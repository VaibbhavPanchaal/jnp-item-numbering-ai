export type HelpNavTarget = 'search' | 'catalog' | 'backfill' | 'taxonomy' | 'sync' | 'import';

export interface AppTabGuide {
  tabKey: HelpNavTarget | 'help';
  label: string;
  usedFor: string;
  whenToUse: string;
  keyControls: string;
  navigable: boolean;
  articleId?: string;
}

export const APP_TAB_GUIDES: AppTabGuide[] = [
  {
    tabKey: 'search',
    label: 'Search',
    usedFor: 'Find existing items by name, code, ERP/OEM ID, HSN, alias, or up to 5 photos — and safely propose new 11-char codes.',
    whenToUse: 'Every time before requesting or creating a new ERP item',
    keyControls: 'Add New Item (+), Scope (Category/Sub-Category), AI + Search / Fast Only, Photo / Camera / Ctrl+V, Analyze, Rebuild AI Index, Reuse & Save Alias',
    navigable: true,
    articleId: 'find-and-number',
  },
  {
    tabKey: 'catalog',
    label: 'Catalog',
    usedFor: 'Browse & filter the full item database using BOTH ERP Categories/Sub-Categories and Official Manual v1.0 Master/Sub-Category codes.',
    whenToUse: 'To browse stock by category, spot missing photos, or open/edit any item',
    keyControls: 'Multi-word search, ERP Parent & Sub-Category dropdowns, Official Master/Group, Official + Suggested toggle, Flag pills, Bento/Table, Reset Filters',
    navigable: true,
    articleId: 'catalog-details',
  },
  {
    tabKey: 'backfill',
    label: 'Backfill',
    usedFor: 'Batch cleanup queues for swapped columns, sync conflicts, duplicate/same-use clusters, non-manual prefixes, legacy codes, and blank items.',
    whenToUse: 'Weekly data cleanup sessions to reach 100% Manual v1.0 coverage',
    keyControls: '6 sub-tabs (Swapped, Sync Conflicts, Dup Clusters, Non-Manual 11, Legacy/OEM, Unassigned), Scan Similar Items, Rule Suggestions, Ask AI VLM, Approve Selected',
    navigable: true,
    articleId: 'backfill-cleanup',
  },
  {
    tabKey: 'taxonomy',
    label: 'Taxonomy',
    usedFor: 'Decode any 11-char code, browse all 13 Official Masters × 50 Sub-Categories, browse all 148 ERP Sub-Categories, and manage Functional Similarity Groups.',
    whenToUse: 'To check numbering rules, map ERP sub-categories, or teach same-use groups (e.g. Teltonika ↔ GPS Device)',
    keyControls: 'Part Number Decoder, Official Taxonomy cards, ERP Sub-Categories table ("View in Catalog"), Functional Similarity Groups editor, Escalation Queue',
    navigable: true,
    articleId: 'understanding-subcategories',
  },
  {
    tabKey: 'sync',
    label: 'Sync',
    usedFor: 'Configure Operator Name and shared NAS folder to sync deltas/photos across multiple Windows PCs, export USB .jnp-sync.zip, and manage backups.',
    whenToUse: 'First launch (Operator Name), daily multi-PC sync, or restoring a snapshot',
    keyControls: 'Operator Name, NAS Sync Path, Sync with NAS Now, Export/Import .jnp-sync.zip, Backup Now, Restore Snapshot',
    navigable: true,
    articleId: 'nas-sync-backups',
  },
  {
    tabKey: 'import',
    label: 'Import/Export',
    usedFor: 'Interactive Nway ERP Entry Checklist & Reminders (with 1-click Copy & required ERP ID), plus Smart Merge ERP import and 14-col .xlsx delta exports.',
    whenToUse: 'Whenever header shows ERP Pending: N, for first ERP import, or periodic master refreshes',
    keyControls: '6-step ERP Checklist, Copy buttons, Nway ERP ID input, Snooze 1 Day, Mark Added to Nway ERP, Import/Export .xlsx/.csv',
    navigable: true,
    articleId: 'erp-import-export',
  },
  {
    tabKey: 'help',
    label: 'Help',
    usedFor: 'Offline Microsoft Support-style Help Center explaining every tab, rule, filter, similarity check, and troubleshooting step.',
    whenToUse: 'Anytime you want step-by-step guidance without internet',
    keyControls: 'App Tabs Guide, Live Article Search, Sidebar Table of Contents, Related Articles, Quick Action buttons',
    navigable: false,
    articleId: 'getting-started',
  },
];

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
          'Type any 11-character General code (e.g. MTCMOP05301) or 12-character Equipment Part code (e.g. EQFL-JFK5002) into the Part Number Decoder and click Decode.',
          'Check whether it shows OFFICIAL MANUAL v1.0, OFFICIAL EQ-12 (EQUIPMENT PARTS), or NON-MANUAL / LEGACY.',
        ],
      },
      {
        heading: 'Machine & Equipment Parts scheme (12-char EQXX-YYYYY##)',
        table: {
          headers: ['Feature', 'Equipment / Machine Parts (EQ-12)', 'General ERP Manual v1.0'],
          rows: [
            ['Format', 'EQ + SUB(2) + - + CODE(5) + RUN(2)', 'MT(2) + GR(2) + TP(2) + SPEC(3) + RUN(2)'],
            ['Length', '12 chars (includes hyphen after char 4)', '11 chars (no hyphen)'],
            ['Sub-Categories', '16 (EN, HY, TR, AX, GR, BR, CL, TY, FL, TH, SC, SK, BT, GS, MN, RA)', '65 approved pairs across 14 masters (incl. live directory + FU/FC, BT/BM, HY/HV)'],
            ['Brand Prefixes', 'TH (Tata Hitachi), J (JCB), K (Komatsu), T (Tata)', 'Extracted separately'],
            ['Example', 'EQFL-JFK5002 (JCB 500HR Filter Kit Y-23/24)', 'EQEXKO21001 (Komatsu Excavator PC210)'],
          ],
        },
        callout: {
          kind: 'warning',
          title: 'Dual meaning of TH in EQ-12',
          body: 'TH in positions 3–4 (Sub-Code) means TOOTH (e.g., EQTH-J00TH01). TH in positions 6–7 (Part Name Code) means TATA HITACHI (e.g., EQFL-THK5001). New EQ-12 items leave Short Name blank unless entered explicitly.',
        },
      },
    ],
    relatedIds: ['find-and-number', 'backfill-cleanup'],
  },
  {
    id: 'understanding-subcategories',
    category: 'Standards',
    title: 'Understanding Categories & Sub-Categories (ERP vs Official)',
    summary: 'Learn the difference between ERP Parent/Sub-Categories (148) and Official Manual v1.0 Master/Sub-Categories (50), and why Official + Suggested shows all matching rows.',
    appliesTo: 'Catalog · Search Scope · Taxonomy',
    readTime: '3 min',
    targetTab: 'catalog',
    targetLabel: 'Open Catalog Filters',
    quickAnswer:
      'Your catalog has TWO hierarchies: (1) Real ERP hierarchy (Parent Group -> ERP Sub-Category / Item Group, covering all items) and (2) Official Manual v1.0 hierarchy (Master -> Sub-Category / Group -> Type). By default, Catalog uses Official + Suggested so unnumbered items are never hidden when filtering.',
    keywords: ['subcategory', 'sub-category', 'category', 'parent group', 'item group', 'master', 'group', 'suggested', 'official', 'filter', 'empty', '0 items'],
    sections: [
      {
        heading: 'ERP hierarchy vs Official Manual v1.0 hierarchy',
        table: {
          headers: ['Level', 'ERP Hierarchy (Imported)', 'Official Manual v1.0'],
          rows: [
            ['Top Level', 'ERP Parent Category (parent_group_erp, 14 + No Parent)', 'Official Master (AS, EL, EQ, FC, LB, MN, MT, ME, SF, SP, TL, VH, CH)'],
            ['Sub-Category', 'ERP Sub-Category (item_group_erp, 148 values like CEMENT, HARDWARE, FILTER)', 'Official Sub-Category / Group (50 approved pairs like MT-CM, ME-HW, SP-HY)'],
            ['Variant / Spec', 'ERP Item Type (Component, Raw Material, Store & Spare…)', 'Type Code (2 chars) + Spec Code (3 chars) + Run No. (01–99)'],
            ['Coverage', '100% of items have an ERP Sub-Category', 'Only OFFICIAL_11 rows have permanent official codes; unnumbered rows show SUG badges'],
          ],
        },
      },
      {
        heading: 'Official + Suggested vs Official Only toggle',
        bullets: [
          'Official + Suggested (default): Picking Master = MT shows both approved MT items AND unnumbered items whose ERP Sub-Category maps to MT (marked with a blue SUG badge).',
          'Official Only: Shows strictly items that already have permanent 11-char Official codes (useful for compliance checks).',
          'No Parent Group: Use this option in All ERP Categories to view the items whose parent_group_erp column is blank in ERP.',
        ],
      },
    ],
    relatedIds: ['catalog-details', 'part-numbering-rules', 'smart-similarity'],
  },
  {
    id: 'smart-similarity',
    category: 'Daily tasks',
    title: 'Auto Item Similarity (Different Name, Same Use)',
    summary: 'How the app spots duplicate working items even when names differ completely (e.g., DUCT TAPE vs PLASTIC TAPE, TELTONIKA vs GPS DEVICE).',
    appliesTo: 'Search · DecisionView · Backfill · Taxonomy',
    readTime: '3 min',
    targetTab: 'taxonomy',
    targetLabel: 'Manage Similarity Groups',
    quickAnswer:
      'The app compares items across 3 layers: (1) editable Functional Similarity Groups (instant, works offline), (2) enriched AI semantic vectors (nomic-embed-text-v1.5), and (3) Stage 2 VLM functional_purpose + aliases. When a match shares the same working use, you get a soft warning with Reuse & Save Alias or Keep Both (with a logged reason).',
    keywords: ['similarity', 'same use', 'function', 'duct tape', 'plastic tape', 'teltonika', 'gps', 'duplicate', 'alias', 'concept'],
    sections: [
      {
        heading: 'Examples caught automatically',
        table: {
          headers: ['Concept Group', 'Equivalent Different Names', 'Smart-Split Caution'],
          rows: [
            ['GPS_TRACKER', 'TELTONIKA, FMB920, FMC920, GPS DEVICE, VEHICLE TRACKER, VLT, AIS 140', 'Check wired vs battery, 2G/4G, and AIS-140 compliance'],
            ['ADHESIVE_WRAPPING_TAPE', 'DUCT TAPE, PLASTIC TAPE, PVC TAPE, MASKING TAPE, CELLO TAPE, BOPP, PACKING TAPE', 'Electrical insulation & PTFE Teflon tapes are kept separate for safety'],
            ['ELECTRICAL_INSULATION_TAPE', 'ELECTRICAL TAPE, INSULATION TAPE, PVC INSULATION TAPE', 'Verify voltage rating & flame resistance'],
            ['PTFE_TEFLON_TAPE', 'TEFLON TAPE, PTFE TAPE, THREAD SEAL TAPE', 'Used specifically for threaded pipe joints'],
          ],
        },
      },
      {
        heading: 'What to do when the amber "Same Function" warning appears',
        steps: [
          'If the existing item really serves the same job, click Reuse & Save Alias — future searches for your new term will match automatically!',
          'If it genuinely differs (e.g., high-voltage rated vs general packing tape), tick Keep Both, enter a short reason (logged to ai_decisions_log), and click Create.',
          'To scan the entire existing catalog for hidden same-use pairs, open Backfill -> Dup Clusters and click Scan Similar Items.',
          'Admins can add new concept groups anytime in Taxonomy -> Functional Similarity Groups.',
        ],
      },
    ],
    relatedIds: ['find-and-number', 'backfill-cleanup', 'ai-and-photo-search'],
  },
  {
    id: 'ai-and-photo-search',
    category: 'Support',
    title: 'AI Search, Photo Search & Index Diagnostics',
    summary: 'Understand Text AI, Photo AI, and VLM status chips, rebuild the search index, and get the best results from photo searches.',
    appliesTo: 'Search tab · AI Engine',
    readTime: '3 min',
    targetTab: 'search',
    targetLabel: 'Check AI Status Strip',
    quickAnswer:
      'Look at the live status strip inside the Search tab: Text AI indexes item meanings (nomic-embed-text-v1.5), Photo AI matches visual thumbnails (SigLIP), and VLM reads text/labels from photos (Qwen3-VL-4B). Even with 0 catalog photos indexed yet, attaching a photo triggers Stage 2 VLM OCR when VLM is READY.',
    keywords: ['ai', 'photo', 'image', 'siglip', 'nomic', 'vlm', 'qwen', 'onnx', 'rebuild index', 'not working', 'offline', 'warming'],
    sections: [
      {
        heading: 'Status strip explained',
        table: {
          headers: ['Chip', 'Meaning', 'Action if OFF / 0'],
          rows: [
            ['Catalog: N items', 'Active items loaded locally in SQLite.', 'If 0 items (fresh install), open Import/Export and import your ERP .xls/.xlsx/.csv.'],
            ['Text AI: ON (N)', 'nomic-embed-text-v1.5 semantic vectors ready.', 'Click Rebuild AI Index in Search (also runs automatically in background after ERP import).'],
            ['Photo AI: N photos', 'SigLIP visual vectors across attached item photos.', 'Attach photos inside ItemDetailDrawer so future photo searches match visually too.'],
            ['VLM: READY / WARMING / OFFLINE', 'Local Qwen3-VL-4B OCR & functional attribute engine.', 'If OFFLINE with models present, click Retry VLM. Stage 1 search stays instant regardless.'],
          ],
        },
      },
      {
        heading: 'How to make Photo Search work great',
        steps: [
          'Always wait for VLM: READY if you want OCR label reading on items that do not have reference photos saved yet.',
          'You can paste screenshots directly with Ctrl+V, drag-and-drop JPG/PNG/WebP files, click Photo, or snap via Webcam.',
          'When creating or matching items, keep attaching 1–3 clear photos — SigLIP builds instant visual matching for future lookups.',
        ],
      },
    ],
    relatedIds: ['find-and-number', 'smart-similarity', 'troubleshooting'],
  },
  {
    id: 'catalog-details',
    category: 'Daily tasks',
    title: 'Catalog, Filters, Photos, Re-Coding & Merging',
    summary: 'Use the 2-row ERP & Official filter bar, flag pills, Bento/Table toggle, photo manager, safe re-coding, and duplicate merging.',
    appliesTo: 'Catalog tab · ItemDetailDrawer',
    readTime: '3 min',
    targetTab: 'catalog',
    targetLabel: 'Open Master Catalog',
    quickAnswer:
      'Catalog search supports any word order (e.g., "53 OPC" finds "OPC 53 GRADE CEMENT"). Row 1 filters ERP Categories/Sub-Categories (always enabled); Row 2 filters Official Master/Sub-Category, Code State, and Lifecycle; Row 3 toggles quick flags (Has Photo, Swapped, Duplicate, Pending Export, Placeholder).',
    keywords: ['catalog', 'filter', 'bento', 'table', 'edit', 'alias', 'hsn', 'uom', 'photo', 'primary', 'delete', 'merge', 'recode', 'history'],
    sections: [
      {
        heading: 'Using the 2-row filter bar & flag pills',
        bullets: [
          'Row 1 (ERP Hierarchy): Search any words in any order, filter by All ERP Categories (incl. No Parent Group), All ERP Sub-Categories (always enabled!), and All ERP Types.',
          'Row 2 (Official Hierarchy): Filter by Official Master, dependent Official Sub-Category (Group), Code State, Lifecycle (Active/Archived/Merged/All), and Official + Suggested vs Official Only toggle.',
          'Row 3 (Quick Flags): 1-click chips for Has Photo, Swapped, Duplicate, Pending Export, and Placeholder (automatically includes Archived when enabled).',
          'Use Reset Filters anytime to clear all active filters back to defaults.',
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
    relatedIds: ['understanding-subcategories', 'backfill-cleanup', 'erp-import-export'],
  },
  {
    id: 'backfill-cleanup',
    category: 'Data cleanup',
    title: 'Backfill & Data Cleanup Queue (All 6 Sub-Tabs)',
    summary: 'Clean up blank part numbers, swapped Short Name columns, non-manual prefixes, same-use duplicates, and sync conflicts.',
    appliesTo: 'Backfill tab',
    readTime: '3 min',
    targetTab: 'backfill',
    targetLabel: 'Open Backfill Queue',
    quickAnswer:
      'Use the inline search + ERP Sub-Category filter to work in small focused batches. Work through Swapped -> Sync Conflicts -> Dup Clusters (click Scan Similar Items!) -> Non-Manual 11 -> Legacy / OEM -> Unassigned.',
    keywords: ['backfill', 'swapped', 'swap fix', 'nonmanual', 'legacy', 'oem', 'unassigned', 'rule suggestions', 'batch', 'approve', 'scan similar'],
    sections: [
      {
        heading: 'What each Backfill sub-tab is for',
        table: {
          headers: ['Sub-Tab', 'What It Holds', 'Recommended Action'],
          rows: [
            ['Swapped', 'Rows where Short Name and Part No. columns were swapped in ERP.', 'Click Swap Fix (1 click).'],
            ['Sync Conflicts', 'Offline 11-char code collisions between two PCs.', 'Open row and allocate the next running number (01–99).'],
            ['Dup Clusters', 'EXACT DUP + SAME FUNCTION clusters found by Scan Similar Items.', 'Compare side-by-side: Merge duplicates or click Not Same to dismiss.'],
            ['Non-Manual 11', '11-char codes using unapproved/legacy prefixes (e.g., MTHW, EQBP).', 'Click Rule Suggestions -> verify -> Approve Selected.'],
            ['Legacy / OEM', 'Old hyphenated codes or OEM numbers in Part No. column.', 'Generate Rule Suggestions or Ask AI VLM -> Approve Selected.'],
            ['Unassigned', 'Blank ERP part numbers waiting for official 11-char codes.', 'Filter by ERP Sub-Category -> Rule Suggestions -> Approve Selected.'],
          ],
        },
        callout: {
          kind: 'tip',
          title: 'Safe preview before commit',
          body: 'Generating Rule Suggestions never burns running numbers (01–99). Sequences increment only when you click Approve Selected.',
        },
      },
    ],
    relatedIds: ['smart-similarity', 'part-numbering-rules', 'erp-import-export'],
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
          'Do I lose registered items or photos when upgrading the app? No — data/ is marked onlyifdoesntexist + uninsneveruninstall in the Windows installer, and in-app patches replace only JNP-ItemNumbering.exe, _internal/, ui/, and version.json.',
          'How do I check for app updates? Click the Gear icon (top-right header) to open Settings & App Updates. Installed Windows EXEs silently check GitHub Releases, verify SHA-256, stage the ~50 MB app-only patch, and show a Restart to Update pill without touching AI models or data/.',
          'Does this app send company data to the internet? No — search, OCR, embeddings, backups, and sync run 100% locally / on your LAN. Auto-update checks can be turned off in Settings & App Updates for air-gapped PCs.',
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
          body: 'Trigger the manual workflow_dispatch job in .github/workflows/build-windows.yml to build Setup.exe + .bin slices plus the companion ~50 MB app patch and update-manifest.json.',
        },
      },
      {
        heading: 'Automatic delta updates (~50 MB app-only patches)',
        bullets: [
          'Bump APP_VERSION in backend/app/version.py and push to main (or push a v* tag). .github/workflows/build-app-patch.yml builds and publishes JNP-AppPatch-vX.Y.Z.zip + update-manifest.json in ~2 minutes without re-downloading the 3.2 GB AI models.',
          'Installed Windows PCs check GitHub Releases in the background, enforce HTTPS domain allowlisting + SHA-256 + zip-slip guards, take a WAL-safe pre-update DB backup, and show a Restart to Update pill when ready.',
          'Air-gapped PCs can disable background checks in the Settings modal (Gear icon). Read-only admin installs disable silent self-overwrite and link directly to the GitHub Release page.',
          'Only bump MODELS_VERSION when Qwen3-VL, mmproj, ONNX models, or llama-server.exe change — the app will prompt users for a full installer download.',
        ],
      },
    ],
    relatedIds: ['getting-started', 'troubleshooting'],
  },
];
