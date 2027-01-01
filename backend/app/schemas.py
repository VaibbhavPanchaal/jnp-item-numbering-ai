from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

RecordStatus = Literal["ACTIVE", "ARCHIVED", "MERGED"]
PartNoStatus = Literal[
    "OFFICIAL_11",
    "OFFICIAL_EQ_12",
    "UNASSIGNED",
    "NONMANUAL_11",
    "LEGACY_NONSTD",
    "OEM_ONLY",
    "SYNC_CONFLICT",
]
NumberingScheme = Literal["GENERAL_11", "EQ_12"]
AgentOutcome = Literal[
    "FOUND",
    "FOUND_UNNUMBERED",
    "POSSIBLE_DUPLICATE",
    "NEW_PROPOSAL",
    "ESCALATE",
]


class ItemImageOut(BaseModel):
    id: str
    item_id: str
    thumb_url: str | None = None
    orig_url: str | None = None
    sha256: str
    is_primary: bool
    width: int | None = None
    height: int | None = None


class ItemOut(BaseModel):
    id: str
    erp_id: str | None = None
    part_no: str | None = None
    conflict_code: str | None = None
    legacy_part_no: str | None = None
    oem_part_no: str | None = None
    short_name: str | None = None
    name: str
    standardized_name: str
    normalized_name: str
    master_code: str | None = None
    group_code: str | None = None
    type_code: str | None = None
    spec_code: str | None = None
    run_no: str | None = None
    tax_name: str | None = None
    item_type_erp: str | None = None
    item_group_erp: str | None = None
    parent_group_erp: str | None = None
    primary_uom: str | None = None
    alt_uoms: list[str] = Field(default_factory=list)
    hsn_code: str | None = None
    purchase_account: str | None = None
    brand: str | None = None
    attributes: dict[str, Any] = Field(default_factory=dict)
    ai_caption: str | None = None
    record_status: RecordStatus
    part_no_status: PartNoStatus
    numbering_scheme: NumberingScheme = "GENERAL_11"
    is_placeholder: bool = False
    swapped_short_flag: bool = False
    needs_rename_note: bool = False
    dup_cluster_id: str | None = None
    needs_erp_export: bool = False
    is_brand_override: bool = False
    curated_by_user: bool = False
    merged_into_id: str | None = None
    origin_pc_id: str | None = None
    updated_at: str
    primary_thumb_url: str | None = None
    aliases: list[str] = Field(default_factory=list)
    images: list[ItemImageOut] = Field(default_factory=list)


class ItemCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=300)
    numbering_scheme: NumberingScheme = "GENERAL_11"
    master_code: str = Field(default="EQ", min_length=2, max_length=2)
    group_code: str = Field(min_length=2, max_length=2)
    type_code: str = Field(default="GN", min_length=1, max_length=6)
    spec_code: str = Field(default="000", max_length=12)
    eq_name_code: str | None = Field(default=None, max_length=12)
    type_name: str | None = None
    short_name: str | None = None
    erp_id: str | None = None
    legacy_part_no: str | None = None
    oem_part_no: str | None = None
    primary_uom: str | None = None
    alt_uoms: list[str] = Field(default_factory=list)
    hsn_code: str | None = None
    item_group_erp: str | None = None
    parent_group_erp: str | None = None
    item_type_erp: str | None = None
    tax_name: str | None = None
    purchase_account: str | None = None
    brand: str | None = None
    attributes: dict[str, Any] = Field(default_factory=dict)
    aliases: list[str] = Field(default_factory=list)
    ai_caption: str | None = None
    brand_override: bool = False
    override_reason: str | None = None
    similarity_override: bool = False
    similarity_override_reason: str | None = None
    escalation_id: str | None = None


class ItemUpdateRequest(BaseModel):
    erp_id: str | None = None
    name: str | None = None
    standardized_name: str | None = None
    short_name: str | None = None
    oem_part_no: str | None = None
    primary_uom: str | None = None
    alt_uoms: list[str] | None = None
    hsn_code: str | None = None
    item_group_erp: str | None = None
    parent_group_erp: str | None = None
    item_type_erp: str | None = None
    tax_name: str | None = None
    purchase_account: str | None = None
    brand: str | None = None
    attributes: dict[str, Any] | None = None
    aliases: list[str] | None = None
    record_status: RecordStatus | None = None
    ai_caption: str | None = None


class AssignCodeRequest(BaseModel):
    numbering_scheme: NumberingScheme = "GENERAL_11"
    master_code: str = Field(default="EQ", min_length=2, max_length=2)
    group_code: str = Field(min_length=2, max_length=2)
    type_code: str = Field(default="GN", min_length=1, max_length=6)
    spec_code: str = Field(default="000", max_length=12)
    eq_name_code: str | None = Field(default=None, max_length=12)
    type_name: str | None = None
    allow_recode: bool = False
    reason: str | None = None


class MergeItemsRequest(BaseModel):
    keep_id: str
    drop_id: str
    reason: str | None = "Manual duplicate merge"


class TypeCodeRequest(BaseModel):
    master_code: str
    group_code: str
    type_code: str
    type_name: str
    synonyms: list[str] = Field(default_factory=list)


class EscalationCreateRequest(BaseModel):
    query_text: str | None = None
    raw_name: str | None = None
    suggested_master: str | None = None
    suggested_group: str | None = None
    reason: str


class EscalationResolveRequest(BaseModel):
    status: Literal["RESOLVED", "DISMISSED"] = "RESOLVED"
    resolved_item_id: str | None = None


class DeviceSettingsRequest(BaseModel):
    operator_name: str | None = None
    nas_sync_path: str | None = None
    theme: Literal["system", "light", "dark"] | None = None
    auto_check_updates: bool | None = None
    skipped_update_version: str | None = None


class BackfillCommitItem(BaseModel):
    item_id: str
    master_code: str
    group_code: str
    type_code: str
    spec_code: str = "000"
    type_name: str | None = None
    allow_recode: bool = True


class BackfillCommitRequest(BaseModel):
    items: list[BackfillCommitItem]


class BackfillAiRequest(BaseModel):
    item_ids: list[str] = Field(min_length=1, max_length=25)


class MarkUploadedRequest(BaseModel):
    item_ids: list[str]


class SimilarityCheckRequest(BaseModel):
    query_text: str = Field(min_length=1, max_length=300)
    item_group_erp: str | None = None
    master_code: str | None = None
    exclude_id: str | None = None
    limit: int = Field(default=6, ge=1, le=20)


class AddAliasRequest(BaseModel):
    alias: str = Field(min_length=1, max_length=120)
    source: str = "LEARNED"


class DismissPairRequest(BaseModel):
    item_id_a: str
    item_id_b: str
    reason: str = ""


class FunctionalConceptRequest(BaseModel):
    concept_code: str = Field(min_length=2, max_length=48)
    label: str = Field(min_length=2, max_length=120)
    terms: list[str] = Field(min_length=1)
    category_hint: str = ""
    caution_note: str = ""


class ErpChecklistUpdateRequest(BaseModel):
    checklist: dict[str, bool] = Field(default_factory=dict)
    erp_id: str | None = None
    remind_after: str | None = None


class MarkErpAddedRequest(BaseModel):
    erp_id: str | None = None
    note: str | None = None
