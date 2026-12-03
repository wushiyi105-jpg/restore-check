from __future__ import annotations

import copy
import json
import re
from pathlib import Path

from fastapi.testclient import TestClient

from restore_check.adapters.db import RevisionConflict
from restore_check.app import service
from restore_check.app.review import build_context, run_review
from restore_check.iface import web
from restore_check.iface.settings_store import SettingsStore


def _fp() -> str:
    from restore_check.iface import web
    return web.review_task.config_fingerprint(web.settings_store.ai_config() or {})

ROOT = Path(__file__).resolve().parents[1]


class MemoryStore:
    def __init__(self) -> None:
        self.rows: dict[str, dict] = {}

    def save(self, kind, status, fields, result, record_id):
        self.rows[record_id] = {
            "id": record_id,
            "kind": kind,
            "status": status,
            "fields": copy.deepcopy(fields),
            "result": copy.deepcopy(result),
            "created_at": "2026-12-02T00:00:00+00:00",
        }
        return record_id

    def get(self, record_id):
        row = self.rows.get(record_id)
        return copy.deepcopy(row) if row else None

    def update(self, record_id, expected_revision, status, fields, result):
        row = self.rows.get(record_id)
        if row is None:
            raise KeyError(record_id)
        current = int(row["fields"].get("revision", 0))
        if current != expected_revision:
            raise RevisionConflict(current)
        next_fields = dict(fields)
        next_fields["revision"] = current + 1
        row["fields"] = next_fields
        row["status"] = status
        row["result"] = copy.deepcopy(result)
        return current + 1

    def list(self, kind, limit=20):
        return [
            {
                "id": row["id"],
                "status": row["status"],
                "summary": row["result"].get("summary", ""),
                "created_at": row["created_at"],
            }
            for row in self.rows.values()
            if row["kind"] == kind
        ][:limit]


class FakeReviewModel:
    def plan_trace(self, context, history):
        last = history[-1]
        if last["tool"] == "restore_context":
            return {
                "action": "differences" if context["counts"]["problems"] else "finish",
                "args": {},
                "reason": "按差异数量决定",
            }
        if last["tool"] == "differences":
            blocking = [item for item in context["differences"] if item["status"] in ("内容变更", "缺失")]
            if blocking:
                return {"action": "file_context", "args": {"path": blocking[0]["path"]}, "reason": "读取第一条阻断路径"}
            return {"action": "recovery_basis", "args": {}, "reason": "读取恢复依据"}
        if last["tool"] == "file_context":
            return {"action": "recovery_basis", "args": {}, "reason": "读取恢复依据"}
        return {"action": "finish", "args": {}, "reason": "资料足够"}

    def judge_trace(self, context, history):
        return {
            "severity": "high",
            "categories": ["内容变更", "缺失", "额外文件"],
            "rationale": "本次核验有 1 个内容变更、1 个缺失和 1 个额外文件，不能直接覆盖生产。",
            "citations": [
                {"source": "metric:内容变更", "label": "内容变更"},
                {"source": "file:config/settings.json.status", "label": "路径结论"},
                {"source": "tool:2", "label": "差异工具"},
            ],
            "uncertainties": ["额外文件来源待确认"],
        }

    def explain_trace(self, context, history, judgment):
        return {
            "summary": "清单内文件没有全部一致，先处理阻断路径，再做目标环境验证。",
            "points": ["缺失的 LICENSE 必须补齐。", "额外 notes/private.txt 先留在隔离目录。"],
            "citations": [
                {"source": "metric:缺失", "label": "缺失"},
                {"source": "file:LICENSE.status", "label": "缺失路径"},
                {"source": "tool:3", "label": "单文件工具"},
            ],
            "uncertainty": "",
        }

    def generate_memo(self, context, history, judgment, explanation):
        if context["counts"]["problems"]:
            body = (
                "一、核验对象：restore-backup.zip，本次隔离目录逐文件核验。\n"
                "二、结果：6 个路径中 4 个一致，1 个内容变更，1 个缺失，1 个额外。\n"
                "三、阻断：config/settings.json 内容变更，LICENSE 缺失，不能直接覆盖生产目录。\n"
                "四、处置建议：从原始备份重新恢复阻断路径，补齐 LICENSE，额外文件先留在隔离目录。\n"
                "五、待核实：额外文件来源、业务启动验证和备份来源。"
            )
        else:
            body = (
                "一、核验对象：clean.zip，本次隔离目录逐文件核验。\n"
                "二、结果：1 个路径全部一致。\n"
                "三、建议：进入目标环境做启动和关键读写验证，再决定切换。"
            )
        return {
            "title": "恢复核验处置备忘录（草稿）",
            "body": body,
            "citations": [
                {"source": "metric:缺失", "label": "缺失"},
                {"source": "file:config/settings.json.status", "label": "内容变更"},
            ],
        }

    def propose_fields(self, text):
        return {"fields": {}}

    def test_connection(self):
        return None


