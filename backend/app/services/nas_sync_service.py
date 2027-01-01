"""QNAP NAS Delta Sync + offline `.jnp-sync.zip` export/import.

NEVER opens SQLite directly over SMB. Writes immutable delta batches:
  <nas_path>/deltas/<YYYYMMDDTHHMMSSZ>_<pc_id>.jsonl
  <nas_path>/thumbs/<sha256>.webp
Each PC pulls unseen batches, merges deterministically by UUID + updated_at,
and flags offline 11-char collisions cleanly as `SYNC_CONFLICT`.
"""
from __future__ import annotations

import io
import json
import shutil
import sqlite3
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.db import (
    backup_database,
    get_meta,
    rebuild_all_fts,
    set_meta,
    utc_now_iso,
    write_tx,
)
from app.models.jnp_code import resync_eq_sequences, resync_sequences
from app.services.onnx_embedder import unpack_vec_b64_f16, upsert_image_vector

SYNC_TABLES = ("items", "item_aliases", "item_images", "type_codes", "escalation_queue")


def _export_delta_records(conn: sqlite3.Connection, since_ts: str) -> tuple[list[dict[str, Any]], set[str]]:
    records: list[dict[str, Any]] = []
    thumb_shas: set[str] = set()
    for tbl in SYNC_TABLES:
        if since_ts:
            rows = conn.execute(f"SELECT * FROM {tbl} WHERE updated_at > ? ORDER BY updated_at", (since_ts,)).fetchall()
        else:
            rows = conn.execute(f"SELECT * FROM {tbl} ORDER BY updated_at").fetchall()
        for r in rows:
            d = dict(r)
            if tbl == "item_images" and d.get("sha256") and d.get("thumb_path"):
                thumb_shas.add(str(d["sha256"]))
            records.append({"table": tbl, "row": d})
    return records, thumb_shas


