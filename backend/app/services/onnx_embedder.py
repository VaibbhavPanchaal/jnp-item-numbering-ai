"""In-process CPU INT8 ONNX Embedders (zero GPU, zero separate server).

- Text:   nomic-embed-text-v1.5 (768-d, L2-normalized)
- Vision: siglip-base-patch16-224 vision tower (768-d, L2-normalized)

Gracefully falls back to disabled mode when model files are not yet downloaded
(so dev, unit tests, and fast exact/FTS5/RapidFuzz search always work).
"""
from __future__ import annotations

import base64
import io
import logging
import struct
from pathlib import Path
from typing import Iterable

import numpy as np
from PIL import Image

from app.db import VEC_DIM, is_sqlite_vec_available

logger = logging.getLogger(__name__)


def l2_normalize(vec: np.ndarray) -> np.ndarray:
    v = np.asarray(vec, dtype=np.float32).reshape(-1)
    norm = float(np.linalg.norm(v))
    if norm > 1e-12:
        v = v / norm
    return v


def pack_vec_b64_f16(vec: list[float] | np.ndarray) -> str:
    arr = np.asarray(vec, dtype=np.float16)
    return base64.b64encode(arr.tobytes()).decode("ascii")


def unpack_vec_b64_f16(b64: str) -> np.ndarray:
    raw = base64.b64decode(b64.encode("ascii"))
    return np.frombuffer(raw, dtype=np.float16).astype(np.float32)


def pack_vec_f32_blob(vec: list[float] | np.ndarray) -> bytes:
    arr = l2_normalize(np.asarray(vec, dtype=np.float32))
    return struct.pack(f"<{len(arr)}f", *arr.tolist())


class OnnxEmbedder:
    def __init__(self, models_dir: Path, disabled: bool = False) -> None:
        self.models_dir = models_dir
        self.disabled = disabled
        self._text_sess = None
        self._text_tokenizer = None
        self._vision_sess = None
        self._load_attempted = False

    def _find_file(self, candidates: Iterable[str]) -> Path | None:
        if not self.models_dir.exists():
            return None
        for rel in candidates:
            p = self.models_dir / rel
            if p.exists():
                return p
        return None

    def ensure_loaded(self) -> None:
        if self._load_attempted or self.disabled:
            return
        self._load_attempted = True
        try:
            import onnxruntime as ort  # type: ignore
        except Exception as exc:
            logger.warning("onnxruntime unavailable: %s", exc)
            return

        opts = ort.SessionOptions()
        opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL

        # Text encoder: nomic-embed-text-v1.5 INT8 ONNX
        text_model = self._find_file([
            "nomic-embed-text-v1.5/model_quantized.onnx",
            "nomic-embed-text-v1.5-int8.onnx",
            "nomic_embed_text_int8.onnx",
        ])
        text_tok = self._find_file([
            "nomic-embed-text-v1.5/tokenizer.json",
            "nomic-tokenizer.json",
        ])
        if text_model and text_tok:
            try:
                from tokenizers import Tokenizer  # type: ignore

                self._text_sess = ort.InferenceSession(
                    str(text_model), sess_options=opts, providers=["CPUExecutionProvider"]
                )
                self._text_tokenizer = Tokenizer.from_file(str(text_tok))
                self._text_tokenizer.enable_truncation(max_length=256)
                self._text_tokenizer.enable_padding(length=None)
                logger.info("Loaded ONNX text embedder: %s", text_model.name)
            except Exception as exc:
                logger.warning("Failed to load text ONNX embedder: %s", exc)

        # Vision encoder: siglip-base-patch16-224 vision tower INT8 ONNX
        vis_model = self._find_file([
            "siglip-base-patch16-224/vision_model_quantized.onnx",
            "siglip-base-vision-int8.onnx",
            "siglip_vision_int8.onnx",
        ])
        if vis_model:
            try:
                self._vision_sess = ort.InferenceSession(
                    str(vis_model), sess_options=opts, providers=["CPUExecutionProvider"]
                )
                logger.info("Loaded ONNX vision embedder: %s", vis_model.name)
            except Exception as exc:
                logger.warning("Failed to load vision ONNX embedder: %s", exc)

    def status(self) -> dict:
        self.ensure_loaded()
        return {
            "disabled": self.disabled,
            "text_ready": self._text_sess is not None and self._text_tokenizer is not None,
            "vision_ready": self._vision_sess is not None,
            "text_model": "nomic-embed-text-v1.5 (ONNX INT8)",
            "vision_model": "siglip-base-patch16-224 (ONNX INT8)",
            "sqlite_vec": is_sqlite_vec_available(),
        }

    def embed_text(self, text: str, prefix: str = "search_document: ") -> np.ndarray | None:
        self.ensure_loaded()
        if not self._text_sess or not self._text_tokenizer or not text.strip():
            return None
        enc = self._text_tokenizer.encode(prefix + text.strip())
        input_ids = np.array([enc.ids], dtype=np.int64)
        attention_mask = np.array([enc.attention_mask], dtype=np.int64)
        inputs = {"input_ids": input_ids, "attention_mask": attention_mask}
        input_names = {i.name for i in self._text_sess.get_inputs()}
        if "token_type_ids" in input_names:
            inputs["token_type_ids"] = np.zeros_like(input_ids, dtype=np.int64)
        outputs = self._text_sess.run(None, inputs)
        hidden = outputs[0]
        if hidden.ndim == 3:
            mask = attention_mask[:, :, None].astype(np.float32)
            pooled = (hidden * mask).sum(axis=1) / np.clip(mask.sum(axis=1), 1e-6, None)
            vec = pooled[0]
        else:
            vec = hidden[0]
        if vec.shape[0] != VEC_DIM:
            return None
        return l2_normalize(vec)

    def embed_image_bytes(self, raw_bytes: bytes) -> np.ndarray | None:
        self.ensure_loaded()
        if not self._vision_sess or not raw_bytes:
            return None
        img = Image.open(io.BytesIO(raw_bytes)).convert("RGB").resize((224, 224), Image.Resampling.BICUBIC)
        arr = np.asarray(img, dtype=np.float32) / 255.0
        # SigLIP normalization: mean=0.5, std=0.5
        arr = (arr - 0.5) / 0.5
        pixel_values = np.transpose(arr, (2, 0, 1))[None, :, :, :]
        input_name = self._vision_sess.get_inputs()[0].name
        outputs = self._vision_sess.run(None, {input_name: pixel_values})
        # Prefer pooler_output (index 1) if present, else mean-pool hidden state
        if len(outputs) >= 2 and outputs[1].ndim == 2 and outputs[1].shape[1] == VEC_DIM:
            vec = outputs[1][0]
        else:
            vec = outputs[0][0]
            if vec.ndim == 2:
                vec = vec.mean(axis=0)
        if vec.shape[0] != VEC_DIM:
            return None
        return l2_normalize(vec)


