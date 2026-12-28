"""SQLite WAL database layer with targeted B-tree/partial indexes, FTS5 prefix,
sqlite-vec 768-d vectors, UUID identity, and online WAL-safe backup/restore.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

from app.models.jnp_taxonomy import (
    NONMANUAL_GROUP_SUGGESTIONS,
    OFFICIAL_MASTERS,
    OFFICIAL_SUB_CATEGORIES,
    SEED_TYPE_CODES,
    SYNONYM_GROUPS,
)

# Deterministic namespace for ERP-imported item UUIDs so two PCs importing
# the same Nway ERP export produce identical items.id PKs!
JNP_UUID_NAMESPACE = uuid.UUID("7f3b9a20-4c11-4f88-9b7a-100100100100")

SCHEMA_VERSION = 1
VEC_DIM = 768

_WRITE_LOCK = threading.RLock()
_SQLITE_VEC_AVAILABLE: bool | None = None


def utc_now_iso() -> str:
    """Millisecond-precision ISO-8601 UTC timestamp for reliable delta sync."""
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def erp_item_uuid(erp_id: str) -> str:
    return str(uuid.uuid5(JNP_UUID_NAMESPACE, f"erp:{erp_id.strip()}"))


def new_uuid() -> str:
    return str(uuid.uuid4())


def _try_load_sqlite_vec(conn: sqlite3.Connection) -> bool:
    global _SQLITE_VEC_AVAILABLE
    try:
        import sqlite_vec  # type: ignore

        conn.enable_load_extension(True)
        sqlite_vec.load(conn)
        conn.enable_load_extension(False)
        _SQLITE_VEC_AVAILABLE = True
        return True
    except Exception:
        _SQLITE_VEC_AVAILABLE = False
        return False


def is_sqlite_vec_available() -> bool:
    return bool(_SQLITE_VEC_AVAILABLE)


def connect_db(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), timeout=15.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    conn.execute("PRAGMA cache_size = -64000;")       # 64 MB page cache
    conn.execute("PRAGMA temp_store = MEMORY;")
    conn.execute("PRAGMA mmap_size = 268435456;")     # 256 MB mmap for fast reads
    _try_load_sqlite_vec(conn)
    return conn


@contextmanager
def write_tx(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """Thread-safe BEGIN IMMEDIATE transaction for atomic sequence & state updates."""
    with _WRITE_LOCK:
        conn.execute("BEGIN IMMEDIATE;")
        try:
            yield conn
            conn.execute("COMMIT;")
        except Exception:
            conn.execute("ROLLBACK;")
            raise


DDL_STATEMENTS = """
CREATE TABLE IF NOT EXISTS app_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS master_categories (
    code TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    color_hex TEXT NOT NULL,
    has_subcategories INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS sub_categories (
    master_code TEXT NOT NULL,
    group_code TEXT NOT NULL,
    name TEXT NOT NULL,
    PRIMARY KEY (master_code, group_code),
    FOREIGN KEY (master_code) REFERENCES master_categories(code)
);

CREATE TABLE IF NOT EXISTS nonmanual_group_map (
    legacy_prefix TEXT PRIMARY KEY,
    suggested_master TEXT NOT NULL,
    suggested_group TEXT NOT NULL,
    note TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS type_codes (
    master_code TEXT NOT NULL,
    group_code TEXT NOT NULL,
    type_code TEXT NOT NULL,
    type_name TEXT NOT NULL,
    synonyms_json TEXT NOT NULL DEFAULT '[]',
    updated_at TEXT NOT NULL,
    PRIMARY KEY (master_code, group_code, type_code),
    FOREIGN KEY (master_code, group_code) REFERENCES sub_categories(master_code, group_code)
);

CREATE TABLE IF NOT EXISTS synonym_aliases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    canonical_term TEXT NOT NULL,
    alias_term TEXT NOT NULL,
    UNIQUE(canonical_term, alias_term)
);

CREATE TABLE IF NOT EXISTS duplicate_clusters (
    id TEXT PRIMARY KEY,
    normalized_signature TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL DEFAULT 'OPEN' CHECK(status IN ('OPEN', 'RESOLVED', 'DISMISSED')),
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS items (
    id TEXT PRIMARY KEY,
    erp_id TEXT,
    part_no TEXT,
    conflict_code TEXT,
    legacy_part_no TEXT,
    oem_part_no TEXT,
    short_name TEXT,
    name TEXT NOT NULL,
    standardized_name TEXT NOT NULL,
    normalized_name TEXT NOT NULL,
    master_code TEXT,
    group_code TEXT,
    type_code TEXT,
    spec_code TEXT,
    run_no TEXT,
    tax_name TEXT,
    item_type_erp TEXT,
    item_group_erp TEXT,
    parent_group_erp TEXT,
    primary_uom TEXT,
    alt_uoms_json TEXT NOT NULL DEFAULT '[]',
    vat_tax_type TEXT,
    excise_tax_type TEXT,
    hsn_code TEXT,
    purchase_account TEXT,
    raw_erp_row_json TEXT,
    brand TEXT,
    attributes_json TEXT NOT NULL DEFAULT '{}',
    ai_caption TEXT,
    record_status TEXT NOT NULL DEFAULT 'ACTIVE' CHECK(record_status IN ('ACTIVE', 'ARCHIVED', 'MERGED')),
    part_no_status TEXT NOT NULL DEFAULT 'UNASSIGNED' CHECK(part_no_status IN ('OFFICIAL_11', 'UNASSIGNED', 'NONMANUAL_11', 'LEGACY_NONSTD', 'OEM_ONLY', 'SYNC_CONFLICT')),
    is_placeholder INTEGER NOT NULL DEFAULT 0,
    swapped_short_flag INTEGER NOT NULL DEFAULT 0,
    needs_rename_note INTEGER NOT NULL DEFAULT 0,
    dup_cluster_id TEXT,
    needs_erp_export INTEGER NOT NULL DEFAULT 0,
    is_brand_override INTEGER NOT NULL DEFAULT 0,
    curated_by_user INTEGER NOT NULL DEFAULT 0,
    merged_into_id TEXT,
    part_no_assigned_at TEXT,
    origin_pc_id TEXT,
    updated_at TEXT NOT NULL,
    deleted_at TEXT,
    sync_version INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS item_aliases (
    id TEXT PRIMARY KEY,
    item_id TEXT NOT NULL,
    alias TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT 'MANUAL',
    updated_at TEXT NOT NULL,
    deleted_at TEXT,
    FOREIGN KEY (item_id) REFERENCES items(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS item_images (
    id TEXT PRIMARY KEY,
    item_id TEXT NOT NULL,
    file_path TEXT,
    thumb_path TEXT,
    sha256 TEXT NOT NULL,
    is_primary INTEGER NOT NULL DEFAULT 0,
    width INTEGER,
    height INTEGER,
    vec_b64_f16 TEXT,
    updated_at TEXT NOT NULL,
    deleted_at TEXT,
    FOREIGN KEY (item_id) REFERENCES items(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS item_code_history (
    id TEXT PRIMARY KEY,
    item_id TEXT NOT NULL,
    old_code TEXT,
    new_code TEXT,
    action TEXT NOT NULL,
    reason TEXT,
    operator_name TEXT,
    pc_id TEXT,
    changed_at TEXT NOT NULL,
    FOREIGN KEY (item_id) REFERENCES items(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS part_number_sequences (
    master_code TEXT NOT NULL,
    group_code TEXT NOT NULL,
    type_code TEXT NOT NULL,
    spec_code TEXT NOT NULL,
    next_run INTEGER NOT NULL DEFAULT 1,
    PRIMARY KEY (master_code, group_code, type_code, spec_code)
);

CREATE TABLE IF NOT EXISTS escalation_queue (
    id TEXT PRIMARY KEY,
    query_text TEXT,
    raw_name TEXT,
    image_thumb_path TEXT,
    suggested_master TEXT,
    suggested_group TEXT,
    reason TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'OPEN' CHECK(status IN ('OPEN', 'RESOLVED', 'DISMISSED')),
    resolved_item_id TEXT,
    operator_name TEXT,
    origin_pc_id TEXT,
    updated_at TEXT NOT NULL,
    deleted_at TEXT
);

CREATE TABLE IF NOT EXISTS ai_decisions_log (
    id TEXT PRIMARY KEY,
    query_text TEXT,
    image_sha256 TEXT,
    extracted_json TEXT,
    scores_json TEXT,
    outcome TEXT NOT NULL,
    selected_item_id TEXT,
    assigned_part_no TEXT,
    brand_override INTEGER NOT NULL DEFAULT 0,
    override_reason TEXT,
    model_name TEXT,
    latency_ms INTEGER,
    operator_name TEXT,
    origin_pc_id TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sync_history (
    batch_filename TEXT PRIMARY KEY,
    direction TEXT NOT NULL CHECK(direction IN ('PUSH', 'PULL')),
    items_count INTEGER NOT NULL DEFAULT 0,
    images_count INTEGER NOT NULL DEFAULT 0,
    conflicts_count INTEGER NOT NULL DEFAULT 0,
    applied_at TEXT NOT NULL
);

-- FTS5 full-text + prefix index (sub-ms partial typing: OPC, SIL, MTPI, TMT)
CREATE VIRTUAL TABLE IF NOT EXISTS items_fts USING fts5(
    item_id UNINDEXED,
    part_no,
    legacy_part_no,
    oem_part_no,
    erp_id,
    name,
    standardized_name,
    short_name,
    item_group_erp,
    hsn_code,
    ai_caption,
    aliases,
    tokenize = 'porter unicode61 remove_diacritics 2',
    prefix = '2 3 4'
);

-- Integer rowid <-> UUID maps for sqlite-vec
CREATE TABLE IF NOT EXISTS vec_text_map (
    rowid INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS vec_image_map (
    rowid INTEGER PRIMARY KEY AUTOINCREMENT,
    image_id TEXT NOT NULL UNIQUE,
    item_id TEXT NOT NULL
);

-- === TARGETED B-TREE, COMPOSITE & PARTIAL INDEXES ===
-- Exact Identification (O(log N) — non-partial so bound '?' always hits index)
CREATE UNIQUE INDEX IF NOT EXISTS idx_items_active_part_no
    ON items(part_no)
    WHERE part_no IS NOT NULL AND part_no_status = 'OFFICIAL_11' AND record_status = 'ACTIVE';

CREATE UNIQUE INDEX IF NOT EXISTS idx_items_erp_id
    ON items(erp_id);

CREATE INDEX IF NOT EXISTS idx_items_legacy_part_no
    ON items(legacy_part_no);

CREATE INDEX IF NOT EXISTS idx_items_oem_part_no
    ON items(oem_part_no);

CREATE INDEX IF NOT EXISTS idx_items_short_name
    ON items(short_name);

CREATE INDEX IF NOT EXISTS idx_items_hsn_code
    ON items(hsn_code);

CREATE INDEX IF NOT EXISTS idx_items_normalized_name
    ON items(normalized_name)
    WHERE record_status = 'ACTIVE';

-- Taxonomy & Catalog filters
CREATE INDEX IF NOT EXISTS idx_items_taxonomy_path
    ON items(master_code, group_code, type_code, spec_code)
    WHERE record_status = 'ACTIVE';

CREATE INDEX IF NOT EXISTS idx_items_catalog_filter
    ON items(record_status, part_no_status, master_code, group_code, name);

CREATE INDEX IF NOT EXISTS idx_items_erp_group
    ON items(item_group_erp)
    WHERE record_status = 'ACTIVE';

-- Partial Backfill / Queue Indexes
CREATE INDEX IF NOT EXISTS idx_items_unassigned
    ON items(item_group_erp, name)
    WHERE part_no_status = 'UNASSIGNED' AND record_status = 'ACTIVE';

CREATE INDEX IF NOT EXISTS idx_items_swapped_queue
    ON items(updated_at)
    WHERE swapped_short_flag = 1 AND record_status = 'ACTIVE';

CREATE INDEX IF NOT EXISTS idx_items_dup_cluster
    ON items(dup_cluster_id)
    WHERE dup_cluster_id IS NOT NULL AND record_status = 'ACTIVE';

CREATE INDEX IF NOT EXISTS idx_items_needs_export
    ON items(updated_at)
    WHERE needs_erp_export = 1;

CREATE INDEX IF NOT EXISTS idx_items_conflicts
    ON items(conflict_code)
    WHERE part_no_status = 'SYNC_CONFLICT';

-- Sync & Child FK Indexes
CREATE INDEX IF NOT EXISTS idx_items_updated_at ON items(updated_at);
CREATE INDEX IF NOT EXISTS idx_item_aliases_item_id ON item_aliases(item_id);
CREATE INDEX IF NOT EXISTS idx_item_aliases_alias ON item_aliases(alias) WHERE deleted_at IS NULL;
CREATE INDEX IF NOT EXISTS idx_item_aliases_updated_at ON item_aliases(updated_at);
CREATE INDEX IF NOT EXISTS idx_item_images_item_id ON item_images(item_id, is_primary) WHERE deleted_at IS NULL;
CREATE INDEX IF NOT EXISTS idx_item_images_sha256 ON item_images(sha256);
CREATE INDEX IF NOT EXISTS idx_item_images_updated_at ON item_images(updated_at);
CREATE INDEX IF NOT EXISTS idx_code_history_item_id ON item_code_history(item_id, changed_at DESC);
CREATE INDEX IF NOT EXISTS idx_escalation_status ON escalation_queue(status, updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_decisions_created ON ai_decisions_log(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_synonym_alias_term ON synonym_aliases(alias_term);
CREATE INDEX IF NOT EXISTS idx_vec_image_map_item_id ON vec_image_map(item_id);
"""


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(DDL_STATEMENTS)
    if is_sqlite_vec_available():
        conn.execute(
            f"CREATE VIRTUAL TABLE IF NOT EXISTS item_text_vec USING vec0(embedding float[{VEC_DIM}]);"
        )
        conn.execute(
            f"CREATE VIRTUAL TABLE IF NOT EXISTS item_image_vec USING vec0(embedding float[{VEC_DIM}]);"
        )
    seed_taxonomy(conn)
    conn.execute(
        "INSERT OR REPLACE INTO app_meta(key, value) VALUES ('schema_version', ?)",
        (str(SCHEMA_VERSION),),
    )
    conn.commit()


def seed_taxonomy(conn: sqlite3.Connection) -> None:
    now = utc_now_iso()
    conn.executemany(
        """INSERT INTO master_categories(code, name, color_hex, has_subcategories)
           VALUES (?, ?, ?, ?)
           ON CONFLICT(code) DO UPDATE SET name=excluded.name, color_hex=excluded.color_hex,
               has_subcategories=excluded.has_subcategories""",
        OFFICIAL_MASTERS,
    )
    conn.executemany(
        """INSERT INTO sub_categories(master_code, group_code, name)
           VALUES (?, ?, ?)
           ON CONFLICT(master_code, group_code) DO UPDATE SET name=excluded.name""",
        OFFICIAL_SUB_CATEGORIES,
    )
    conn.executemany(
        """INSERT INTO nonmanual_group_map(legacy_prefix, suggested_master, suggested_group, note)
           VALUES (?, ?, ?, ?)
           ON CONFLICT(legacy_prefix) DO UPDATE SET suggested_master=excluded.suggested_master,
               suggested_group=excluded.suggested_group, note=excluded.note""",
        NONMANUAL_GROUP_SUGGESTIONS,
    )
    for mt, gr, tp, name, syns in SEED_TYPE_CODES:
        conn.execute(
            """INSERT OR IGNORE INTO type_codes(master_code, group_code, type_code, type_name, synonyms_json, updated_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (mt, gr, tp, name, json.dumps(syns), now),
        )
    for canon, alts in SYNONYM_GROUPS:
        for alt in alts:
            conn.execute(
                "INSERT OR IGNORE INTO synonym_aliases(canonical_term, alias_term) VALUES (?, ?)",
                (canon, alt),
            )


def upsert_item_fts(conn: sqlite3.Connection, item_id: str) -> None:
    """Keep items_fts row strictly synchronized with item + active aliases."""
    conn.execute("DELETE FROM items_fts WHERE item_id = ?", (item_id,))
    row = conn.execute(
        """SELECT id, part_no, legacy_part_no, oem_part_no, erp_id, name,
                  standardized_name, short_name, item_group_erp, hsn_code,
                  ai_caption, record_status, deleted_at
           FROM items WHERE id = ?""",
        (item_id,),
    ).fetchone()
    if not row or row["deleted_at"] or row["record_status"] != "ACTIVE":
        return
    aliases = [
        r[0]
        for r in conn.execute(
            "SELECT alias FROM item_aliases WHERE item_id = ? AND deleted_at IS NULL",
            (item_id,),
        ).fetchall()
    ]
    conn.execute(
        """INSERT INTO items_fts(
               item_id, part_no, legacy_part_no, oem_part_no, erp_id, name,
               standardized_name, short_name, item_group_erp, hsn_code, ai_caption, aliases
           ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            row["id"],
            row["part_no"] or "",
            row["legacy_part_no"] or "",
            row["oem_part_no"] or "",
            row["erp_id"] or "",
            row["name"] or "",
            row["standardized_name"] or "",
            row["short_name"] or "",
            row["item_group_erp"] or "",
            row["hsn_code"] or "",
            row["ai_caption"] or "",
            " ".join(aliases),
        ),
    )


def rebuild_all_fts(conn: sqlite3.Connection) -> int:
    """Fast bulk rebuild of items_fts + FTS5 segment optimization + ANALYZE."""
    conn.execute("DELETE FROM items_fts;")
    alias_rows = conn.execute(
        "SELECT item_id, GROUP_CONCAT(alias, ' ') FROM item_aliases WHERE deleted_at IS NULL GROUP BY item_id"
    ).fetchall()
    alias_map = {r[0]: r[1] or "" for r in alias_rows}
    rows = conn.execute(
        """SELECT id, part_no, legacy_part_no, oem_part_no, erp_id, name,
                  standardized_name, short_name, item_group_erp, hsn_code, ai_caption
           FROM items WHERE record_status = 'ACTIVE' AND deleted_at IS NULL"""
    ).fetchall()
    conn.executemany(
        """INSERT INTO items_fts(
               item_id, part_no, legacy_part_no, oem_part_no, erp_id, name,
               standardized_name, short_name, item_group_erp, hsn_code, ai_caption, aliases
           ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        [
            (
                r["id"],
                r["part_no"] or "",
                r["legacy_part_no"] or "",
                r["oem_part_no"] or "",
                r["erp_id"] or "",
                r["name"] or "",
                r["standardized_name"] or "",
                r["short_name"] or "",
                r["item_group_erp"] or "",
                r["hsn_code"] or "",
                r["ai_caption"] or "",
                alias_map.get(r["id"], ""),
            )
            for r in rows
        ],
    )
    conn.execute("INSERT INTO items_fts(items_fts) VALUES ('optimize');")
    conn.execute("ANALYZE;")
    return len(rows)


def backup_database(conn: sqlite3.Connection, backups_dir: Path, reason: str = "manual", keep: int = 10) -> Path:
    """WAL-safe online backup using SQLite's native backup() API."""
    backups_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    safe_reason = "".join(c for c in reason.lower() if c.isalnum() or c in ("-", "_"))[:24] or "manual"
    dest_path = backups_dir / f"items_{ts}_{safe_reason}.db"
    # Ensure unique name if two backups occur in same second
    if dest_path.exists():
        dest_path = backups_dir / f"items_{ts}_{uuid.uuid4().hex[:4]}_{safe_reason}.db"
    with _WRITE_LOCK:
        dest_conn = sqlite3.connect(str(dest_path))
        try:
            conn.backup(dest_conn)
            dest_conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
        finally:
            dest_conn.close()
    # Prune oldest snapshots beyond `keep`
    snapshots = sorted(backups_dir.glob("items_*.db"), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in snapshots[keep:]:
        old.unlink(missing_ok=True)
    return dest_path


def list_backups(backups_dir: Path) -> list[dict]:
    if not backups_dir.exists():
        return []
    out = []
    for p in sorted(backups_dir.glob("items_*.db"), key=lambda x: x.stat().st_mtime, reverse=True):
        st = p.stat()
        out.append({
            "filename": p.name,
            "size_bytes": st.st_size,
            "created_at": datetime.fromtimestamp(st.st_mtime, tz=timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        })
    return out


def verify_sqlite_integrity(db_path: Path) -> bool:
    try:
        c = sqlite3.connect(str(db_path))
        try:
            res = c.execute("PRAGMA integrity_check;").fetchone()
            return bool(res and str(res[0]).lower() == "ok")
        finally:
            c.close()
    except sqlite3.Error:
        return False


def get_meta(conn: sqlite3.Connection, key: str, default: str = "") -> str:
    row = conn.execute("SELECT value FROM app_meta WHERE key = ?", (key,)).fetchone()
    return str(row[0]) if row else default


def set_meta(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO app_meta(key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, value),
    )
