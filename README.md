<div align="center">

# JNP AI Item Numbering System

**An easy offline Windows app that finds existing items by name or photo and creates official 11-character part numbers — no internet needed after installing.**

![Windows 10/11](https://img.shields.io/badge/Windows-10%20%7C%2011%20(64--bit)-0078D6?logo=windows&logoColor=white)
![Works Offline](https://img.shields.io/badge/Internet-Not%20Required-1a9c46)
![No GPU Needed](https://img.shields.io/badge/Graphics%20Card-Not%20Required-5E5CE6)
![Tests](https://img.shields.io/badge/Automated%20Checks-24%20Passed-1a9c46)

</div>

---

## How to Install (No Technical Skills Needed)

You do **not** need Python, coding tools, Ollama, an account, or internet while using the app.

### Step 1: Download the Installer
1. Open the **[Releases](https://github.com/VaibbhavPanchaal/jnp-item-numbering-ai/releases)** page on the right side of this repository.
   *(If no installer is posted yet, ask your IT person to download it from **Actions → Build Windows Installer**.)*
2. Download **every file** shown there (`JNP-ItemNumbering-Setup.exe` and all `Setup-*.bin` files) into **one folder** (for example, your `Downloads` folder).

> **Important:** Keep `Setup.exe` and all `.bin` files together in the same folder. Do not rename or move only one file.

### Step 2: Run the Setup Wizard
1. Double-click **`JNP-ItemNumbering-Setup.exe`**.
2. If Windows shows a blue box saying **"Windows protected your PC"**:
   - Click **More info**.
   - Click **Run anyway**.
   *(This happens simply because the free installer isn't digitally signed by Microsoft yet.)*
3. Click **Next** → **Next** → **Install** → **Finish**.

### Step 3: Open & Start Using
1. Double-click the **JNP AI Item Numbering** icon on your **Desktop**.
2. Wait 1 second — the app opens right away! You can start typing item names immediately.
3. Click the **Sync** tab once, type **your name** under *Operator Name*, and click **Save Path & Operator** so your changes are tracked.
4. Click the **Help** tab inside the app anytime for step-by-step picture-free guides.

> **Updating later?** Just run the new `Setup.exe`. Your saved items, photos, and backups inside `data\` are **never deleted or overwritten**.

---

## Will My Computer Run It?

| Part of Your PC | Minimum | Recommended (Faster) |
| :--- | :--- | :--- |
| **Windows** | Windows 10 or 11 (64-bit) | Windows 11 (64-bit) |
| **Processor** | Any modern Intel i3 (8th Gen+) / Ryzen 3 (3000+) | Intel i5 (12th Gen+) / Ryzen 5 (5000+) |
| **Memory (RAM)** | **8 GB** *(close extra Chrome tabs when scanning photos)* | **16 GB or more** |
| **Free Disk Space** | **12 GB free** (SSD strongly recommended) | **25 GB free NVMe SSD** |
| **Graphics Card** | **None needed** | None needed |

---

## What the App Does (In Plain English)

- **Find items fast:** Type an item name, ERP ID, old code, OEM number, HSN code — or even a typo / Hindi site word (like `SILING` or `GHAMELA`).
- **Search using photos:** Drop a photo, paste a screenshot (`Ctrl+V`), or snap a picture with your webcam (up to 5 photos per item).
- **Stop duplicate items:** Warns you if the exact same item already exists before creating a new number.
- **Create official 11-character codes automatically:**
  ```text
  M T   C M   O P   0 5 3   0 1
  ───   ───   ───   ─────   ───
  MT  = Material     (Master)
  CM  = Cement       (Group under Material)
  OP  = OPC          (Type)
  053 = 53 Grade     (Spec)
  01  = Running No.  (01 to 99)
  ```
- **Clean up old Excel sheets:** Imports your ERP `.xls` / `.xlsx` / `.csv` files, flags blank/swapped/duplicate rows, and exports clean update sheets back to your ERP.
- **Share updates across office PCs:** Click **Sync with NAS Now** (or export/import a `.jnp-sync.zip` file on a USB drive) to keep multiple computers up to date safely.
- **Automatic backups:** Saves a safety copy of your database before every sync or import (keeps the last 10 snapshots for 1-click Restore).
- **Built-in Help Center:** Click the **Help** tab inside the app for 9 searchable step-by-step guides that work offline.

---

## Built-In Help Center Topics

1. **Getting Started & First Launch** — install, Operator Name, status chips, closing safely
2. **Find or Number an Item** — text/photo/webcam search, 5 outcomes, brand override
3. **11-Character Part Numbering Rules** — format, 13×50 categories, Spec rules, Decoder
4. **Catalog, Photos, Re-Coding & Merging** — Bento/Table view, 5 photos, merge duplicates
5. **Backfill & Data Cleanup Queue** — swapped columns, conflicts, batch suggestions
6. **ERP Import & Export** — safe Smart Merge, 14-column delta `.xlsx`, full audit `.csv`
7. **NAS Delta Sync & Local Backups** — shared folder setup, USB zip fallback, Restore
8. **Troubleshooting & FAQ** — common fixes, SmartScreen, slow photo scan, `99/99` cap
9. **Windows Installer Build & Rollout Guide** — for IT admins building `Setup.exe`

---

<details>
<summary><b>For IT Admins & Developers (Build, Run from Source, Architecture & Tests)</b></summary>

### Build the Windows Installer (1 Click on Any Windows 10/11 PC)
Just double-click **`packaging\windows\BUILD-INSTALLER.bat`** (requires Python 3.12, Node.js 22, `uv`, and Inno Setup 6 — the script checks each and tells you plainly if anything is missing).
Or run in PowerShell:
```powershell
cd packaging\windows
.\download-assets.ps1    # One-time ~3.5 GB download (llama-server + Qwen3-VL-4B + ONNX models)
.\build-windows.ps1      # Builds React UI -> PyInstaller EXE -> Inno Setup Setup.exe + .bin
```
Prefer cloud build? Run the **Build Windows Installer** workflow inside the **Actions** tab (`.github/workflows/build-windows.yml`).

### System Architecture
```mermaid
flowchart LR
    U["Store / Office User\n(Windows 10/11 PC)"] --> EXE["JNP-ItemNumbering.exe\n(Single-Instance Launcher + Job Object)"]
    EXE --> UI["React + TS Bento UI\n(Edge/WebView2 App Mode, Dark/Light)"]
    EXE --> API["FastAPI Backend\n(127.0.0.1 dynamic port)"]
    EXE --> LLM["llama-server.exe\n(Qwen3-VL-4B-Instruct Q4_K_M + mmproj-Q8_0, CPU)"]
    API --> ONNX["In-Process ONNX Runtime (CPU INT8)\n• nomic-embed-text-v1.5 (768-d)\n• siglip-base-patch16-224 vision (768-d)"]
    API --> DB[("SQLite WAL + FTS5 prefix\n+ sqlite-vec 768-d\n+ UUID PKs & online backups")]
    API <-->|Manual Delta Sync| NAS["Shared NAS Folder\n(\\\\YOUR-NAS\\ItemSync\\)"]
```

### Run from Source (macOS / Linux / Windows)
```bash
# Backend
cd backend
uv sync --extra dev --python 3.12
uv run python seed_db.py /path/to/your_erp_export.xls   # optional
uv run uvicorn app.main:app --reload --port 8000

# Frontend (second terminal)
cd frontend
npm install
npm run dev
```

### Run Tests & Production UI Build
```bash
cd frontend && npm run typecheck && npm run build
cd ../backend && uv run pytest -v
```
*(Optional: set `JNP_SAMPLE_XLS_PATH=/path/to/export.xls` to include real-file ERP import regression tests.)*

### Verified Stage 1 Latency (2,499 Items, CPU-Only)
| Operation | p50 | max |
| :--- | ---: | ---: |
| Health & KPI Stats | 2.65 ms | 4.58 ms |
| Exact OEM Part No. Lookup | 5.36 ms | 6.46 ms |
| Exact 11-Char Part No. Lookup | 5.67 ms | 16.48 ms |
| Spec-Aware Fuzzy (`OPC 53`) | 5.70 ms | 9.30 ms |
| Typo Expansion (`SILING`) | 7.19 ms | 11.66 ms |
| Site Alias (`GHAMELA`) | 8.73 ms | 10.70 ms |
| Catalog Page (50 rows) | 12.58 ms | 16.74 ms |
| Rule Suggestions (50 rows) | 21.84 ms | 46.83 ms |
| Full Audit CSV (2,499 rows) | 48.25 ms | 55.66 ms |

### Security & Data Hygiene
- No hardcoded secrets (`.env` gitignored; template in `.env.example`).
- Image uploads validated by magic bytes (JPG/PNG/WebP), 10 MB cap, EXIF/GPS stripped, `/api/files/` allowlisted strictly to `images/{orig,thumbs}/`.
- Zip-slip protection on `.jnp-sync.zip`, CSV formula neutralization (`=`, `+`, `@`), parameterized SQL, WAL-safe `sqlite3.backup()`.
- `data/`, `*.db`, `*.xls*`, `*.csv`, `models/`, `runtime/`, and internal SOP files are excluded via `.gitignore`.

### Project Structure
```text
jnp-item-numbering-ai/
├── backend/              # FastAPI app, SQLite WAL/FTS5/vec, launcher.py, 24 pytest tests
├── frontend/             # React 18 + TS Apple-Bento UI + built-in Help Center
├── packaging/windows/    # BUILD-INSTALLER.bat, HOW_TO_INSTALL.txt, download-assets.ps1, build-windows.ps1, installer.iss
├── .github/workflows/    # windows-latest installer workflow
└── docs/GITHUB_BIO.md    # GitHub description, topics, profile bio & release notes
```

</details>

---

## License

**All Rights Reserved.** No open-source license is granted. This repository is published for portfolio and reference viewing only.
