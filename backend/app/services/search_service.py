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
        "is_placeholder": bool(row["is_placeholder"]),
        "swapped_short_flag": bool(row["swapped_short_flag"]),
        "needs_rename_note": bool(row["needs_rename_note"]),
        "dup_cluster_id": row["dup_cluster_id"],
        "needs_erp_export": bool(row["needs_erp_export"]),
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
    """O(log N) exact lookup via B-tree / partial UNIQUE indexes."""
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
               OR short_name = ?
               OR hsn_code = ?
               OR normalized_name = ?
             )
           LIMIT 10""",
        (up, q, up, up, up, up, norm),
    ).fetchall()
    return rows


def _fts_query_string(expanded_tokens: set[str]) -> str:
    safe_terms = []
    for tok in sorted(expanded_tokens):
        # Allow ASCII alphanumerics + Unicode letters/marks (Hindi/Gujarati aliases)
        cleaned = re.sub(r"[^\w]", "", tok.upper(), flags=re.UNICODE).replace("_", "")
        if len(cleaned) >= 2:
            safe_terms.append(f'"{cleaned}"*')
    if not safe_terms:
        return ""
    return " OR ".join(safe_terms[:12])


def hybrid_search(
    conn: sqlite3.Connection,
    embedder: OnnxEmbedder,
    *,
    query_text: str = "",
    image_bytes_list: list[bytes] | None = None,
    limit: int = 12,
) -> list[dict[str, Any]]:
    """Combine Exact (1.00), FTS5+RapidFuzz, nomic text cosine, and SigLIP image cosine."""
    q = (query_text or "").strip()
    imgs = image_bytes_list or []
    has_text = bool(q)
    has_img = bool(imgs)

    if not has_text and not has_img:
        return []

    # 1. Exact short-circuit (uses B-tree / partial UNIQUE indexes)
    exact_hits: dict[str, float] = {}
    if has_text:
        for r in exact_lookup(conn, q):
            exact_hits[r["id"]] = 1.0

    # 2. FTS5 prefix BM25 + Synonym/Typo expansion + Unicode alias lookup
    text_candidates: set[str] = set()
    direct_alias_hits: set[str] = set()
    expanded_tokens: set[str] = set()
    if has_text:
        expanded_tokens = expand_query_tokens(q)
        fts_expr = _fts_query_string(expanded_tokens)
        if fts_expr:
            try:
                fts_rows = conn.execute(
                    """SELECT item_id
                       FROM items_fts
                       WHERE items_fts MATCH ?
                       ORDER BY bm25(items_fts)
                       LIMIT 40""",
                    (fts_expr,),
                ).fetchall()
                for fr in fts_rows:
                    text_candidates.add(str(fr["item_id"]))
            except Exception:
                pass

        # Direct Unicode alias match (handles Hindi/Gujarati terms via idx_item_aliases_alias)
        alias_hits = conn.execute(
            """SELECT item_id FROM item_aliases
               WHERE deleted_at IS NULL AND (alias = ? OR alias LIKE ?)
               LIMIT 20""",
            (q.upper(), f"%{q.upper()}%"),
        ).fetchall()
        for ar in alias_hits:
            aid = str(ar["item_id"])
            text_candidates.add(aid)
            direct_alias_hits.add(aid)

        # RapidFuzz pass on direct normalized LIKE fallback for short typos
        if len(text_candidates) < 8:
            for tok in list(expanded_tokens)[:4]:
                if len(tok) >= 3:
                    like_rows = conn.execute(
                        """SELECT id FROM items
                           WHERE record_status = 'ACTIVE' AND deleted_at IS NULL
                             AND (normalized_name LIKE ? OR upper(name) LIKE ?)
                           LIMIT 20""",
                        (f"%{tok}%", f"%{tok}%"),
                    ).fetchall()
                    for lr in like_rows:
                        text_candidates.add(str(lr["id"]))

    # 3. Semantic text vector (nomic-embed-text-v1.5 INT8 ONNX)
    text_vec_scores: dict[str, float] = {}
    if has_text:
        tvec = embedder.embed_text(q, prefix="search_query: ")
        if tvec is not None:
            text_vec_scores = query_text_vectors(conn, tvec, limit=25)

    # 4. Visual image vector (SigLIP INT8 ONNX, MAX per item_id across up to 5 photos)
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
    rows = conn.execute(
        f"SELECT * FROM items WHERE id IN ({placeholders}) AND record_status = 'ACTIVE' AND deleted_at IS NULL",
        list(all_ids),
    ).fetchall()

    q_norm = normalize_for_match(q)
    q_nobrand = strip_brand_tokens(q)

    # Hydrate all matched rows in 2 batched queries (zero N+1)
    item_dicts = rows_to_item_dicts(conn, rows, include_images=True)
    results: list[dict[str, Any]] = []
    for r, item_dict in zip(rows, item_dicts):
        iid = r["id"]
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
                # Blend token_set (catches subset queries like "OPC 53" -> "OPC 53 GRADE CEMENT")
                # with token_sort & ratio so shorter/tighter matches rank above noisy supersets.
                lex_score = (0.50 * max(rf_full, rf_nb)) + (0.30 * rf_sort) + (0.20 * rf_ratio)
                # Boost synonym-canonical substring containment slightly (e.g., GHAMELA -> TAGARA)
                if q_norm and q_norm in cand_norm:
                    lex_score = max(lex_score, 0.88 if len(q_norm) >= 5 else 0.78)
                up_q = q.upper()
                if (r["part_no"] and r["part_no"].startswith(up_q)) or (r["legacy_part_no"] and r["legacy_part_no"].startswith(up_q)):
                    lex_score = max(lex_score, 0.90)
                if (r["oem_part_no"] and up_q in r["oem_part_no"]):
                    lex_score = max(lex_score, 0.92)
                # Direct Unicode alias match (e.g., Hindi/Gujarati alias)
                if iid in direct_alias_hits:
                    lex_score = max(lex_score, 0.90)
                # Numeric spec guard: if query specifies a number like 53/43/33/16 and candidate lacks it, penalize
                q_nums = set(re.findall(r"\b\d+\b", q_norm))
                if q_nums:
                    cand_nums = set(re.findall(r"\b\d+\b", cand_norm))
                    if not q_nums.issubset(cand_nums):
                        lex_score *= 0.65
            else:
                lex_score = 0.0

            tvec_sc = text_vec_scores.get(iid, 0.0)
            ivec_sc = img_vec_scores.get(iid, 0.0)
            final_score = w_lex * lex_score + w_tvec * tvec_sc + w_ivec * ivec_sc
            match_reason = "VISUAL" if (ivec_sc > lex_score and ivec_sc > tvec_sc) else (
                "SEMANTIC" if (tvec_sc > lex_score) else "TEXT_FUZZY"
            )

        # Brand-only difference detection (Rule 06 warning banner!)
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
        })

    results.sort(key=lambda x: x["score"], reverse=True)
    return results[:limit]
