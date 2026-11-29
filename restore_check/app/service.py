"""应用用例：在隔离目录恢复 ZIP，按实际文件计算 SHA-256。"""
from __future__ import annotations

import csv
import io
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from restore_check.adapters import archive
from restore_check.domain.engine import compare, parse_manifest, run
from restore_check.domain.reconcile import DomainError

ROOT = Path(__file__).resolve().parents[2]
RESTORE_DIR = ROOT / "data" / "restores"
ARTIFACT_DIR = ROOT / "data" / "artifacts"


def _now() -> str:
    return datetime.now().astimezone().isoformat()


def restore(backup: Path, manifest_text: str, backup_name: str) -> dict[str, Any]:
    record_id = uuid4().hex[:12]
    record_dir = RESTORE_DIR / record_id
    root = record_dir / "root"
    zip_path = ARTIFACT_DIR / f"{record_id}-restored.zip"
    # 清单先校验；清单不合法时连隔离目录都不创建，也不碰此前成功记录。
    manifest = parse_manifest(manifest_text)
    if root.exists():
        raise DomainError("隔离目录已存在，请重试")
    try:
        files = archive.safe_extract(backup, root)
        actual = archive.hash_tree(root)
        if not actual:
            raise DomainError("恢复目录为空")
        result = compare(manifest, actual)
        zip_info = archive.create_zip(root, zip_path)
    except Exception:
        shutil.rmtree(record_dir, ignore_errors=True)
        zip_path.unlink(missing_ok=True)
        raise
    status = "ok" if result["problems"] == 0 else "partial"
    summary = (f"隔离目录恢复 {len(files)} 个文件，按实际字节计算 SHA-256："
               f"{result['matched']} 个一致，{result['changed']} 个内容变更，"
               f"{result['missing']} 个缺失，{len(result['extras'])} 个额外文件。")
    sections = [
        {"heading": "逐文件核验", "type": "table",
         "columns": ["路径", "期望 SHA-256", "实际 SHA-256", "字节", "结论"], "rows": result["table"]},
        {"heading": "差异", "type": "list", "items": result["issues"] or ["全部文件一致。"]},
    ]
    metrics = [
        {"label": "文件", "value": str(len(actual))},
        {"label": "一致", "value": str(result["matched"]), "tone": "good"},
        {"label": "内容变更", "value": str(result["changed"]), "tone": "bad" if result["changed"] else "good"},
        {"label": "缺失", "value": str(result["missing"]), "tone": "bad" if result["missing"] else "good"},
        {"label": "额外", "value": str(len(result["extras"])), "tone": "bad" if result["extras"] else "good"},
    ]
    final_result = {
        "kind": "restore-report",
        "title": "恢复核验报告",
        "summary": summary,
        "status": status,
        "metrics": metrics,
        "sections": sections,
        "scope": ("核验范围：只比较期望清单里的路径与本次隔离目录实际落盘的文件；"
                  "不验证备份来源、加密、业务可用性或未列入清单的外部系统。"),
        "restore": {
            "root": f"data/restores/{record_id}/root",
            "files": actual,
            "source": backup_name,
            "zip_files": zip_info["files"],
            "zip_bytes": zip_info["bytes"],
        },
        "download": f"/app/records/{record_id}/download.zip",
        "artifact": {"name": f"{record_id}-恢复核验.csv", "content": _report_csv(result["table"])},
        "generated_at": _now(),
    }
    return {
        "id": record_id,
        "kind": "restore-check",
        "status": status,
        "created_at": _now(),
        "fields": {"backup_path": str(backup.resolve()), "backup_name": backup_name,
                   "manifest": manifest_text, "restore_root": str(root.resolve()),
                   "artifact_path": str(zip_path.resolve())},
        "result": final_result,
        "summary": summary,
    }


def _report_csv(table: list[list[Any]]) -> str:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["path", "expected_sha256", "actual_sha256", "size", "status"])
    writer.writerows(table)
    return out.getvalue()


def execute(fields: dict[str, Any]) -> dict[str, Any]:
    """文本模式兼容入口（没有上传 ZIP）。真实产品走 restore()。"""
    result = run(fields)
    return {
        "id": uuid4().hex[:12],
        "kind": "restore-check",
        "status": result.get("status", "ok"),
        "created_at": _now(),
        "fields": fields,
        "result": result,
        "summary": result.get("summary", ""),
    }


__all__ = ["execute", "restore", "DomainError", "RESTORE_DIR", "ARTIFACT_DIR"]
