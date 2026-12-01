"""Record Restore Check v0.1.4 tool-planning branches without a language model.

The planner below is a local deterministic decision class. It only proves that
the history-driven tool loop takes different next steps for a record with
differences and a fully consistent record.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from restore_check.app.review import run_review
from restore_check.domain.engine import run
from restore_check.iface.config import PRODUCT

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "assets" / "evidence"


class DeterministicReview:
    def plan_trace(self, context, history):
        last = history[-1]
        if last["tool"] == "restore_context":
            return {"action": "differences" if context["counts"]["problems"] else "finish",
                    "args": {}, "reason": "按差异数量决定"}
        if last["tool"] == "differences":
            blocking = [item for item in context["differences"] if item["status"] in ("内容变更", "缺失")]
            if blocking:
                return {"action": "file_context", "args": {"path": blocking[0]["path"]},
                        "reason": "读取第一条阻断路径"}
            return {"action": "recovery_basis", "args": {}, "reason": "读取恢复依据"}
        if last["tool"] == "file_context":
            return {"action": "recovery_basis", "args": {}, "reason": "读取恢复依据"}
        return {"action": "finish", "args": {}, "reason": "资料足够"}

    def judge_trace(self, context, history):
        return {
            "severity": "high" if context["counts"]["problems"] else "none",
            "categories": ["内容变更", "缺失", "额外文件"] if context["counts"]["problems"] else ["全部一致"],
            "rationale": ("本次核验有差异，不能直接覆盖生产。" if context["counts"]["problems"]
                          else "清单内路径全部一致。"),
            "citations": [],
            "uncertainties": [],
        }

    def explain_trace(self, context, history, judgment):
        return {"summary": "按工具返回解释。", "points": [], "citations": [], "uncertainty": ""}

    def generate_memo(self, context, history, judgment, explanation):
        return {"title": "恢复核验处置备忘录（草稿）", "body": "按核验结果处置。", "citations": []}

    def propose_fields(self, text):
        return {"fields": {}}

    def test_connection(self):
        return None


def _sample_record():
    result = run(PRODUCT["sample"])
    return {"id": "sample-restore", "fields": {"backup_name": "restore-backup.zip"}, "result": result}


def _clean_record():
    digest = "a" * 64
    return {
        "id": "clean-restore",
        "fields": {"backup_name": "clean.zip"},
        "result": {
            "title": "恢复核验报告",
            "summary": "1 个文件一致。",
            "status": "ok",
            "metrics": [{"label": "文件", "value": "1"}, {"label": "一致", "value": "1"}],
            "sections": [{"type": "table", "columns": ["路径", "期望", "实际", "字节", "结论"],
                          "rows": [["a.txt", digest, digest, "3", "一致"]]}],
            "scope": "只比较清单内路径。",
        },
    }


def _view(record):
    review = run_review(record, DeterministicReview(), model_label="deterministic-local")
    return {
        "record_id": record["id"],
        "counts": review["counts"],
        "tools": [step["tool"] for step in review["tool_trace"]],
        "stop_reason": review["stop_reason"],
        "memo_has_pending": "待核实" in review["memo"]["body"],
        "summary": review["summary"],
    }


def main() -> dict:
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    out = {
        "version": "v0.1.4",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "note": "local deterministic decision class; not a language model",
        "with_differences": _view(_sample_record()),
        "clean": _view(_clean_record()),
    }
    (EVIDENCE / "restore-check-v0.1.4-plan-branches.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return out


if __name__ == "__main__":
    print(json.dumps(main(), ensure_ascii=False, indent=2))
