"""Auto Functional Item Similarity Engine (Layer 1 + Layer 2 + Layer 3 integration).

Detects items with DIFFERENT names/brands that serve the SAME working purpose / category
of use — e.g., `DUCT TAPE` <-> `PLASTIC TAPE`, `TELTONIKA DEVICE` <-> `GPS DEVICE` —
even when ONNX/VLM are offline.

Layer 1: Editable `functional_concepts` dictionary (smart-split with caution notes).
Layer 2: Enriched `nomic-embed-text-v1.5` 768-d semantic cosine similarity.
Layer 3: Stage 2 Qwen3-VL-4B `functional_purpose` + `search_aliases` fed back in.
"""
from __future__ import annotations

import json
import re
import sqlite3
from collections import defaultdict
from typing import Any

from app.db import new_uuid, utc_now_iso, write_tx
from app.models.jnp_taxonomy import ERP_GROUP_TO_OFFICIAL
from app.services.onnx_embedder import OnnxEmbedder, query_text_vectors


def make_pair_key(id_a: str, id_b: str) -> str:
    a, b = sorted([str(id_a), str(id_b)])
    return f"{a}::{b}"


def _norm_phrase(text: str) -> str:
    up = re.sub(r"[^A-Z0-9\s]", " ", (text or "").upper())
    return " ".join(up.split())


def load_functional_concepts(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT concept_code, label, terms_json, category_hint, caution_note, updated_at FROM functional_concepts ORDER BY concept_code"
    ).fetchall()
    out: list[dict[str, Any]] = []
    for r in rows:
        try:
            terms = [str(t).strip().upper() for t in json.loads(r["terms_json"] or "[]") if str(t).strip()]
        except Exception:
            terms = []
        out.append({
            "concept_code": r["concept_code"],
            "label": r["label"],
            "terms": terms,
            "category_hint": r["category_hint"] or "",
            "caution_note": r["caution_note"] or "",
            "updated_at": r["updated_at"],
        })
    return out


