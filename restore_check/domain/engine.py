"""恢复核验：路径、SHA-256 与一致/缺失/内容变更。"""
from __future__ import annotations

import re
from pathlib import PurePosixPath
from typing import Any

from ._base import DomainError, finish, list_section, rows, table_section

HEX64 = re.compile(r"^[0-9a-f]{64}$")
CONSISTENT = "一致"
MISSING = "缺失"
CHANGED = "内容变更"
EXTRA = "额外"


def normalize_path(raw: str) -> str:
    name = str(raw or "").strip().replace("\\", "/")
    while name.startswith("./"):
        name = name[2:]
    p = PurePosixPath(name)
    if not name or p.is_absolute() or any(part in ("..", "") for part in p.parts):
        raise DomainError(f"路径不安全或不合法：{raw}")
    return p.as_posix()


def parse_manifest(text: str) -> list[dict[str, str]]:
    data = rows(text, ("path", "sha256"), "期望清单")
    out: list[dict[str, str]] = []
    seen: set[str] = set()
    for index, row in enumerate(data, start=2):
        path = normalize_path(row["path"])
        digest = row["sha256"].strip().lower()
        if not HEX64.fullmatch(digest):
            raise DomainError(f"第 {index} 行 sha256 必须是 64 位小写十六进制")
        if path in seen:
            raise DomainError(f"清单路径重复：{path}")
        seen.add(path)
        out.append({"path": path, "sha256": digest})
    if not out:
        raise DomainError("期望清单为空")
    return out


def compare(manifest: list[dict[str, str]], actual: list[dict[str, Any]]) -> dict[str, Any]:
    actual_map = {str(item["path"]): item for item in actual}
    table: list[list[Any]] = []
    issues: list[str] = []
    matched = changed = missing = 0
    for expected in manifest:
        got = actual_map.get(expected["path"])
        if got is None:
            state = MISSING
            missing += 1
            issues.append(f"{expected['path']}：恢复目录没有这个文件")
            actual_hash = ""
        elif str(got["sha256"]).lower() != expected["sha256"]:
            state = CHANGED
            changed += 1
            issues.append(f"{expected['path']}：SHA-256 不一致，文件内容已变更")
            actual_hash = str(got["sha256"])
        else:
            state = CONSISTENT
            matched += 1
            actual_hash = str(got["sha256"])
        table.append([expected["path"], expected["sha256"], actual_hash or "—", got["size"] if got else "—", state])
    manifest_paths = {item["path"] for item in manifest}
    extras = sorted(path for path in actual_map if path not in manifest_paths)
    for path in extras:
        got = actual_map[path]
        table.append([path, "—", str(got["sha256"]), got["size"], EXTRA])
        issues.append(f"{path}：不在期望清单中的额外文件")
    return {
        "table": table,
        "matched": matched,
        "changed": changed,
        "missing": missing,
        "extras": extras,
        "issues": issues,
        "problems": missing + changed + len(extras),
    }


def run(fields: dict[str, Any]) -> dict[str, Any]:
    """文本模式兼容入口：实际哈希来自用户提供，不走文件系统。"""
    manifest = parse_manifest(str(fields.get("manifest", "")))
    actual_rows = rows(str(fields.get("actual", "")), ("path", "sha256"), "实际恢复")
    actual = []
    for row in actual_rows:
        actual.append({"path": normalize_path(row["path"]), "sha256": row["sha256"].strip().lower(),
                       "size": row.get("size", "")})
    result = compare(manifest, actual)
    status = "partial" if result["problems"] else "ok"
    summary = (f"{result['matched']} 个一致，{result['changed']} 个内容变更，"
               f"{result['missing']} 个缺失，{len(result['extras'])} 个额外文件。")
    sections = [
        table_section("逐文件核验", ["路径", "期望 SHA-256", "实际 SHA-256", "字节", "结论"], result["table"]),
        list_section("差异", result["issues"] or ["全部文件一致。"]),
    ]
    metrics = [
        {"label": "文件", "value": str(len({item["path"] for item in actual})), "tone": ""},
        {"label": "一致", "value": str(result["matched"]), "tone": "good"},
        {"label": "内容变更", "value": str(result["changed"]), "tone": "bad" if result["changed"] else "good"},
        {"label": "缺失", "value": str(result["missing"]), "tone": "bad" if result["missing"] else "good"},
        {"label": "额外", "value": str(len(result["extras"])), "tone": "bad" if result["extras"] else "good"},
    ]
    return finish(status, "恢复核验报告", summary, metrics, sections, "恢复核验.csv",
                  ["path", "expected_sha256", "actual_sha256", "size", "status"], result["table"])


__all__ = ["normalize_path", "parse_manifest", "compare", "run", "CONSISTENT", "MISSING", "CHANGED"]
