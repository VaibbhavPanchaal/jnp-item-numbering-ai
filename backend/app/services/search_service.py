"""Hybrid Search Engine using targeted B-tree indexes, FTS5 prefix BM25,
RapidFuzz typo/word-order matching, JNP Hindi/Gujarati aliases, and sqlite-vec 768-d.
"""
from __future__ import annotations

import json
import re
import sqlite3
from typing import Any

from rapidfuzz import fuzz

from app.models.jnp_code import expand_query_tokens, normalize_for_match, strip_brand_tokens
from app.services.onnx_embedder import (
    OnnxEmbedder,
    query_image_vectors,
    query_text_vectors,
)


def _build_item_dict(
    row: sqlite3.Row,
    aliases: list[str],
    images: list[dict[str, Any]],
    primary_thumb: str | None,
) -> dict[str, Any]:
    alt_uoms = []
    attrs = {}
    try:
        alt_uoms = json.loads(row["alt_uoms_json"] or "[]")
    except Exception:
        pass
    try:
        attrs = json.loads(row["attributes_json"] or "{}")
    except Exception:
        pass
    erp_checklist: dict[str, bool] = {}
    try:
        raw_cl = row["erp_checklist_json"] if "erp_checklist_json" in row.keys() else "{}"
        erp_checklist = json.loads(raw_cl or "{}")
    except Exception:
        erp_checklist = {}
    return {
        "id": row["id"],
        "erp_id": row["erp_id"],
        "part_no": row["part_no"],
        "conflict_code": row["conflict_code"],
        "legacy_part_no": row["legacy_part_no"],
        "oem_part_no": row["oem_part_no"],
        "short_name": row["short_name"],
        "name": row["name"],
        "standardized_name": row["standardized_name"],
        "normalized_name": row["normalized_name"],
        "master_code": row["master_code"],
        "group_code": row["group_code"],
        "type_code": row["type_code"],
        "spec_code": row["spec_code"],
        "run_no": row["run_no"],
        "tax_name": row["tax_name"],
        "item_type_erp": row["item_type_erp"],
        "item_group_erp": row["item_group_erp"],
        "parent_group_erp": row["parent_group_erp"],
        "primary_uom": row["primary_uom"],
        "alt_uoms": alt_uoms,
        "hsn_code": row["hsn_code"],
        "purchase_account": row["purchase_account"],
        "brand": row["brand"],
        "attributes": attrs,
        "ai_caption": row["ai_caption"],
        "record_status": row["record_status"],
        "part_no_status": row["part_no_status"],
        "numbering_scheme": row["numbering_scheme"] if "numbering_scheme" in row.keys() else "GENERAL_11",
        "is_placeholder": bool(row["is_placeholder"]),
        "swapped_short_flag": bool(row["swapped_short_flag"]),
        "needs_rename_note": bool(row["needs_rename_note"]),
        "dup_cluster_id": row["dup_cluster_id"],
        "needs_erp_export": bool(row["needs_erp_export"]),
        "erp_sync_status": row["erp_sync_status"] if "erp_sync_status" in row.keys() else "SYNCED",
        "erp_checklist": erp_checklist,
        "erp_added_at": row["erp_added_at"] if "erp_added_at" in row.keys() else None,
        "erp_remind_after": row["erp_remind_after"] if "erp_remind_after" in row.keys() else None,
        "is_brand_override": bool(row["is_brand_override"]),
        "curated_by_user": bool(row["curated_by_user"]),
        "merged_into_id": row["merged_into_id"],
        "origin_pc_id": row["origin_pc_id"],
        "updated_at": row["updated_at"],
        "primary_thumb_url": primary_thumb,
        "aliases": aliases,
        "images": images,
    }


