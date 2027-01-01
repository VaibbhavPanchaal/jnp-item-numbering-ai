"""Nway ERP HTML-table `.xls`, `.xlsx`, and `.csv` importer + Smart Merge + exports.

Handles all verified anomalies in JNP's 2,499-row item_list619.xls:
- HTML <table> disguised as .xls (parsed cleanly via stdlib html.parser)
- Multi-UOMs ("NOS, KGS", "MTS, BAG, KGS, TON")
- Blank Part Nos (1,901) -> UNASSIGNED
- Official 11-char vs Non-Manual 11-char (MTPC, MEMI, ELEA, FULF, MTLB, etc.)
- OEM / numeric Part Nos (60) -> OEM_ONLY
- Legacy non-standard / hyphenated (7) -> LEGACY_NONSTD
- Swapped Short Name <-> Item Part No. (3) -> swapped_short_flag = 1
- Pure EDITABLE placeholders (889, 699) -> ARCHIVED, is_placeholder = 1
- "(name to be edited)" / "(name to br edited)" (192, 196) -> ACTIVE, needs_rename_note = 1
- Suspected duplicate names -> clustered in duplicate_clusters
"""
from __future__ import annotations

import csv
import io
import json
import re
import sqlite3
from collections import Counter, defaultdict
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

import openpyxl
from openpyxl.styles import Font, PatternFill

from app.db import (
    backup_database,
    erp_item_uuid,
    new_uuid,
    rebuild_all_fts,
    utc_now_iso,
    write_tx,
)
from app.models.jnp_code import (
    classify_raw_part_no,
    extract_spec_from_name,
    normalize_for_match,
    parse_jnp_code,
    resync_eq_sequences,
    resync_sequences,
    standardize_item_name,
    strip_brand_tokens,
    suggest_type_code,
)
from app.models.jnp_taxonomy import ERP_GROUP_TO_OFFICIAL

NWAY_HEADERS = [
    "Sr",
    "ERP ID",
    "Item Name",
    "Tax Name",
    "Item Type",
    "Item Group",
    "Item Unit",
    "Short Name",
    "Item Part No.",
    "Vat Tax Type",
    "Excise Tax Type",
    "HSN Code",
    "Parent Group",
    "Purchase A/c",
]


class _HtmlTableParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.in_cell = False
        self.rows: list[list[str]] = []
        self.row: list[str] = []
        self.buf: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t == "tr":
            self.row = []
        elif t in ("td", "th"):
            self.in_cell = True
            self.buf = []

    def handle_data(self, data: str) -> None:
        if self.in_cell:
            self.buf.append(data)

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in ("td", "th"):
            self.in_cell = False
            self.row.append(" ".join("".join(self.buf).split()))
        elif t == "tr" and self.row:
            self.rows.append(self.row)


def parse_erp_bytes(filename: str, raw_bytes: bytes) -> list[dict[str, str]]:
    """Parse Nway HTML-table `.xls`, `.xlsx`, or `.csv` into normalized 14-field dicts."""
    ext = Path(filename).suffix.lower()
    rows: list[list[str]] = []

    head = raw_bytes[:512].lstrip().lower()
    is_html = b"<table" in head or b"<html" in head or b"<tr" in head

    if is_html or ext == ".xls":
        text = raw_bytes.decode("utf-8", errors="replace")
        parser = _HtmlTableParser()
        parser.feed(text)
        rows = parser.rows
    elif ext == ".xlsx":
        wb = openpyxl.load_workbook(io.BytesIO(raw_bytes), read_only=True, data_only=True)
        ws = wb.active
        for r in ws.iter_rows(values_only=True):
            rows.append(["" if v is None else str(v).strip() for v in r])
        wb.close()
    elif ext == ".csv":
        text = raw_bytes.decode("utf-8-sig", errors="replace")
        reader = csv.reader(io.StringIO(text))
        rows = [[c.strip() for c in r] for r in reader]
    else:
        raise ValueError(f"Unsupported file format '{ext}'. Upload .xls, .xlsx, or .csv.")

    if not rows:
        return []

    # Locate header row (contains "ERP ID" or "Item Name")
    header_idx = -1
    for i, r in enumerate(rows[:15]):
        joined = " ".join(r).upper()
        if "ERP ID" in joined and "ITEM NAME" in joined:
            header_idx = i
            break

    if header_idx >= 0:
        header = [c.strip().lower() for c in rows[header_idx]]
        data_rows = rows[header_idx + 1 :]
    else:
        header = [h.lower() for h in NWAY_HEADERS]
        data_rows = rows

    def col_idx(name: str, fallback: int) -> int:
        target = name.lower()
        for i, h in enumerate(header):
            if h == target or target in h:
                return i
        return fallback

    idx_map = {
        "Sr": col_idx("sr", 0),
        "ERP ID": col_idx("erp id", 1),
        "Item Name": col_idx("item name", 2),
        "Tax Name": col_idx("tax name", 3),
        "Item Type": col_idx("item type", 4),
        "Item Group": col_idx("item group", 5),
        "Item Unit": col_idx("item unit", 6),
        "Short Name": col_idx("short name", 7),
        "Item Part No.": col_idx("item part no", 8),
        "Vat Tax Type": col_idx("vat tax", 9),
        "Excise Tax Type": col_idx("excise tax", 10),
        "HSN Code": col_idx("hsn", 11),
        "Parent Group": col_idx("parent group", 12),
        "Purchase A/c": col_idx("purchase a/c", 13),
    }

    records: list[dict[str, str]] = []
    for r in data_rows:
        if len(r) < 3:
            continue
        erp_id = r[idx_map["ERP ID"]].strip() if idx_map["ERP ID"] < len(r) else ""
        item_name = r[idx_map["Item Name"]].strip() if idx_map["Item Name"] < len(r) else ""
        if not item_name or item_name.upper() == "ITEM NAME":
            continue
        rec: dict[str, str] = {}
        for k, idx in idx_map.items():
            rec[k] = r[idx].strip() if idx < len(r) else ""
        # Skip non-item total/footer rows
        if not erp_id and not rec["Sr"].isdigit():
            continue
        records.append(rec)
    return records


