export type RecordStatus = 'ACTIVE' | 'ARCHIVED' | 'MERGED';
export type PartNoStatus =
  | 'OFFICIAL_11'
  | 'UNASSIGNED'
  | 'NONMANUAL_11'
  | 'LEGACY_NONSTD'
  | 'OEM_ONLY'
  | 'SYNC_CONFLICT';
export type AgentOutcome =
  | 'FOUND'
  | 'FOUND_UNNUMBERED'
  | 'POSSIBLE_DUPLICATE'
  | 'NEW_PROPOSAL'
  | 'ESCALATE';

export interface ItemImage {
  id: string;
  item_id: string;
  thumb_url: string | null;
  orig_url: string | null;
  sha256: string;
  is_primary: boolean;
  width: number | null;
  height: number | null;
}

export interface CodeHistoryEntry {
  id: string;
  old_code: string | null;
  new_code: string | null;
  action: string;
  reason: string | null;
  operator_name: string | null;
  pc_id: string | null;
  changed_at: string;
}

export interface Item {
  id: string;
  erp_id: string | null;
  part_no: string | null;
  conflict_code: string | null;
  legacy_part_no: string | null;
  oem_part_no: string | null;
  short_name: string | null;
  name: string;
  standardized_name: string;
  normalized_name: string;
  master_code: string | null;
  group_code: string | null;
  type_code: string | null;
  spec_code: string | null;
  run_no: string | null;
  tax_name: string | null;
  item_type_erp: string | null;
  item_group_erp: string | null;
  parent_group_erp: string | null;
  primary_uom: string | null;
  alt_uoms: string[];
  hsn_code: string | null;
  purchase_account: string | null;
  brand: string | null;
  attributes: Record<string, unknown>;
  ai_caption: string | null;
  record_status: RecordStatus;
  part_no_status: PartNoStatus;
  is_placeholder: boolean;
  swapped_short_flag: boolean;
  needs_rename_note: boolean;
  dup_cluster_id: string | null;
  needs_erp_export: boolean;
  is_brand_override: boolean;
  curated_by_user: boolean;
  merged_into_id: string | null;
  origin_pc_id: string | null;
  updated_at: string;
  primary_thumb_url: string | null;
  aliases: string[];
  images: ItemImage[];
  code_history?: CodeHistoryEntry[];
}

export interface SearchResult {
  item: Item;
  score: number;
  scores: { exact: number; lexical: number; text_vec: number; image_vec: number };
  match_reason: string;
  brand_only_diff: boolean;
}

export interface CodePreview {
  code: string;
  master_code: string;
  group_code: string;
  type_code: string;
  spec_code: string;
  run_no: string;
  master_name: string;
  group_name: string;
  is_new_type: boolean;
  type_name: string | null;
  valid: boolean;
}

export interface AnalysisResult {
  stage: number;
  latency_ms: number;
  outcome: AgentOutcome;
  reason: string;
  standardized_name: string;
  brand_warning: boolean;
  escalation_hint: string | null;
  suggested_master: string | null;
  suggested_group: string | null;
  code_preview: CodePreview | null;
  candidates: SearchResult[];
  extracted: Record<string, unknown> | null;
}

export interface SubCategory {
  master_code: string;
  group_code: string;
  name: string;
  item_count: number;
}

export interface MasterCategory {
  code: string;
  name: string;
  color_hex: string;
  has_subcategories: boolean;
  groups: SubCategory[];
}

export interface DeviceConfig {
  origin_pc_id: string;
  operator_name: string;
  nas_sync_path: string;
  theme: 'system' | 'light' | 'dark';
}

export interface HealthData {
  status: string;
  device: DeviceConfig;
  data_dir: string;
  db_path: string;
  sqlite_vec: boolean;
  vlm: { state: string; model: string; url: string | null; detail?: string };
  onnx: {
    disabled: boolean;
    text_ready: boolean;
    vision_ready: boolean;
    text_model: string;
    vision_model: string;
    sqlite_vec: boolean;
  };
  stats: {
    total: number;
    active: number;
    official_11: number;
    unassigned: number;
    nonmanual_11: number;
    legacy_nonstd: number;
    oem_only: number;
    sync_conflicts: number;
    swapped: number;
    dup_items: number;
    dup_clusters: number;
    needs_erp_export: number;
    placeholders: number;
    open_escalations: number;
    backfill_total: number;
  };
  last_nas_sync_at: string;
  last_erp_export_at: string;
}

export interface RuleSuggestion {
  item_id: string;
  master_code: string | null;
  group_code: string | null;
  type_code: string;
  spec_code: string;
  preview_code: string | null;
  valid?: boolean;
  note: string;
  source: string;
  error?: string;
}

export interface BackupSnapshot {
  filename: string;
  size_bytes: number;
  created_at: string;
}