def _apply_incoming_records(
    conn: sqlite3.Connection,
    records: list[dict[str, Any]],
    thumbs_src_dir: Path | None,
    local_thumbs_dir: Path,
    local_data_dir: Path,
) -> dict[str, int]:
    applied_items = 0
    applied_images = 0
    conflicts = 0
    now = utc_now_iso()

    local_thumbs_dir.mkdir(parents=True, exist_ok=True)
    with write_tx(conn):
        for entry in records:
            tbl = entry.get("table")
            row = entry.get("row")
            if not isinstance(row, dict) or tbl not in SYNC_TABLES:
                continue

            if tbl == "type_codes":
                existing = conn.execute(
                    """SELECT updated_at FROM type_codes
                       WHERE master_code=? AND group_code=? AND type_code=?""",
                    (row["master_code"], row["group_code"], row["type_code"]),
                ).fetchone()
                if not existing or str(row.get("updated_at", "")) > str(existing["updated_at"]):
                    conn.execute(
                        """INSERT INTO type_codes(master_code, group_code, type_code, type_name, synonyms_json, updated_at)
                           VALUES (?, ?, ?, ?, ?, ?)
                           ON CONFLICT(master_code, group_code, type_code) DO UPDATE SET
                           type_name=excluded.type_name, synonyms_json=excluded.synonyms_json, updated_at=excluded.updated_at""",
                        (
                            row["master_code"], row["group_code"], row["type_code"],
                            row["type_name"], row.get("synonyms_json", "[]"), row.get("updated_at", now),
                        ),
                    )
                continue

            pk = row.get("id")
            if not pk:
                continue

            if tbl == "items":
                existing = conn.execute("SELECT updated_at, part_no, part_no_assigned_at FROM items WHERE id = ?", (pk,)).fetchone()
                if existing and str(row.get("updated_at", "")) <= str(existing["updated_at"]):
                    continue

                incoming_part_no = row.get("part_no")
                incoming_status = row.get("part_no_status", "UNASSIGNED")
                incoming_record_status = row.get("record_status", "ACTIVE")
                conflict_code = row.get("conflict_code")

                # Partial UNIQUE collision guard across offline PCs (covers both OFFICIAL_11 and OFFICIAL_EQ_12)!
                if incoming_part_no and incoming_status in ("OFFICIAL_11", "OFFICIAL_EQ_12") and incoming_record_status == "ACTIVE":
                    collider = conn.execute(
                        """SELECT id, part_no_assigned_at, updated_at FROM items
                           WHERE part_no = ? AND part_no_status IN ('OFFICIAL_11', 'OFFICIAL_EQ_12')
                             AND record_status = 'ACTIVE' AND id <> ?""",
                        (incoming_part_no, pk),
                    ).fetchone()
                    if collider:
                        local_ts = str(collider["part_no_assigned_at"] or collider["updated_at"] or "")
                        inc_ts = str(row.get("part_no_assigned_at") or row.get("updated_at") or "")
                        if local_ts <= inc_ts:
                            # Local item wins -> mark incoming as SYNC_CONFLICT
                            conflict_code = incoming_part_no
                            incoming_part_no = None
                            incoming_status = "SYNC_CONFLICT"
                            conflicts += 1
                        else:
                            # Incoming wins -> demote local collider to SYNC_CONFLICT
                            conn.execute(
                                """UPDATE items SET conflict_code = part_no, part_no = NULL,
                                   part_no_status = 'SYNC_CONFLICT', updated_at = ?
                                   WHERE id = ?""",
                                (now, collider["id"]),
                            )
                            conflicts += 1

                row_copy = dict(row)
                row_copy["part_no"] = incoming_part_no
                row_copy["part_no_status"] = incoming_status
                row_copy["conflict_code"] = conflict_code

                cols = [r[1] for r in conn.execute("PRAGMA table_info(items)").fetchall()]
                present = [c for c in cols if c in row_copy]
                placeholders = ", ".join("?" for _ in present)
                updates = ", ".join(f"{c}=excluded.{c}" for c in present if c != "id")
                conn.execute(
                    f"INSERT INTO items({', '.join(present)}) VALUES ({placeholders}) "
                    f"ON CONFLICT(id) DO UPDATE SET {updates}",
                    [row_copy[c] for c in present],
                )
                applied_items += 1

            elif tbl == "item_aliases":
                item_exists = conn.execute("SELECT 1 FROM items WHERE id = ?", (row.get("item_id"),)).fetchone()
                if not item_exists:
                    continue
                existing = conn.execute("SELECT updated_at FROM item_aliases WHERE id = ?", (pk,)).fetchone()
                if existing and str(row.get("updated_at", "")) <= str(existing["updated_at"]):
                    continue
                conn.execute(
                    """INSERT INTO item_aliases(id, item_id, alias, source, updated_at, deleted_at)
                       VALUES (?, ?, ?, ?, ?, ?)
                       ON CONFLICT(id) DO UPDATE SET alias=excluded.alias, source=excluded.source,
                       updated_at=excluded.updated_at, deleted_at=excluded.deleted_at""",
                    (pk, row["item_id"], row["alias"], row.get("source", "SYNC"), row.get("updated_at", now), row.get("deleted_at")),
                )

            elif tbl == "item_images":
                item_exists = conn.execute("SELECT 1 FROM items WHERE id = ?", (row.get("item_id"),)).fetchone()
                if not item_exists:
                    continue
                existing = conn.execute("SELECT updated_at FROM item_images WHERE id = ?", (pk,)).fetchone()
                if existing and str(row.get("updated_at", "")) <= str(existing["updated_at"]):
                    continue
                sha = str(row.get("sha256") or "")
                thumb_rel = None
                if sha:
                    dest_thumb = local_thumbs_dir / f"{sha}.webp"
                    if thumbs_src_dir and (thumbs_src_dir / f"{sha}.webp").exists() and not dest_thumb.exists():
                        shutil.copy2(thumbs_src_dir / f"{sha}.webp", dest_thumb)
                    if dest_thumb.exists():
                        thumb_rel = str(dest_thumb.relative_to(local_data_dir)).replace("\\", "/")

                conn.execute(
                    """INSERT INTO item_images(
                           id, item_id, file_path, thumb_path, sha256, is_primary,
                           width, height, vec_b64_f16, updated_at, deleted_at
                       ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                       ON CONFLICT(id) DO UPDATE SET
                       thumb_path=COALESCE(excluded.thumb_path, item_images.thumb_path),
                       is_primary=excluded.is_primary,
                       vec_b64_f16=COALESCE(excluded.vec_b64_f16, item_images.vec_b64_f16),
                       updated_at=excluded.updated_at,
                       deleted_at=excluded.deleted_at""",
                    (
                        pk, row["item_id"], None, thumb_rel, sha,
                        int(row.get("is_primary") or 0),
                        row.get("width"), row.get("height"),
                        row.get("vec_b64_f16"),
                        row.get("updated_at", now), row.get("deleted_at"),
                    ),
                )
                if row.get("vec_b64_f16") and not row.get("deleted_at"):
                    try:
                        vec = unpack_vec_b64_f16(str(row["vec_b64_f16"]))
                        upsert_image_vector(conn, pk, row["item_id"], vec)
                    except Exception:
                        pass
                applied_images += 1

            elif tbl == "escalation_queue":
                existing = conn.execute("SELECT updated_at FROM escalation_queue WHERE id = ?", (pk,)).fetchone()
                if existing and str(row.get("updated_at", "")) <= str(existing["updated_at"]):
                    continue
                cols = [r[1] for r in conn.execute("PRAGMA table_info(escalation_queue)").fetchall()]
                present = [c for c in cols if c in row]
                placeholders = ", ".join("?" for _ in present)
                updates = ", ".join(f"{c}=excluded.{c}" for c in present if c != "id")
                conn.execute(
                    f"INSERT INTO escalation_queue({', '.join(present)}) VALUES ({placeholders}) "
                    f"ON CONFLICT(id) DO UPDATE SET {updates}",
                    [row[c] for c in present],
                )

        if applied_items > 0 or applied_images > 0 or conflicts > 0:
            resync_sequences(conn)
            resync_eq_sequences(conn)
            rebuild_all_fts(conn)

    return {"items": applied_items, "images": applied_images, "conflicts": conflicts}