def _split_uoms(raw_uom: str) -> tuple[str | None, list[str]]:
    if not raw_uom:
        return (None, [])
    parts = [p.strip().upper() for p in re.split(r"[,;/]+", raw_uom) if p.strip()]
    if not parts:
        return (None, [])
    return (parts[0], parts[1:])


def _detect_flags(item_name: str) -> tuple[bool, bool]:
    """Return (is_placeholder, needs_rename_note)."""
    up = item_name.upper().strip()
    is_placeholder = up in ("EDITABLE ITEM NAME", "EDITABLE ITEM") or up.startswith("EDITABLE ITEM")
    needs_rename = bool(re.search(r"NAME\s+TO\s+B[ER]\s+EDITED", up))
    return (is_placeholder, needs_rename)


def analyze_erp_records(records: list[dict[str, str]], conn: sqlite3.Connection | None = None) -> dict[str, Any]:
    counts: Counter[str] = Counter()
    nonmanual_prefixes: Counter[str] = Counter()
    dup_buckets: dict[str, list[str]] = defaultdict(list)
    existing_erp_ids: set[str] = set()
    if conn is not None:
        existing_erp_ids = {
            str(r[0]) for r in conn.execute("SELECT erp_id FROM items WHERE erp_id IS NOT NULL").fetchall()
        }

    samples: dict[str, list[dict[str, str]]] = defaultdict(list)
    new_count = 0
    update_count = 0

    for rec in records:
        erp_id = rec["ERP ID"]
        if erp_id in existing_erp_ids:
            update_count += 1
        else:
            new_count += 1
        name = rec["Item Name"]
        short = rec["Short Name"]
        raw_part = rec["Item Part No."]
        status, off_part, leg_part, oem_part, swapped = classify_raw_part_no(raw_part, short)
        is_ph, needs_rn = _detect_flags(name)

        counts[status] += 1
        if swapped:
            counts["SWAPPED_FLAG"] += 1
        if is_ph:
            counts["PLACEHOLDER"] += 1
        if needs_rn:
            counts["NEEDS_RENAME"] += 1
        if status == "NONMANUAL_11" and leg_part:
            nonmanual_prefixes[leg_part[:4]] += 1
        if not is_ph:
            sig = strip_brand_tokens(name)
            if sig:
                dup_buckets[sig].append(erp_id or name)

        if len(samples[status]) < 5:
            samples[status].append({"erp_id": erp_id, "name": name, "short": short, "raw_part": raw_part})

    dup_clusters = sum(1 for v in dup_buckets.values() if len(v) > 1)
    return {
        "total_rows": len(records),
        "new_rows": new_count,
        "existing_update_rows": update_count,
        "counts": dict(counts),
        "nonmanual_prefixes": dict(nonmanual_prefixes.most_common()),
        "suspected_dup_clusters": dup_clusters,
        "samples": dict(samples),
    }


