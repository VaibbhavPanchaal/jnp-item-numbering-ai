# Changelog — JNP AI Item Numbering System

All notable changes, new features, additions, and fixes are documented here.

---

## `v1.0.4` — 2027-01-01 *(App-Only Delta Patch Release)*

> **Upgrade size:** ~50 MB (`JNP-AppPatch-v1.0.4.zip` + `update-manifest.json`). Existing `v1.0.2+` Windows installs update automatically inside the app — `data\`, `models\`, and `runtime\` are never touched.  
> **Fresh PCs:** Install `v1.0.2` full setup first (see [INSTALL.md](./INSTALL.md)), then apply `v1.0.4` in-app.

### New Features & Additions
- **Separate Machine & Equipment Parts Scheme (`EQ_12`, 12-char hyphenated `EQXX-YYYYY##`):**
  - Keeps original 11-char General scheme (`GENERAL_11`) untouched as the default.
  - Added 16 approved `EQ` sub-categories (`EN`, `HY`, `TR`, `AX`, `GR`, `BR`, `CL`, `TY`, `FL`, `TH`, `SC`, `SK`, `BT`, `GS`, `MN`, `RA`), brand prefixes (`TH` Tata Hitachi, `J` JCB, `K` Komatsu, `T` Tata), zero-padding rule (`J+TH → J00TH`, `J+SCK → J0SCK`), and **dual-meaning `TH` warnings** (`pos 3–4` = `TOOTH`, `pos 6–7` = `TATA HITACHI`).
  - Added separate `eq_part_sequences` table (zero collision with General `EQ-*` codes) and `eq_part_reference` table seeded with all **61 reference parts** (`GET /api/taxonomy/eq-reference`, `GET /api/taxonomy/eq-preview-code`, optional idempotent `POST /api/taxonomy/eq-reference/import-missing` leaving `erp_id` and `short_name` blank and queueing `PENDING_ADD`).
  - **UI updates:** 12-char hyphenated `CodeAnatomyBadge`, scheme toggle in `+ Add New Item` (`General (11-char)` | `Equipment Part (EQ-12)`, blank Short Name default), dual decoder + 16-sub-category filter + 61-part reference catalog in **Taxonomy**, `OFFICIAL_EQ_12` filter in **Catalog**, combined `OFFICIAL CODED` KPI card (`general (11) · EQ parts (12)`), and Help Center docs.
- **Expanded General 11-Char Official Taxonomy (`14 Masters × 65 Sub-Categories`, Schema v5):**
  - Merged approved live General directory pairs: `EL-EA`, `EL-EC`, `EL-EE`, `EQ-VE`, `EQ-WB`, `FU-GS`, `FU-LF`, `MT-AM`, `MT-CO`, `MT-LB`, `MT-OS`, `MT-PC`, `ME-MI`.
  - **`FU` canonical** for Fuel (`FC` kept as Manual v1.0 alias); **`MT-BT` & `EQ-HY` canonical** (`MT-BM` & `EQ-HV` accepted as aliases); bad template row `EQUIPMENT/EQUIPMENT` ignored.
  - Updated `ERP_GROUP_TO_OFFICIAL` suggestions and trimmed `NONMANUAL_GROUP_SUGGESTIONS` to genuine legacy prefixes (`EQBP`, `EQFL`, `EQRA`, `EQTY`, `MTHW`).
- **Non-Destructive Auto-Promotion Migrations (`Schema v3 → v4 → v5`):**
  - Rebuilt `items` CHECK constraint safely to allow `OFFICIAL_EQ_12`, added `numbering_scheme` + non-partial `idx_items_part_no`.
  - Auto-promoted **46 existing `EQXX-YYYYY##` rows** from `OEM_ONLY → OFFICIAL_EQ_12` (audited as `EQ12_PROMOTE`) and **132 approved General rows** from `NONMANUAL_11 → OFFICIAL_11` (audited as `TAX_V2_PROMOTE`). Live 2,499-row catalog now has **`525` `OFFICIAL_11` + `46` `OFFICIAL_EQ_12` = `571` officially coded items**, with only **`3` `NONMANUAL_11`** left.
- **Synced VLM System Prompt (`EXTRACT_SYSTEM_PROMPT`):** Updated `llama_client.py` with **`FU`**, all **65 General sub-codes**, the **`EQ_12`** scheme (`16` sub-codes, brand prefixes, `TH` dual-meaning), `numbering_scheme` / `eq_name_code` JSON hints, and explicit `"NEVER emit a final part number."` guard.

### Bug Fixes (Caught via RED→GREEN TDD)
- **`fix_swap` on 12-char `EQ-12` codes (`items.py`):** Replaced fixed 11-char slicing with `parse_jnp_code(off_part)` and set `numbering_scheme = 'EQ_12'` when applicable.
- **Offline `EQ-12` collision guard in NAS sync (`nas_sync_service.py`):** Expanded collision check to `('OFFICIAL_11', 'OFFICIAL_EQ_12')` (prevents `sqlite3.IntegrityError` on concurrent offline allocations) and added `resync_eq_sequences(conn)` after sync.
- **Indexed exact `part_no` lookup (`db.py`):** Added non-partial `idx_items_part_no` and updated `idx_items_active_part_no` for `('OFFICIAL_11', 'OFFICIAL_EQ_12')`.

