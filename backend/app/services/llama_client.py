"""OpenAI-compatible client for bundled single `llama-server.exe` running Qwen3-VL-4B-Instruct.

NEVER generates final 11-char codes directly — strictly returns structured JSON
perception/OCR/attribute hints that pass through `jnp_code.py` deterministic validation.
"""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import re
import time
from typing import Any, Callable

import httpx

logger = logging.getLogger(__name__)

EXTRACT_SYSTEM_PROMPT = """You are the perception & classification assistant for JNP Megastructures Limited (construction, civil, infrastructure ERP).
Analyze the item description and/or photo(s). Return ONLY valid JSON with these exact keys (no markdown fences):
{
  "raw_name": "short descriptive UPPERCASE item name",
  "standardized_name": "clean UPPERCASE name without supplier/brand noise if avoidable",
  "brand": "brand name or empty string",
  "oem_part_no": "stamped/printed OEM part number or empty string",
  "size": "size/diameter/length (e.g. 16 MM, 1/2 INCH, 1200 MM) or empty string",
  "grade": "grade (e.g. 53 GRADE, M30, NP4) or empty string",
  "model": "machine model (e.g. PC210, 3DX, EX210) or empty string",
  "material": "material (e.g. UPVC, DI, MS, GI, SS) or empty string",
  "ocr_text": "verbatim text read from labels/stamps/boxes or empty string",
  "visual_caption": "concise 1-sentence physical description",
  "suggested_master": "one of AS,CH,EL,EQ,FC,LB,MN,MT,ME,SF,SP,TL,VH",
  "suggested_group": "approved 2-letter dependent group under suggested_master, or empty string if CH/unsure",
  "suggested_type": "2-letter uppercase item type hint",
  "suggested_spec": "3-char uppercase spec hint (000 if none)"
}"""


def _extract_json_object(text: str) -> dict[str, Any]:
    cleaned = text.strip()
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
            b64 = base64.b64encode(raw).decode("ascii")
            content.append({
                "type": "image_url",
                "image_url": {"url": f"data:image/jpeg;base64,{b64}"},
            })

        payload = {
            "model": self.model_name,
            "temperature": 0.1,
            "max_tokens": 512,
            "messages": [
                {"role": "system", "content": EXTRACT_SYSTEM_PROMPT},
                {"role": "user", "content": content},
            ],
        }
        async with self._semaphore:
            try:
                async with httpx.AsyncClient(timeout=self.timeout_sec) as client:
                    resp = await client.post(f"{self.base_url}/v1/chat/completions", json=payload)
                    resp.raise_for_status()
                    data = resp.json()
                    text = data["choices"][0]["message"]["content"]
                    parsed = _extract_json_object(text)
                    self._record_success()
                    return parsed
            except Exception:
                self._record_failure()
                raise