def _build_duplicate_clusters(conn: sqlite3.Connection, now: str) -> int:
    rows = conn.execute(
        """SELECT id, name FROM items
           WHERE record_status = 'ACTIVE' AND is_placeholder = 0 AND deleted_at IS NULL"""
    ).fetchall()
    buckets: dict[str, list[str]] = defaultdict(list)
    for r in rows:
        sig = strip_brand_tokens(r["name"])
        if len(sig) >= 3:
            buckets[sig].append(r["id"])

    conn.execute("UPDATE items SET dup_cluster_id = NULL WHERE record_status = 'ACTIVE'")
    cluster_count = 0
    for sig, item_ids in buckets.items():
        if len(item_ids) < 2:
            continue
        existing = conn.execute(
            "SELECT id, status FROM duplicate_clusters WHERE normalized_signature = ?",
            (sig,),
        ).fetchone()
        if existing:
            cid, st = existing["id"], existing["status"]
            if st == "DISMISSED":
                continue
            conn.execute(
                "UPDATE duplicate_clusters SET status = 'OPEN', updated_at = ? WHERE id = ?",
                (now, cid),
            )
        else:
            cid = new_uuid()
            conn.execute(
                "INSERT INTO duplicate_clusters(id, normalized_signature, status, updated_at) VALUES (?, ?, 'OPEN', ?)",
                (cid, sig, now),
            )
        conn.executemany(
            "UPDATE items SET dup_cluster_id = ? WHERE id = ?",
            [(cid, iid) for iid in item_ids],
        )
        cluster_count += 1
    return cluster_count


