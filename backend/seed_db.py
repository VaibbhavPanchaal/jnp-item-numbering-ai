"""CLI helper to seed data/items.db from an Nway ERP .xls/.xlsx/.csv export."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from app.config import Settings, load_device_config
from app.db import connect_db, init_db
from app.services.erp_import_service import analyze_erp_records, commit_erp_import, parse_erp_bytes


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: uv run python seed_db.py <path-to-item_list.xls>")
        sys.exit(1)
    src = Path(sys.argv[1]).expanduser().resolve()
    if not src.exists():
        print(f"File not found: {src}")
        sys.exit(1)

    settings = Settings()
    cfg = load_device_config(settings)
    conn = connect_db(settings.db_path)
    init_db(conn)

    raw = src.read_bytes()
    records = parse_erp_bytes(src.name, raw)
    preview = analyze_erp_records(records, conn=conn)
    result = commit_erp_import(
        conn,
        records,
        origin_pc_id=cfg["origin_pc_id"],
        backups_dir=settings.backups_dir,
        overwrite_curated=False,
        create_backup=False,
    )
    print(json.dumps({"preview": {k: v for k, v in preview.items() if k != "samples"}, "commit": result}, indent=2))
    conn.close()


if __name__ == "__main__":
    main()
