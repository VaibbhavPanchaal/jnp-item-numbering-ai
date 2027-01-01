"""Two-Stage JNP Numbering Agent (zero UI freeze).

Stage 1 (<1 s deterministic): Exact + FTS5 + RapidFuzz + ONNX vectors + Rule draft.
Stage 2 (async SSE via llama-server): Qwen3-VL-4B OCR/JSON enrichment + re-rank.
"""
from __future__ import annotations

import json
import re
import sqlite3
import time
from typing import Any

from app.config import Settings
from app.db import new_uuid, utc_now_iso, write_tx
from app.models.jnp_code import (
    InvalidJnpCodeError,
    extract_spec_from_name,
    normalize_spec_code,
    preview_next_code,
    standardize_item_name,
    suggest_type_code,
)
from app.models.jnp_taxonomy import OFFICIAL_PAIR_MAP
from app.services.llama_client import LlamaServerClient
from app.services.onnx_embedder import OnnxEmbedder
from app.services.search_service import hybrid_search


def _guess_master_group_from_text(text: str) -> tuple[str | None, str | None, str]:
    up = (text or "").upper()
    if any(k in up for k in ("CHEMICAL", "ACID", "SOLVENT", "REAGENT")):
        return ("MT", "AD", "CH (CHEMICAL) is undefined in Manual v1.0 — closest official option is MT-AD (confirm or escalate).")
    if any(k in up for k in ("PAINT", "PRIMER", "ENAMEL", "THINNER", "THINER", "COATING", "PUTTY", "CRACK SEAL")):
        return ("MT", "AD", "Paint & Coating is non-manual MTPC — closest official Manual v1.0 group is MT-AD.")
    if any(k in up for k in ("CEMENT", "OPC", "PPC")):
        return ("MT", "CM", "")
    if any(k in up for k in ("TMT", "REBAR", "SARIYA", "MS PLATE", "ANGLE", "CHANNEL", "SHUTTERING", "SCAFFOLDING")):
        return ("MT", "ST", "")
    if any(k in up for k in ("PIPE", "ELBOW", "TEE", "VALVE", "NIPPLE", "COLLAR", "RUBBER RING", "UPVC", "CPVC", "GI ", "DI ", "HDPE", "SWR")):
        return ("MT", "PI", "")
    if any(k in up for k in ("PRECAST", "RCC RING", "U DRAIN", "SLUICE GATE", "MANHOLE")):
        return ("MT", "PR", "")
    if any(k in up for k in ("AGGREGATE", "GSB", "KAPCHI")):
        return ("MT", "AG", "")
    if "SAND" in up or "RETI" in up:
        return ("MT", "SA", "")
    if any(k in up for k in ("BRICK", "BLOCK", "KERB")):
        return ("MT", "BK", "")
    if "BITUM" in up:
        return ("MT", "BT", "")
    if "RMC" in up or "READY MIX" in up:
        return ("MT", "RM", "")
    if any(k in up for k in ("ADHESIVE", "EPOXY", "FEVIKWIK", "SEALANT", "SILICON")):
        return ("MT", "AD", "")
    if any(k in up for k in ("EXCAVATOR", "KOMATSU", "HITACHI", "PC210", "EX210")):
        return ("EQ", "EX", "")
    if any(k in up for k in ("JCB", "3DX", "4DX", "BACK LOADER", "BACKHOE")):
        return ("EQ", "BL", "")
    if any(k in up for k in ("GENERATOR", "DG SET", "GENSET", "KVA")):
        return ("EQ", "GN", "")
    if any(k in up for k in ("PUMP", "SUBMERSIBLE", "DEWATERING")):
        return ("EQ", "PU", "")
    if any(k in up for k in ("HYDRA", "FRANNA")):
        return ("EQ", "HD", "")
    if any(k in up for k in ("HYVA", "TIPPER")):
        return ("EQ", "HY", "")
    if any(k in up for k in ("DIESEL", "PETROL", "HSD")):
        return ("FC", "LF", "")
    if any(k in up for k in ("LPG", "OXYGEN", "ACETYLENE", "GAS CYLINDER")):
        return ("FC", "GS", "")
    if any(k in up for k in ("OIL", "GREASE", "LUBRICANT", "COOLANT", "COOLENT")):
        return ("MN", "LU", "")
    if any(k in up for k in ("CABLE", "WIRE", "MCB", "RCCB", "SWITCH", "SOCKET", "SHOCKET", "CONTACTOR", "CONTECTOR")):
        return ("EL", "CB", "Check EL-CB (only approved EL sub-group in Manual v1.0).")
    if any(k in up for k in ("HELMET", "SHOES", "GLOVES", "JACKET", "GOGGLE", "HARNESS", "SAFETY")):
        return ("SF", "PE", "")
    if any(k in up for k in ("EXTINGUISHER", "EXTINGUISER", "FIRE")):
        return ("SF", "FF", "")
    if any(k in up for k in ("BARRICAD", "BARBED", "CAUTION TAPE")):
        return ("SF", "BC", "")
    if any(k in up for k in ("SIGN BOARD", "SIGNAGE")):
        return ("SF", "SG", "")
    if any(k in up for k in ("NUT", "BOLT", "WASHER", "WASER", "WAISER", "SCREW", "FASTENER")):
        return ("ME", "FS", "")
    if any(k in up for k in ("SLING", "SILING", "SILLING", "TIE ROD", "TROLLEY", "TROLLY", "WHEEL", "LIFTING BELT")):
        return ("ME", "HW", "")
    if any(k in up for k in ("SPANNER", "PANNA", "WRENCH", "GHAMELA", "TAGARA", "HAMMER")):
        return ("TL", "HT", "")
    if any(k in up for k in ("CUTTING WHEEL", "BLADE", "GRINDER", "DRILL MACHINE")):
        return ("TL", "PT", "")
    if any(k in up for k in ("WELDING", "ELECTRODE")):
        return ("TL", "WT", "")
    if any(k in up for k in ("MOUSE", "KEYBOARD", "LAPTOP", "PRINTER", "MONITOR", "ROUTER", "CCTV")):
        return ("AS", "IT", "")
    if any(k in up for k in ("CHAIR", "TABLE", "ALMIRAH", "FURNITURE")):
        return ("AS", "FN", "")
    if any(k in up for k in ("AC ", "AIR CONDITION", "FRIDGE", "MOBILE", "TV ")):
        return ("AS", "AP", "")
    if any(k in up for k in ("CONTAINER", "SITE OFFICE", "PAPER", "STATIONERY")):
        return ("AS", "OF", "")
    if any(k in up for k in ("SLUMP CONE", "CUBE MOULD", "TESTING")):
        return ("LB", "MS", "")
    if any(k in up for k in ("HYDRAULIC", "SOLENOID", "FILTER", "RADIATOR", "O-RING")):
        return ("SP", "HY", "Verify SP-HY vs ME-HW.")
    return (None, None, "Could not confidently map to an official Manual v1.0 group — escalate or select manually.")


