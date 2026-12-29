# Windows Installation Guide — JNP AI Item Numbering System

> **Applies to:** Windows 10 (64-bit, 22H2+) & Windows 11 (64-bit) · **Release:** `v1.0.1` · **Reading time:** 3 minutes  
> **Quick answer:** Download all 4 files from Release `v1.0.1` into **one folder**, double-click **`JNP-ItemNumbering-Setup.exe`**, click **Next → Next → Install → Finish**, then open the Desktop icon.

---

## 1. Quick Readiness Checklist

Before installing, confirm your Windows PC meets these basics:

- [ ] **Windows 10 or Windows 11 (64-bit)**
- [ ] **Memory (RAM):** `8 GB` minimum *(`16 GB` or more recommended for faster photo analysis)*
- [ ] **Free Disk Space:** `12 GB` free SSD *(works on HDD, but SSD is much faster)*
- [ ] **Graphics Card (GPU):** **Not required** (runs CPU-only)
- [ ] **Software / Accounts:** **None required** (no Python, no Ollama, no cloud account, no internet after install)

---

## 2. Download All 4 Installer Files (`v1.0.1`)

Create **one folder** on your PC — for example `Downloads\JNP-Setup\` — and download **all 4 files** below into that **exact same folder**:

| File | Size | Direct Download | SHA-256 Checksum |
| :--- | :---: | :--- | :--- |
| **`JNP-ItemNumbering-Setup.exe`** | `2.02 MB` | [Download](https://github.com/VaibbhavPanchaal/jnp-item-numbering-ai/releases/download/v1.0.1/JNP-ItemNumbering-Setup.exe) | `a441a470cb9605478e0199b61d34b79a32118aba974f4c331467070a94161f82` |
| **`JNP-ItemNumbering-Setup-1.bin`** | `1.77 GB` | [Download](https://github.com/VaibbhavPanchaal/jnp-item-numbering-ai/releases/download/v1.0.1/JNP-ItemNumbering-Setup-1.bin) | `8424ebc32bf14ef2cf6ecd2bfbe592b7e7a204d19e2c344f8c68d932a72ed22d` |
| **`JNP-ItemNumbering-Setup-2.bin`** | `1.16 GB` | [Download](https://github.com/VaibbhavPanchaal/jnp-item-numbering-ai/releases/download/v1.0.1/JNP-ItemNumbering-Setup-2.bin) | `c4aa42ba8e939e8cd15eb77028e1a837021dbc133985acc5aea20e7fa15c145a` |
| **`HOW_TO_INSTALL.txt`** | `1.19 KB` | [Download](https://github.com/VaibbhavPanchaal/jnp-item-numbering-ai/releases/download/v1.0.1/HOW_TO_INSTALL.txt) | `d69730e4ffac47c5bf39a454338733ca7d3a4e73c8431281d035551574a6ec9d` |

> **Full release page:** https://github.com/VaibbhavPanchaal/jnp-item-numbering-ai/releases/tag/v1.0.1

> [!IMPORTANT]
> **Keep all 4 files together in one folder.** Do not rename, move, or delete either `.bin` file — they hold the bundled offline AI models (`Qwen3-VL-4B-Instruct`, `nomic-embed-text-v1.5`, and `SigLIP`).

<details>
<summary>Optional: Verify download checksums (IT Admins — PowerShell)</summary>

```powershell
cd "$env:USERPROFILE\Downloads\JNP-Setup"
Get-FileHash .\JNP-ItemNumbering-Setup.exe, .\JNP-ItemNumbering-Setup-1.bin, .\JNP-ItemNumbering-Setup-2.bin, .\HOW_TO_INSTALL.txt -Algorithm SHA256
```

</details>

---

## 3. Run the Setup Wizard

1. Open the folder containing all 4 downloaded files (for example, `Downloads\JNP-Setup\`).
2. Double-click **`JNP-ItemNumbering-Setup.exe`**.
3. If Windows shows a blue box saying **"Windows protected your PC"**:
   - Click **More info**.
   - Click **Run anyway**.
   *(This appears only because the free installer is not digitally signed with a Microsoft EV certificate.)*
4. Choose your install folder *(default is fine)* and click **Next**.
5. Keep **Create a desktop icon** checked and click **Next**.
6. Click **Install** and wait 1–2 minutes while the offline AI models copy to your SSD.
7. Click **Finish** — the app launches automatically (or double-click **JNP AI Item Numbering** on your Desktop).

> [!TIP]
> Once installed, you can safely delete the downloaded files inside `Downloads\JNP-Setup\` (or keep them on a USB drive to install on other office PCs offline!).

---

## 4. First 5 Minutes After Opening

1. **Start searching immediately:** Exact part-number, ERP ID, OEM, HSN, typo, and alias searches work in milliseconds right after launch — you do **not** have to wait for `VLM: WARMING` to finish.
2. **Set your Operator Name:**
   - Click the **Sync** tab in the top navigation bar.
   - Type your name under **Operator Name** *(stamps your audit trail)*.
   - Click **Save Path & Operator**.
3. **Import your existing ERP item sheet (first time only):**
   - Click the **Import/Export** tab.
   - Click **Choose Nway ERP Export File** and select your `.xls` (HTML table), `.xlsx`, or `.csv` export.
   - Review the dry-run preview counts and click **Commit Import**.
4. *(Optional)* **Connect multi-PC office sync:**
   - On the **Sync** tab, enter your shared NAS folder path (e.g., `\\YOUR-NAS\ItemSync\`) and click **Save Path & Operator**.
   - Click **Sync with NAS Now** whenever you want to pull/push updates, WebP thumbnails, and visual vectors.
   - No office LAN? Use **Export `.jnp-sync.zip`** and **Import `.jnp-sync.zip`** via USB drive.
5. **Explore the built-in Help Center:** Click the **Help** tab inside the app anytime for 9 searchable step-by-step guides (works 100% offline).

---

## 5. How to Update to a Newer Version Safely

1. Download the new release files into one folder.
2. Double-click the new **`JNP-ItemNumbering-Setup.exe`** and complete the wizard.
3. **No backup panic needed:** The installer marks `data\` as **`onlyifdoesntexist` + `uninsneveruninstall`**, so your registered items (`data\items.db`), photos, settings, and snapshots inside `data\backups\` are **never overwritten or deleted**.

---

## 6. How to Uninstall

1. Open **Windows Settings → Apps → Installed apps**.
2. Search for **JNP AI Item Numbering**.
3. Click **`…` → Uninstall** and follow the prompts.
4. Your saved **`data\`** folder is intentionally kept on disk so you never lose ERP master data by accident. Delete it manually only if you are 100% sure you no longer need it.

---

## 7. Plain-English Troubleshooting

| Problem | Why It Happens | Easy Fix |
| :--- | :--- | :--- |
| **"Please insert Disk 1 / cannot find Setup-1.bin"** | `Setup.exe` was moved away from the `.bin` files, or a `.bin` file wasn't downloaded. | Put **all 4 files** together inside the same folder with their exact original filenames. |
| **Blue box: "Windows protected your PC"** | Free installer is not code-signed yet. | Click **More info → Run anyway** (or ask IT to allowlist it). |
| **Header shows `VLM: WARMING`** | Local `Qwen3-VL-4B` AI model is loading into RAM on CPU. | Keep searching normally — Stage 1 search works instantly; photo OCR starts once it turns `VLM: READY`. |
| **Header shows `VLM: OFFLINE`** | Antivirus quarantined `llama-server.exe` or a model file is missing. | Check `runtime\llama-server.exe` and `models\` inside the install folder, or add an antivirus exclusion. Use **Fast Only** mode anytime. |
| **Photo scan takes 20–60 seconds** | Normal speed for a 4B vision model running on CPU without a GPU. | Close heavy browser tabs, or click **Cancel** after Stage 1 results appear if you don't need OCR. |
| **"No webcam detected"** | Windows privacy blocked camera access or PC has no camera. | Enable desktop camera access in **Windows Settings → Privacy & security → Camera**, or use **Photo** upload / **`Ctrl+V` paste**. |
| **Double-clicking the icon doesn't open a 2nd window** | Single-instance guard prevents wasting RAM on two AI models. | Look at your taskbar/browser — the existing app window is reused automatically. |
| **NAS shows `Offline / Unset`** | PC isn't on office LAN or lacks folder permissions. | Check `\\YOUR-NAS\ItemSync\` in File Explorer, or use **`.jnp-sync.zip`** via USB. |

---

## 8. Building the Installer Yourself (IT Admins)

Want to compile a fresh `.exe` from source?
- **No Windows PC needed:** Run **Actions → Build Windows Installer → Run workflow** on GitHub (`.github/workflows/build-windows.yml`).
- **On a Windows 10/11 PC:** Double-click **`packaging\windows\BUILD-INSTALLER.bat`** (checks Python 3.12, Node.js 22, `uv`, and Inno Setup 6 automatically and outputs `dist-installer\`).

---

## Related Links

- **[README.md](./README.md)** — Full overview, architecture diagram, benchmarks, part-number rules & developer quick start
- **Releases (`v1.0.1`):** https://github.com/VaibbhavPanchaal/jnp-item-numbering-ai/releases/tag/v1.0.1
- **In-App Help Center:** Open the **Help** tab after installing