def commit_erp_import(
    conn: sqlite3.Connection,
    records: list[dict[str, str]],
    *,
    origin_pc_id: str,
    backups_dir: Path | None = None,
    overwrite_curated: bool = False,
    create_backup: bool = True,
) -> dict[str, Any]:
    """Smart Merge import into items table with deterministic uuid5(erp_id) PKs."""
    if create_backup and backups_dir is not None:
        existing_count = conn.execute("SELECT COUNT(*) FROM items").fetchone()[0]
        if existing_count > 0:
            backup_database(conn, backups_dir, reason="pre-import")

    now = utc_now_iso()
    inserted = 0
    updated = 0
    skipped_curated = 0

    with write_tx(conn):
        for rec in records:
            erp_id = rec["ERP ID"].strip()
            name = rec["Item Name"].strip()
            if not name:
                continue
            item_id = erp_item_uuid(erp_id) if erp_id else new_uuid()
            std_name = standardize_item_name(name)
            norm_name = normalize_for_match(name)
            primary_uom, alt_uoms = _split_uoms(rec["Item Unit"])
            status, off_part, leg_part, oem_part, swapped = classify_raw_part_no(
                rec["Item Part No."], rec["Short Name"]
            )
            is_ph, needs_rn = _detect_flags(name)
            record_status = "ARCHIVED" if is_ph else "ACTIVE"

            mt = gr = tp = sp = rn = None
            scheme = "EQ_12" if status == "OFFICIAL_EQ_12" else "GENERAL_11"
            if off_part:
                parsed = parse_jnp_code(off_part)
                mt, gr, tp, sp, rn = (
                    parsed.master_code,
                    parsed.group_code,
                    parsed.type_code,
                    parsed.spec_code,
                    parsed.run_no,
                )

            existing = conn.execute(
                "SELECT id, curated_by_user, part_no, part_no_status, record_status, standardized_name FROM items WHERE id = ?",
                (item_id,),
            ).fetchone()

            raw_json = json.dumps(rec, ensure_ascii=False)
            if existing is None:
                # Guard against partial unique collision if two ERP IDs share identical official code
                if off_part:
                    dup = conn.execute(
                        """SELECT id FROM items WHERE part_no = ? AND part_no_status IN ('OFFICIAL_11', 'OFFICIAL_EQ_12')
                           AND record_status = 'ACTIVE'""",
                        (off_part,),
                    ).fetchone()
                    if dup:
                        status = "LEGACY_NONSTD"
                        scheme = "GENERAL_11"
                        leg_part = off_part
                        off_part = None
                        mt = gr = tp = sp = rn = None

                conn.execute(
                    """INSERT INTO items(
                        id, erp_id, part_no, legacy_part_no, oem_part_no, short_name,
                        name, standardized_name, normalized_name,
                        master_code, group_code, type_code, spec_code, run_no,
                        tax_name, item_type_erp, item_group_erp, parent_group_erp,
                        primary_uom, alt_uoms_json, vat_tax_type, excise_tax_type,
                        hsn_code, purchase_account, raw_erp_row_json,
                        record_status, part_no_status, numbering_scheme, is_placeholder, swapped_short_flag,
                        needs_rename_note, needs_erp_export, curated_by_user,
                        origin_pc_id, updated_at, sync_version
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, ?, ?, 1)""",
                    (
                        item_id,
                        erp_id or None,
                        off_part,
                        leg_part,
                        oem_part,
                        rec["Short Name"] or None,
                        name,
                        std_name,
                        norm_name,
                        mt, gr, tp, sp, rn,
                        rec["Tax Name"] or None,
                        rec["Item Type"] or None,
                        rec["Item Group"] or None,
                        rec["Parent Group"] or None,
                        primary_uom,
                        json.dumps(alt_uoms),
                        rec["Vat Tax Type"] or None,
                        rec["Excise Tax Type"] or None,
                        rec["HSN Code"] or None,
                        rec["Purchase A/c"] or None,
                        raw_json,
                        record_status,
                        status,
                        scheme,
                        1 if is_ph else 0,
                        1 if swapped else 0,
                        1 if needs_rn else 0,
                        origin_pc_id,
                        now,
                    ),
                )
                inserted += 1
            else:
                # Smart Merge: always refresh ERP-owned metadata; preserve curated fields unless overwrite requested
                if existing["curated_by_user"] and not overwrite_curated:
                    conn.execute(
                        """UPDATE items SET
                            tax_name=?, item_type_erp=?, item_group_erp=?, parent_group_erp=?,
                            primary_uom=?, alt_uoms_json=?, vat_tax_type=?, excise_tax_type=?,
                            hsn_code=?, purchase_account=?, raw_erp_row_json=?, updated_at=?,
                            sync_version=sync_version+1
                           WHERE id=?""",
                        (
                            rec["Tax Name"] or None,
                            rec["Item Type"] or None,
                            rec["Item Group"] or None,
                            rec["Parent Group"] or None,
                            primary_uom,
                            json.dumps(alt_uoms),
                            rec["Vat Tax Type"] or None,
                            rec["Excise Tax Type"] or None,
                            rec["HSN Code"] or None,
                            rec["Purchase A/c"] or None,
                            raw_json,
                            now,
                            item_id,
                        ),
                    )
                    skipped_curated += 1
                else:
                    if existing["record_status"] == "MERGED" and not overwrite_curated:
                        skipped_curated += 1
                        continue
                    conn.execute(
                        """UPDATE items SET
                            name=?, standardized_name=?, normalized_name=?,
                            short_name=?, tax_name=?, item_type_erp=?, item_group_erp=?,
                            parent_group_erp=?, primary_uom=?, alt_uoms_json=?,
                            vat_tax_type=?, excise_tax_type=?, hsn_code=?, purchase_account=?,
                            raw_erp_row_json=?, is_placeholder=?, needs_rename_note=?,
                            updated_at=?, sync_version=sync_version+1
                           WHERE id=?""",
                        (
                            name, std_name, norm_name,
                            rec["Short Name"] or None,
                            rec["Tax Name"] or None,
                            rec["Item Type"] or None,
                            rec["Item Group"] or None,
                            rec["Parent Group"] or None,
                            primary_uom,
                            json.dumps(alt_uoms),
                            rec["Vat Tax Type"] or None,
                            rec["Excise Tax Type"] or None,
                            rec["HSN Code"] or None,
                            rec["Purchase A/c"] or None,
                            raw_json,
                            1 if is_ph else 0,
                            1 if needs_rn else 0,
                            now,
                            item_id,
                        ),
                    )
                    updated += 1

        clusters = _build_duplicate_clusters(conn, now)
        seq_count = resync_sequences(conn)
        resync_eq_sequences(conn)
        fts_count = rebuild_all_fts(conn)

    return {
        "inserted": inserted,
        "updated": updated,
        "preserved_curated": skipped_curated,
        "dup_clusters": clusters,
        "sequences_synced": seq_count,
        "fts_indexed": fts_count,
    }