def _build_type_map(conn: sqlite3.Connection, mt: str, gr: str) -> dict[str, str]:
    rows = conn.execute(
        "SELECT type_code, type_name, synonyms_json FROM type_codes WHERE master_code=? AND group_code=?",
        (mt, gr),
    ).fetchall()
    out: dict[str, str] = {}
    for r in rows:
        out[r["type_name"].upper()] = r["type_code"]
        try:
            for s in json.loads(r["synonyms_json"] or "[]"):
                out[str(s).upper()] = r["type_code"]
        except Exception:
            pass
    return out


def decide_outcome(
    conn: sqlite3.Connection,
    settings: Settings,
    *,
    query_text: str,
    candidates: list[dict[str, Any]],
    extracted: dict[str, Any] | None = None,
) -> dict[str, Any]:
    effective_name = (
        (extracted or {}).get("standardized_name")
        or (extracted or {}).get("raw_name")
        or query_text
        or ""
    ).strip()
    std_name = standardize_item_name(effective_name)
    top = candidates[0] if candidates else None
    top_score = float(top["score"]) if top else 0.0
    brand_warning = bool(top and top.get("brand_only_diff"))

    # Suggested taxonomy classification (prefers valid LLM hint, falls back to rule)
    mt = gr = None
    esc_note = ""
    if extracted:
        em = str(extracted.get("suggested_master") or "").upper().strip()
        eg = str(extracted.get("suggested_group") or "").upper().strip()
        if em == "CH":
            mt, gr, esc_note = _guess_master_group_from_text("CHEMICAL " + effective_name)
        elif (em, eg) in OFFICIAL_PAIR_MAP:
            mt, gr = em, eg
    if not mt or not gr:
        mt, gr, esc_note = _guess_master_group_from_text(effective_name)

    code_preview = None
    if mt and gr and (mt, gr) in OFFICIAL_PAIR_MAP:
        type_map = _build_type_map(conn, mt, gr)
        tp_hint = (extracted or {}).get("suggested_type") or ""
        tp = tp_hint[:2].upper() if re.fullmatch(r"[A-Za-z0-9]{2}", str(tp_hint)) else suggest_type_code(effective_name, type_map)
        sp_hint = (extracted or {}).get("suggested_spec") or (extracted or {}).get("size") or (extracted or {}).get("grade") or (extracted or {}).get("model") or ""
        sp = normalize_spec_code(str(sp_hint)) if sp_hint else extract_spec_from_name(effective_name)
        try:
            code_preview = preview_next_code(conn, mt, gr, tp, sp)
        except InvalidJnpCodeError:
            code_preview = None

    # Decision state selection
    top_func = top.get("functional_match") if top else None
    similarity_warning = bool(
        (top and top.get("match_reason") == "FUNCTIONAL")
        or any(c.get("functional_match") for c in candidates[:3])
    )
    similarity_note = None
    if top_func:
        similarity_note = f"Same working function: {top_func['label']} ({top_func['concept_code']}). {top_func.get('caution_note', '')}".strip()

    if top and top_score >= settings.match_found_threshold:
        top_item = top["item"]
        if top_item["part_no_status"] == "OFFICIAL_11" and top_item["part_no"]:
            outcome = "FOUND"
            reason = f"Matched existing official item ({int(top_score * 100)}% confidence)."
            if brand_warning:
                reason += " Rule 06 notice: same spec exists under a different brand — override available if genuinely required."
        else:
            outcome = "FOUND_UNNUMBERED"
            reason = f"Found existing ERP #{top_item['erp_id'] or 'N/A'} ({top_item['part_no_status']}) — assign an official 11-char code instead of duplicating."
    elif top and top_score >= settings.match_possible_threshold:
        outcome = "POSSIBLE_DUPLICATE"
        if top_func and top.get("match_reason") == "FUNCTIONAL":
            reason = f"Same working use-case detected ({int(top_score * 100)}%): {top_func['label']}. Compare before creating a new code (Reuse & Add Alias, or Keep Both with reason)."
        else:
            reason = f"Similar item(s) found ({int(top_score * 100)}%). Compare before creating a new part number (Rule 05/06)."
        if brand_warning:
            reason += " Brand/supplier difference detected — Rule 06 warning active."
    else:
        if code_preview and not esc_note:
            outcome = "NEW_PROPOSAL"
            reason = "No matching item found in catalog. Ready to register with proposed official 11-char code."
        else:
            outcome = "ESCALATE"
            reason = esc_note or "Unable to classify cleanly under Manual v1.0. Confirm suggested group or send to Escalation Queue."

    return {
        "outcome": outcome,
        "reason": reason,
        "standardized_name": std_name,
        "brand_warning": brand_warning or any(c.get("brand_only_diff") for c in candidates[:3]),
        "similarity_warning": similarity_warning,
        "similarity_note": similarity_note,
        "escalation_hint": esc_note or None,
        "suggested_master": mt,
        "suggested_group": gr,
        "code_preview": code_preview,
        "candidates": candidates,
        "extracted": extracted,
    }


