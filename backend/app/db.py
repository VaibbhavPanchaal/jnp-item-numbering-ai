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
    EQ_PART_REFERENCE_CATALOG,
    EQ_PART_SUB_CATEGORIES,
    FUNCTIONAL_CONCEPTS,
    NONMANUAL_GROUP_SUGGESTIONS,
    OFFICIAL_MASTERS,
    OFFICIAL_SUB_CATEGORIES,
    SEED_TYPE_CODES,
    SYNONYM_GROUPS,
)

# Deterministic namespace for ERP-imported item UUIDs so two PCs importing
# the same Nway ERP export produce identical items.id PKs!
JNP_UUID_NAMESPACE = uuid.UUID("7f3b9a20-4c11-4f88-9b7a-100100100100")

SCHEMA_VERSION = 5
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


class _BufferedCursor:
    """Thread-safe snapshot cursor returned by _LockedConnection.execute()."""

    def __init__(self, rows: list, description, rowcount: int, lastrowid: int | None) -> None:
        self._rows = rows
        self._idx = 0
        self.description = description
        self.rowcount = rowcount
        self.lastrowid = lastrowid

    def fetchone(self):
        if self._idx >= len(self._rows):
            return None
        row = self._rows[self._idx]
        self._idx += 1
        return row

    def fetchmany(self, size: int = 1):
        if size <= 0:
            return []
        end = self._idx + size
        chunk = self._rows[self._idx:end]
        self._idx = min(end, len(self._rows))
        return chunk

    def fetchall(self) -> list:
        if self._idx == 0:
            self._idx = len(self._rows)
            return list(self._rows)
        rest = self._rows[self._idx:]
        self._idx = len(self._rows)
        return rest

    def close(self) -> None:
        pass

    def __iter__(self):
        while self._idx < len(self._rows):
            row = self._rows[self._idx]
            self._idx += 1
            yield row


class _LockedConnection:
    """Serializes all SQLite operations on a shared connection across FastAPI worker threads."""

    def __init__(self, raw: sqlite3.Connection, lock: threading.RLock) -> None:
        self._raw = raw
        self._lock = lock

    def execute(self, sql: str, parameters=()) -> _BufferedCursor:
        with self._lock:
            cur = self._raw.execute(sql, parameters)
            desc = cur.description
            rows = cur.fetchall() if desc is not None else []
            return _BufferedCursor(rows, desc, cur.rowcount, cur.lastrowid)

    def executemany(self, sql: str, seq_of_parameters) -> _BufferedCursor:
        with self._lock:
            cur = self._raw.executemany(sql, seq_of_parameters)
            return _BufferedCursor([], cur.description, cur.rowcount, cur.lastrowid)

    def executescript(self, sql_script: str) -> _BufferedCursor:
        with self._lock:
            cur = self._raw.executescript(sql_script)
            return _BufferedCursor([], cur.description, cur.rowcount, cur.lastrowid)

    def commit(self) -> None:
        with self._lock:
            self._raw.commit()

    def rollback(self) -> None:
        with self._lock:
            self._raw.rollback()

    def backup(self, target, **kwargs) -> None:
        raw_target = getattr(target, "_raw", target)
        with self._lock:
            self._raw.backup(raw_target, **kwargs)

    def close(self) -> None:
        with self._lock:
            self._raw.close()

    def enable_load_extension(self, enabled: bool) -> None:
        with self._lock:
            self._raw.enable_load_extension(enabled)

    def set_trace_callback(self, trace_callback) -> None:
        with self._lock:
            self._raw.set_trace_callback(trace_callback)

    @property
    def total_changes(self) -> int:
        with self._lock:
            return self._raw.total_changes

    @property
    def in_transaction(self) -> bool:
        with self._lock:
            return self._raw.in_transaction

    @property
    def row_factory(self):
        return self._raw.row_factory

    @row_factory.setter
    def row_factory(self, value) -> None:
        with self._lock:
            self._raw.row_factory = value

    def __enter__(self):
        self._lock.acquire()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        try:
            if exc_type is None:
                self._raw.commit()
            else:
                self._raw.rollback()
        finally:
            self._lock.release()