def match_concepts_in_text(text: str, concepts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return every functional concept whose phrase/token appears in `text`."""
    norm = _norm_phrase(text)
    if not norm:
        return []
    padded = f" {norm} "
    matched: list[dict[str, Any]] = []
    for c in concepts:
        hit_term = None
        for term in c["terms"]:
            tn = _norm_phrase(term)
            if not tn:
                continue
            if f" {tn} " in padded:
                hit_term = term
                break
        if hit_term:
            matched.append({
                "concept_code": c["concept_code"],
                "label": c["label"],
                "matched_term": hit_term,
                "category_hint": c["category_hint"],
                "caution_note": c["caution_note"],
                "terms": c["terms"],
            })
    return matched


def detect_functional_concepts(conn: sqlite3.Connection, text: str) -> list[dict[str, Any]]:
    return match_concepts_in_text(text, load_functional_concepts(conn))


def expand_functional_terms(conn: sqlite3.Connection, text: str, max_terms: int = 16) -> tuple[set[str], list[dict[str, Any]]]:
    """Return sibling terms from matched functional concepts for recall expansion."""
    hits = detect_functional_concepts(conn, text)
    extra: set[str] = set()
    for h in hits:
        for t in h["terms"]:
            extra.add(t)
            if len(extra) >= max_terms:
                break
    return extra, hits


def infer_official_pair_for_row(
    row: sqlite3.Row | dict[str, Any],
    nonmanual_map: dict[str, tuple[str, str, str]] | None = None,
) -> tuple[str | None, str | None, str]:
    """Return (official_or_suggested_master, group, source) where source is OFFICIAL|SUGGESTED|NONE."""
    mt = row["master_code"]
    gr = row["group_code"]
    if mt and gr:
        return str(mt), str(gr), "OFFICIAL"
    leg = str(row["legacy_part_no"] or "").strip().upper()
    if len(leg) >= 4 and nonmanual_map and leg[:4] in nonmanual_map:
        sm, sg, _ = nonmanual_map[leg[:4]]
        return sm, sg, "SUGGESTED"
    eg = str(row["item_group_erp"] or "").strip().upper()
    if eg in ERP_GROUP_TO_OFFICIAL:
        sm, sg, _ = ERP_GROUP_TO_OFFICIAL[eg]
        return sm, sg, "SUGGESTED"
    return None, None, "NONE"


def load_nonmanual_map(conn: sqlite3.Connection) -> dict[str, tuple[str, str, str]]:
    out: dict[str, tuple[str, str, str]] = {}
    for r in conn.execute("SELECT legacy_prefix, suggested_master, suggested_group, note FROM nonmanual_group_map").fetchall():
        prefix = (r["legacy_prefix"] or "").strip().upper()
        if prefix:
            out[prefix] = (r["suggested_master"] or "", r["suggested_group"] or "", r["note"] or "")
    return out


def build_enriched_embedding_text(
    row: sqlite3.Row,
    aliases: list[str],
    concepts: list[dict[str, Any]],
) -> str:
    """Rich text fed to nomic-embed-text-v1.5 so items cluster by FUNCTION & USE."""
    attrs: dict[str, Any] = {}
    try:
        attrs = json.loads(row["attributes_json"] or "{}")
    except Exception:
        attrs = {}
    base_text = " ".join(
        str(x) for x in [
            row["name"] or "",
            row["standardized_name"] or "",
            row["item_group_erp"] or "",
            row["parent_group_erp"] or "",
            row["item_type_erp"] or "",
            row["brand"] or "",
            row["ai_caption"] or "",
            attrs.get("functional_purpose") or "",
            " ".join(aliases),
        ] if str(x).strip()
    )
    matched = match_concepts_in_text(base_text, concepts)
    concept_text = " ".join(
        f"{m['label']} {' '.join(m['terms'][:6])}" for m in matched
    )
    return f"{base_text} {concept_text}".strip()


def load_dismissed_pairs(conn: sqlite3.Connection) -> set[str]:
    try:
        return {r[0] for r in conn.execute("SELECT pair_key FROM similarity_dismissals").fetchall()}
    except sqlite3.Error:
        return set()


def dismiss_similarity_pair(
    conn: sqlite3.Connection,
    item_id_a: str,
    item_id_b: str,
    reason: str = "",
    operator_name: str = "Store Operator",
) -> str:
    pk = make_pair_key(item_id_a, item_id_b)
    with write_tx(conn):
        conn.execute(
            """INSERT INTO similarity_dismissals(id, pair_key, reason, operator_name, created_at)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(pair_key) DO UPDATE SET reason=excluded.reason, operator_name=excluded.operator_name, created_at=excluded.created_at""",
            (new_uuid(), pk, reason.strip()[:240], operator_name, utc_now_iso()),
        )
    return pk


def find_similar_items(
    conn: sqlite3.Connection,
    embedder: OnnxEmbedder,
    *,
    query_text: str,
    item_group_erp: str | None = None,
    master_code: str | None = None,
    exclude_id: str | None = None,
    limit: int = 8,
    min_semantic: float = 0.72,
) -> dict[str, Any]:
    """Return functional + semantic similar catalog items even when names differ completely."""
    q = (query_text or "").strip()
    if not q:
        return {"concepts": [], "matches": []}

    concepts = load_functional_concepts(conn)
    q_concepts = match_concepts_in_text(q, concepts)
    q_concept_codes = {c["concept_code"] for c in q_concepts}
    dismissed = load_dismissed_pairs(conn)

    # Layer 1: Scan active items for overlapping functional concepts (fast for ~2.5k–15k rows)
    score_map: dict[str, dict[str, Any]] = {}
    if q_concepts:
        rows = conn.execute(
            """SELECT id, erp_id, part_no, part_no_status, name, standardized_name,
                      item_group_erp, parent_group_erp, master_code, group_code,
                      ai_caption, attributes_json, brand
               FROM items
               WHERE record_status = 'ACTIVE' AND deleted_at IS NULL"""
        ).fetchall()
        # Batch active aliases for concept matching
        alias_map: dict[str, list[str]] = defaultdict(list)
        for ar in conn.execute("SELECT item_id, alias FROM item_aliases WHERE deleted_at IS NULL").fetchall():
            alias_map[str(ar[0])].append(str(ar[1]))

        q_eg = (item_group_erp or "").strip().upper()
        q_mt = (master_code or "").strip().upper()
        for r in rows:
            iid = str(r["id"])
            if exclude_id and iid == exclude_id:
                continue
            if exclude_id and make_pair_key(exclude_id, iid) in dismissed:
                continue
            hay = " ".join([
                r["name"] or "",
                r["standardized_name"] or "",
                r["ai_caption"] or "",
                " ".join(alias_map.get(iid, [])),
            ])
            r_concepts = match_concepts_in_text(hay, concepts)
            overlap = [c for c in r_concepts if c["concept_code"] in q_concept_codes]
            if not overlap:
                continue
            top_c = overlap[0]
            base_score = 0.68
            same_cat = False
            if q_eg and (r["item_group_erp"] or "").strip().upper() == q_eg:
                base_score += 0.10
                same_cat = True
            elif q_mt and (r["master_code"] or "").strip().upper() == q_mt:
                base_score += 0.06
                same_cat = True
            score_map[iid] = {
                "item_id": iid,
                "erp_id": r["erp_id"],
                "part_no": r["part_no"],
                "part_no_status": r["part_no_status"],
                "standardized_name": r["standardized_name"],
                "item_group_erp": r["item_group_erp"],
                "parent_group_erp": r["parent_group_erp"],
                "master_code": r["master_code"],
                "group_code": r["group_code"],
                "brand": r["brand"],
                "score": round(min(0.84, base_score), 4),
                "match_type": "FUNCTIONAL",
                "concept_code": top_c["concept_code"],
                "concept_label": top_c["label"],
                "caution_note": top_c["caution_note"],
                "same_category": same_cat,
                "reason": f"Same function: {top_c['label']} ({top_c['concept_code']})",
            }

    # Layer 2: Semantic cosine similarity via nomic-embed-text-v1.5 ONNX
    qvec = embedder.embed_text(q, prefix="search_query: ")
    if qvec is not None:
        vec_hits = query_text_vectors(conn, qvec, limit=25)
        q_eg = (item_group_erp or "").strip().upper()
        for iid, cos in vec_hits.items():
            if exclude_id and iid == exclude_id:
                continue
            if exclude_id and make_pair_key(exclude_id, iid) in dismissed:
                continue
            if cos < min_semantic:
                continue
            row = conn.execute(
                """SELECT id, erp_id, part_no, part_no_status, standardized_name,
                          item_group_erp, parent_group_erp, master_code, group_code, brand
                   FROM items WHERE id = ? AND record_status = 'ACTIVE' AND deleted_at IS NULL""",
                (iid,),
            ).fetchone()
            if not row:
                continue
            boost = 0.06 if (q_eg and (row["item_group_erp"] or "").strip().upper() == q_eg) else 0.0
            eff = round(min(0.84, cos + boost), 4)
            if iid in score_map:
                score_map[iid]["score"] = max(score_map[iid]["score"], eff)
                score_map[iid]["semantic_score"] = round(cos, 3)
            else:
                score_map[iid] = {
                    "item_id": iid,
                    "erp_id": row["erp_id"],
                    "part_no": row["part_no"],
                    "part_no_status": row["part_no_status"],
                    "standardized_name": row["standardized_name"],
                    "item_group_erp": row["item_group_erp"],
                    "parent_group_erp": row["parent_group_erp"],
                    "master_code": row["master_code"],
                    "group_code": row["group_code"],
                    "brand": row["brand"],
                    "score": eff,
                    "semantic_score": round(cos, 3),
                    "match_type": "SEMANTIC",
                    "concept_code": None,
                    "concept_label": None,
                    "caution_note": "Verify technical spec & use-case before merging.",
                    "same_category": bool(boost),
                    "reason": f"High semantic similarity ({int(cos * 100)}% meaning match)",
                }

    ranked = sorted(score_map.values(), key=lambda x: x["score"], reverse=True)[:limit]
    return {
        "concepts": [
            {
                "concept_code": c["concept_code"],
                "label": c["label"],
                "matched_term": c["matched_term"],
                "category_hint": c["category_hint"],
                "caution_note": c["caution_note"],
            }
            for c in q_concepts
        ],
        "matches": ranked,
    }


def scan_similar_clusters(conn: sqlite3.Connection, embedder: OnnxEmbedder | None = None) -> dict[str, int]:
    """Scan catalog for FUNCTIONAL same-use clusters and populate `duplicate_clusters`."""
    now = utc_now_iso()
    concepts = load_functional_concepts(conn)
    dismissed_sigs = {
        r[0]
        for r in conn.execute("SELECT normalized_signature FROM duplicate_clusters WHERE status IN ('DISMISSED', 'RESOLVED')").fetchall()
    }
    rows = conn.execute(
        """SELECT id, name, standardized_name, item_group_erp, parent_group_erp, ai_caption, dup_cluster_id
           FROM items WHERE record_status = 'ACTIVE' AND is_placeholder = 0 AND deleted_at IS NULL"""
    ).fetchall()
    alias_map: dict[str, list[str]] = defaultdict(list)
    for ar in conn.execute("SELECT item_id, alias FROM item_aliases WHERE deleted_at IS NULL").fetchall():
        alias_map[str(ar[0])].append(str(ar[1]))

    concept_buckets: dict[str, list[str]] = defaultdict(list)
    concept_meta: dict[str, dict[str, Any]] = {c["concept_code"]: c for c in concepts}

    for r in rows:
        iid = str(r["id"])
        hay = " ".join([
            r["name"] or "",
            r["standardized_name"] or "",
            r["ai_caption"] or "",
            " ".join(alias_map.get(iid, [])),
        ])
        for m in match_concepts_in_text(hay, concepts):
            concept_buckets[m["concept_code"]].append(iid)

    created = 0
    updated = 0
    with write_tx(conn):
        for code, item_ids in concept_buckets.items():
            uniq_ids = sorted(set(item_ids))
            if len(uniq_ids) < 2 or len(uniq_ids) > 40:
                # Skip ultra-broad buckets (>40) to avoid noisy giant clusters
                continue
            sig = f"FUNC::{code}"
            if sig in dismissed_sigs:
                continue
            meta = concept_meta[code]
            reason = f"Same function: {meta['label']} — {meta['caution_note']}"
            existing = conn.execute(
                "SELECT id FROM duplicate_clusters WHERE normalized_signature = ?", (sig,)
            ).fetchone()
            if existing:
                cid = existing["id"]
                conn.execute(
                    "UPDATE duplicate_clusters SET status='OPEN', cluster_type='FUNCTIONAL', reason=?, updated_at=? WHERE id=?",
                    (reason, now, cid),
                )
                updated += 1
            else:
                cid = new_uuid()
                conn.execute(
                    """INSERT INTO duplicate_clusters(id, normalized_signature, status, cluster_type, reason, updated_at)
                       VALUES (?, ?, 'OPEN', 'FUNCTIONAL', ?, ?)""",
                    (cid, sig, reason, now),
                )
                created += 1
            # Attach only items not already in a stricter EXACT cluster
            for iid in uniq_ids:
                conn.execute(
                    "UPDATE items SET dup_cluster_id = ? WHERE id = ? AND dup_cluster_id IS NULL",
                    (cid, iid),
                )

    return {"clusters_created": created, "clusters_updated": updated}
