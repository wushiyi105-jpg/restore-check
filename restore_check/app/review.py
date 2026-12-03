"""AI 恢复复核：判断、解释、恢复备忘录，以及读取工具结果的有限规划。

模型只读应用层整理过的核验摘要、差异路径、哈希和指标。文件数量、一致/变更/
缺失/额外由领域层计算；工具不接受任意文件路径、目录、网络地址或未登记动作。
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Callable, Literal

from pydantic import BaseModel, Field, ValidationError

from restore_check.ports.model_client import ModelClient, ModelError

MAX_STEPS = 5
MAX_TEXT = 6000
LIMITS = "只核验清单内路径与本次隔离目录实际字节，不验证备份来源、加密、权限、数据库一致性或业务可用性。"
ALLOWED_TOOLS = {
    "restore_context": "读取本次恢复的状态、文件数、一致/变更/缺失/额外和指标；无参数。",
    "differences": "读取本次核验的差异路径、期望/实际 SHA-256、字节和结论；无参数。",
    "file_context": "读取一条已核验路径的期望/实际 SHA-256、字节和结论；参数只能是本次表中的 path。",
    "recovery_basis": "按领域层结果汇总阻断路径、额外文件和恢复建议；无参数。",
}


class ReviewError(ValueError):
    """用户可读的复核失败；页面保留原记录并给重试/手工处理入口。"""


class Citation(BaseModel):
    source: str = Field(default="", max_length=120)
    label: str = Field(default="", max_length=160)
    value: str = Field(default="", max_length=240)


class Judgment(BaseModel):
    severity: Literal["none", "low", "medium", "high"]
    categories: list[str] = Field(default_factory=list, max_length=8)
    rationale: str = Field(min_length=1, max_length=2000)
    citations: list[Citation] = Field(default_factory=list, max_length=12)
    uncertainties: list[str] = Field(default_factory=list, max_length=8)


class Explanation(BaseModel):
    summary: str = Field(min_length=1, max_length=2000)
    points: list[str] = Field(default_factory=list, max_length=8)
    citations: list[Citation] = Field(default_factory=list, max_length=12)
    uncertainty: str = Field(default="", max_length=600)


class Memo(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    body: str = Field(min_length=1, max_length=MAX_TEXT)
    citations: list[Citation] = Field(default_factory=list, max_length=12)


class PlanDecision(BaseModel):
    action: str = Field(min_length=1, max_length=40)
    args: dict[str, Any] = Field(default_factory=dict)
    reason: str = Field(default="", max_length=600)


def _text(value: Any, limit: int = 240) -> str:
    return str(value if value is not None else "")[:limit]


def _table(result: dict[str, Any]) -> list[list[Any]]:
    for section in result.get("sections", []):
        if section.get("type") == "table" and section.get("columns"):
            return list(section.get("rows", []))
    return []


def _file_rows(result: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for row in _table(result):
        if len(row) < 5:
            continue
        rows.append(
            {
                "path": _text(row[0], 500),
                "expected_sha256": _text(row[1], 80),
                "actual_sha256": _text(row[2], 80),
                "size": _text(row[3], 40),
                "status": _text(row[4], 20),
            }
        )
    return rows


def _counts(files: list[dict[str, Any]]) -> dict[str, int]:
    matched = sum(1 for item in files if item["status"] == "一致")
    changed = sum(1 for item in files if item["status"] == "内容变更")
    missing = sum(1 for item in files if item["status"] == "缺失")
    extra = sum(1 for item in files if item["status"] == "额外")
    return {
        "path_count": len(files),
        "matched": matched,
        "changed": changed,
        "missing": missing,
        "extra": extra,
        "problems": changed + missing + extra,
    }


def build_context(record: dict[str, Any], *, include_notes: bool = False) -> dict[str, Any]:
    """只发送复核所需的业务字段；恢复目录、上传原文件、Key 和设置不进模型。"""
    result = record.get("result") or {}
    fields = record.get("fields") or {}
    files = _file_rows(result)
    counts = _counts(files)
    differences = [item for item in files if item["status"] != "一致"]
    metrics = [
        {"label": _text(item.get("label"), 40), "value": _text(item.get("value"), 80)}
        for item in result.get("metrics", [])
    ]
    return {
        "record_id": _text(record.get("id"), 40),
        "title": _text(result.get("title", "恢复核验"), 160),
        "status": _text(result.get("status"), 20),
        "status_label": "需处理" if result.get("status") != "ok" else "全部一致",
        "summary": _text(result.get("summary"), 2000),
        "scope": _text(result.get("scope"), 1000),
        "source": {
            "backup": _text(fields.get("backup_name", "备份 ZIP"), 240),
            "manifest": "期望清单 CSV",
        },
        "files": files,
        "differences": differences,
        "metrics": metrics,
        "counts": counts,
        "allowed_tools": ALLOWED_TOOLS,
        "limits": LIMITS,
        "notes_included": include_notes,
    }


def _tool_restore_context(context: dict[str, Any]) -> dict[str, Any]:
    counts = context["counts"]
    return {
        "summary": context["summary"],
        "status": context["status"],
        "status_label": context["status_label"],
        "source": context["source"],
        "counts": counts,
        "metrics": context["metrics"],
        "scope": context["scope"],
        "quick_summary": (
            f"共核对 {counts['path_count']} 个路径：{counts['matched']} 个一致，"
            f"{counts['changed']} 个内容变更，{counts['missing']} 个缺失，"
            f"{counts['extra']} 个额外。"
        ),
    }


def _tool_differences(context: dict[str, Any]) -> dict[str, Any]:
    items = context["differences"]
    by_status: dict[str, int] = {}
    for item in items:
        by_status[item["status"]] = by_status.get(item["status"], 0) + 1
    return {
        "items": items,
        "count": len(items),
        "by_status": by_status,
        "summary": f"{len(items)} 个差异路径" if items else "没有差异路径，清单内文件全部一致",
    }


def _tool_file_context(context: dict[str, Any], args: dict[str, Any]) -> dict[str, Any]:
    if set(args) - {"path"}:
        raise ReviewError("file_context 只接受 path 参数")
    path = _text(args.get("path"), 500).strip()
    if not path:
        raise ReviewError("file_context 需要本次核验表中的 path")
    item = next((row for row in context["files"] if row["path"] == path), None)
    if item is None:
        raise ReviewError("路径不在本次核验表中，不能读取任意文件")
    meanings = {
        "一致": "路径存在，实际字节的 SHA-256 与清单一致。",
        "内容变更": "路径存在，但实际字节的 SHA-256 与清单不一致。",
        "缺失": "清单要求这个路径，但恢复目录没有落盘这个文件。",
        "额外": "恢复目录存在这个文件，但它不在期望清单中。",
    }
    return {
        "path": item["path"],
        "status": item["status"],
        "expected_sha256": item["expected_sha256"],
        "actual_sha256": item["actual_sha256"],
        "size": item["size"],
        "meaning": meanings.get(item["status"], "本次核验表中的一条路径。"),
        "summary": f"{item['path']}：{item['status']}",
    }


def _tool_recovery_basis(context: dict[str, Any]) -> dict[str, Any]:
    counts = context["counts"]
    blocking = [item for item in context["differences"] if item["status"] in ("内容变更", "缺失")]
    extra = [item for item in context["differences"] if item["status"] == "额外"]
    actions: list[str] = []
    if counts["changed"]:
        actions.append("对内容变更路径从原始备份重新恢复，或由负责人确认变更是有意为之；确认前不要覆盖生产目录。")
    if counts["missing"]:
        actions.append("补齐缺失文件后重新解压并重算 SHA-256；缺失未补齐前不要宣称恢复完整。")
    if counts["extra"]:
        actions.append("确认额外文件来源，先留在隔离目录；不要直接放回生产目录。")
    if not counts["problems"]:
        actions.append("清单内路径全部一致；仍建议在目标环境做启动、登录和关键读写验证后再切换。")
    return {
        "safe_to_restore": counts["problems"] == 0,
        "blocking_paths": blocking,
        "extra_paths": extra,
        "actions": actions,
        "limits": LIMITS,
        "summary": (
            f"未通过全部一致检查：{counts['changed']} 个内容变更、{counts['missing']} 个缺失、"
            f"{counts['extra']} 个额外；不建议直接覆盖生产。"
            if counts["problems"]
            else f"清单内 {counts['path_count']} 个路径全部一致；可进入目标环境验证。"
        ),
        "note": "一致/变更/缺失/额外由领域层按本次隔离目录实际字节计算；模型只解释和起草建议。",
    }


def execute_tool(name: str, args: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    if name not in ALLOWED_TOOLS:
        raise ReviewError(f"未登记的工具：{name}")
    if not isinstance(args, dict):
        raise ReviewError("工具参数必须是对象")
    if name != "file_context" and args:
        raise ReviewError(f"{name} 不接受参数")
    if name == "restore_context":
        return _tool_restore_context(context)
    if name == "differences":
        return _tool_differences(context)
    if name == "file_context":
        return _tool_file_context(context, args)
    if name == "recovery_basis":
        return _tool_recovery_basis(context)
    raise ReviewError(f"未登记的工具：{name}")


def _resolve_source(
    context: dict[str, Any],
    history: list[dict[str, Any]],
    source: str,
) -> tuple[str, str] | None:
    source = source.strip()
    if source == "summary":
        return "核验摘要", context["summary"]
    if source.startswith("metric:"):
        label = source.split(":", 1)[1]
        metric = next((item for item in context["metrics"] if item["label"] == label), None)
        if metric is None:
            return None
        return f"指标 · {label}", metric["value"]
    if source.startswith("file:"):
        rest = source.split(":", 1)[1]
        if "." not in rest:
            return None
        path, field = rest.rsplit(".", 1)
        item = next((row for row in context["files"] if row["path"] == path), None)
        if item is None or field not in item:
            return None
        return f"文件 {path} · {field}", str(item[field])
    if source.startswith("tool:"):
        try:
            step_no = int(source.split(":", 1)[1])
        except ValueError:
            return None
        step = next((item for item in history if int(item.get("step", 0)) == step_no), None)
        if step is None or step.get("error"):
            return None
        return f"工具 {step['tool']} 第 {step_no} 步", str(step.get("summary") or "")[:200]
    return None


def _normalize_citations(
    context: dict[str, Any],
    history: list[dict[str, Any]],
    raw: list[Citation],
) -> tuple[list[dict[str, str]], list[str]]:
    citations: list[dict[str, str]] = []
    dropped: list[str] = []
    seen: set[str] = set()
    for citation in raw:
        source = citation.source.strip()
        if not source or source in seen:
            continue
        resolved = _resolve_source(context, history, source)
        if resolved is None:
            dropped.append(source)
            continue
        label, value = resolved
        citations.append({"source": source, "label": label, "value": value})
        seen.add(source)
    return citations, dropped


SEVERITY_RANK = {"none": 0, "low": 1, "medium": 2, "high": 3}


def _parse_judgment(
    payload: dict[str, Any],
    context: dict[str, Any],
    history: list[dict[str, Any]],
) -> dict[str, Any]:
    try:
        judgment = Judgment.model_validate(payload)
    except ValidationError as exc:
        raise ReviewError(f"模型判断字段不符合约定：{exc.errors()[0].get('msg', '校验失败')}") from None
    citations, dropped = _normalize_citations(context, history, judgment.citations)
    counts = context["counts"]
    floor = "high" if counts["changed"] or counts["missing"] else ("medium" if counts["extra"] else "none")
    severity: str = judgment.severity
    if counts["problems"] and SEVERITY_RANK[severity] < SEVERITY_RANK[floor]:
        severity = floor
    uncertainties = [str(item)[:400] for item in judgment.uncertainties] + [f"来源未定位：{item}" for item in dropped]
    if counts["problems"]:
        note = (
            f"本次核验有 {counts['changed']} 个内容变更、{counts['missing']} 个缺失、"
            f"{counts['extra']} 个额外，未通过全部一致检查"
        )
        if not any("全部一致" in item or "差异" in item for item in uncertainties):
            uncertainties.append(note)
    if not any("业务可用性" in item or "备份来源" in item for item in uncertainties):
        uncertainties.append(LIMITS)
    return {
        "severity": severity,
        "categories": [str(item)[:60] for item in judgment.categories],
        "rationale": judgment.rationale,
        "citations": citations,
        "uncertainties": uncertainties,
    }


def _parse_explanation(
    payload: dict[str, Any],
    context: dict[str, Any],
    history: list[dict[str, Any]],
) -> dict[str, Any]:
    try:
        explanation = Explanation.model_validate(payload)
    except ValidationError as exc:
        raise ReviewError(f"模型解释字段不符合约定：{exc.errors()[0].get('msg', '校验失败')}") from None
    citations, dropped = _normalize_citations(context, history, explanation.citations)
    counts = context["counts"]
    fact = (
        f"领域层结果：共核对 {counts['path_count']} 个路径，{counts['matched']} 个一致，"
        f"{counts['changed']} 个内容变更，{counts['missing']} 个缺失，{counts['extra']} 个额外。"
    )
    points = [fact] + [str(item)[:500] for item in explanation.points]
    uncertainty = explanation.uncertainty
    if dropped:
        uncertainty = (uncertainty + "；" if uncertainty else "") + f"来源未定位：{', '.join(dropped)}"
    if not uncertainty:
        uncertainty = LIMITS
    return {
        "summary": explanation.summary,
        "points": points,
        "citations": citations,
        "uncertainty": uncertainty,
    }


def _parse_memo(
    payload: dict[str, Any],
    context: dict[str, Any],
    history: list[dict[str, Any]],
) -> dict[str, Any]:
    try:
        memo = Memo.model_validate(payload)
    except ValidationError as exc:
        raise ReviewError(f"模型生成字段不符合约定：{exc.errors()[0].get('msg', '校验失败')}") from None
    citations, dropped = _normalize_citations(context, history, memo.citations)
    body = memo.body.strip()
    if not body:
        raise ReviewError("模型没有生成可保存的恢复备忘录")
    counts = context["counts"]
    pending_notice = ""
    if counts["problems"]:
        pending_notice = (
            f"待核实：本次仍有 {counts['changed']} 个内容变更、{counts['missing']} 个缺失、"
            f"{counts['extra']} 个额外；未确认前不要覆盖生产目录。"
        )
        if pending_notice not in body:
            body = (body[: MAX_TEXT - len(pending_notice) - 2].rstrip() + "\n\n" + pending_notice).strip()
    boundary = f"核验边界：{LIMITS}"
    if boundary not in body:
        body = (body[: MAX_TEXT - len(boundary) - 2].rstrip() + "\n\n" + boundary).strip()
    return {
        "title": memo.title,
        "body": body,
        "citations": citations,
        "dropped_sources": dropped,
        "pending_notice": pending_notice,
        "saved_at": "",
        "edited_at": "",
    }


def run_review(
    record: dict[str, Any],
    client: ModelClient,
    model_label: str = "",
    *,
    include_notes: bool = False,
    tool_executor: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    tool_call = tool_executor or execute_tool

    context = build_context(record, include_notes=include_notes)
    first = tool_call("restore_context", {}, context)
    history: list[dict[str, Any]] = [
        {
            "step": 1,
            "tool": "restore_context",
            "args": {},
            "summary": first["quick_summary"],
            "result": first,
        }
    ]
    stop_reason = "step_limit"
    for step_no in range(2, MAX_STEPS + 1):
        try:
            raw = client.plan_trace(context, history)
            decision = PlanDecision.model_validate(raw)
        except ModelError:
            raise
        except ValidationError:
            stop_reason = "invalid_action"
            break
        if decision.action == "finish":
            stop_reason = "finished"
            history.append(
                {
                    "step": step_no,
                    "tool": "finish",
                    "args": {},
                    "summary": decision.reason or "模型判断资料已足够，结束规划",
                    "result": {},
                }
            )
            break
        key = (decision.action, json.dumps(decision.args, ensure_ascii=False, sort_keys=True))
        if any(
            item["tool"] == decision.action
            and json.dumps(item.get("args", {}), ensure_ascii=False, sort_keys=True) == key[1]
            for item in history
        ):
            stop_reason = "duplicate_action"
            history.append(
                {
                    "step": step_no,
                    "tool": decision.action,
                    "args": decision.args,
                    "error": "重复调用同一工具和参数，已停止",
                    "summary": "重复动作，已停止",
                }
            )
            break
        try:
            tool_result = tool_call(decision.action, decision.args, context)
        except ReviewError as exc:
            stop_reason = "tool_error"
            history.append(
                {
                    "step": step_no,
                    "tool": decision.action,
                    "args": decision.args,
                    "error": str(exc),
                    "summary": f"工具失败：{exc}",
                }
            )
            continue
        history.append(
            {
                "step": step_no,
                "tool": decision.action,
                "args": decision.args,
                "summary": str(tool_result.get("summary") or "工具返回结果"),
                "result": tool_result,
            }
        )
        stop_reason = "max_steps"
    if stop_reason == "step_limit":
        stop_reason = "max_steps"

    judgment = _parse_judgment(client.judge_trace(context, history), context, history)
    explanation = _parse_explanation(client.explain_trace(context, history, judgment), context, history)
    memo = _parse_memo(client.generate_memo(context, history, judgment, explanation), context, history)
    severity_label = {
        "none": "无风险",
        "low": "低风险",
        "medium": "中风险",
        "high": "高风险",
    }.get(judgment["severity"], judgment["severity"])
    counts = context["counts"]
    return {
        "mode": "restore-review",
        "source_record_id": context["record_id"],
        "source": context["source"],
        "title": f"恢复复核 · {context['source']['backup']}",
        "status": context["status"],
        "status_label": context["status_label"],
        "revision": 1,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "model_label": model_label,
        "sent_scope": {
            "include_notes": include_notes,
            "fields": "记录 ID、备份文件名、核验摘要、指标、差异路径、期望/实际 SHA-256、字节和工具返回",
            "excluded": "恢复目录绝对路径、上传原文件、文件内容、模型 Key、设置和原始表单",
        },
        "judgment": judgment,
        "explanation": explanation,
        "memo": memo,
        "tool_trace": history,
        "stop_reason": stop_reason,
        "severity_label": severity_label,
        "counts": counts,
        "summary": f"{severity_label} · {judgment['rationale'][:80]}",
    }


def review_markdown(review: dict[str, Any]) -> str:
    result = review.get("result") or {}
    memo = result.get("memo") or {}
    judgment = result.get("judgment") or {}
    explanation = result.get("explanation") or {}
    lines = [
        f"# {memo.get('title', '恢复核验处置备忘录')}",
        "",
        f"- 源记录：{result.get('source_record_id', '')}",
        f"- 备份：{(result.get('source') or {}).get('backup', '')}",
        f"- 判断：{result.get('severity_label', '')}",
        f"- 核验状态：{result.get('status_label', '')}",
        "",
        "## 判断",
        "",
        str(judgment.get("rationale", "")),
        "",
    ]
    for item in judgment.get("uncertainties", []):
        lines.append(f"- 待核实：{item}")
    lines += ["", "### 判断引用", ""]
    for item in judgment.get("citations", []):
        lines.append(f"- `{item['source']}` · {item['label']}：{item['value']}")
    lines += ["", "## 解释", "", str(explanation.get("summary", "")), ""]
    for item in explanation.get("points", []):
        lines.append(f"- {item}")
    if explanation.get("uncertainty"):
        lines += ["", f"待核实：{explanation['uncertainty']}"]
    lines += ["", "## 工具轨迹", "", "| 步 | 工具 | 返回摘要 | 错误 |", "| --- | --- | --- | --- |"]
    for step in result.get("tool_trace", []):
        lines.append(
            f"| {step.get('step', '')} | `{step.get('tool', '')}` | "
            f"{str(step.get('summary', '')).replace('|', '/')} | {str(step.get('error', '') or '').replace('|', '/')} |"
        )
    lines += ["", "## 恢复处置备忘录", "", str(memo.get("body", "")), ""]
    if memo.get("edited_at"):
        lines.append(f"最后编辑：{memo['edited_at']}")
    return "\n".join(lines).rstrip() + "\n"


__all__ = [
    "ALLOWED_TOOLS",
    "Citation",
    "Explanation",
    "Judgment",
    "Memo",
    "PlanDecision",
    "ReviewError",
    "build_context",
    "execute_tool",
    "review_markdown",
    "run_review",
]
