"""核对 v0.1.2 样本库升级后旧记录仍可读。仅用于 CI，不调用模型。"""
from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path


def main() -> None:
    db = Path(os.environ["RESTORE_CHECK_DB"])
    conn = sqlite3.connect(db)
    version = conn.execute("SELECT version_num FROM alembic_version").fetchone()
    rows = conn.execute(
        "SELECT id, kind, status, fields, result FROM records ORDER BY created_at"
    ).fetchall()
    assert version == ("0001",), f"alembic_version 不符：{version}"
    assert len(rows) == 1, f"旧记录数量不符：{len(rows)}"
    record_id, kind, status, fields_raw, result_raw = rows[0]
    assert record_id == "legacyv01201"
    assert kind == "restore-check"
    assert status == "partial"
    fields = json.loads(fields_raw)
    result = json.loads(result_raw)
    assert fields["backup_name"] == "legacy-backup.zip"
    assert result["summary"] == "4 个一致，1 个内容变更，1 个缺失，1 个额外文件。"
    assert result["metrics"][1]["value"] == "4"
    conn.close()
    print(json.dumps({
        "db": str(db), "bytes": db.stat().st_size, "alembic_version": version[0],
        "records": len(rows), "record_id": record_id, "status": status,
        "summary": result["summary"],
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