def rows_to_item_dicts(
    conn: sqlite3.Connection,
    rows: list[sqlite3.Row],
    include_images: bool = True,
) -> list[dict[str, Any]]:
    """Batch-hydrate items with aliases & images in 2 queries (eliminates N+1)."""
    if not rows:
        return []
    ids = [str(r["id"]) for r in rows]
    placeholders = ",".join("?" for _ in ids)

    alias_map: dict[str, list[str]] = {iid: [] for iid in ids}
    for ar in conn.execute(
        f"SELECT item_id, alias FROM item_aliases WHERE item_id IN ({placeholders}) AND deleted_at IS NULL ORDER BY alias",
        ids,
    ).fetchall():
        alias_map[str(ar["item_id"])].append(ar["alias"])

    images_map: dict[str, list[dict[str, Any]]] = {iid: [] for iid in ids}
    primary_map: dict[str, str | None] = {iid: None for iid in ids}
    if include_images:
        for ir in conn.execute(
            f"""SELECT id, item_id, file_path, thumb_path, sha256, is_primary, width, height
                FROM item_images WHERE item_id IN ({placeholders}) AND deleted_at IS NULL
                ORDER BY is_primary DESC, updated_at DESC""",
            ids,
        ).fetchall():
            iid = str(ir["item_id"])
            t_url = f"/api/files/{ir['thumb_path']}" if ir["thumb_path"] else None
            o_url = f"/api/files/{ir['file_path']}" if ir["file_path"] else None
            if ir["is_primary"] or primary_map[iid] is None:
                primary_map[iid] = t_url
            images_map[iid].append({
                "id": ir["id"],
                "item_id": iid,
                "thumb_url": t_url,
                "orig_url": o_url,
                "sha256": ir["sha256"],
                "is_primary": bool(ir["is_primary"]),
                "width": ir["width"],
                "height": ir["height"],
            })

    return [
        _build_item_dict(r, alias_map[str(r["id"])], images_map[str(r["id"])], primary_map[str(r["id"])])
        for r in rows
    ]


def row_to_item_dict(conn: sqlite3.Connection, row: sqlite3.Row, include_images: bool = True) -> dict[str, Any]:
    return rows_to_item_dicts(conn, [row], include_images=include_images)[0]


def exact_lookup(conn: sqlite3.Connection, query: str) -> list[sqlite3.Row]:
    """O(log N) exact lookup via B-tree / partial UNIQUE indexes.

    NOTE: Does NOT treat generic `short_name` (e.g. "PIPE") as a 100% exact hijack —
    short_name still scores highly in lexical ranking without suppressing other matches
    or skipping Stage 2 AI enrichment.
    """
    q = query.strip()
    if not q:
        return []
    up = q.upper()
    norm = normalize_for_match(q)

    rows = conn.execute(
        """SELECT * FROM items
           WHERE record_status = 'ACTIVE' AND deleted_at IS NULL
             AND (
                  part_no = ?
               OR erp_id = ?
               OR legacy_part_no = ?
               OR oem_part_no = ?
               OR hsn_code = ?
               OR normalized_name = ?
             )
           LIMIT 10""",
        (up, q, up, up, up, norm),
    ).fetchall()
    return rows


def _extract_decimals(raw_query: str) -> list[str]:
    return re.findall(r"\b\d+\.\d+\b", raw_query or "")


def _fts_terms(tokens: set[str] | list[str]) -> list[str]:
    safe_terms: list[str] = []
    seen: set[str] = set()
    for tok in tokens:
        # Skip dotted decimal fragments so "1.5" is matched literally via LIKE instead of "15"*
        if "." in tok:
            continue
        cleaned = re.sub(r"[^\w]", "", tok.upper(), flags=re.UNICODE).replace("_", "")
        if len(cleaned) >= 2 and cleaned not in seen:
            seen.add(cleaned)
            safe_terms.append(f'"{cleaned}"*')
    return safe_terms


def _fts_query_string(expanded_tokens: set[str], operator: str = "OR", max_terms: int = 16) -> str:
    safe_terms = _fts_terms(sorted(expanded_tokens))
    if not safe_terms:
        return ""
    return f" {operator} ".join(safe_terms[:max_terms])