def _record() -> dict:
    data = service.restore(
        ROOT / "static/samples/restore-backup.zip",
        (ROOT / "static/samples/restore-manifest.csv").read_text("utf-8"),
        "restore-backup.zip",
    )
    data["id"] = "rec-ai-test"
    data["fields"]["revision"] = 1
    return data


def _clean_record() -> dict:
    digest = "a" * 64
    return {
        "id": "rec-clean",
        "fields": {"backup_name": "clean.zip", "revision": 1},
        "result": {
            "kind": "restore-report",
            "title": "恢复核验报告",
            "summary": "1 个文件一致。",
            "status": "ok",
            "metrics": [{"label": "文件", "value": "1"}, {"label": "一致", "value": "1"}],
            "sections": [
                {
                    "type": "table",
                    "columns": ["路径", "期望", "实际", "字节", "结论"],
                    "rows": [["a.txt", digest, digest, "3", "一致"]],
                }
            ],
            "scope": "只比较清单内路径。",
            "restore": {"files": [{"path": "a.txt", "sha256": digest, "size": 3}]},
        },
    }


def test_build_context_counts_and_excludes_restore_root():
    context = build_context(_record())
    assert context["counts"] == {
        "path_count": 7,
        "matched": 4,
        "changed": 1,
        "missing": 1,
        "extra": 1,
        "problems": 3,
    }
    assert context["differences"][0]["path"] == "config/settings.json"
    dumped = json.dumps(context, ensure_ascii=False)
    assert "data/restores" not in dumped
    assert "backup_path" not in dumped


def test_run_review_uses_tool_results_and_injects_pending_notice():
    review = run_review(_record(), FakeReviewModel(), model_label="fake")
    assert review["counts"]["problems"] == 3
    assert [step["tool"] for step in review["tool_trace"]] == [
        "restore_context",
        "differences",
        "file_context",
        "recovery_basis",
        "finish",
    ]
    assert review["judgment"]["severity"] == "high"
    assert any(item["source"] == "file:config/settings.json.status" for item in review["judgment"]["citations"])
    assert "待核实" in review["memo"]["body"]
    assert "业务可用性" in review["judgment"]["uncertainties"][-1]


def test_clean_record_finishes_after_context_without_pending_notice():
    review = run_review(_clean_record(), FakeReviewModel(), model_label="fake")
    assert [step["tool"] for step in review["tool_trace"]] == ["restore_context", "finish"]
    assert review["counts"]["problems"] == 0
    assert "待核实：" not in review["memo"]["body"]
    assert "核验边界" in review["memo"]["body"]