### Verification
- `pytest`: **`63/63` passed** (16 modules, incl. new `test_eq12_scheme.py` & `test_qa_v104_tdd.py`).
- Frontend: `tsc --noEmit && vite build` clean (`0` errors); `impeccable detect --json --changed` → `[]`.
- Live DB integrity & perf (`data/items.db`, Schema v5): `integrity_check: ok`, `0` FK violations, `ACTIVE=FTS=2497`, all 9 API endpoints `1.12–7.19 ms` p50 / `<=7.89 ms` p95.
- Live browser E2E (`http://127.0.0.1:8000`): `0` HTTP 4xx/5xx, `0` console errors.

---

## `v1.0.3` — 2027-01-01 *(App-Only Delta Patch Release)*

> **Upgrade size:** ~50 MB (`JNP-AppPatch-v1.0.3.zip` + `update-manifest.json`). Existing `v1.0.2` Windows installs keep `data\`, `models\`, and `runtime\` untouched.  
> **Fresh PCs:** Install `v1.0.2` full setup first (see [INSTALL.md](./INSTALL.md)), then apply `v1.0.3` in-app or via `JNP-AppPatch-v1.0.3.zip`.

### New Features & Additions
- **`+ Add New Item` Wizard (`AddItemModal.tsx`):** Accessible from both the Search hero and Catalog header. Features live 11-character code preview, full Nway ERP metadata (`Parent Category`, `Item Group`, `Item Type`, `Primary/Alt UOMs`, `HSN`, `Tax Name`, `Purchase A/c`, `Brand`, `OEM Part No.`, `Aliases`), up to 5 item photos, and a live duplicate / same-use warning panel with 1-click **`Save Alias`** or **`Keep Both`** (required reason).
- **Nway ERP Reminder & 6-Step Interactive Checklist:**
  - Non-destructive SQLite **Schema v3 migration** adding `erp_sync_status`, `erp_checklist_json`, `erp_added_at`, `erp_remind_after`, and `idx_items_erp_pending` (safely ordered after column creation for v2→v3 upgrades).
  - Persistent `ERP Pending: N` header badge, 24-hour overdue launch banner, `Snooze 1 Day`, copyable 6-step checklist (`PATCH /api/items/{id}/erp-checklist`), and `Mark Added` (`POST /api/items/{id}/mark-erp-added`) requiring an Nway ERP ID for single new `PENDING_ADD` items.
- **In-App Delta (~50 MB) Auto-Updater & Settings Modal (`SettingsModal.tsx`):**
  - Single source of truth in `backend/app/version.py` (`APP_VERSION`, `MODELS_VERSION`, `UPDATE_REPO`).
  - Silent background update check & download on installed Windows EXEs, displaying a **`Restart to Update`** pill when staged (never interrupts active work).
  - Security controls: HTTPS domain allowlist (`github.com`, `objects.githubusercontent.com`, `release-assets.githubusercontent.com`), mandatory SHA-256 verification, zip-slip & top-level allowlist validation (`JNP-ItemNumbering.exe`, `_internal/`, `ui/`, `version.json`), WAL-safe pre-update DB snapshot, read-only admin-install check, and detached `apply-update.ps1` helper with automatic rollback protecting `data/`, `models/`, and `runtime/`.
  - Dedicated **Settings & App Updates** modal opened from the top-right gear icon (`Current Version`, `Models Version`, `Check for Updates`, `Auto-check & download` toggle for air-gapped PCs, progress bar, `Restart & Apply`, `Skip This Version`).
  - New GitHub Actions workflow **`.github/workflows/build-app-patch.yml`** triggered on pushes to `main` touching `backend/app/version.py` or `v*` tags (~2 min, no 3.2 GB model download). Updated **`.github/workflows/build-windows.yml`** to also emit companion `JNP-AppPatch-$Tag.zip`, `update-manifest.json`, and `version.json` (`build-windows.ps1`).
- **3-Layer Auto Functional Item Similarity Engine (`similarity_service.py`):**
  - Matches items that work the same under different names (e.g., `DUCT TAPE ↔ PLASTIC TAPE ↔ BROWN TAPE ↔ ADHESIVE TAPE`, `TELTONIKA ↔ GPS DEVICE ↔ VEHICLE TRACKER ↔ VLT ↔ AIS 140`).
  - Smart-split 24 editable `functional_concepts` groups (keeping `ELECTRICAL_INSULATION_TAPE` and `PTFE_TEFLON_TAPE` separate with safety caution notes).
  - Layer 1 offline concept match, Layer 2 enriched `nomic-embed-text-v1.5` embedding text, Layer 3 VLM `functional_purpose` & `search_aliases`.
  - Added `Scan Similar Items` + `Not Same` pair dismissal in **Backfill → Dup Clusters**, editable **Functional Similarity Groups** in **Taxonomy**, and pre-create **`Reuse & Save Alias`** learning (`POST /api/items/{id}/add-alias`).
- **Help Center Overhaul:** Added visual **App Tabs Guide (7 Tabs)** Bento grid plus **12 searchable articles**, covering Categories & Sub-Categories (ERP vs Official), Auto Item Similarity, AI/Photo Search Diagnostics, Backfill sub-tabs, and In-App Delta Auto-Updates.

### Search, Filter & AI Improvements
- Removed `short_name` hijack from exact lookup (so searching `PIPE` returns matching pipes instead of jumping to a single item as `100% EXACT` and skipping AI).
- Added decimal-safe tokenization (`"1.5"` matches `1.5"` pipes instead of `M-15(G)`).
- Expanded **FTS5 v2** with `parent_group_erp`, `item_type_erp`, `brand`, and official `taxonomy_labels` (`AND → OR` fallback).
- Added **2-row Catalog filter bar** with default **`include_suggested`** mode (shows official + `SUG:` ERP-suggested rows with an **`Official Only`** toggle), all **14 ERP Parent Categories** (including `(No Parent Group)`), **148 ERP Sub-Categories**, **11 ERP Item Types**, flag pills, visible **`Reset Filters`**, and live `GET /api/taxonomy/facets`.
- Added **AI & Catalog Readiness Strip** in SearchHero (`Catalog` count, `Text AI`, `Photo AI`, `VLM`, `Retry VLM`, **`Rebuild AI Index`**) and automatic background post-import vector indexing (`POST /api/system/rebuild-index`).
- Hardened `llama_client.py` (strips `<think>...</think>`, `reasoning_content` fallback, 1024 px JPEG resize, HTTP error snippet) and bumped `llama-server` context (`-c 8192`).