def hybrid_search(
    conn: sqlite3.Connection,
    embedder: OnnxEmbedder,
    *,
    query_text: str = "",
    image_bytes_list: list[bytes] | None = None,
    master_code: str | None = None,
    group_code: str | None = None,
    parent_group_erp: str | None = None,
    item_group_erp: str | None = None,
    include_archived: bool = False,
    limit: int = 12,
) -> list[dict[str, Any]]:
    """Combine Exact (1.00), FTS5 (AND->OR)+RapidFuzz, Functional Concepts, nomic text cosine, and SigLIP image cosine."""
    from app.services.similarity_service import load_functional_concepts, match_concepts_in_text

    q = (query_text or "").strip()
    imgs = image_bytes_list or []
    has_text = bool(q)
    has_img = bool(imgs)

    if not has_text and not has_img:
        return []

    # Optional category/sub-category scope filter clauses
    scope_clauses: list[str] = ["deleted_at IS NULL"]
    scope_params: list[Any] = []
    if not include_archived:
        scope_clauses.append("record_status = 'ACTIVE'")
    if master_code:
        scope_clauses.append("master_code = ?")
        scope_params.append(master_code.upper().strip())
    if group_code:
        scope_clauses.append("group_code = ?")
        scope_params.append(group_code.upper().strip())
    if parent_group_erp:
        if parent_group_erp == "__NONE__":
            scope_clauses.append("(parent_group_erp IS NULL OR trim(parent_group_erp) = '')")
        else:
            scope_clauses.append("upper(parent_group_erp) = ?")
            scope_params.append(parent_group_erp.upper().strip())
    if item_group_erp:
        scope_clauses.append("upper(item_group_erp) = ?")
        scope_params.append(item_group_erp.upper().strip())

    # 1. Exact short-circuit (uses B-tree / partial UNIQUE indexes; ignores generic short_name hijack)
    exact_hits: dict[str, float] = {}
    if has_text:
        for r in exact_lookup(conn, q):
            exact_hits[r["id"]] = 1.0

    # 2. Functional Concepts (Layer 1 — different name, same working purpose!)
    concepts = load_functional_concepts(conn) if has_text else []
    q_concepts = match_concepts_in_text(q, concepts) if has_text else []
    q_concept_codes = {c["concept_code"] for c in q_concepts}
    func_terms: set[str] = set()
    for c in q_concepts:
        for t in c["terms"]:
            func_terms.add(t)

    # 3. FTS5 prefix BM25 (AND on primary tokens first, then OR with synonyms & functional terms)
    text_candidates: set[str] = set()
    direct_alias_hits: set[str] = set()
    expanded_tokens: set[str] = set()
    decimals = _extract_decimals(q) if has_text else []
    if has_text:
        raw_tokens = [tok for tok in q.upper().split() if len(tok.strip()) >= 1]
        expanded_tokens = expand_query_tokens(q)

        # Pass A: strict AND across raw query terms (precision for multi-word queries)
        and_expr = _fts_query_string(set(raw_tokens), operator="AND", max_terms=8)
        if and_expr:
            try:
                for fr in conn.execute(
                    "SELECT item_id FROM items_fts WHERE items_fts MATCH ? ORDER BY bm25(items_fts) LIMIT 60",
                    (and_expr,),
                ).fetchall():
                    text_candidates.add(str(fr["item_id"]))
            except Exception:
                pass

        # Pass B: OR across expanded typo/synonym/functional tokens if fewer than 10 hits (or functional query)
        if len(text_candidates) < 10 or q_concepts:
            or_pool = set(expanded_tokens)
            for ft in func_terms:
                for part in ft.split():
                    if len(part) >= 3:
                        or_pool.add(part)
            or_expr = _fts_query_string(or_pool, operator="OR", max_terms=24)
            if or_expr:
                try:
                    for fr in conn.execute(
                        "SELECT item_id FROM items_fts WHERE items_fts MATCH ? ORDER BY bm25(items_fts) LIMIT 80",
                        (or_expr,),
                    ).fetchall():
                        text_candidates.add(str(fr["item_id"]))
                except Exception:
                    pass

        # Decimal literal safeguard (e.g., "1.5" matches "1.5" in name, NOT "M-15(G)")
        if decimals:
            for dec in decimals[:3]:
                for lr in conn.execute(
                    """SELECT id FROM items
                       WHERE record_status='ACTIVE' AND deleted_at IS NULL
                         AND (upper(name) LIKE ? OR short_name LIKE ?)
                       LIMIT 40""",
                    (f"%{dec}%", f"%{dec}%"),
                ).fetchall():
                    text_candidates.add(str(lr["id"]))

        # Direct Unicode alias match (handles Hindi/Gujarati terms via idx_item_aliases_alias)
        for ar in conn.execute(
            """SELECT item_id FROM item_aliases
               WHERE deleted_at IS NULL AND (alias = ? OR alias LIKE ?)
               LIMIT 25""",
            (q.upper(), f"%{q.upper()}%"),
        ).fetchall():
            aid = str(ar["item_id"])
            text_candidates.add(aid)
            direct_alias_hits.add(aid)

        # Normalized substring LIKE fallback for short typos / concatenated tokens (e.g., "12MM", "3DX")
        if len(text_candidates) < 12:
            for tok in list(expanded_tokens)[:6]:
                if len(tok) >= 2 and "." not in tok:
                    for lr in conn.execute(
                        """SELECT id FROM items
                           WHERE record_status = 'ACTIVE' AND deleted_at IS NULL
                             AND (normalized_name LIKE ? OR upper(name) LIKE ? OR upper(short_name) = ?)
                           LIMIT 30""",
                        (f"%{tok}%", f"%{tok}%", tok),
                    ).fetchall():
                        text_candidates.add(str(lr["id"]))

    # 4. Semantic text vector (nomic-embed-text-v1.5 INT8 ONNX)
    text_vec_scores: dict[str, float] = {}
    if has_text:
        tvec = embedder.embed_text(q, prefix="search_query: ")
        if tvec is not None:
            text_vec_scores = query_text_vectors(conn, tvec, limit=30)

    # 5. Visual image vector (SigLIP INT8 ONNX, MAX per item_id across up to 5 photos)
    img_vec_scores: dict[str, float] = {}
    if has_img:
        for raw_img in imgs[:3]:
            ivec = embedder.embed_image_bytes(raw_img)
            if ivec is not None:
                hits = query_image_vectors(conn, ivec, limit=35)
                for iid, sc in hits.items():
                    if sc > img_vec_scores.get(iid, -1.0):
                        img_vec_scores[iid] = sc

    # Dynamic weights per blueprint
    has_tvec = bool(text_vec_scores)
    has_ivec = bool(img_vec_scores)
    if has_img and has_text:
        w_lex, w_tvec, w_ivec = (0.25, 0.25, 0.50) if (has_tvec and has_ivec) else (
            (0.45, 0.0, 0.55) if has_ivec else (0.75, 0.25, 0.0) if has_tvec else (1.0, 0.0, 0.0)
        )
    elif has_img:
        w_lex, w_tvec, w_ivec = (0.15, 0.20, 0.65) if (has_tvec and has_ivec) else (
            (0.25, 0.0, 0.75) if has_ivec else (1.0, 0.0, 0.0)
        )
    else:
        w_lex, w_tvec, w_ivec = (0.50, 0.50, 0.0) if has_tvec else (1.0, 0.0, 0.0)

    all_ids = set(exact_hits) | set(text_candidates) | set(text_vec_scores) | set(img_vec_scores)
    if not all_ids:
        return []

    placeholders = ",".join("?" for _ in all_ids)
    scope_sql = " AND ".join(scope_clauses)
    rows = conn.execute(
        f"SELECT * FROM items WHERE id IN ({placeholders}) AND {scope_sql}",
        [*list(all_ids), *scope_params],
    ).fetchall()
    if not rows:
        return []

    q_norm = normalize_for_match(q)
    q_nobrand = strip_brand_tokens(q)

    # Hydrate all matched rows in 2 batched queries (zero N+1)
    item_dicts = rows_to_item_dicts(conn, rows, include_images=True)
    results: list[dict[str, Any]] = []
    for r, item_dict in zip(rows, item_dicts):
        iid = r["id"]
        func_match_info = None
        if q_concepts:
            cand_hay = " ".join([
                r["name"] or "",
                r["standardized_name"] or "",
                r["ai_caption"] or "",
                " ".join(item_dict.get("aliases") or []),
            ])
            r_concepts = match_concepts_in_text(cand_hay, concepts)
            overlap = [c for c in r_concepts if c["concept_code"] in q_concept_codes]
            if overlap:
                func_match_info = {
                    "concept_code": overlap[0]["concept_code"],
                    "label": overlap[0]["label"],
                    "caution_note": overlap[0]["caution_note"],
                }

        if iid in exact_hits:
            final_score = 1.0
            match_reason = "EXACT"
            lex_score = 1.0
        else:
            cand_norm = r["normalized_name"] or normalize_for_match(r["name"])
            cand_nobrand = strip_brand_tokens(r["name"])
            if has_text:
                rf_full = fuzz.token_set_ratio(q_norm, cand_norm) / 100.0
                rf_nb = fuzz.token_set_ratio(q_nobrand, cand_nobrand) / 100.0 if q_nobrand else rf_full
                rf_sort = fuzz.token_sort_ratio(q_nobrand, cand_nobrand) / 100.0 if q_nobrand else rf_full
                rf_ratio = fuzz.ratio(q_norm, cand_norm) / 100.0
                lex_score = (0.50 * max(rf_full, rf_nb)) + (0.30 * rf_sort) + (0.20 * rf_ratio)
                # Literal substring containment (respects dotted decimals!)
                up_q = q.upper()
                if decimals:
                    if all(d in (r["name"] or "").upper() for d in decimals):
                        lex_score = max(lex_score, 0.88)
                    else:
                        lex_score *= 0.35
                elif q_norm and q_norm in cand_norm:
                    lex_score = max(lex_score, 0.88 if len(q_norm) >= 5 else 0.78)
                # Short-name exact match ranks high (0.90) without hijacking Stage 2 as 1.00
                if r["short_name"] and r["short_name"].strip().upper() == up_q:
                    lex_score = max(lex_score, 0.90)
                if (r["part_no"] and r["part_no"].startswith(up_q)) or (r["legacy_part_no"] and r["legacy_part_no"].startswith(up_q)):
                    lex_score = max(lex_score, 0.90)
                if (r["oem_part_no"] and up_q in r["oem_part_no"]):
                    lex_score = max(lex_score, 0.92)
                if iid in direct_alias_hits:
                    lex_score = max(lex_score, 0.90)
                # Functional similarity floor (e.g. DUCT TAPE <-> PLASTIC TAPE, TELTONIKA <-> GPS DEVICE)
                is_pure_func = False
                if func_match_info and lex_score < 0.72:
                    lex_score = 0.72
                    is_pure_func = True
                # Numeric spec guard (skip for decimal queries already guarded above)
                if not decimals:
                    q_nums = set(re.findall(r"\b\d+\b", q_norm))
                    if q_nums:
                        cand_nums = set(re.findall(r"\b\d+\b", cand_norm))
                        if not q_nums.issubset(cand_nums):
                            lex_score *= 0.65
            else:
                lex_score = 0.0
                is_pure_func = False

            tvec_sc = text_vec_scores.get(iid, 0.0)
            ivec_sc = img_vec_scores.get(iid, 0.0)
            final_score = w_lex * lex_score + w_tvec * tvec_sc + w_ivec * ivec_sc
            if has_text and is_pure_func and ivec_sc < 0.7:
                match_reason = "FUNCTIONAL"
            else:
                match_reason = "VISUAL" if (ivec_sc > lex_score and ivec_sc > tvec_sc) else (
                    "SEMANTIC" if (tvec_sc > lex_score) else "TEXT_FUZZY"
                )

        brand_only_match = False
        if has_text and q_nobrand and strip_brand_tokens(r["name"]) == q_nobrand and q_norm != normalize_for_match(r["name"]):
            brand_only_match = True

        results.append({
            "item": item_dict,
            "score": round(min(1.0, final_score), 4),
            "scores": {
                "exact": round(exact_hits.get(iid, 0.0), 3),
                "lexical": round(lex_score, 3) if iid not in exact_hits else 1.0,
                "text_vec": round(text_vec_scores.get(iid, 0.0), 3),
                "image_vec": round(img_vec_scores.get(iid, 0.0), 3),
            },
            "match_reason": match_reason,
            "brand_only_diff": brand_only_match,
            "functional_match": func_match_info,
        })

    results.sort(key=lambda x: x["score"], reverse=True)
    return results[:limit]
