"""Local OpenAI-compatible test double for Restore Check UI evidence only.

It is NOT a language model. It exercises the real HTTP adapter, tool planning,
judgment, explanation, memo save and revision-conflict paths without a key.
"""
from __future__ import annotations

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def _review_response(system: str, payload: dict) -> dict | None:
    if "Restore Check 恢复复核规划器" in system:
        history = payload.get("history") or []
        context = payload.get("context") or {}
        last = history[-1] if history else {}
        if last.get("tool") == "restore_context":
            problems = int(((last.get("result") or {}).get("counts") or {}).get("problems", 0))
            action = "differences" if problems else "finish"
        elif last.get("tool") == "differences":
            blocking = [
                item for item in context.get("differences", [])
                if item.get("status") in ("内容变更", "缺失")
            ]
            action = "file_context" if blocking else "recovery_basis"
        elif last.get("tool") == "file_context":
            action = "recovery_basis"
        else:
            action = "finish"
        args = {}
        if action == "file_context":
            blocking = [
                item for item in context.get("differences", [])
                if item.get("status") in ("内容变更", "缺失")
            ]
            args = {"path": blocking[0]["path"]} if blocking else {}
        return {"action": action, "args": args, "reason": f"根据 {last.get('tool')} 的真实返回继续"}
    if "Restore Check 恢复影响判断" in system:
        context = payload.get("context") or {}
        counts = context.get("counts") or {}
        blocking = [
            item for item in context.get("differences", [])
            if item.get("status") in ("内容变更", "缺失")
        ]
        source = f"file:{blocking[0]['path']}.status" if blocking else "metric:文件"
        return {
            "severity": "high" if counts.get("changed") or counts.get("missing") else "medium",
            "categories": ["内容变更", "缺失", "额外文件"],
            "rationale": (
                f"共核对 {counts.get('path_count', 0)} 个路径，{counts.get('changed', 0)} 个内容变更、"
                f"{counts.get('missing', 0)} 个缺失、{counts.get('extra', 0)} 个额外；不能直接覆盖生产目录。"
            ),
            "citations": [
                {"source": "metric:内容变更", "label": "内容变更"},
                {"source": source, "label": "阻断路径"},
                {"source": "tool:2", "label": "差异工具"},
            ],
            "uncertainties": ["额外文件来源待确认", "未验证备份来源、加密、权限或业务可用性"],
        }
    if "Restore Check 恢复结果解释" in system:
        context = payload.get("context") or {}
        counts = context.get("counts") or {}
        missing = next((item["path"] for item in context.get("differences", []) if item["status"] == "缺失"), "缺失路径")
        extra = next((item["path"] for item in context.get("differences", []) if item["status"] == "额外"), "额外文件")
        return {
            "summary": "本次核验没有全部通过；先处理阻断路径，再做目标环境验证。",
            "points": [
                f"共 {counts.get('path_count', 0)} 个路径：{counts.get('matched', 0)} 个一致，"
                f"{counts.get('changed', 0)} 个内容变更，{counts.get('missing', 0)} 个缺失，"
                f"{counts.get('extra', 0)} 个额外。",
                f"缺失路径 {missing} 必须补齐；额外文件 {extra} 先留在隔离目录。",
            ],
            "citations": [
                {"source": "metric:缺失", "label": "缺失"},
                {"source": f"file:{missing}.status", "label": "缺失路径"},
                {"source": "tool:3", "label": "单文件工具"},
            ],
            "uncertainty": "",
        }
    if "Restore Check 恢复处置备忘录" in system:
        context = payload.get("context") or {}
        counts = context.get("counts") or {}
        changed = next((item["path"] for item in context.get("differences", []) if item["status"] == "内容变更"), "内容变更路径")
        missing = next((item["path"] for item in context.get("differences", []) if item["status"] == "缺失"), "缺失路径")
        extra = next((item["path"] for item in context.get("differences", []) if item["status"] == "额外"), "额外文件")
        return {
            "title": "恢复核验处置备忘录（草稿）",
            "body": (
                f"一、核验对象：{((context.get('source') or {}).get('backup') or '备份 ZIP')}，"
                f"记录 {context.get('record_id', '')}。\n"
                f"二、结果：共核对 {counts.get('path_count', 0)} 个路径，{counts.get('matched', 0)} 个一致，"
                f"{counts.get('changed', 0)} 个内容变更，{counts.get('missing', 0)} 个缺失，"
                f"{counts.get('extra', 0)} 个额外。\n"
                f"三、阻断：{changed} 内容变更，{missing} 缺失；未确认前不要覆盖生产目录。\n"
                f"四、处置建议：从原始备份重恢复阻断路径，补齐 {missing}；{extra} 先留在隔离目录。\n"
                "五、待核实：额外文件来源、业务启动验证和备份来源。"
            ),
            "citations": [
                {"source": "metric:缺失", "label": "缺失"},
                {"source": "file:config/settings.json.status", "label": "内容变更"},
            ],
        }
    return None


class Handler(BaseHTTPRequestHandler):
    server_version = "RestoreCheckLocalStub/0.0"
    log_path: Path | None = None

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw.decode("utf-8"))
            messages = payload.get("messages") or []
            system = next((m.get("content", "") for m in messages if m.get("role") == "system"), "")
            user = next((m.get("content", "") for m in reversed(messages) if m.get("role") == "user"), "")
        except (json.JSONDecodeError, AttributeError):
            self.send_error(400, "bad json")
            return
        if "只回复 ok" in user:
            content = "ok"
        else:
            try:
                review = _review_response(system, json.loads(user))
            except (json.JSONDecodeError, AttributeError):
                review = None
            content = json.dumps(
                review if review is not None else {"fields": {}, "missing": [], "notes": []},
                ensure_ascii=False,
            )
        body = json.dumps({"choices": [{"message": {"content": content}}]}, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        if self.log_path:
            with self.log_path.open("a", encoding="utf-8") as out:
                out.write(json.dumps({"user": user, "returned": json.loads(content)}, ensure_ascii=False) + "\n")

    def log_message(self, format: str, *args: object) -> None:
        return


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8799)
    parser.add_argument("--log", default="")
    args = parser.parse_args()
    Handler.log_path = Path(args.log) if args.log else None
    if Handler.log_path:
        Handler.log_path.parent.mkdir(parents=True, exist_ok=True)
        Handler.log_path.write_text("", encoding="utf-8")
    ThreadingHTTPServer(("127.0.0.1", args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
