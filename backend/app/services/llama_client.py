"""OpenAI-compatible client for bundled single `llama-server.exe` running Qwen3-VL-4B-Instruct.

NEVER generates final 11-char codes directly — strictly returns structured JSON
perception/OCR/attribute hints that pass through `jnp_code.py` deterministic validation.
"""
from __future__ import annotations

import asyncio
import base64
import io
import json
import logging
import re
import time
from typing import Any, Callable

import httpx
from PIL import Image

logger = logging.getLogger(__name__)

EXTRACT_SYSTEM_PROMPT = """You are the perception & classification assistant for JNP Megastructures Limited (construction, civil, infrastructure ERP).
Analyze the item description and/or photo(s). NEVER emit a final part number. Return ONLY valid JSON with these exact keys (no markdown fences):

Schemes:
1. GENERAL_11 (default, 11-char no hyphen): all general items, materials, electrical, tools, safety, assets, lab, fuel, maintenance, mechanical, and whole machines.
   Approved Masters -> Sub-Codes (FU canonical for Fuel, FC legacy alias; CH undefined -> leave group empty; BT/HY canonical over BM/HV):
   - AS(Asset): AP,FN,IT,OF
   - CH(Chemical): none (escalate)
   - EL(Electrical): CB(Cable),EA(Accessories),EC(Electronics),EE(Equipment)
   - EQ(Whole Equipment): AR,BL,CE,EX,GN,HD,HY(Hyva),PL,PU,RR,TN,TM,VE,WB,WT (HV alias for HY)
   - FU(Fuel): GS,LF (FC legacy alias: GS,LF)
   - LB(Lab): MS,TM
   - MN(Maintenance): LB(Labour),LU(Lubricant),SV(Service/AMC)
   - MT(Material): AD,AG,AM(Admixture),BK,BT(Bitumen),CM,CO(Consumables),LB(Lubricant),OS(Office Supplies),PC(Paint/Coating),PI,PR,RM,SA,ST (BM alias for BT)
   - ME(Mechanical): FS(Fastener),HW(Hardware),MI(Machinery Item)
   - SF(Safety): BC,FF,PE,SG
   - SP(Spare): HY
   - TL(Tool): HT,PT,WT
   - VH(Vehicle): LM,PK,ST,TC,TL
2. EQ_12 (12-char hyphenated EQXX-YYYYY##): machine/equipment spare parts, filter kits, oils, coolants, tyres, teeth, side cutters, batteries, grease, maintenance, radiators.
   Master is always EQ. Sub-Codes: EN,HY,TR,AX,GR,BR,CL,TY,FL,TH(Tooth),SC(Side Cutter),SK(Cutter Kit),BT(Battery),GS(Grease),MN,RA(Radiator).
   Brand prefixes for 5-char eq_name_code (zero-padded, e.g. J+TH -> J00TH): TH=Tata Hitachi, J=JCB, K=Komatsu, T=Tata. Note: TH in sub-code means TOOTH; TH in eq_name_code means TATA HITACHI.

{
  "raw_name": "short descriptive UPPERCASE item name",
  "standardized_name": "clean UPPERCASE name without supplier/brand noise if avoidable",
  "brand": "brand name or empty string",
  "oem_part_no": "stamped/printed OEM part number or empty string",
  "size": "size/diameter/length (e.g. 16 MM, 1/2 INCH, 1200 MM) or empty string",
  "grade": "grade (e.g. 53 GRADE, M30, NP4, 15W40) or empty string",
  "model": "machine model (e.g. PC210, 3DX, EX210) or empty string",
  "material": "material (e.g. UPVC, DI, MS, GI, SS) or empty string",
  "ocr_text": "verbatim text read from labels/stamps/boxes or empty string",
  "visual_caption": "concise 1-sentence physical description",
  "functional_purpose": "plain-English description of what this item does / where it is used (e.g. Vehicle GPS tracking telematics device)",
  "search_aliases": ["3 to 6 alternative common names/terms people use for this same item"],
  "numbering_scheme": "GENERAL_11 or EQ_12",
  "suggested_master": "one of AS,CH,EL,EQ,FU,LB,MN,MT,ME,SF,SP,TL,VH (always EQ for EQ_12)",
  "suggested_group": "approved 2-letter sub-code under suggested_master (or 16 EQ_12 sub-codes when EQ_12), or empty string if CH/unsure",
  "suggested_type": "2-letter uppercase item type hint",
  "suggested_spec": "3-char uppercase spec hint for GENERAL_11 (000 if none)",
  "eq_name_code": "5-char uppercase alphanumeric code hint for EQ_12 (empty string for GENERAL_11)"
}"""