def upsert_text_vector(conn, item_id: str, vec: np.ndarray | None) -> None:
    if vec is None or not is_sqlite_vec_available():
        return
    blob = pack_vec_f32_blob(vec)
    row = conn.execute("SELECT rowid FROM vec_text_map WHERE item_id = ?", (item_id,)).fetchone()
    if row:
        rid = int(row[0])
        conn.execute("DELETE FROM item_text_vec WHERE rowid = ?", (rid,))
    else:
        cur = conn.execute("INSERT INTO vec_text_map(item_id) VALUES (?)", (item_id,))
        rid = int(cur.lastrowid)
    conn.execute("INSERT INTO item_text_vec(rowid, embedding) VALUES (?, ?)", (rid, blob))


def upsert_image_vector(conn, image_id: str, item_id: str, vec: np.ndarray | None) -> None:
    if vec is None or not is_sqlite_vec_available():
        return
    blob = pack_vec_f32_blob(vec)
    row = conn.execute("SELECT rowid FROM vec_image_map WHERE image_id = ?", (image_id,)).fetchone()
    if row:
        rid = int(row[0])
        conn.execute("DELETE FROM item_image_vec WHERE rowid = ?", (rid,))
    else:
        cur = conn.execute(
            "INSERT INTO vec_image_map(image_id, item_id) VALUES (?, ?)",
            (image_id, item_id),
        )
        rid = int(cur.lastrowid)
    conn.execute("INSERT INTO item_image_vec(rowid, embedding) VALUES (?, ?)", (rid, blob))


def delete_image_vector(conn, image_id: str) -> None:
    if not is_sqlite_vec_available():
        return
    row = conn.execute("SELECT rowid FROM vec_image_map WHERE image_id = ?", (image_id,)).fetchone()
    if row:
        rid = int(row[0])
        conn.execute("DELETE FROM item_image_vec WHERE rowid = ?", (rid,))
        conn.execute("DELETE FROM vec_image_map WHERE rowid = ?", (rid,))


def query_text_vectors(conn, vec: np.ndarray | None, limit: int = 25) -> dict[str, float]:
    if vec is None or not is_sqlite_vec_available():
        return {}
    blob = pack_vec_f32_blob(vec)
    rows = conn.execute(
        """SELECT m.item_id, v.distance
           FROM item_text_vec v
           JOIN vec_text_map m ON m.rowid = v.rowid
           WHERE v.embedding MATCH ? AND k = ?
           ORDER BY v.distance""",
        (blob, limit),
    ).fetchall()
    # L2 distance for normalized vectors: cos = 1 - d^2 / 2
    out: dict[str, float] = {}
    for item_id, dist in rows:
        cos = max(0.0, min(1.0, 1.0 - (float(dist) ** 2) / 2.0))
        out[str(item_id)] = cos
    return out


def query_image_vectors(conn, vec: np.ndarray | None, limit: int = 35) -> dict[str, float]:
    """Return MAX(cosine_sim) per item_id across up to 5 photos/item."""
    if vec is None or not is_sqlite_vec_available():
        return {}
    blob = pack_vec_f32_blob(vec)
    rows = conn.execute(
        """SELECT m.item_id, v.distance
           FROM item_image_vec v
           JOIN vec_image_map m ON m.rowid = v.rowid
           WHERE v.embedding MATCH ? AND k = ?
           ORDER BY v.distance""",
        (blob, limit),
    ).fetchall()
    out: dict[str, float] = {}
    for item_id, dist in rows:
        cos = max(0.0, min(1.0, 1.0 - (float(dist) ** 2) / 2.0))
        iid = str(item_id)
        if cos > out.get(iid, -1.0):
            out[iid] = cos
    return out
