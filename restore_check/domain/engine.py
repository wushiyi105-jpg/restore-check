"""恢复核验：路径、SHA-256 与缺失/不符。"""
from __future__ import annotations

from typing import Any

from ._base import DomainError, finish, list_section, rows, table_section


def run(fields: dict[str, Any]) -> dict[str, Any]:
    manifest = rows(str(fields.get("manifest", "")), ("path", "sha256"), "期望清单")
    actual = rows(str(fields.get("actual", "")), ("path", "sha256"), "实际恢复")
    if not manifest:
        raise DomainError("期望清单为空")
    actual_map = {r["path"]: r["sha256"] for r in actual}
    out, issues = [], []
    for m in manifest:
        got = actual_map.get(m["path"])
        if got is None:
            state = "缺失"
            issues.append(f"{m['path']}：恢复目录没有这个文件")
        elif got != m["sha256"]:
            state = "内容不符"
            issues.append(f"{m['path']}：SHA-256 不一致")
        else:
            state = "一致"
        out.append([m["path"], m["sha256"], got or "—", state])
    extras = [p for p in actual_map if p not in {m["path"] for m in manifest}]
    status = "partial" if issues else "ok"
    summary = f"{len(manifest) - len(issues)} 个文件一致，{len(issues)} 个问题，{len(extras)} 个额外文件。"
    sections = [table_section("逐文件核验", ["路径", "期望", "实测", "结论"], out),
                list_section("差异", issues or ["全部一致。"])]
    return finish(status, "恢复核验报告", summary,
                  [{"label": "文件", "value": str(len(manifest))}, {"label": "一致", "value": str(len(manifest) - len(issues))},
                   {"label": "问题", "value": str(len(issues)), "tone": "bad" if issues else "good"}],
                  sections, "恢复核验.csv", ["path", "expected", "actual", "status"], out)
