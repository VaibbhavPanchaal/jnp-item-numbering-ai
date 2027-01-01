from __future__ import annotations

import json
from typing import AsyncIterator

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import StreamingResponse

from app.models.jnp_code import normalize_spec_code, preview_next_code, InvalidJnpCodeError, SequenceExhaustedError
from app.models.jnp_taxonomy import OFFICIAL_PAIR_MAP
from app.schemas import BackfillAiRequest
from app.services.agent_service import run_stage1, run_stage2
from app.services.search_service import hybrid_search
from app.services.storage import InvalidUploadError, make_clean_jpeg_and_thumb

router = APIRouter(prefix="/api", tags=["search"])


@router.get("/search/text")
def search_text(
    request: Request,
    q: str = Query(..., min_length=1),
    limit: int = Query(12, ge=1, le=50),
    master_code: str | None = None,
    group_code: str | None = None,
    parent_group_erp: str | None = None,
    item_group_erp: str | None = None,
    include_archived: bool = False,
):
    st = request.app.state.ctx
    results = hybrid_search(
        st.conn,
        st.embedder,
        query_text=q,
        master_code=master_code,
        group_code=group_code,
        parent_group_erp=parent_group_erp,
        item_group_erp=item_group_erp,
        include_archived=include_archived,
        limit=limit,
    )
    return {"query": q, "count": len(results), "results": results}


@router.post("/search/image")
async def search_image(
    request: Request,
):
    st = request.app.state.ctx
    form = await request.form()
    q = str(form.get("q") or "")
    try:
        limit = max(1, min(50, int(form.get("limit") or 12)))
    except ValueError:
        limit = 12
    master_code = str(form.get("master_code") or "").strip() or None
    group_code = str(form.get("group_code") or "").strip() or None
    parent_group_erp = str(form.get("parent_group_erp") or "").strip() or None
    item_group_erp = str(form.get("item_group_erp") or "").strip() or None
    cleaned_imgs: list[bytes] = []
    for f in form.getlist("files")[:5]:
        if isinstance(f, (bytes, bytearray)):
            raw = bytes(f)
        elif hasattr(f, "read"):
            raw = await f.read()
        else:
            continue
        if not raw:
            continue
        try:
            orig_bytes, _, _, _, _ = make_clean_jpeg_and_thumb(raw, max_bytes=st.settings.max_upload_bytes)
            cleaned_imgs.append(orig_bytes)
        except InvalidUploadError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    results = hybrid_search(
        st.conn,
        st.embedder,
        query_text=q,
        image_bytes_list=cleaned_imgs,
        master_code=master_code,
        group_code=group_code,
        parent_group_erp=parent_group_erp,
        item_group_erp=item_group_erp,
        limit=limit,
    )
    return {"query": q, "count": len(results), "results": results}


