# GitHub Repository Metadata & Bio Copy

Ready-to-paste copy for GitHub's **About** panel, **Profile Bio**, and **v1.0.0 Release Notes**.

---

## Repository Short Description *(GitHub About box — 148 chars)*

```text
Offline Windows AI item-numbering app: Qwen3-VL-4B + ONNX image/text search, SQLite FTS5/vec, 11-char part-code engine, and NAS delta sync.
```

## Extended Description *(≤350 chars)*

```text
Offline-first Windows x64 ERP item numbering agent built with FastAPI, React/TS, SQLite (WAL + FTS5 + sqlite-vec), in-process ONNX INT8 embeddings (nomic + SigLIP), and bundled llama-server.exe (Qwen3-VL-4B-Instruct). Features deterministic 11-char coding, photo search, duplicate prevention, Smart Merge Excel I/O, and multi-PC NAS delta sync.
```

## Recommended GitHub Topics

```text
inventory-management, part-numbering, erp, offline-ai, llama-cpp, qwen-vl, onnxruntime, sqlite-fts5, sqlite-vec, fastapi, react-typescript, windows-desktop, inno-setup, construction-tech
```

---

## GitHub Profile Bio Variants

### Option 1 — Concise (1-liner, ≤160 chars)
```text
IT Manager & AI Builder | Offline local LLMs, Python/FastAPI, React/TS, Docker & ERP automation. Building practical industrial & ops tools.
```

### Option 2 — Technical Builder Bio
```text
IT Manager & AI Developer building offline-first enterprise software, ERP master-data automation, and local VLM/LLM tools. Stack: Python, FastAPI, React/TS, SQLite (FTS5/vec), ONNX Runtime, llama.cpp, Docker (ARM64), and Google Apps Script.
```

---

## Initial Release Notes (`v1.0.0`)

```markdown
### JNP AI Item Numbering System v1.0.0

First complete release — offline-first Windows x64 item numbering & ERP master-data platform.

#### Highlights
- **Deterministic 11-char part-number engine** (`[MT:2][GR:2][TP:2][SPEC:3][RUN:2]`) with composite `(master, group)` validation and atomic `BEGIN IMMEDIATE` `01`–`99` sequencing.
- **Two-stage hybrid search:** sub-10 ms p50 exact/FTS5/RapidFuzz/ONNX Stage 1 + async SSE `Qwen3-VL-4B-Instruct` (`llama-server.exe`) Stage 2 OCR & attribute extraction.
- **Photo search & multi-angle storage:** drag-drop, `Ctrl+V`, and webcam capture (up to 5 photos/item, EXIF stripped, 512 px WebP thumbs).
- **Backfill & Cleanup Queue:** handles blank codes, swapped columns, non-manual prefixes, legacy/OEM codes, duplicate clusters, and sync conflicts.
- **Smart Merge ERP I/O:** HTML-table `.xls`, `.xlsx`, and `.csv` import preserving curated data + 14-column delta `.xlsx` and full audit `.csv` exports.
- **Multi-PC NAS Delta Sync:** immutable JSONL deltas + WebP thumbnails + float16 SigLIP vectors + offline `.jnp-sync.zip` fallback.
- **Built-in Help Center:** 9 searchable Microsoft Support–style guides inside the app.
- **Windows Packaging:** PyInstaller `--onedir` + Inno Setup `DiskSpanning=yes` scripts and GitHub Actions `windows-latest` workflow.

#### Verification
- `pytest`: 24/24 passed (unit, concurrency, security, SQLi, zip-slip, NAS collision, query-plan checks).
- Frontend: `tsc --noEmit` & `vite build` clean (0 errors).
```
