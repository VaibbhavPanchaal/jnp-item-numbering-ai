<div align="center">

# JNP AI Item Numbering System

**Offline-first Windows x64 AI agent & ERP master-data app for standardized 11-character part numbering, photo identification, duplicate prevention, and multi-PC delta sync.**

![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688?logo=fastapi&logoColor=white)
![React 18](https://img.shields.io/badge/React-18%20%2B%20TypeScript-61DAFB?logo=react&logoColor=0B192C)
![SQLite](https://img.shields.io/badge/SQLite-WAL%20%2B%20FTS5%20%2B%20vec-003B57?logo=sqlite&logoColor=white)
![Windows x64](https://img.shields.io/badge/Windows-CPU--Only%20x64-0078D6?logo=windows&logoColor=white)
![Tests](https://img.shields.io/badge/pytest-63%20passed-1a9c46)
![Version](https://img.shields.io/badge/version-v1.0.4-0071e3)

</div>

---

## Easy Installation (No Technical Skills Needed)

> **Full step-by-step guide with direct download links, SHA-256 checksums, updates, uninstall & troubleshooting:** Read **[INSTALL.md](./INSTALL.md)**.

Normal office users do **not** need Python, coding tools, Ollama, an account, or internet after installing.

### Step 1: Download the Installer
1. Open the **[Releases](https://github.com/VaibbhavPanchaal/jnp-item-numbering-ai/releases)** page on this repository.
2. **Fresh PC:** Download **every file** listed under **`v1.0.2`** (`JNP-ItemNumbering-Setup.exe`, all `Setup-*.bin` files, and `HOW_TO_INSTALL.txt`) into **one folder** (for example, `Downloads`).
3. **Already installed (`v1.0.2+`)?** Just click the **Gear icon** inside the app (**Settings & App Updates**) to install the ~50 MB **`v1.0.4`** app-only delta patch automatically — no 3.2 GB re-download needed!

> **Important:** Keep `Setup.exe` and all `.bin` files together in the same folder. Do not move or rename only one file.

### Step 2: Run the Setup Wizard
1. Double-click **`JNP-ItemNumbering-Setup.exe`**.
2. If Windows shows a blue box saying **"Windows protected your PC"**:
   - Click **More info**.
   - Click **Run anyway**.
   *(This appears simply because the free installer isn't digitally signed by Microsoft yet.)*
3. Click **Next** → **Next** → **Install** → **Finish**.

### Step 3: Open & Start Using
1. Double-click the **JNP AI Item Numbering** icon on your **Desktop**.
2. The app opens right away — start searching immediately!
3. Click the **Sync** tab once, enter **your name** under *Operator Name*, and click **Save Path & Operator**.
4. First time only? Open **Import/Export**, select your ERP `.xls` / `.xlsx` / `.csv` file, and click **Commit Import**.
5. Click the **Help** tab inside the app anytime for **12 searchable step-by-step offline guides** (plus the visual **7-Tab App Guide**).

> **Updating later?** Installed `v1.0.2+` Windows apps update automatically via **~50 MB app-only delta patches** (Gear icon → **Settings & App Updates**), or by running a newer `Setup.exe`. Your saved items, photos, settings, backups (`data\`), and AI models (`models\`) are **never deleted or overwritten**.

---

## What's New in `v1.0.4`

> **Full release history & technical breakdown:** Read **[CHANGELOG.md](./CHANGELOG.md)**.

- **Dual Numbering Schemes (Original 11-Char Kept + New `EQ-12` Equipment Parts):**
  - **General (`GENERAL_11`, 11-char no hyphen):** Expanded to **14 Masters × 65 Sub-Categories** (`FU` canonical / `FC` legacy alias; `BT`/`HY` canonical / `BM`/`HV` aliases), auto-promoting **132** live items from `NONMANUAL_11` → `OFFICIAL_11` (`525` total).
  - **Equipment & Machine Parts (`EQ_12`, 12-char `EQXX-YYYYY##`):** Separate scheme with **16 `EQ` sub-categories**, zero-padding (`J+TH → J00TH`), dual-meaning `TH` warnings, **61-part reference catalog** with optional 1-click ERP checklist import, auto-promoting **46** existing items (`OEM_ONLY` → `OFFICIAL_EQ_12`).
- **Synced VLM Prompt (`EXTRACT_SYSTEM_PROMPT`):** Updated `Qwen3-VL-4B` prompt with `FU`, all 65 General sub-codes, `EQ_12` rules, `numbering_scheme` / `eq_name_code` JSON hints, and `"NEVER emit a final part number."` guard.
- **TDD Bug Fixes & Indexing:** Fixed `fix_swap` for 12-char `EQ-12` codes, fixed NAS sync offline collision guard for `OFFICIAL_EQ_12` (+ `resync_eq_sequences`), added non-partial `idx_items_part_no` (`63/63 pytest`, `<=7.89 ms` p95).

---

## Previous Highlight: `v1.0.3`

> **Full release history & technical breakdown:** Read **[CHANGELOG.md](./CHANGELOG.md)**.

- **`+ Add New Item` Wizard** (Search hero + Catalog header) with live 11-char code preview, full Nway ERP metadata, up to 5 photos, and live duplicate / same-use warning guard (`Save Alias` or `Keep Both`).
- **Nway ERP Reminder & 6-Step Interactive Checklist** (Schema v3 migration, persistent `ERP Pending: N` header badge, 24h overdue banner, `Snooze 1 Day`, and required Nway ERP ID on single new items).
- **In-App Delta (~50 MB) Auto-Updater** (`Settings & App Updates` gear modal, silent background check/download, HTTPS allowlist + SHA-256 + zip-slip check, detached PowerShell swap with rollback, and automated `.github/workflows/build-app-patch.yml` CI).
- **3-Layer Auto Functional Item Similarity Engine** matching same-use items across different names (`DUCT TAPE ↔ PLASTIC TAPE`, `TELTONIKA ↔ GPS DEVICE`, with safety-split tape groups and `Scan Similar Items` + alias learning).
- **Search, Filter & AI Overhaul:** Fixed `short_name` hijack, decimal-safe tokenization (`1.5`), FTS5 v2 (`parent_group_erp`, `item_type_erp`, `brand`, `taxonomy_labels`), 2-row filter bar (`include_suggested` default + `Official Only` toggle, 148 ERP sub-categories), AI readiness strip + `Rebuild AI Index`, `<think>` tag stripping, and photo upload `422` fix.
- **UI & Reliability Fixes:** Fixed concurrent SQLite `HTTP 500` race (`_LockedConnection` + `_BufferedCursor`), search dropdown stacking overlap, pinned `AddItemModal` footer, single-row `1280px` topbar, and **12-article Help Center** with visual 7-Tab Guide.

---

## Why This Exists

Growing ERP catalogs accumulate blank part numbers, swapped short-name columns, legacy hyphenated codes, spelling variants, and duplicate items purchased under different brands. **JNP AI Item Numbering System** runs **100% locally on standard CPU-only Windows PCs** — no Python, no Ollama, no cloud API, and no GPU required on end-user machines — combining instant indexed search with a bundled local vision-language model (`Qwen3-VL-4B-Instruct`) and visual similarity encoder (`SigLIP` INT8 ONNX).

---

## Official 11-Character Part Number Anatomy

Every approved item number is **11 UPPERCASE alphanumeric characters with zero separators**:

```text
  M T   C M   O P   0 5 3   0 1
  ───   ───   ───   ─────   ───
   │     │     │      │      └── Running No. (01–99, atomic per path)
   │     │     │      └───────── Spec Code (grade/size/model, e.g. 053, 016, 3DX, 000)
   │     │     └──────────────── Type Code (2-char item variant, reused from registry)
   │     └────────────────────── Group Code (dependent on Master Code — composite key!)
   └──────────────────────────── Master Code (13 top-level categories)
```

> **Deterministic Code Guarantee:** The local VLM **never** emits final part numbers directly. It extracts structured JSON (OCR text, brand, OEM part no., size, grade, classification hints) which passes through a strict Python regex validator and an atomic SQLite `BEGIN IMMEDIATE` sequence allocator (`01`–`99`).

---

## System Architecture

```mermaid
flowchart LR
    U["Store / Procurement User\n(Windows 10/11 PC)"] --> EXE["JNP-ItemNumbering.exe\n(Single-Instance Launcher + Job Object)"]
    EXE --> UI["React + TS Bento UI\n(Edge/WebView2 App Mode, Dark/Light)"]
    EXE --> API["FastAPI Backend\n(127.0.0.1 dynamic port)"]
    EXE --> LLM["llama-server.exe\n(Qwen3-VL-4B-Instruct Q4_K_M + mmproj-Q8_0, CPU)"]

    API --> ONNX["In-Process ONNX Runtime (CPU INT8)\n• nomic-embed-text-v1.5 (768-d)\n• siglip-base-patch16-224 vision (768-d)"]
    API --> DB[("SQLite WAL + FTS5 prefix\n+ sqlite-vec 768-d\n+ UUID PKs & online backups")]
    API <-->|Manual Delta Sync| NAS["Shared NAS Folder\n(\\\\YOUR-NAS\\ItemSync\\)\nJSONL deltas + WebP thumbs + vectors"]
```

---

## Key Features

| Module | What It Does |
| :--- | :--- |
| **Two-Stage Hybrid Search** | **Stage 1 (<10 ms p50):** exact B-tree lookup (`part_no`, `erp_id`, `legacy_part_no`, `oem_part_no`, `short_name`, `hsn_code`), FTS5 prefix BM25, RapidFuzz, numeric spec mismatch guard, domain typos/aliases (incl. Unicode/Hindi terms), and in-process ONNX vectors. **Stage 2 (async SSE):** local `Qwen3-VL-4B` OCR & attribute extraction with live `Cancel` and `Fast Only` mode. |
| **Multi-Mode Photo Input** | Upload / drag-drop, `Ctrl+V` clipboard paste, or live webcam capture — up to **5 photos per item** (magic-byte validated, EXIF stripped, 512 px WebP thumbnails). |
| **Governance & Duplicate Guard** | Composite `(master_code, group_code)` validation across 13 Masters × 50 approved Groups, Rule 06 brand-difference warning with audited manual override, escalation queue for unmapped categories, and live **Part Number Decoder**. |
| **Backfill & Data Cleanup** | Dedicated queues for `Swapped`, `Sync Conflicts`, `Dup Clusters`, `Non-Manual 11`, `Legacy / OEM`, and `Unassigned` items — fast rule-based batch suggestions + optional `Ask AI VLM` (10–25 rows) + 1-click `Swap Fix`. |
| **Smart Merge ERP Import/Export** | Parses HTML-table `.xls`, `.xlsx`, and `.csv` exports. Deterministic `uuid5(erp_id)` upserts preserve curated codes, names, photos, and aliases on future re-imports. Exports **14-column changed-rows `.xlsx`** + **full audit `.csv`** with explicit `Mark Uploaded`. |
| **Multi-PC NAS Delta Sync** | Standalone SQLite DB per PC (zero SMB file locking). Manual **Sync with NAS** pushes/pulls immutable JSONL deltas, compressed WebP thumbnails, and float16 SigLIP vectors. Offline 11-char collisions land cleanly as `SYNC_CONFLICT` with 1-click re-numbering. Includes `.jnp-sync.zip` USB fallback. |
| **Safety & Backups** | Online WAL-safe `sqlite3.backup()` snapshots (last 10 retained automatically before every sync, ERP import, & app update) with 1-click integrity-checked Restore. |
| **`+ Add New Item` & Nway ERP Checklist** | Dedicated wizard with full Nway ERP fields, up to 5 photos, live duplicate/same-use guard, persistent `ERP Pending: N` pill, 24h overdue reminders, `Snooze 1 Day`, and 6-step copyable checklist requiring ERP ID on `PENDING_ADD`. |
| **Auto Functional Similarity** | 3-layer engine (24 editable concepts, enriched `nomic` embeddings, VLM `functional_purpose`) flags same-use items (`DUCT TAPE ↔ PLASTIC TAPE`, `TELTONIKA ↔ GPS DEVICE`) with 1-click alias learning. |
| **In-App Delta Auto-Updater** | Silent ~50 MB app-only patch check/download on installed Windows EXEs (Gear icon → Settings & App Updates) with SHA-256, zip-slip guard, and automatic rollback — never touches `data\` or `models\`. |
| **Built-In Microsoft-Style Help Center** | Offline, searchable **Help** tab inside the app with the visual **7-Tab App Guide**, **12 step-by-step guides**, callouts, troubleshooting matrix, and `Try it now` tab shortcuts. |

---

## Verified Performance (2,499-Item Catalog, CPU-Only)

Measured locally with `TestClient` across 10 runs per endpoint (ONNX/VLM disabled for Stage 1 lexical/index baseline):

| Query / Operation | p50 Latency | max |
| :--- | ---: | ---: |
| Health & KPI Stats | **2.65 ms** | 4.58 ms |
| Exact OEM Part No. Lookup | **5.36 ms** | 6.46 ms |
| Exact 11-Char Part No. Lookup | **5.67 ms** | 16.48 ms |
| Spec-Aware Fuzzy (`OPC 53`) | **5.70 ms** | 9.30 ms |
| Typo Expansion (`SILING`) | **7.19 ms** | 11.66 ms |
| Site Alias (`GHAMELA`) | **8.73 ms** | 10.70 ms |
| Catalog Page (50 rows) | **12.58 ms** | 16.74 ms |
| Unassigned Queue (50 rows) | **16.45 ms** | 21.76 ms |
| Rule Suggestions (50 rows) | **21.84 ms** | 46.83 ms |
| Full Audit CSV Export (2,499 rows) | **48.25 ms** | 55.66 ms |

---

## Minimum Windows PC Specs (Bundled Offline Build)

| Spec | Minimum (Usable) | Recommended (Smooth Daily Use) |
| :--- | :--- | :--- |
| **OS** | Windows 10 64-bit (22H2+) / Windows 11 64-bit | Windows 11 64-bit |
| **CPU** | 4-core x64 with **AVX2** (i3 8th Gen / Ryzen 3 3000+) | 6–8 core x64 (i5 12th Gen+ / Ryzen 5 5000+) |
| **RAM** | **8 GB** *(close heavy browsers during VLM runs)* | **16 GB+** |
| **Storage** | **12 GB free SSD** | **25 GB+ free NVMe SSD** |
| **GPU** | **None required** *(CPU-only)* | Optional |

Bundled offline installer payload: **~3.5–3.9 GB** (`Qwen3-VL-4B-Instruct` `Q4_K_M` + `mmproj-Q8_0`, `nomic-embed-text-v1.5` INT8 ONNX, `siglip-base-patch16-224` vision INT8 ONNX, `llama-server.exe` AVX2, FastAPI runtime, built React UI).

---

## Quick Start (Local Development)

### Backend (`uv`, Python 3.12)
```bash
cd backend
uv sync --extra dev --python 3.12
# Optional: seed from your own ERP export (.xls HTML table, .xlsx, or .csv)
uv run python seed_db.py /path/to/your_erp_export.xls
uv run uvicorn app.main:app --reload --port 8000
```

### Frontend (React 18 + TypeScript + Vite)
```bash
cd frontend
npm install
npm run dev
```

### Build Production UI + Run Tests
```bash
cd frontend && npm run typecheck && npm run build
cd ../backend && uv run pytest -v
```
*(Optional: set `JNP_SAMPLE_XLS_PATH=/path/to/export.xls` to run real-file ERP import regression tests.)*

---

## Building the Offline Windows Installer (`.exe`)

### Option A — Cloud Build on GitHub Actions *(No Windows PC Needed)*
Open **Actions → Build Windows Installer → Run workflow** (`.github/workflows/build-windows.yml`).
It compiles `JNP-ItemNumbering-Setup.exe` + `Setup-*.bin` slices (each ≤1.9 GB) + `HOW_TO_INSTALL.txt` and automatically publishes them to **Releases (`v1.0.2`)**.

### Option B — Build Locally on a Windows 10/11 PC
Double-click **`packaging\windows\BUILD-INSTALLER.bat`** *(checks Python 3.12, Node.js 22, `uv`, and Inno Setup 6 automatically)* — or run in PowerShell:

```powershell
cd packaging\windows
.\download-assets.ps1    # One-time download of llama-server.exe + GGUF + ONNX models
.\build-windows.ps1      # Builds React dist -> PyInstaller --onedir -> Inno Setup Setup.exe
```

Outputs `dist-installer\JNP-ItemNumbering-Setup.exe` + `Setup-*.bin` + `HOW_TO_INSTALL.txt` (`DiskSpanning=yes`, `1.9 GB` slice cap, `data\` preserved on upgrades & uninstall).

---

## Built-In Help Center Topics

Open the **Help** tab inside the app for offline Microsoft Support–style articles:

1. **Getting Started** — install, Operator Name, VLM status chip, theme toggle, clean quit
2. **Find & Number Items** — text/photo/camera search, 5 outcomes, Rule 06 brand override
3. **Part Numbering Rules** — 11-char grammar, 13×50 composite taxonomy, `SPEC` rules, Decoder
4. **Catalog & Item Details** — filters, Bento/Table toggle, multi-photo rules, merge & re-code
5. **Backfill & Cleanup Queue** — swaps, conflicts, duplicates, batch rules & AI suggestions
6. **ERP Import & Export** — Smart Merge dry-run, 14-col `.xlsx` delta, `Mark Uploaded`
7. **NAS Sync & Backups** — delta folder setup, conflict resolution, `.jnp-sync.zip`, Restore
8. **Troubleshooting & FAQ** — VLM warming, slow CPU OCR, SmartScreen, lockfile, `99/99` cap
9. **Windows Admin & Build Guide** — packaging scripts, GitHub Actions, upgrades, code-signing

---

## Security & Data Hygiene

- **No hardcoded secrets**; environment config via `.env.example` (runtime `.env` gitignored).
- **Strict image validation:** magic-byte check (JPG/PNG/WebP), 10 MB cap, EXIF/GPS stripping, UUID filenames, `/api/files/` allowlisted strictly to `images/{orig,thumbs}/`.
- **Archive & export hardening:** zip-slip check on `.jnp-sync.zip`, CSV formula neutralization (`=`, `+`, `@`), parameterized SQL throughout, WAL-safe `sqlite3.backup()`.
- **No customer data committed:** `data/`, `*.db`, `*.xls*`, `*.csv`, `models/`, `runtime/`, and internal SOP files are excluded via `.gitignore`.

---

## Project Structure

```text
jnp-item-numbering-ai/
├── backend/
│   ├── app/
│   │   ├── models/          # Taxonomy rules & deterministic 11-char code engine
│   │   ├── routers/         # health, items, search, taxonomy, imports, sync, system, updates
│   │   ├── services/        # storage, onnx_embedder, llama_client, search, similarity, agent,
│   │   │                    # erp_import, nas_sync, updater_service
│   │   ├── config.py        # Portable frozen/dev path resolver
│   │   ├── version.py       # Single source of truth (APP_VERSION, MODELS_VERSION, UPDATE_REPO)
│   │   ├── db.py            # Thread-safe SQLite WAL, targeted indexes, FTS5 v2, sqlite-vec, backups
│   │   └── main.py          # FastAPI app + SPA serving
│   ├── launcher.py          # Single-instance lock, Windows Job Object, Edge app window, watchdog
│   ├── seed_db.py           # CLI ERP importer
│   └── tests/               # 16 pytest modules (63 tests)
├── frontend/
│   └── src/
│       ├── api/client.ts    # Typed API + SSE client
│       ├── data/helpArticles.ts
│       └── components/      # SearchHero, DecisionView, CatalogGrid, ItemDetailDrawer, AddItemModal,
│                            # SettingsModal, BackfillQueue, TaxonomyPanel, SyncPanel, ImportExportPanel, HelpPanel
├── packaging/windows/       # BUILD-INSTALLER.bat, HOW_TO_INSTALL.txt, PyInstaller spec,
│                            # download-assets.ps1, build-windows.ps1, installer.iss
├── .github/workflows/       # build-windows.yml (full installer + patch) & build-app-patch.yml (~50 MB patch)
├── CHANGELOG.md             # Full release notes & change history
└── docs/GITHUB_BIO.md       # GitHub description, topics, profile bio & release notes
```

---

## License

**All Rights Reserved.** No open-source license is granted. This repository is published for portfolio and reference viewing only.