def test_review_page_save_conflict_and_markdown(tmp_path, monkeypatch):
    store = MemoryStore()
    settings = SettingsStore(tmp_path / "settings.json")
    settings.save_ai("https://example.com/v1", "fake-model", "sk-test-1234")
    monkeypatch.setattr(web, "store", store)
    monkeypatch.setattr(web, "settings_store", settings)
    monkeypatch.setattr(web, "build_model_client", lambda config: FakeReviewModel())
    record = _record()
    store.save("restore-check", "partial", record["fields"], record["result"], record["id"])
    client = TestClient(web.app)

    consent = client.get("/app/records/rec-ai-test/review")
    assert consent.status_code == 200
    assert "复核前确认" in consent.text

    response = client.post("/app/records/rec-ai-test/review", data={"confirm_send": "1", "config_fingerprint": _fp()}, follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"].startswith("/app/reviews/")
    review_id = response.headers["location"].rsplit("/", 1)[-1]

    page = client.get(f"/app/reviews/{review_id}")
    assert page.status_code == 200
    assert "高风险" in page.text
    assert "工具轨迹" in page.text
    assert "恢复处置备忘录" in page.text
    assert page.text.count('class="review-table trace"') == 1
    assert len(re.findall(r"<tr", page.text)) >= 6

    body = "人工复核：先隔离 config/settings.json，再补齐 LICENSE。"
    saved = client.post(
        f"/app/reviews/{review_id}/memo",
        data={
            "memo_body": body,
            "expected_revision": "1",
        },
        follow_redirects=False,
    )
    assert saved.status_code == 303
    page = client.get(f"/app/reviews/{review_id}?saved=1")
    assert "恢复备忘录已保存" in page.text
    assert body in page.text

    stale = client.post(
        f"/app/reviews/{review_id}/memo",
        data={
            "memo_body": "旧页面这次编辑不能丢。",
            "expected_revision": "1",
        },
        follow_redirects=False,
    )
    assert stale.status_code == 409
    assert "旧页面这次编辑不能丢" in stale.text
    assert "可直接再次保存" in stale.text
    assert 'name="expected_revision" value="2"' in stale.text

    recovered = client.post(
        f"/app/reviews/{review_id}/memo",
        data={
            "memo_body": "旧页面这次编辑不能丢。",
            "expected_revision": "2",
        },
        follow_redirects=False,
    )
    assert recovered.status_code == 303

    exported = client.get(f"/app/reviews/{review_id}.md")
    assert exported.status_code == 200
    assert "旧页面这次编辑不能丢" in exported.text
    assert "file:config/settings.json.status" in exported.text


class FeedbackModel(FakeReviewModel):
    """同一次恢复核验里按上一步工具的真实返回值改选动作。"""

    def plan_trace(self, context, history):
        last = history[-1]
        if last["tool"] == "restore_context":
            return {"action": "differences", "args": {}, "reason": "先读差异路径"}
        if last["tool"] == "differences":
            if last.get("error"):
                return {"action": "finish", "args": {}, "reason": "差异路径读取失败，停止并请人工确认"}
            items = last.get("result", {}).get("items") or []
            if items:
                return {
                    "action": "file_context",
                    "args": {"path": items[0]["path"]},
                    "reason": "读到差异，核对第一个路径",
                }
            return {"action": "recovery_basis", "args": {}, "reason": "工具返回无差异，改看恢复依据"}
        return {"action": "finish", "args": {}, "reason": "资料足够"}


def test_same_planner_branches_on_controlled_tool_result(monkeypatch):
    import restore_check.app.review as review_mod

    record = _record()
    real = review_mod.execute_tool
    mode = {"value": "dirty"}

    def controlled(name, args, context):
        if name == "differences":
            if mode["value"] == "error":
                raise review_mod.ReviewError("差异路径暂时不可读")
            if mode["value"] == "clean":
                return {"items": [], "count": 0, "by_status": {}, "summary": "没有差异路径，清单内文件全部一致"}
        return real(name, args, context)

    monkeypatch.setattr(review_mod, "execute_tool", controlled)
    model = FeedbackModel()

    dirty = run_review(record, model, model_label="fake-model")
    assert dirty["tool_trace"][1]["tool"] == "differences"
    assert dirty["tool_trace"][2]["tool"] == "file_context"
    assert dirty["tool_trace"][2]["args"]["path"] == dirty["tool_trace"][1]["result"]["items"][0]["path"]

    mode["value"] = "clean"
    clean = run_review(record, model, model_label="fake-model")
    assert clean["tool_trace"][1]["result"]["count"] == 0
    assert clean["tool_trace"][2]["tool"] == "recovery_basis"

    mode["value"] = "error"
    failed = run_review(record, model, model_label="fake-model")
    assert "不可读" in failed["tool_trace"][1]["error"]
    assert failed["tool_trace"][2]["tool"] == "finish"
    assert "读取失败" in failed["tool_trace"][2]["summary"]