def rule_suggest_for_item(conn: sqlite3.Connection, row: sqlite3.Row) -> dict[str, Any]:
    """Fast deterministic rule-based suggestion for Backfill Queue (no LLM wait)."""
    name = row["name"] or ""
    erp_grp = (row["item_group_erp"] or "").strip().upper()
    legacy = (row["legacy_part_no"] or "").strip().upper()

    mt, gr, note = "ME", "HW", "Default fallback — please verify"
    if len(legacy) >= 4 and legacy[:4] in (
        "MTPC", "MTCO", "MTOS", "MTAM", "MTHW", "MTLB", "MEMI",
        "ELEA", "ELEC", "ELEE", "FULF", "FUGS", "EQBP", "EQVE", "EQWB", "EQFL", "EQTY", "EQRA",
    ):
        nm = conn.execute(
            "SELECT suggested_master, suggested_group, note FROM nonmanual_group_map WHERE legacy_prefix = ?",
            (legacy[:4],),
        ).fetchone()
        if nm:
            mt, gr, note = nm["suggested_master"], nm["suggested_group"], nm["note"]
    elif erp_grp in ERP_GROUP_TO_OFFICIAL:
        mt, gr, note = ERP_GROUP_TO_OFFICIAL[erp_grp]

    # Look up known type codes under (mt, gr)
    t_rows = conn.execute(
        "SELECT type_code, type_name, synonyms_json FROM type_codes WHERE master_code=? AND group_code=?",
        (mt, gr),
    ).fetchall()
    syn_map: dict[str, str] = {}
    for tr in t_rows:
        syn_map[tr["type_name"].upper()] = tr["type_code"]
        try:
            for s in json.loads(tr["synonyms_json"] or "[]"):
                syn_map[str(s).upper()] = tr["type_code"]
        except Exception:
            pass
    tp = suggest_type_code(name, syn_map)
    sp = extract_spec_from_name(name)
    return {
        "item_id": row["id"],
        "master_code": mt,
        "group_code": gr,
        "type_code": tp,
        "spec_code": sp,
        "note": note,
        "source": "RULE",
    }


def export_nway_xlsx_bytes(conn: sqlite3.Connection, changed_only: bool = True) -> tuple[bytes, list[str]]:
    """Build 14-column Nway ERP-matching `.xlsx` (default: changed rows only)."""
    where = "WHERE needs_erp_export = 1 AND deleted_at IS NULL" if changed_only else "WHERE deleted_at IS NULL"
    rows = conn.execute(f"SELECT * FROM items {where} ORDER BY COALESCE(CAST(erp_id AS INTEGER), 999999), name").fetchall()

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Nway Item Update"
    header_fill = PatternFill(start_color="1D1D1F", end_color="1D1D1F", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)
    ws.append(NWAY_HEADERS)
    for col_idx in range(1, len(NWAY_HEADERS) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font

    exported_ids: list[str] = []
    for i, r in enumerate(rows, start=1):
        raw: dict[str, str] = {}
        if r["raw_erp_row_json"]:
            try:
                raw = json.loads(r["raw_erp_row_json"])
            except Exception:
                raw = {}
        alt_uoms = json.loads(r["alt_uoms_json"] or "[]")
        uom_str = ", ".join([u for u in [r["primary_uom"], *alt_uoms] if u])
        ws.append([
            i,
            r["erp_id"] or "",
            r["standardized_name"] or r["name"],
            raw.get("Tax Name") or r["tax_name"] or "",
            raw.get("Item Type") or r["item_type_erp"] or "",
            raw.get("Item Group") or r["item_group_erp"] or "",
            uom_str or raw.get("Item Unit") or "",
            r["short_name"] or "",
            r["part_no"] or "",
            raw.get("Vat Tax Type") or r["vat_tax_type"] or "",
            raw.get("Excise Tax Type") or r["excise_tax_type"] or "",
            r["hsn_code"] or raw.get("HSN Code") or "",
            raw.get("Parent Group") or r["parent_group_erp"] or "",
            raw.get("Purchase A/c") or r["purchase_account"] or "",
        ])
        exported_ids.append(r["id"])

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue(), exported_ids


def _csv_safe(val: Any) -> Any:
    if isinstance(val, str) and val and val[0] in ("=", "+", "@"):
        return "'" + val
    return val


def export_audit_csv_bytes(conn: sqlite3.Connection) -> bytes:
    cols = [
        "id", "erp_id", "part_no", "conflict_code", "legacy_part_no", "oem_part_no",
        "short_name", "name", "standardized_name", "master_code", "group_code",
        "type_code", "spec_code", "run_no", "item_group_erp", "primary_uom",
        "hsn_code", "brand", "record_status", "part_no_status", "is_placeholder",
        "swapped_short_flag", "needs_rename_note", "needs_erp_export",
        "is_brand_override", "merged_into_id", "origin_pc_id", "updated_at",
    ]
    rows = conn.execute(f"SELECT {', '.join(cols)} FROM items ORDER BY updated_at DESC").fetchall()
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(cols)
    for r in rows:
        writer.writerow([_csv_safe(r[c]) for c in cols])
    return out.getvalue().encode("utf-8")