### UI/UX & Bug Fixes
- **SQLite Thread-Safety Fix:** Wrapped `connect_db()` in `_LockedConnection` + `_BufferedCursor` with per-connection `threading.RLock()` (shared by `write_tx()` and `backup_database()`) eliminating concurrent FastAPI worker `HTTP 500` row-buffer corruption (`AttributeError: 'NoneType' object has no attribute 'upper'` in `load_nonmanual_map()`).
- **Search Dropdown Overlap Fix:** Raised `.search-hero-card` (`z-index: 25`) above `.bento-grid` (`z-index: 1`) with opaque `.search-dropdown`, keyboard arrow-key navigation, and `onMouseDown` selection so rows never slip behind KPI cards or lose to `onBlur`.
- **`AddItemModal` Pinned Footer:** Converted to `.modal-panel-flex` with fixed header, independently scrolling `.modal-body`, and pinned `.modal-footer` so `Cancel` / `Create Official Item` stay visible even when similarity warnings expand.
- **Single-Row Topbar (`1280px`):** Tightened `.topbar`, `.brand`, `.nav-pill`, and `.top-actions` spacing with `flex-wrap: nowrap` above `1080px` (wrapping gracefully on narrower screens).
- **Photo Upload `422` Fix:** Switched `/api/search/image` and `/api/agent/analyze` to `request.form()` with fallback filename generation for clipboard/blob uploads.

### Verification
- `pytest`: **`46/46` passed** (including new tests for SQLite concurrency, v2→v3 migration, ERP checklist, auto-updater security/rollback, functional similarity, and search/filter fixes).
- Frontend: `tsc --noEmit && vite build` clean (0 errors).
- Design check: `impeccable detect --json --changed` → `[]`.
- Live browser QA at `http://127.0.0.1:8000`: 0 HTTP 4xx/5xx errors, single-row topbar at `1280px`, pinned `AddItemModal` footer, clean search dropdown stacking.

---

## `v1.0.2` — 2026-12-29 *(Full Offline Windows Installer)*

- Top-5 `preductionready` fixes: batch `rows_to_item_dicts` (eliminated N+1 queries), GZip compression + p95 latency tracking, VLM circuit breaker, structured JSON log formatter, and safe windowed-EXE stream handling (fixes `uvicorn` `NoneType.isatty` crash).
- Upgraded GitHub Actions runner steps to native Node.js 24 (`actions/checkout@v7`, `actions/setup-node@v7`, `astral-sh/setup-uv@v10.4.2`, `actions/upload-artifact@v7`, cache disabled).
- Published full offline Windows installer (`Setup.exe` + 2 `.bin` slices + `HOW_TO_INSTALL.txt`) with verified SHA-256 checksums.

---

## `v1.0.0` — 2026-12-28 *(Initial Release)*

- Deterministic 11-character part-numbering engine (`[MT:2][GR:2][TP:2][SPEC:3][RUN:2]`).
- Two-stage hybrid search (SQLite WAL + FTS5 prefix + RapidFuzz + ONNX INT8 + `Qwen3-VL-4B-Instruct`).
- Multi-mode photo input (upload, `Ctrl+V`, webcam), Backfill & Cleanup queues, Smart Merge ERP Excel I/O, Multi-PC NAS delta sync (`.jnp-sync.zip` USB fallback), WAL-safe backups, built-in Help Center, and Windows Inno Setup packaging.