def run_nas_sync(
    conn: sqlite3.Connection,
    *,
    nas_path: Path,
    origin_pc_id: str,
    local_data_dir: Path,
    local_thumbs_dir: Path,
    backups_dir: Path,
) -> dict[str, Any]:
    if not str(nas_path).strip():
        raise ValueError("QNAP NAS sync path is not configured.")
    deltas_dir = nas_path / "deltas"
    thumbs_dir = nas_path / "thumbs"
    deltas_dir.mkdir(parents=True, exist_ok=True)
    thumbs_dir.mkdir(parents=True, exist_ok=True)

    # WAL-safe snapshot before every NAS sync
    backup_database(conn, backups_dir, reason="pre-nas-sync")

    # 1. Push local delta since last_pushed_at
    last_pushed = get_meta(conn, "last_pushed_at", "")
    out_records, thumb_shas = _export_delta_records(conn, last_pushed)
    pushed_items = 0
    pushed_images = 0
    pushed_file = None
    now_tag = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    now_iso = utc_now_iso()

    if out_records:
        for sha in thumb_shas:
            src = local_thumbs_dir / f"{sha}.webp"
            dst = thumbs_dir / f"{sha}.webp"
            if src.exists() and not dst.exists():
                shutil.copy2(src, dst)
        pushed_file = f"{now_tag}_{origin_pc_id}.jsonl"
        tmp = deltas_dir / f".{pushed_file}.tmp"
        final = deltas_dir / pushed_file
        with tmp.open("w", encoding="utf-8") as fh:
            for rec in out_records:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                if rec["table"] == "items":
                    pushed_items += 1
                elif rec["table"] == "item_images":
                    pushed_images += 1
        tmp.replace(final)
        with write_tx(conn):
            set_meta(conn, "last_pushed_at", now_iso)
            conn.execute(
                """INSERT OR REPLACE INTO sync_history(batch_filename, direction, items_count, images_count, conflicts_count, applied_at)
                   VALUES (?, 'PUSH', ?, ?, 0, ?)""",
                (pushed_file, pushed_items, pushed_images, now_iso),
            )

    # 2. Pull unseen remote deltas (skip own pc_id files)
    seen = {r[0] for r in conn.execute("SELECT batch_filename FROM sync_history").fetchall()}
    pulled_items = 0
    pulled_images = 0
    total_conflicts = 0
    pulled_files = 0
    for f in sorted(deltas_dir.glob("*.jsonl")):
        if f.name in seen or f.name.endswith(f"_{origin_pc_id}.jsonl"):
            continue
        incoming: list[dict[str, Any]] = []
        with f.open("r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    incoming.append(json.loads(line))
        stats = _apply_incoming_records(conn, incoming, thumbs_dir, local_thumbs_dir, local_data_dir)
        pulled_items += stats["items"]
        pulled_images += stats["images"]
        total_conflicts += stats["conflicts"]
        pulled_files += 1
        with write_tx(conn):
            conn.execute(
                """INSERT OR REPLACE INTO sync_history(batch_filename, direction, items_count, images_count, conflicts_count, applied_at)
                   VALUES (?, 'PULL', ?, ?, ?, ?)""",
                (f.name, stats["items"], stats["images"], stats["conflicts"], utc_now_iso()),
            )

    with write_tx(conn):
        set_meta(conn, "last_nas_sync_at", utc_now_iso())

    return {
        "pushed_file": pushed_file,
        "pushed_items": pushed_items,
        "pushed_images": pushed_images,
        "pulled_files": pulled_files,
        "pulled_items": pulled_items,
        "pulled_images": pulled_images,
        "conflicts": total_conflicts,
        "last_nas_sync_at": get_meta(conn, "last_nas_sync_at"),
    }


def export_sync_zip_bytes(
    conn: sqlite3.Connection,
    *,
    origin_pc_id: str,
    local_thumbs_dir: Path,
    since_ts: str = "",
) -> tuple[bytes, str, int]:
    records, thumb_shas = _export_delta_records(conn, since_ts)
    now_tag = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    batch_name = f"{now_tag}_{origin_pc_id}.jsonl"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"deltas/{batch_name}", "\n".join(json.dumps(r, ensure_ascii=False) for r in records))
        for sha in thumb_shas:
            p = local_thumbs_dir / f"{sha}.webp"
            if p.exists():
                zf.write(p, arcname=f"thumbs/{sha}.webp")
    return buf.getvalue(), f"JNP-Sync-{now_tag}-{origin_pc_id}.jnp-sync.zip", len(records)