def run_stage1(
    conn: sqlite3.Connection,
    embedder: OnnxEmbedder,
    settings: Settings,
    *,
    query_text: str,
    images_bytes: list[bytes],
    master_code: str | None = None,
    group_code: str | None = None,
    parent_group_erp: str | None = None,
    item_group_erp: str | None = None,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    candidates = hybrid_search(
        conn,
        embedder,
        query_text=query_text,
        image_bytes_list=images_bytes,
        master_code=master_code,
        group_code=group_code,
        parent_group_erp=parent_group_erp,
        item_group_erp=item_group_erp,
        limit=12,
    )
    decision = decide_outcome(conn, settings, query_text=query_text, candidates=candidates, extracted=None)
    decision["stage"] = 1
    decision["latency_ms"] = int((time.perf_counter() - t0) * 1000)
    try:
        decision["image_index_count"] = int(conn.execute("SELECT COUNT(*) FROM vec_image_map").fetchone()[0])
    except Exception:
        decision["image_index_count"] = 0
    return decision


async def run_stage2(
    conn: sqlite3.Connection,
    embedder: OnnxEmbedder,
    llama_client: LlamaServerClient,
    settings: Settings,
    *,
    query_text: str,
    images_bytes: list[bytes],
    operator_name: str,
    origin_pc_id: str,
    image_sha256: str | None = None,
    master_code: str | None = None,
    group_code: str | None = None,
    parent_group_erp: str | None = None,
    item_group_erp: str | None = None,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    extracted = await llama_client.analyze_item(query_text=query_text, images_bytes=images_bytes)
    aliases_val = extracted.get("search_aliases")
    alias_str = " ".join(str(a) for a in aliases_val) if isinstance(aliases_val, list) else str(aliases_val or "")
    # Re-run hybrid search enriched with OCR / OEM / extracted name / functional purpose / aliases
    enriched_query = " ".join(
        part for part in [
            query_text,
            str(extracted.get("oem_part_no") or ""),
            str(extracted.get("standardized_name") or extracted.get("raw_name") or ""),
            str(extracted.get("ocr_text") or ""),
            str(extracted.get("functional_purpose") or ""),
            alias_str,
        ]
        if part.strip()
    )
    candidates = hybrid_search(
        conn,
        embedder,
        query_text=enriched_query,
        image_bytes_list=images_bytes,
        master_code=master_code,
        group_code=group_code,
        parent_group_erp=parent_group_erp,
        item_group_erp=item_group_erp,
        limit=12,
    )
    decision = decide_outcome(
        conn,
        settings,
        query_text=query_text or str(extracted.get("raw_name") or ""),
        candidates=candidates,
        extracted=extracted,
    )
    latency_ms = int((time.perf_counter() - t0) * 1000)
    decision["stage"] = 2
    decision["latency_ms"] = latency_ms

    # Audit log
    with write_tx(conn):
        conn.execute(
            """INSERT INTO ai_decisions_log(
                id, query_text, image_sha256, extracted_json, scores_json, outcome,
                selected_item_id, model_name, latency_ms, operator_name, origin_pc_id, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                new_uuid(),
                query_text or None,
                image_sha256,
                json.dumps(extracted, ensure_ascii=False),
                json.dumps([{"id": c["item"]["id"], "score": c["score"]} for c in candidates[:5]]),
                decision["outcome"],
                candidates[0]["item"]["id"] if candidates else None,
                llama_client.model_name,
                latency_ms,
                operator_name,
                origin_pc_id,
                utc_now_iso(),
            ),
        )
    return decision
