export type RecordStatus = 'ACTIVE' | 'ARCHIVED' | 'MERGED';
export type PartNoStatus =
  | 'OFFICIAL_11'
  | 'OFFICIAL_EQ_12'
  | 'UNASSIGNED'
  | 'NONMANUAL_11'
  | 'LEGACY_NONSTD'
  | 'OEM_ONLY'
  | 'SYNC_CONFLICT';
export type NumberingScheme = 'GENERAL_11' | 'EQ_12';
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
  numbering_scheme?: NumberingScheme;
  is_placeholder: boolean;
  swapped_short_flag: boolean;
  needs_rename_note: boolean;
  dup_cluster_id: string | null;
  needs_erp_export: boolean;
  erp_sync_status?: 'SYNCED' | 'PENDING_ADD' | 'PENDING_UPDATE' | 'ADDED_TO_ERP';
  erp_checklist?: Record<string, boolean>;
  erp_added_at?: string | null;
  erp_remind_after?: string | null;
  is_overdue?: boolean;
  is_snoozed?: boolean;
  is_brand_override: boolean;
  curated_by_user: boolean;
  merged_into_id: string | null;
  origin_pc_id: string | null;
  updated_at: string;
  primary_thumb_url: string | null;
  aliases: string[];
  images: ItemImage[];
  code_history?: CodeHistoryEntry[];
  match_source?: 'OFFICIAL' | 'SUGGESTED' | 'NONE';
  suggested_master?: string | null;
  suggested_group?: string | null;
  dup_cluster_type?: string | null;
  dup_cluster_reason?: string | null;
}

export interface FunctionalMatchInfo {
  concept_code: string;
  label: string;
  caution_note: string;
}

export interface SearchResult {
  item: Item;
  score: number;
  scores: { exact: number; lexical: number; text_vec: number; image_vec: number };
  match_reason: string;
  brand_only_diff: boolean;
  functional_match?: FunctionalMatchInfo | null;
}

export interface CodePreview {
  code: string;
  numbering_scheme?: NumberingScheme;
  master_code: string;
  group_code: string;
  type_code: string;
  spec_code: string;
  run_no: string;
  master_name: string;
  group_name: string;
  brand_hint?: string | null;
  note?: string;
  is_new_type: boolean;
  type_name: string | null;
  valid: boolean;
}

export interface EqSubCategory {
  sub_code: string;
  excel_name: string;
  name: string;
  item_count: number;
  ref_count: number;
}

export interface EqReferenceItem {
  part_no: string;
  part_name: string;
  sub_code: string;
  name_code: string;
  run_no: string;
  ref_status: string;
  sign_off: string;
  note: string;
  in_catalog: boolean;
  item_id: string | null;
  erp_id: string | null;
  catalog_status: string | null;
}

export interface EqReferenceData {
  sub_categories: EqSubCategory[];
  reference_items: EqReferenceItem[];
  total_reference: number;
  in_catalog_count: number;
  missing_count: number;
}

export interface AnalysisResult {
  stage: number;
  latency_ms: number;
  outcome: AgentOutcome;
  reason: string;
  standardized_name: string;
  brand_warning: boolean;
  similarity_warning?: boolean;
  similarity_note?: string | null;
  image_index_count?: number;
  escalation_hint: string | null;
  suggested_master: string | null;
  suggested_group: string | null;
  code_preview: CodePreview | null;
  candidates: SearchResult[];
  extracted: Record<string, unknown> | null;
}

export interface SimilarityMatch {
  item_id: string;
  erp_id: string | null;
  part_no: string | null;
  part_no_status: PartNoStatus;
  standardized_name: string;
  item_group_erp: string | null;
  parent_group_erp: string | null;
  master_code: string | null;
  group_code: string | null;
  brand: string | null;
  score: number;
  match_type: 'FUNCTIONAL' | 'SEMANTIC';
  concept_code: string | null;
  concept_label: string | null;
  caution_note: string;
  same_category: boolean;
  reason: string;
}

export interface FunctionalConcept {
  concept_code: string;
  label: string;
  terms: string[];
  category_hint: string;
  caution_note: string;
  updated_at?: string;
}

export interface FacetOption {
  value: string;
  label: string;
  item_count: number;
}

export interface ErpSubCategoryFacet {
  name: string;
  parent_group: string;
  item_count: number;
  suggested_master: string | null;
  suggested_group: string | null;
}

export interface TaxonomyFacets {
  masters: {
    code: string;
    name: string;
    color_hex: string;
    has_subcategories: boolean;
    official_count: number;
    suggested_count: number;
    total_count: number;
    groups: {
      master_code: string;
      group_code: string;
      name: string;
      official_count: number;
      suggested_count: number;
      total_count: number;
    }[];
  }[];
  parent_groups: FacetOption[];
  item_groups: ErpSubCategoryFacet[];
  item_types: FacetOption[];
  flags: {
    has_photo: number;
    swapped: number;
    duplicates: number;
    needs_export: number;
    placeholders: number;
    needs_rename: number;
  };
}

export interface CatalogFilterPreset {
  master?: string;
  group?: string;
  parentGroup?: string;
  itemGroup?: string;
  partNoStatus?: string;
  taxonomyMode?: 'include_suggested' | 'official';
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
  auto_check_updates?: boolean;
  skipped_update_version?: string;
}

export interface AvailableUpdate {
  version: string;
  tag: string;
  models_version: number;
  update_kind: 'app_patch' | 'full_installer_required' | 'none';
  patch_url: string | null;
  patch_sha256: string | null;
  patch_size_bytes: number;
  full_release_url: string;
  release_notes: string;
  published_at: string;
}

export interface UpdateStatus {
  current_version: string;
  models_version: number;
  repo: string;
  is_frozen: boolean;
  app_dir_writable: boolean;
  auto_check_updates: boolean;
  skipped_update_version: string;
  checking: boolean;
  last_check_at: string;
  last_error: string | null;
  available_update: AvailableUpdate | null;
  show_notification: boolean;
  download_state: 'idle' | 'downloading' | 'verifying' | 'staged' | 'applying' | 'error';
  download_error: string | null;
  progress_percent: number;
  downloaded_bytes: number;
  total_bytes: number;
  staged_version: string | null;
  last_apply_result: { status: string; version: string; error?: string } | null;
}

export interface HealthData {
  status: string;
  app_version?: string;
  models_version?: number;
  device: DeviceConfig;
  data_dir: string;
  db_path: string;
  sqlite_vec: boolean;
  vlm: { state: string; model: string; url: string | null; detail?: string };
  llama_assets_present?: boolean;
  onnx: {
    disabled: boolean;
    text_ready: boolean;
    vision_ready: boolean;
    text_error?: string | null;
    vision_error?: string | null;
    text_vec_count?: number;
    image_vec_count?: number;
    images_count?: number;
    text_model: string;
    vision_model: string;
    sqlite_vec: boolean;
  };
  index_job?: { running: boolean; last_result: Record<string, unknown> | null };
  stats: {
    total: number;
    active: number;
    official_11: number;
    official_eq_12?: number;
    unassigned: number;
    nonmanual_11: number;
    legacy_nonstd: number;
    oem_only: number;
    sync_conflicts: number;
    swapped: number;
    dup_items: number;
    dup_clusters: number;
    needs_erp_export: number;
    erp_pending_new?: number;
    erp_pending_update?: number;
    erp_pending_overdue?: number;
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