@router.post("/agent/analyze")
async def agent_analyze(
    request: Request,
):
    """Two-stage SSE stream:
      event: stage1  -> instant deterministic/vector/FTS5/functional results (<1 s)
      event: stage2  -> async Qwen3-VL-4B OCR/JSON enrichment (or skipped with real detail)
    """
    st = request.app.state.ctx
    form = await request.form()
    q = str(form.get("q") or "")
    use_ai = str(form.get("use_ai") or "true").strip().lower() not in ("false", "0", "no")
    mt_f = str(form.get("master_code") or "").strip() or None
    gr_f = str(form.get("group_code") or "").strip() or None
    pg_f = str(form.get("parent_group_erp") or "").strip() or None
    ig_f = str(form.get("item_group_erp") or "").strip() or None
    cleaned_imgs: list[bytes] = []
    first_sha: str | None = None
    for f in form.getlist("files")[:5]:
        if isinstance(f, (bytes, bytearray)):
            raw = bytes(f)
        elif hasattr(f, "read"):
            raw = await f.read()
        else:
            continue
        if not raw:
            continue
        try:
            orig_bytes, _, _, _, sha = make_clean_jpeg_and_thumb(raw, max_bytes=st.settings.max_upload_bytes)
            cleaned_imgs.append(orig_bytes)
            if first_sha is None:
                first_sha = sha
        except InvalidUploadError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    if not q.strip() and not cleaned_imgs:
        raise HTTPException(status_code=400, detail="Enter an item name/code or attach at least one photo.")

    async def event_stream() -> AsyncIterator[str]:
        s1 = run_stage1(
            st.conn,
            st.embedder,
            st.settings,
            query_text=q,
            images_bytes=cleaned_imgs,
            master_code=mt_f,
            group_code=gr_f,
            parent_group_erp=pg_f,
            item_group_erp=ig_f,
        )
        yield f"event: stage1\ndata: {json.dumps(s1, ensure_ascii=False)}\n\n"

        if not use_ai:
            yield f"event: stage2\ndata: {json.dumps({'skipped': True, 'reason': 'FAST_ONLY', 'detail': 'Fast Only mode selected — skipped Qwen3-VL-4B OCR.'})}\n\n"
            return
        if not cleaned_imgs and s1["outcome"] == "FOUND" and s1["candidates"] and s1["candidates"][0]["score"] >= 0.99:
            yield f"event: stage2\ndata: {json.dumps({'skipped': True, 'reason': 'EXACT_MATCH', 'detail': 'Exact ID/code match found — skipped VLM.'})}\n\n"
            return

        vlm_status = await st.llama.get_status()
        if vlm_status["state"] != "READY":
            reason_code = f"VLM_{vlm_status['state']}"
            detail_msg = vlm_status.get("detail") or "Local Qwen3-VL-4B model is not running."
            if cleaned_imgs and s1.get("image_index_count", 0) == 0:
                detail_msg += " Note: 0 catalog photos indexed yet — attach photos to catalog items to enable visual matching without VLM."
            yield f"event: stage2\ndata: {json.dumps({'skipped': True, 'reason': reason_code, 'detail': detail_msg})}\n\n"
            return

        try:
            s2 = await run_stage2(
                st.conn,
                st.embedder,
                st.llama,
                st.settings,
                query_text=q,
                images_bytes=cleaned_imgs,
                operator_name=st.device_config["operator_name"],
                origin_pc_id=st.device_config["origin_pc_id"],
                image_sha256=first_sha,
                master_code=mt_f,
                group_code=gr_f,
                parent_group_erp=pg_f,
                item_group_erp=ig_f,
            )
            yield f"event: stage2\ndata: {json.dumps(s2, ensure_ascii=False)}\n\n"
        except Exception as exc:
            yield f"event: stage2\ndata: {json.dumps({'skipped': True, 'reason': 'VLM_ERROR', 'detail': str(exc)[:240]})}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.post("/backfill/suggest-ai")
async def backfill_suggest_ai(request: Request, body: BackfillAiRequest):
    st = request.app.state.ctx
    vlm_status = await st.llama.get_status()
    if vlm_status["state"] != "READY":
        raise HTTPException(status_code=503, detail=f"AI VLM not ready ({vlm_status['state']}). Use Rule-Based Suggestions or wait for VLM.")
    results = []
    for item_id in body.item_ids[:25]:
        row = st.conn.execute("SELECT * FROM items WHERE id=? AND deleted_at IS NULL", (item_id,)).fetchone()
        if not row:
            continue
        try:
            ext = await st.llama.analyze_item(query_text=f"{row['name']} (ERP Group: {row['item_group_erp'] or ''})")
            mt = str(ext.get("suggested_master") or "").upper().strip()
            gr = str(ext.get("suggested_group") or "").upper().strip()
            tp = str(ext.get("suggested_type") or "GN").upper().strip()[:2]
            sp = normalize_spec_code(str(ext.get("suggested_spec") or ext.get("size") or "000"))
            preview = None
            if (mt, gr) in OFFICIAL_PAIR_MAP:
                try:
                    preview = preview_next_code(st.conn, mt, gr, tp, sp)["code"]
                except (InvalidJnpCodeError, SequenceExhaustedError):
                    preview = None
            results.append({
                "item_id": item_id,
                "master_code": mt if (mt, gr) in OFFICIAL_PAIR_MAP else None,
                "group_code": gr if (mt, gr) in OFFICIAL_PAIR_MAP else None,
                "type_code": tp,
                "spec_code": sp,
                "preview_code": preview,
                "note": ext.get("visual_caption") or "",
                "source": "AI_VLM",
            })
        except Exception as exc:
            results.append({"item_id": item_id, "error": str(exc)[:160], "source": "AI_VLM"})
    return {"suggestions": results}
