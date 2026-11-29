"""生成 v0.1.2 样本库 fixture（仅含合成记录，不含用户数据）。"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "tests" / "fixtures" / "restore-check-v012.db"


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.unlink(missing_ok=True)
    conn = sqlite3.connect(OUT)
    conn.executescript(
        """
        CREATE TABLE records (
            id VARCHAR(24) NOT NULL PRIMARY KEY,
            kind VARCHAR(48) NOT NULL,
            status VARCHAR(16) NOT NULL,
            fields JSON NOT NULL,
            result JSON NOT NULL,
            created_at DATETIME NOT NULL,
            updated_at DATETIME NOT NULL
        );
        CREATE INDEX ix_records_kind ON records (kind);
        CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL PRIMARY KEY);
        """
    )
    result = {
        "kind": "restore-report",
        "title": "恢复核验报告",
        "summary": "4 个一致，1 个内容变更，1 个缺失，1 个额外文件。",
        "status": "partial",
        "metrics": [
            {"label": "文件", "value": "6"},
            {"label": "一致", "value": "4", "tone": "good"},
            {"label": "内容变更", "value": "1", "tone": "bad"},
            {"label": "缺失", "value": "1", "tone": "bad"},
            {"label": "额外", "value": "1", "tone": "bad"},
        ],
        "sections": [],
        "restore": {"root": "data/restores/legacyv01201/root", "files": [],
                    "source": "legacy-backup.zip", "zip_files": 6, "zip_bytes": 815},
        "download": "/app/records/legacyv01201/download.zip",
        "artifact": {"name": "legacyv01201-恢复核验.csv",
                     "content": "path,expected_sha256,actual_sha256,size,status\n"},
        "generated_at": "2026-11-28T21:00:00+00:00",
    }
    fields = {"backup_name": "legacy-backup.zip",
              "restore_root": "data/restores/legacyv01201/root",
              "artifact_path": "data/artifacts/legacyv01201-restored.zip",
              "manifest": "path,sha256\napp/main.py," + "a" * 64 + "\n"}
    conn.execute(
        "INSERT INTO records VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            "legacyv01201", "restore-check", "partial",
            json.dumps(fields, ensure_ascii=False), json.dumps(result, ensure_ascii=False),
            "2026-11-28 21:00:00+00:00", "2026-11-28 21:00:00+00:00",
        ),
    )
    conn.execute("INSERT INTO alembic_version VALUES ('0001')")
    conn.commit()
    conn.close()
    print(f"written {OUT} bytes={OUT.stat().st_size}")


if __name__ == "__main__":
    main()