def _extract_json_object(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    # Strip <think>...</think> blocks emitted by Qwen3 reasoning variants
    cleaned = re.sub(r"<think>[\s\S]*?</think>", "", cleaned, flags=re.IGNORECASE).strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        obj = json.loads(cleaned)
        if isinstance(obj, dict):
            return obj
    except Exception:
        pass
    m = re.search(r"\{[\s\S]*\}", cleaned)
    if m:
        obj = json.loads(m.group(0))
        if isinstance(obj, dict):
            return obj
    raise ValueError("Model did not return a valid JSON object.")


def _shrink_for_vlm(raw_bytes: bytes, max_px: int = 1024) -> bytes:
    """Resize large photos before base64 encoding to prevent context overflow & speed up CPU OCR."""
    try:
        img = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
        if max(img.size) > max_px:
            img.thumbnail((max_px, max_px), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=82, optimize=True)
        return buf.getvalue()
    except Exception:
        return raw_bytes


class LlamaServerClient:
    def __init__(
        self,
        base_url: str = "",
        model_name: str = "Qwen3-VL-4B-Instruct",
        timeout_sec: float = 120.0,
        disabled: bool = False,
        restart_hook: Callable[[], bool] | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model_name = model_name
        self.timeout_sec = timeout_sec
        self.disabled = disabled
        self._restart_hook = restart_hook
        # Serialize CPU VLM inference (prevents stacking 4B runs on 8 GB PCs)
        self._semaphore = asyncio.Semaphore(1)
        # Lightweight circuit breaker: 3 consecutive failures -> 30s cooldown
        self._failure_count = 0
        self._circuit_open_until = 0.0
        self._max_failures = 3
        self._cooldown_sec = 30.0

    def _is_circuit_open(self) -> bool:
        return time.monotonic() < self._circuit_open_until

    def _record_success(self) -> None:
        self._failure_count = 0
        self._circuit_open_until = 0.0

    def _record_failure(self) -> None:
        self._failure_count += 1
        if self._failure_count >= self._max_failures:
            self._circuit_open_until = time.monotonic() + self._cooldown_sec
            logger.warning("VLM circuit breaker opened for %.0fs after %d failures", self._cooldown_sec, self._failure_count)

    def set_base_url(self, url: str) -> None:
        self.base_url = url.rstrip("/")
        self._record_success()

    async def get_status(self) -> dict[str, Any]:
        if self.disabled or not self.base_url:
            return {
                "state": "OFFLINE",
                "model": self.model_name,
                "url": self.base_url or None,
                "detail": "Disabled or llama-server not running (Stage 1 search active).",
            }
        if self._is_circuit_open():
            rem = max(1, int(self._circuit_open_until - time.monotonic()))
            return {
                "state": "OFFLINE",
                "model": self.model_name,
                "url": self.base_url,
                "detail": f"Cooldown active after repeated VLM errors ({rem}s remaining).",
            }
        try:
            async with httpx.AsyncClient(timeout=2.5) as client:
                r = await client.get(f"{self.base_url}/health")
                if r.status_code == 200:
                    return {"state": "READY", "model": self.model_name, "url": self.base_url, "detail": "Online"}
                if r.status_code == 503:
                    return {"state": "WARMING", "model": self.model_name, "url": self.base_url, "detail": "Loading Qwen3-VL-4B weights…"}
                return {"state": "OFFLINE", "model": self.model_name, "url": self.base_url, "detail": f"HTTP {r.status_code}"}
        except Exception as exc:
            return {"state": "OFFLINE", "model": self.model_name, "url": self.base_url, "detail": str(exc)[:120]}

    def restart(self) -> bool:
        self._record_success()
        if self._restart_hook:
            return bool(self._restart_hook())
        return False

    async def analyze_item(
        self,
        query_text: str = "",
        images_bytes: list[bytes] | None = None,
    ) -> dict[str, Any]:
        if self.disabled or not self.base_url:
            raise RuntimeError("VLM offline")
        if self._is_circuit_open():
            raise RuntimeError("VLM temporarily paused (circuit breaker cooldown)")
        content: list[dict[str, Any]] = []
        prompt_text = (
            f"Item text / clue: {query_text.strip()}"
            if query_text and query_text.strip()
            else "Identify this item from the attached photo(s)."
        )
        content.append({"type": "text", "text": prompt_text})
        for raw in (images_bytes or [])[:3]:
            shrunk = _shrink_for_vlm(raw, max_px=1024)
            b64 = base64.b64encode(shrunk).decode("ascii")
            content.append({
                "type": "image_url",
                "image_url": {"url": f"data:image/jpeg;base64,{b64}"},
            })

        payload = {
            "model": self.model_name,
            "temperature": 0.1,
            "max_tokens": 640,
            "messages": [
                {"role": "system", "content": EXTRACT_SYSTEM_PROMPT},
                {"role": "user", "content": content},
            ],
        }
        async with self._semaphore:
            try:
                async with httpx.AsyncClient(timeout=self.timeout_sec) as client:
                    resp = await client.post(f"{self.base_url}/v1/chat/completions", json=payload)
                    if resp.status_code >= 400:
                        snippet = resp.text[:200].replace("\n", " ")
                        raise RuntimeError(f"llama-server HTTP {resp.status_code}: {snippet}")
                    data = resp.json()
                    msg = data["choices"][0]["message"]
                    text = msg.get("content") or msg.get("reasoning_content") or ""
                    parsed = _extract_json_object(text)
                    self._record_success()
                    return parsed
            except Exception:
                self._record_failure()
                raise