def connect_db(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    raw = sqlite3.connect(str(db_path), timeout=15.0, check_same_thread=False)
    raw.row_factory = sqlite3.Row
    raw.execute("PRAGMA journal_mode = WAL;")
    raw.execute("PRAGMA synchronous = NORMAL;")
    raw.execute("PRAGMA foreign_keys = ON;")
    raw.execute("PRAGMA busy_timeout = 5000;")
    raw.execute("PRAGMA cache_size = -64000;")       # 64 MB page cache
    raw.execute("PRAGMA temp_store = MEMORY;")
    raw.execute("PRAGMA mmap_size = 268435456;")     # 256 MB mmap for fast reads
    _try_load_sqlite_vec(raw)
    return _LockedConnection(raw, threading.RLock())  # type: ignore[return-value]


@contextmanager
def write_tx(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """Thread-safe BEGIN IMMEDIATE transaction for atomic sequence & state updates."""
    lock = getattr(conn, "_lock", _WRITE_LOCK)
    with lock:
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

CREATE TABLE IF NOT EXISTS eq_sub_categories (
    sub_code TEXT PRIMARY KEY,
    excel_name TEXT NOT NULL,
    name TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS eq_part_sequences (
    sub_code TEXT NOT NULL,
    name_code TEXT NOT NULL,
    next_run INTEGER NOT NULL DEFAULT 1,
    PRIMARY KEY (sub_code, name_code)
);

CREATE TABLE IF NOT EXISTS eq_part_reference (
    part_no TEXT PRIMARY KEY,
    part_name TEXT NOT NULL,
    sub_code TEXT NOT NULL,
    name_code TEXT NOT NULL,
    run_no TEXT NOT NULL,
    ref_status TEXT NOT NULL DEFAULT 'DONE',
    sign_off TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT ''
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
    cluster_type TEXT NOT NULL DEFAULT 'EXACT',
    reason TEXT,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS functional_concepts (
    concept_code TEXT PRIMARY KEY,
    label TEXT NOT NULL,
    terms_json TEXT NOT NULL DEFAULT '[]',
    category_hint TEXT NOT NULL DEFAULT '',
    caution_note TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS similarity_dismissals (
    id TEXT PRIMARY KEY,
    pair_key TEXT NOT NULL UNIQUE,
    reason TEXT,
    operator_name TEXT,
    created_at TEXT NOT NULL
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
    part_no_status TEXT NOT NULL DEFAULT 'UNASSIGNED' CHECK(part_no_status IN ('OFFICIAL_11', 'OFFICIAL_EQ_12', 'UNASSIGNED', 'NONMANUAL_11', 'LEGACY_NONSTD', 'OEM_ONLY', 'SYNC_CONFLICT')),
    numbering_scheme TEXT NOT NULL DEFAULT 'GENERAL_11',
    is_placeholder INTEGER NOT NULL DEFAULT 0,
    swapped_short_flag INTEGER NOT NULL DEFAULT 0,
    needs_rename_note INTEGER NOT NULL DEFAULT 0,
    dup_cluster_id TEXT,
    needs_erp_export INTEGER NOT NULL DEFAULT 0,
    erp_sync_status TEXT NOT NULL DEFAULT 'SYNCED',
    erp_checklist_json TEXT NOT NULL DEFAULT '{}',
    erp_added_at TEXT,
    erp_remind_after TEXT,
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
    parent_group_erp,
    item_type_erp,
    brand,
    taxonomy_labels,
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
    WHERE part_no IS NOT NULL AND part_no_status IN ('OFFICIAL_11', 'OFFICIAL_EQ_12') AND record_status = 'ACTIVE';

CREATE INDEX IF NOT EXISTS idx_items_part_no
    ON items(part_no);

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

CREATE INDEX IF NOT EXISTS idx_items_erp_parent_group
    ON items(parent_group_erp, item_group_erp)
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


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, col_ddl: str) -> None:
    cols = {r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_ddl};")


def _fts_has_column(conn: sqlite3.Connection, column: str) -> bool:
    cols = {r[1] for r in conn.execute("PRAGMA table_info(items_fts)").fetchall()}
    return column in cols


def _migrate_items_check_for_eq12(conn: sqlite3.Connection) -> None:
    """Non-destructively rebuild items table only when CHECK constraint lacks OFFICIAL_EQ_12."""
    row = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='items'").fetchone()
    if not row or not row[0] or "OFFICIAL_EQ_12" in str(row[0]):
        return
    # Ensure newer columns exist before reading column intersection
    _ensure_column(conn, "items", "erp_sync_status", "TEXT NOT NULL DEFAULT 'SYNCED'")
    _ensure_column(conn, "items", "erp_checklist_json", "TEXT NOT NULL DEFAULT '{}'")
    _ensure_column(conn, "items", "erp_added_at", "TEXT")
    _ensure_column(conn, "items", "erp_remind_after", "TEXT")
    _ensure_column(conn, "items", "numbering_scheme", "TEXT NOT NULL DEFAULT 'GENERAL_11'")

    existing_cols = [r[1] for r in conn.execute("PRAGMA table_info(items)").fetchall()]
    new_ddl = """
    CREATE TABLE items_new (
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
        part_no_status TEXT NOT NULL DEFAULT 'UNASSIGNED' CHECK(part_no_status IN ('OFFICIAL_11', 'OFFICIAL_EQ_12', 'UNASSIGNED', 'NONMANUAL_11', 'LEGACY_NONSTD', 'OEM_ONLY', 'SYNC_CONFLICT')),
        numbering_scheme TEXT NOT NULL DEFAULT 'GENERAL_11',
        is_placeholder INTEGER NOT NULL DEFAULT 0,
        swapped_short_flag INTEGER NOT NULL DEFAULT 0,
        needs_rename_note INTEGER NOT NULL DEFAULT 0,
        dup_cluster_id TEXT,
        needs_erp_export INTEGER NOT NULL DEFAULT 0,
        erp_sync_status TEXT NOT NULL DEFAULT 'SYNCED',
        erp_checklist_json TEXT NOT NULL DEFAULT '{}',
        erp_added_at TEXT,
        erp_remind_after TEXT,
        is_brand_override INTEGER NOT NULL DEFAULT 0,
        curated_by_user INTEGER NOT NULL DEFAULT 0,
        merged_into_id TEXT,
        part_no_assigned_at TEXT,
        origin_pc_id TEXT,
        updated_at TEXT NOT NULL,
        deleted_at TEXT,
        sync_version INTEGER NOT NULL DEFAULT 1
    );
    """
    conn.execute("PRAGMA foreign_keys = OFF;")
    try:
        conn.execute("DROP TABLE IF EXISTS items_new;")
        conn.execute(new_ddl)
        target_cols = {r[1] for r in conn.execute("PRAGMA table_info(items_new)").fetchall()}
        common = [c for c in existing_cols if c in target_cols]
        col_list = ", ".join(common)
        conn.execute(f"INSERT INTO items_new ({col_list}) SELECT {col_list} FROM items;")
        conn.execute("DROP TABLE items;")
        conn.execute("ALTER TABLE items_new RENAME TO items;")
        conn.execute("DROP INDEX IF EXISTS idx_items_active_part_no;")
        conn.executescript(DDL_STATEMENTS)
    finally:
        conn.execute("PRAGMA foreign_keys = ON;")


def promote_existing_eq12_items(conn: sqlite3.Connection) -> int:
    """Auto-promote OEM_ONLY rows carrying valid EQXX-YYYYY## codes to OFFICIAL_EQ_12."""
    from app.models.jnp_code import EQ_PART_CODE_REGEX, resync_eq_sequences
    from app.models.jnp_taxonomy import EQ_PART_SUB_MAP

    now = utc_now_iso()
    rows = conn.execute(
        """SELECT id, part_no, oem_part_no, legacy_part_no
           FROM items
           WHERE deleted_at IS NULL
             AND part_no_status IN ('OEM_ONLY', 'LEGACY_NONSTD')
             AND (oem_part_no GLOB 'EQ[A-Z][A-Z]-*' OR legacy_part_no GLOB 'EQ[A-Z][A-Z]-*')"""
    ).fetchall()
    promoted = 0
    for r in rows:
        candidate = (r["oem_part_no"] or r["legacy_part_no"] or "").strip().upper()
        if not EQ_PART_CODE_REGEX.fullmatch(candidate):
            continue
        sub = candidate[2:4]
        if sub not in EQ_PART_SUB_MAP:
            continue
        # Guard against collision with an existing active code
        collision = conn.execute(
            """SELECT id FROM items WHERE part_no=? AND part_no_status IN ('OFFICIAL_11', 'OFFICIAL_EQ_12')
               AND record_status='ACTIVE' AND id != ?""",
            (candidate, r["id"]),
        ).fetchone()
        if collision:
            continue
        name5 = candidate[5:10]
        rn = candidate[10:12]
        conn.execute(
            """UPDATE items SET
                part_no=?, oem_part_no=NULL,
                master_code='EQ', group_code=?, type_code=?, spec_code=?, run_no=?,
                part_no_status='OFFICIAL_EQ_12', numbering_scheme='EQ_12',
                part_no_assigned_at=COALESCE(part_no_assigned_at, ?),
                updated_at=?
               WHERE id=?""",
            (candidate, sub, name5[:2], name5, rn, now, now, r["id"]),
        )
        conn.execute(
            """INSERT INTO item_code_history(id, item_id, old_code, new_code, action, reason, operator_name, pc_id, changed_at)
               VALUES (?, ?, ?, ?, 'EQ12_PROMOTE', 'Auto-promoted from OEM_ONLY under JNP Equipment Parts (EQ-12) rules', 'SYSTEM', 'MIGRATION', ?)""",
            (new_uuid(), r["id"], candidate, candidate, now),
        )
        promoted += 1
    if promoted:
        resync_eq_sequences(conn)
    return promoted


def promote_approved_general_items(conn: sqlite3.Connection) -> int:
    """Auto-promote NONMANUAL_11 rows whose (master, group) is now in OFFICIAL_PAIR_MAP."""
    from app.models.jnp_code import JNP_CODE_REGEX, resync_sequences
    from app.models.jnp_taxonomy import OFFICIAL_PAIR_MAP

    now = utc_now_iso()
    rows = conn.execute(
        """SELECT id, legacy_part_no FROM items
           WHERE deleted_at IS NULL AND part_no_status = 'NONMANUAL_11' AND legacy_part_no IS NOT NULL"""
    ).fetchall()
    promoted = 0
    for r in rows:
        code = str(r["legacy_part_no"] or "").strip().upper()
        if not JNP_CODE_REGEX.fullmatch(code):
            continue
        mt, gr, tp, sp, rn = code[:2], code[2:4], code[4:6], code[6:9], code[9:11]
        if (mt, gr) not in OFFICIAL_PAIR_MAP:
            continue
        collision = conn.execute(
            """SELECT id FROM items WHERE part_no=? AND part_no_status IN ('OFFICIAL_11', 'OFFICIAL_EQ_12')
               AND record_status='ACTIVE' AND id != ?""",
            (code, r["id"]),
        ).fetchone()
        if collision:
            continue
        conn.execute(
            """UPDATE items SET
                part_no=?, legacy_part_no=NULL,
                master_code=?, group_code=?, type_code=?, spec_code=?, run_no=?,
                part_no_status='OFFICIAL_11', numbering_scheme='GENERAL_11',
                part_no_assigned_at=COALESCE(part_no_assigned_at, ?),
                updated_at=?
               WHERE id=?""",
            (code, mt, gr, tp, sp, rn, now, now, r["id"]),
        )
        conn.execute(
            """INSERT INTO item_code_history(id, item_id, old_code, new_code, action, reason, operator_name, pc_id, changed_at)
               VALUES (?, ?, ?, ?, 'TAX_V2_PROMOTE', 'Auto-promoted from NONMANUAL_11 under approved live General directory', 'SYSTEM', 'MIGRATION', ?)""",
            (new_uuid(), r["id"], code, code, now),
        )
        promoted += 1
    if promoted:
        resync_sequences(conn)
    return promoted


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(DDL_STATEMENTS)
    # Non-destructive v1 -> v2 -> v3 -> v4 migrations for existing user DBs
    _ensure_column(conn, "duplicate_clusters", "cluster_type", "TEXT NOT NULL DEFAULT 'EXACT'")
    _ensure_column(conn, "duplicate_clusters", "reason", "TEXT")
    _ensure_column(conn, "ai_decisions_log", "similarity_override", "INTEGER NOT NULL DEFAULT 0")
    _ensure_column(conn, "items", "erp_sync_status", "TEXT NOT NULL DEFAULT 'SYNCED'")
    _ensure_column(conn, "items", "erp_checklist_json", "TEXT NOT NULL DEFAULT '{}'")
    _ensure_column(conn, "items", "erp_added_at", "TEXT")
    _ensure_column(conn, "items", "erp_remind_after", "TEXT")
    _ensure_column(conn, "items", "numbering_scheme", "TEXT NOT NULL DEFAULT 'GENERAL_11'")
    _migrate_items_check_for_eq12(conn)
    # Upgrade partial unique index on existing DBs so OFFICIAL_EQ_12 is also enforced
    idx_row = conn.execute("SELECT sql FROM sqlite_master WHERE type='index' AND name='idx_items_active_part_no'").fetchone()
    if idx_row and idx_row[0] and "OFFICIAL_EQ_12" not in str(idx_row[0]):
        conn.execute("DROP INDEX IF EXISTS idx_items_active_part_no;")
        conn.execute(
            """CREATE UNIQUE INDEX idx_items_active_part_no
               ON items(part_no)
               WHERE part_no IS NOT NULL AND part_no_status IN ('OFFICIAL_11', 'OFFICIAL_EQ_12') AND record_status = 'ACTIVE';"""
        )
    # Ensure pre-existing needs_erp_export=1 rows show up as PENDING_ADD / PENDING_UPDATE
    conn.execute(
        """UPDATE items
           SET erp_sync_status = CASE WHEN erp_id IS NULL OR trim(erp_id) = '' THEN 'PENDING_ADD' ELSE 'PENDING_UPDATE' END
           WHERE needs_erp_export = 1 AND erp_sync_status = 'SYNCED' AND deleted_at IS NULL"""
    )
    conn.execute(
        """CREATE INDEX IF NOT EXISTS idx_items_erp_pending
           ON items(erp_sync_status, updated_at)
           WHERE needs_erp_export = 1 AND deleted_at IS NULL;"""
    )
    conn.execute(
        """CREATE INDEX IF NOT EXISTS idx_items_numbering_scheme
           ON items(numbering_scheme, part_no_status)
           WHERE record_status = 'ACTIVE' AND deleted_at IS NULL;"""
    )
    promoted_eq = promote_existing_eq12_items(conn)
    promoted_gen = promote_approved_general_items(conn)

    need_fts_rebuild = False
    if not _fts_has_column(conn, "parent_group_erp"):
        conn.execute("DROP TABLE IF EXISTS items_fts;")
        conn.execute(
            """CREATE VIRTUAL TABLE items_fts USING fts5(
                item_id UNINDEXED,
                part_no,
                legacy_part_no,
                oem_part_no,
                erp_id,
                name,
                standardized_name,
                short_name,
                item_group_erp,
                parent_group_erp,
                item_type_erp,
                brand,
                taxonomy_labels,
                hsn_code,
                ai_caption,
                aliases,
                tokenize = 'porter unicode61 remove_diacritics 2',
                prefix = '2 3 4'
            );"""
        )
        need_fts_rebuild = True

    if is_sqlite_vec_available():
        conn.execute(
            f"CREATE VIRTUAL TABLE IF NOT EXISTS item_text_vec USING vec0(embedding float[{VEC_DIM}]);"
        )
        conn.execute(
            f"CREATE VIRTUAL TABLE IF NOT EXISTS item_image_vec USING vec0(embedding float[{VEC_DIM}]);"
        )
    seed_taxonomy(conn)

    prev_ver = int(get_meta(conn, "schema_version", "0") or "0")
    if need_fts_rebuild or prev_ver < SCHEMA_VERSION or promoted_eq > 0 or promoted_gen > 0:
        rebuild_all_fts(conn)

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
    # Remove obsolete non-manual suggestions for prefixes that are now official
    conn.execute(
        "DELETE FROM nonmanual_group_map WHERE legacy_prefix NOT IN ({})".format(
            ",".join("?" for _ in NONMANUAL_GROUP_SUGGESTIONS)
        ),
        [p[0] for p in NONMANUAL_GROUP_SUGGESTIONS],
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
    for code, label, terms, cat_hint, caution in FUNCTIONAL_CONCEPTS:
        conn.execute(
            """INSERT OR IGNORE INTO functional_concepts(concept_code, label, terms_json, category_hint, caution_note, updated_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (code, label, json.dumps(terms), cat_hint, caution, now),
        )
    conn.executemany(
        """INSERT INTO eq_sub_categories(sub_code, excel_name, name)
           VALUES (?, ?, ?)
           ON CONFLICT(sub_code) DO UPDATE SET excel_name=excluded.excel_name, name=excluded.name""",
        EQ_PART_SUB_CATEGORIES,
    )
    conn.executemany(
        """INSERT INTO eq_part_reference(part_no, part_name, sub_code, name_code, run_no, ref_status, sign_off, note)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT(part_no) DO UPDATE SET
               part_name=excluded.part_name, sub_code=excluded.sub_code,
               name_code=excluded.name_code, run_no=excluded.run_no,
               ref_status=excluded.ref_status, sign_off=excluded.sign_off, note=excluded.note""",
        EQ_PART_REFERENCE_CATALOG,
    )


def _taxonomy_label_maps(conn: sqlite3.Connection) -> tuple[dict[str, str], dict[tuple[str, str], str]]:
    m_map = {r[0]: r[1] for r in conn.execute("SELECT code, name FROM master_categories").fetchall()}
    g_map = {(r[0], r[1]): r[2] for r in conn.execute("SELECT master_code, group_code, name FROM sub_categories").fetchall()}
    return m_map, g_map


def upsert_item_fts(conn: sqlite3.Connection, item_id: str) -> None:
    """Keep items_fts row strictly synchronized with item + taxonomy labels + active aliases."""
    conn.execute("DELETE FROM items_fts WHERE item_id = ?", (item_id,))
    row = conn.execute(
        """SELECT id, part_no, legacy_part_no, oem_part_no, erp_id, name,
                  standardized_name, short_name, master_code, group_code,
                  item_group_erp, parent_group_erp, item_type_erp, brand,
                  hsn_code, ai_caption, record_status, deleted_at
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
    m_map, g_map = _taxonomy_label_maps(conn)
    tax_parts = []
    if row["master_code"]:
        tax_parts.append(row["master_code"])
        if row["master_code"] in m_map:
            tax_parts.append(m_map[row["master_code"]])
    if row["master_code"] and row["group_code"]:
        tax_parts.append(row["group_code"])
        if (row["master_code"], row["group_code"]) in g_map:
            tax_parts.append(g_map[(row["master_code"], row["group_code"])])
    conn.execute(
        """INSERT INTO items_fts(
               item_id, part_no, legacy_part_no, oem_part_no, erp_id, name,
               standardized_name, short_name, item_group_erp, parent_group_erp,
               item_type_erp, brand, taxonomy_labels, hsn_code, ai_caption, aliases
           ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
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
            row["parent_group_erp"] or "",
            row["item_type_erp"] or "",
            row["brand"] or "",
            " ".join(tax_parts),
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
    m_map, g_map = _taxonomy_label_maps(conn)
    rows = conn.execute(
        """SELECT id, part_no, legacy_part_no, oem_part_no, erp_id, name,
                  standardized_name, short_name, master_code, group_code,
                  item_group_erp, parent_group_erp, item_type_erp, brand,
                  hsn_code, ai_caption
           FROM items WHERE record_status = 'ACTIVE' AND deleted_at IS NULL"""
    ).fetchall()

    payload = []
    for r in rows:
        tax_parts = []
        if r["master_code"]:
            tax_parts.append(r["master_code"])
            if r["master_code"] in m_map:
                tax_parts.append(m_map[r["master_code"]])
        if r["master_code"] and r["group_code"]:
            tax_parts.append(r["group_code"])
            if (r["master_code"], r["group_code"]) in g_map:
                tax_parts.append(g_map[(r["master_code"], r["group_code"])])
        payload.append((
            r["id"],
            r["part_no"] or "",
            r["legacy_part_no"] or "",
            r["oem_part_no"] or "",
            r["erp_id"] or "",
            r["name"] or "",
            r["standardized_name"] or "",
            r["short_name"] or "",
            r["item_group_erp"] or "",
            r["parent_group_erp"] or "",
            r["item_type_erp"] or "",
            r["brand"] or "",
            " ".join(tax_parts),
            r["hsn_code"] or "",
            r["ai_caption"] or "",
            alias_map.get(r["id"], ""),
        ))
    conn.executemany(
        """INSERT INTO items_fts(
               item_id, part_no, legacy_part_no, oem_part_no, erp_id, name,
               standardized_name, short_name, item_group_erp, parent_group_erp,
               item_type_erp, brand, taxonomy_labels, hsn_code, ai_caption, aliases
           ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        payload,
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
    lock = getattr(conn, "_lock", _WRITE_LOCK)
    with lock:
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