def import_sync_zip_bytes(
    conn: sqlite3.Connection,
    raw_zip: bytes,
    *,
    origin_pc_id: str,
    local_data_dir: Path,
    local_thumbs_dir: Path,
    backups_dir: Path,
) -> dict[str, Any]:
    backup_database(conn, backups_dir, reason="pre-zip-sync")
    tmp_dir = local_data_dir / "_tmp_sync_unzip"
    if tmp_dir.exists():
        shutil.rmtree(tmp_dir, ignore_errors=True)
    tmp_dir.mkdir(parents=True, exist_ok=True)
    try:
        with zipfile.ZipFile(io.BytesIO(raw_zip), "r") as zf:
            for member in zf.namelist():
                if ".." in Path(member).parts or member.startswith("/"):
                    raise ValueError("Unsafe path inside sync zip.")
            zf.extractall(tmp_dir)
        pulled_items = 0
        pulled_images = 0
        conflicts = 0
        thumbs_src = tmp_dir / "thumbs"
        for f in sorted((tmp_dir / "deltas").glob("*.jsonl")) if (tmp_dir / "deltas").exists() else []:
            incoming = [json.loads(line) for line in f.read_text(encoding="utf-8").splitlines() if line.strip()]
            stats = _apply_incoming_records(conn, incoming, thumbs_src, local_thumbs_dir, local_data_dir)
            pulled_items += stats["items"]
            pulled_images += stats["images"]
            conflicts += stats["conflicts"]
            with write_tx(conn):
                conn.execute(
                    """INSERT OR REPLACE INTO sync_history(batch_filename, direction, items_count, images_count, conflicts_count, applied_at)
                       VALUES (?, 'PULL', ?, ?, ?, ?)""",
                    (f.name, stats["items"], stats["images"], stats["conflicts"], utc_now_iso()),
                )
        return {"pulled_items": pulled_items, "pulled_images": pulled_images, "conflicts": conflicts}
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
