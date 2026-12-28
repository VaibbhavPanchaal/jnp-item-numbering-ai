export type HelpNavTarget = 'search' | 'catalog' | 'backfill' | 'taxonomy' | 'sync' | 'import';

export interface HelpCallout {
  kind: 'tip' | 'note' | 'warning';
  title: string;
  body: string;
}

export interface HelpSection {
  heading: string;
  paragraphs?: string[];
  steps?: string[];
  bullets?: string[];
  table?: { headers: string[]; rows: string[][] };
  callout?: HelpCallout;
}

export interface HelpArticle {
  id: string;
  category: string;
  title: string;
  summary: string;
  appliesTo: string;
  readTime: string;
  targetTab?: HelpNavTarget;
  targetLabel?: string;
  quickAnswer: string;
  keywords: string[];
  sections: HelpSection[];
  relatedIds: string[];
}

export const HELP_ARTICLES: HelpArticle[] = [
  {
    id: 'getting-started',
    category: 'Start here',
    title: 'Getting Started & First Launch',
    summary: 'Install or open the desktop app, set your operator name, understand status chips, and exit cleanly.',
    appliesTo: 'Windows 10/11 (x64 CPU-only) · Local dev',
    readTime: '3 min',
    targetTab: 'search',
    targetLabel: 'Open Search Home',
    quickAnswer:
      'Launch JNP-ItemNumbering.exe, wait less than 1 second for the catalog to appear, set your Operator Name in the Sync tab, and start searching. The local AI vision engine warms up in the background automatically.',
    keywords: ['install', 'launch', 'operator', 'theme', 'dark', 'light', 'vlm', 'warming', 'quit', 'close'],
    sections: [
      {
        heading: 'How to install on Windows (3 easy steps)',
        steps: [
          'Put JNP-ItemNumbering-Setup.exe and ALL Setup-*.bin files together inside ONE folder (like Downloads). Do not separate or rename them.',
          'Double-click JNP-ItemNumbering-Setup.exe. If Windows shows a blue box saying "Windows protected your PC", click More info -> Run anyway.',
          'Click Next -> Next -> Install -> Finish. Double-click the new Desktop icon to start using the app!',
        ],
        callout: {
          kind: 'note',
          title: 'Updating to a newer version is safe',
          body: 'Running a newer Setup.exe updates only the app program. Your saved items, photos, settings, and backups inside data\\ are never deleted or overwritten.',
        },
      },
      {
        heading: 'First-time setup inside the app',
        steps: [
          'Only one copy of the app runs at a time; double-clicking the icon again simply reopens the existing window.',
          'Click the Sync tab, type your name under Operator Name, and click Save Path & Operator so your edits are tracked.',
          'Use the theme button in the top-right corner to switch between System, Light, and Dark mode.',
        ],
        callout: {
          kind: 'tip',
          title: 'You never need to wait for the AI model to search',
          body: 'Exact part-number, ERP ID, OEM, HSN, typo, alias, and visual-embedding searches work in milliseconds while VLM: WARMING transitions to VLM: READY.',
        },
      },
      {
        heading: 'Understanding header status chips',
        table: {
          headers: ['Status', 'Meaning', 'What to do'],
          rows: [
            ['VLM: READY', 'Local Qwen3-VL-4B vision model is loaded and ready for photo OCR.', 'Use AI + Search for deep photo extraction.'],
            ['VLM: WARMING', 'Model weights are loading into RAM on CPU.', 'Keep searching normally; Stage 1 works instantly.'],
            ['VLM: OFFLINE', 'Model file missing, disabled, or stopped.', 'Use Fast Only mode, or check runtime/models folders.'],
          ],
        },
      },
      {
        heading: 'Closing the app safely',
        steps: [
          'Click the Power (Quit App) button in the top-right header to checkpoint SQLite WAL and terminate llama-server.exe cleanly.',
          'If you simply close the browser window, the built-in watchdog shuts down cleanly after 30 seconds of no heartbeat.',
        ],
      },
    ],
    relatedIds: ['find-and-number', 'troubleshooting', 'windows-build'],
  },
  {
    id: 'find-and-number',
    category: 'Daily tasks',
    title: 'Find or Number an Item (Text & Photo)',
    summary: 'Prevent duplicates, search by name or up to 5 photos, read the 5 decision banners, and create official codes.',
    appliesTo: 'Search tab · DecisionView',
    readTime: '4 min',
    targetTab: 'search',
    targetLabel: 'Try Search & Analyze',
    quickAnswer:
      'Always search before creating a new ERP item. Drop, paste (Ctrl+V), or snap up to 5 photos and click Analyze. Stage 1 returns catalog matches in milliseconds; Stage 2 enriches with local AI OCR when VLM is ready.',
    keywords: ['search', 'photo', 'camera', 'paste', 'ctrl+v', 'analyze', 'duplicate', 'brand', 'override', 'rule 06', 'hindi', 'typo'],
    sections: [
      {
        heading: 'Ways to search',
        bullets: [
          'Exact lookup: 11-character Part No., ERP ID, Legacy code, OEM part no., Short Name, or HSN code.',
          'Fuzzy & site aliases: catches typos and regional terms (e.g., SILING -> SLING, GHAMELA -> TAGARA, CONTECTOR -> CONTACTOR).',
          'Photos (up to 5): click Photo to browse, drag-and-drop files, press Ctrl+V to paste from clipboard, or click the Camera icon for webcam capture.',
          'Mode toggle: choose AI + Search for Stage 1 + Stage 2 OCR, or Fast Only for instant sub-second lookups.',
        ],
      },
      {
        heading: 'Reading the 5 decision outcomes',
        table: {
          headers: ['Outcome Banner', 'When it appears', 'Recommended action'],
          rows: [
            ['EXISTING ITEM FOUND', 'Strong match with an official 11-char code.', 'Reuse the existing Part No. — do not create a duplicate.'],
            ['EXISTING ERP ITEM — UNNUMBERED', 'Match exists in ERP without an official code.', 'Click Assign [CODE] to ERP #id instead of creating a new row.'],
            ['POSSIBLE DUPLICATE', 'Medium confidence match (55–84%).', 'Compare side-by-side before confirming Use Existing or Create New.'],
            ['NEW OFFICIAL PROPOSAL', 'No match found and Master/Group is valid.', 'Verify Standardized Name & segments, then click Create Official Item.'],
            ['NEEDS MANUAL CONFIRMATION', 'Category is undefined (e.g., CH) or uncertain.', 'Select the closest official group or click Send to Escalation Queue.'],
          ],
        },
      },
      {
        heading: 'Brand-only duplicate warning (Rule 06)',
        steps: [
          'When a query matches an existing technical spec under a different brand, an amber warning banner appears.',
          'Prefer reusing the existing item whenever the technical specification is identical.',
          'If a separate brand-specific code is genuinely required (e.g., warranty mandate), tick Manual override: split by brand, enter a required reason, and click Override Brand & Create.',
        ],
        callout: {
          kind: 'warning',
          title: 'Overrides are permanently audited',
          body: 'Every brand override writes the reason, operator name, PC ID, and timestamp to ai_decisions_log and item_code_history.',
        },
      },
    ],
    relatedIds: ['part-numbering-rules', 'catalog-details', 'backfill-cleanup'],
  },
  {
    id: 'part-numbering-rules',
    category: 'Standards',
    title: '11-Character Part Numbering Rules',
    summary: 'Understand the [MT:2][GR:2][TP:2][SPEC:3][RUN:2] format, composite keys, SPEC rules, and the Decoder.',
    appliesTo: 'Taxonomy tab · Code Engine',
    readTime: '4 min',
    targetTab: 'taxonomy',
    targetLabel: 'Open Taxonomy & Decoder',
    quickAnswer:
      'Every official code is exactly 11 UPPERCASE alphanumeric characters with zero separators: Master (2) + Group (2, dependent on Master) + Type (2) + Spec (3) + Running No. (2, from 01 to 99).',
    keywords: ['format', '11', 'master', 'group', 'type', 'spec', 'running', 'decoder', 'chemical', 'ch', '1200mm'],
    sections: [
      {
        heading: 'Code anatomy example: MTCMOP05301',
        table: {
          headers: ['Segment', 'Positions', 'Example', 'Meaning'],
          rows: [
            ['MASTER', '1–2', 'MT', 'Top-level category (MATERIAL). 13 approved masters.'],
            ['GROUP', '3–4', 'CM', 'Sub-category dependent on MASTER (CEMENT under MT). Composite key!'],
            ['TYPE', '5–6', 'OP', 'Item type/variant (OPC). Reused from Type Code registry.'],
            ['SPEC', '7–9', '053', 'Key spec: grade, size, model, or 000 if none.'],
            ['RUN', '10–11', '01', 'Atomic sequential number (01–99) within identical path.'],
          ],
        },
      },
      {
        heading: 'Spec code formatting conventions',
        bullets: [
          'Grade or small integer size: 53 Grade -> 053, 16 MM -> 016, 8 MM -> 008.',
          'Large millimeter sizes (>= 1000 MM): divided by 10 (1200 MM -> 120, 1500 MM -> 150).',
          'Common inch fractions: 1/2" -> 015, 3/4" -> 020, 1-1/2" -> 040.',
          'Decimals scaled x10: 1.5 HP -> 015, 7.5 HP -> 075.',
          'No numeric spec: 000 (e.g., MTCMPP00001). Always editable before committing.',
        ],
        callout: {
          kind: 'note',
          title: 'Strict taxonomy enforcement',
          body: 'Group codes are never registered ad-hoc inside the app. Undefined categories (such as CH / Chemical) or legacy non-manual prefixes are auto-suggested to the closest approved official pair for 1-click review.',
        },
      },
      {
        heading: 'Decoding any code',
        steps: [
          'Open the Taxonomy tab.',
          'Type any 11-character code into the Part Number Decoder and click Decode.',
          'Check whether it shows OFFICIAL MANUAL v1.0 or NON-MANUAL / LEGACY with its suggested replacement pair.',
        ],
      },
    ],
    relatedIds: ['find-and-number', 'backfill-cleanup'],
  },
  {
    id: 'catalog-details',
    category: 'Daily tasks',
    title: 'Catalog, Photos, Re-Coding & Merging',
    summary: 'Browse in Bento or Table view, edit item metadata, manage up to 5 photos, re-code safely, and merge duplicates.',
    appliesTo: 'Catalog tab · ItemDetailDrawer',
    readTime: '3 min',
    targetTab: 'catalog',
    targetLabel: 'Open Master Catalog',
    quickAnswer:
      'Filter by Master, Group, Code State, or Lifecycle in Catalog. Click any row or card to open ItemDetailDrawer where you can edit fields, attach up to 5 photos, re-code while preserving legacy history, or merge duplicates.',
    keywords: ['catalog', 'bento', 'table', 'edit', 'alias', 'hsn', 'uom', 'photo', 'primary', 'delete', 'merge', 'recode', 'history'],
    sections: [
      {
        heading: 'Filtering & viewing',
        bullets: [
          'Switch between Table view (dense ERP columns) and Bento view (photo-first cards).',
          'Filter by Code State: OFFICIAL_11, UNASSIGNED, NONMANUAL_11, LEGACY_NONSTD, OEM_ONLY, or SYNC_CONFLICT.',
          'Filter by Lifecycle: Active (default), Archived (includes placeholder rows), Merged, or All.',
        ],
      },
      {
        heading: 'Managing item photos (max 5)',
        steps: [
          'Open an item and scroll to Photos (X/5) in the drawer.',
          'Click Add to upload a JPG, PNG, or WebP (max 10 MB). EXIF/GPS metadata is stripped automatically.',
          'Click the Star icon on any thumbnail to make it primary, or the Trash icon to remove it.',
        ],
      },
      {
        heading: 'Re-coding & merging duplicates',
        bullets: [
          'Re-coding preserves the previous code in legacy_part_no and records an immutable row in Code Audit History.',
          'Merging moves aliases and images onto the kept item, archives the duplicate as MERGED, keeps its legacy/OEM identifiers if missing, and marks the row for ERP export.',
        ],
      },
    ],
    relatedIds: ['backfill-cleanup', 'erp-import-export'],
  },
  {
    id: 'backfill-cleanup',
    category: 'Data cleanup',
    title: 'Backfill & Data Cleanup Queue',
    summary: 'Clean up blank part numbers, swapped Short Name columns, non-manual prefixes, duplicates, and sync conflicts.',
    appliesTo: 'Backfill tab',
    readTime: '3 min',
    targetTab: 'backfill',
    targetLabel: 'Open Backfill Queue',
    quickAnswer:
      'Start with the smallest high-impact queues first: Swapped -> Sync Conflicts -> Dup Clusters -> Non-Manual 11 -> Legacy / OEM -> Unassigned. Use Rule Suggestions for instant batch drafts or Ask AI VLM for hard rows.',
    keywords: ['backfill', 'swapped', 'swap fix', 'nonmanual', 'legacy', 'oem', 'unassigned', 'rule suggestions', 'batch', 'approve'],
    sections: [
      {
        heading: 'Recommended cleanup order',
        steps: [
          'Swapped: click Swap Fix to swap Short Name and Item Part No. in one click.',
          'Sync Conflicts: open any conflicted row and allocate the next available running number (01–99).',
          'Dup Clusters: compare clustered items and merge genuine duplicates inside ItemDetailDrawer.',
          'Non-Manual 11, Legacy / OEM & Unassigned: click Rule Suggestions to generate instant 11-char previews for all visible rows.',
          'Optionally select 10–25 tricky rows and click Ask AI VLM (requires VLM: READY).',
          'Check verified rows and click Approve Selected to commit atomically.',
        ],
        callout: {
          kind: 'tip',
          title: 'Safe preview before commit',
          body: 'Generating Rule Suggestions never burns running numbers (01–99). Sequences increment only when you click Approve Selected.',
        },
      },
    ],
    relatedIds: ['part-numbering-rules', 'erp-import-export', 'nas-sync-backups'],
  },
  {
    id: 'erp-import-export',
    category: 'Data cleanup',
    title: 'ERP Import & Export (Smart Merge)',
    summary: 'Import HTML-table .xls, .xlsx, or .csv exports safely, download 14-column deltas, and mark uploads complete.',
    appliesTo: 'Import/Export tab',
    readTime: '3 min',
    targetTab: 'import',
    targetLabel: 'Open Import / Export',
    quickAnswer:
      'Re-importing an updated ERP file uses Smart Merge by default — updating tax/HSN/UOM metadata while preserving curated part numbers, names, photos, and aliases. Only click Mark Uploaded after you confirm your ERP upload succeeded.',
    keywords: ['import', 'export', 'xls', 'xlsx', 'csv', 'html', 'smart merge', 'delta', 'mark uploaded', 'audit'],
    sections: [
      {
        heading: 'Importing an ERP master file',
        steps: [
          'Open Import/Export and click Choose ERP Export File (.xls HTML table, .xlsx, or .csv).',
          'Inspect the dry-run preview counts (New, Updates, Dup Clusters, Swapped, Placeholders).',
          'Leave Overwrite existing curated item names/notes UNCHECKED (safe Smart Merge).',
          'Click Commit Import. An automatic WAL-safe database backup is taken first.',
        ],
      },
      {
        heading: 'Exporting updates back to your ERP',
        steps: [
          'Click Download 14-Col .xlsx (Changed Rows Only) to get only new/edited rows (untouched ERP columns preserved).',
          'Upload that sheet into your ERP system.',
          'Once the ERP confirms success, return and click Mark Uploaded to Nway to reset the pending badge to 0.',
          'Use Full Audit .csv anytime for complete reporting including legacy/OEM codes, flags, PC ID, and timestamps.',
        ],
      },
    ],
    relatedIds: ['backfill-cleanup', 'nas-sync-backups'],
  },
  {
    id: 'nas-sync-backups',
    category: 'Multi-PC & safety',
    title: 'NAS Delta Sync & Local Backups',
    summary: 'Keep multiple standalone Windows PCs synchronized safely via a shared NAS folder, resolve collisions, and restore snapshots.',
    appliesTo: 'Sync tab',
    readTime: '4 min',
    targetTab: 'sync',
    targetLabel: 'Open Sync & Backups',
    quickAnswer:
      'Each PC keeps its own fast local SQLite database — never open a SQLite file directly over SMB. Click Sync with NAS Now to exchange lightweight JSONL deltas, 512 px WebP thumbnails, and SigLIP visual vectors.',
    keywords: ['nas', 'sync', 'delta', 'conflict', 'zip', 'usb', 'backup', 'restore', 'wal', 'snapshot', 'offline'],
    sections: [
      {
        heading: 'Setting up shared-folder delta sync',
        steps: [
          'Create a shared folder on your office NAS (for example \\\\YOUR-NAS\\ItemSync\\) with read/write permission for store PCs.',
          'On each PC, open Sync, paste the path, enter Operator Name, and click Save Path & Operator.',
          'Click Sync with NAS Now to push local updates and pull remote updates since the last sync.',
        ],
      },
      {
        heading: 'How offline part-number collisions are handled',
        bullets: [
          'If two PCs assign the same 11-char code offline before syncing, the merge never crashes.',
          'The item with the earlier assignment timestamp keeps the official code.',
          'The later item is flagged SYNC_CONFLICT with the contested code preserved in conflict_code — open Backfill -> Sync Conflicts to assign its next running number in one click.',
        ],
      },
      {
        heading: 'Offline USB fallback & local backups',
        bullets: [
          'No office LAN? Click Export .jnp-sync.zip on PC-A, copy via USB/chat, and click Import .jnp-sync.zip on PC-B.',
          'Every NAS sync, zip import, and ERP import automatically takes a WAL-safe sqlite3.backup() snapshot (last 10 kept in data/backups/).',
          'To roll back, click Restore beside any snapshot — the current DB is backed up first and integrity is verified before swapping.',
        ],
      },
    ],
    relatedIds: ['getting-started', 'troubleshooting'],
  },
  {
    id: 'troubleshooting',
    category: 'Support',
    title: 'Troubleshooting & FAQ',
    summary: 'Quick fixes for VLM warming/offline, slow CPU inference, NAS access, webcam permissions, lockfiles, and sequence caps.',
    appliesTo: 'All environments',
    readTime: '3 min',
    quickAnswer:
      'Most issues come down to VLM warm-up time on CPU, a missing NAS share path, or an existing app instance. Stage 1 text/code search remains usable even if the VLM is offline.',
    keywords: ['error', 'fix', 'slow', 'vlm', 'offline', 'camera', 'webcam', 'nas', 'smartscreen', '99', 'sequence', 'lock', 'faq'],
    sections: [
      {
        heading: 'Common issues & fixes',
        table: {
          headers: ['Symptom', 'Likely cause', 'Fix'],
          rows: [
            ['VLM stuck on OFFLINE', 'Model files missing from models/ or llama-server.exe blocked.', 'Verify models/ contains Qwen3VL-4B-Instruct-Q4_K_M.gguf + mmproj and runtime/llama-server.exe exists.'],
            ['Photo OCR takes 20–60 s', 'Normal on 4–8 core CPU for a 4B VLM.', 'Use Fast Only for text/code lookups, or click Cancel after Stage 1 results appear.'],
            ['NAS Offline / Unset', 'PC off office LAN or missing SMB permission.', 'Use .jnp-sync.zip export/import via USB until back on LAN.'],
            ['No webcam detected', 'Windows privacy setting or no camera attached.', 'Enable desktop camera access in Windows Settings, or use Photo upload / Ctrl+V.'],
            ['Windows SmartScreen warning', 'Installer is not code-signed yet.', 'Click More info -> Run anyway, or allowlist the installer via IT policy.'],
            ['Sequence exhausted (99/99)', 'All 99 running numbers used for one (MT, GR, TP, SPEC) path.', 'Differentiate the TYPE (2-char) or SPEC (3-char) segment before saving.'],
            ['Backup restore rejected (400)', 'File corrupted or not a valid SQLite DB.', 'Pick an earlier snapshot from the last-10 backup list.'],
          ],
        },
      },
      {
        heading: 'Frequently asked questions',
        bullets: [
          'Do I lose registered items or photos when upgrading the app? No — data/ is marked onlyifdoesntexist + uninsneveruninstall in the Windows installer.',
          'Does this app send company data to the internet? No — search, OCR, embeddings, backups, and sync run 100% locally / on your LAN.',
          'Can I edit a generated code before saving? Yes — Master, Group, Type, Spec, and Standardized Name are editable in DecisionView before commit.',
        ],
      },
    ],
    relatedIds: ['getting-started', 'nas-sync-backups', 'windows-build'],
  },
  {
    id: 'windows-build',
    category: 'Admin & IT',
    title: 'Windows Installer Build & Rollout Guide',
    summary: 'Compile the offline Windows x64 Setup.exe bundle with PyInstaller, bundled models, Inno Setup, or GitHub Actions.',
    appliesTo: 'IT Administrators · Build PC',
    readTime: '3 min',
    quickAnswer:
      'Run packaging\\windows\\download-assets.ps1 followed by build-windows.ps1 on any Windows 10/11 PC (or trigger .github/workflows/build-windows.yml). Distribute Setup.exe together with all Setup-*.bin slices.',
    keywords: ['windows', 'exe', 'installer', 'inno setup', 'pyinstaller', 'github actions', 'build', 'models', 'upgrade', 'avx2'],
    sections: [
      {
        heading: 'Build prerequisites (build PC only)',
        bullets: [
          'Windows 10/11 64-bit with internet access for the one-time ~3.5 GB model download.',
          'Python 3.12, uv, Node.js 22, and Inno Setup 6 (ISCC.exe).',
          'Target office PCs need none of these installed.',
        ],
      },
      {
        heading: 'One-command Windows build',
        steps: [
          'Open PowerShell in packaging\\windows.',
          'Run .\\download-assets.ps1 to fetch llama-server.exe (AVX2 CPU), Qwen3-VL-4B-Instruct GGUF + mmproj-Q8_0, nomic-embed-text-v1.5 INT8 ONNX, and SigLIP vision INT8 ONNX.',
          'Run .\\build-windows.ps1 to build React dist, compile JNP-ItemNumbering.exe (--onedir), stage the bundle, and emit dist-installer\\JNP-ItemNumbering-Setup.exe + Setup-*.bin.',
          'Distribute Setup.exe together with every .bin slice in the same folder.',
        ],
        callout: {
          kind: 'note',
          title: 'Alternative: cloud build via GitHub Actions',
          body: 'Trigger the manual workflow_dispatch job in .github/workflows/build-windows.yml to build on windows-latest and download the installer artifact directly.',
        },
      },
    ],
    relatedIds: ['getting-started', 'troubleshooting'],
  },
];
