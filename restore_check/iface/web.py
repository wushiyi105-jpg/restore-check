"""FastAPI + Jinja 页面装配。"""
from __future__ import annotations

import csv
import io
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from restore_check.adapters import archive
from restore_check.adapters.db import RevisionConflict, init_db, store
from restore_check.adapters.model_api import OpenAICompatibleClient
from restore_check.app import review_task, service
from restore_check.app.assistant import generate_draft
from restore_check.app.review import ReviewError, review_markdown
from restore_check.app.service import execute
from restore_check.domain.reconcile import DomainError
from restore_check.iface.config import PRODUCT
from restore_check.iface.settings_store import SettingsError, SettingsStore
from restore_check.ports.model_client import ModelClient, ModelError

ROOT = Path(__file__).resolve().parents[2]
SETTINGS_PATH = Path(os.getenv("RESTORE_CHECK_SETTINGS", str(ROOT / "data" / "settings.json")))
SLUG = PRODUCT.get("slug") or PRODUCT.get("repo") or "restore-check"
KIND = PRODUCT.get("kind") or SLUG
UPLOAD_DIR = ROOT / "data" / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
settings_store = SettingsStore(SETTINGS_PATH)
TEMPLATES = Jinja2Templates(directory=str(ROOT / "templates"))
TEMPLATES.env.globals["config_fingerprint"] = (
    lambda: review_task.config_fingerprint(settings_store.ai_config() or {})
)
TEMPLATES.env.globals["current_destination"] = lambda: review_task.destination_label(settings_store.ai_config() or {})
TEMPLATES.env.globals["current_model"] = lambda: (settings_store.ai_config() or {}).get("model", "")
TEMPLATES.env.globals["p"] = PRODUCT
try:
    _dist_version = __import__("importlib.metadata", fromlist=["version"]).version
    PRODUCT["version"] = _dist_version(PRODUCT.get("slug") or PRODUCT["name"].lower())
except Exception:
    pass
MAX_ZIP = 50 * 1024 * 1024
MAX_MANIFEST = 5 * 1024 * 1024

app = FastAPI(title=PRODUCT["name"])
app.mount("/static", StaticFiles(directory=str(ROOT / "static")), name="static")
init_db()


def load_settings() -> dict[str, Any]:
    return settings_store.read()


def save_settings(display_name: str, unit: str) -> None:
    settings_store.save_profile(display_name, unit)


def build_model_client(config: dict[str, str]) -> ModelClient:
    return OpenAICompatibleClient(
        config["base_url"],
        config["model"],
        config["api_key"],
        ROOT / "prompts" / f"{SLUG}_extract.md",
    )


def _review_view(request: Request, rec: dict[str, Any] | None, review: dict[str, Any] | None,
                 error: str = "", saved: bool = False, status_code: int = 200) -> HTMLResponse:
    return TEMPLATES.TemplateResponse(request, "review.html", {
        "rec": rec,
        "review": review,
        "ai": settings_store.ai_view(),
        "error": error,
        "saved": saved,
    }, status_code=status_code)


def _save_draft(text: str) -> dict[str, Any]:
    config = settings_store.ai_config()
    if config is None:
        raise SettingsError("尚未保存完整的 Base URL、模型名和 Key")
    draft = generate_draft(text, build_model_client(config), PRODUCT["fields"], config["model"])
    draft_id = uuid4().hex[:12]
    store.save("assistant-draft", "draft", draft["fields"], draft, draft_id)
    draft["draft_id"] = draft_id
    return draft


@app.get("/", response_class=HTMLResponse)
def landing(request: Request):
    sample = execute(PRODUCT["sample"])["result"]
    return TEMPLATES.TemplateResponse(request, "landing.html", {"sample": sample})


@app.get("/app", response_class=HTMLResponse)
def workbench(request: Request):
    draft = None
    vals: dict[str, str] = {}
    draft_id = request.query_params.get("draft")
    if draft_id:
        rec = store.get(draft_id)
        if rec and rec["kind"] == "assistant-draft":
            draft = rec
            vals = rec["fields"]
    return TEMPLATES.TemplateResponse(request, "index.html", {
        "values": vals, "records": store.list("restore-check", 6), "draft": draft, "error": None,
    })


async def _read_manifest(upload: UploadFile | None) -> str:
    if upload is None or not getattr(upload, "filename", ""):
        raise DomainError("请上传期望清单 CSV")
    name = Path(upload.filename or "manifest.csv").name
    if not name.lower().endswith(".csv"):
        raise DomainError("期望清单必须是 .csv")
    raw = await upload.read()
    if len(raw) > MAX_MANIFEST:
        raise DomainError("期望清单超过 5 MB 限制")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise DomainError("期望清单不是 UTF-8 文本") from exc
    if not text.strip():
        raise DomainError("期望清单为空")
    return text


async def _save_zip(upload: UploadFile | None) -> tuple[Path, str]:
    if upload is None or not getattr(upload, "filename", ""):
        raise DomainError("请上传备份 ZIP")
    name = Path(upload.filename or "backup.zip").name
    if not name.lower().endswith(".zip"):
        raise DomainError("只接受 .zip 备份文件")
    raw = await upload.read()
    if len(raw) > MAX_ZIP:
        raise DomainError("ZIP 超过 50 MB 限制")
    if raw[:2] != b"PK":
        raise DomainError("文件头不是 ZIP")
    target = UPLOAD_DIR / f"{uuid4().hex[:12]}.zip"
    target.write_bytes(raw)
    try:
        archive.inspect_zip(target)
    except Exception as exc:
        target.unlink(missing_ok=True)
        raise DomainError(f"ZIP 无法恢复：{exc}") from exc
    return target, name


@app.post("/app/run")
async def run_product(request: Request,
                      backup: UploadFile | None = File(None, alias="backup"),
                      manifest: UploadFile | None = File(None, alias="manifest")):
    zip_path: Path | None = None
    try:
        # 先校验清单，再落 ZIP；清单不合法时不会产生上传文件或恢复目录。
        manifest_text = await _read_manifest(manifest)
        zip_path, zip_name = await _save_zip(backup)
        data = service.restore(zip_path, manifest_text, zip_name)
        store.save("restore-check", data["status"], data["fields"], data["result"], data["id"])
    except (DomainError, archive.ArchiveError) as exc:
        if zip_path is not None:
            zip_path.unlink(missing_ok=True)
        return TEMPLATES.TemplateResponse(request, "index.html", {
            "values": {}, "records": store.list("restore-check", 6), "draft": None, "error": str(exc),
        }, status_code=400)
    return RedirectResponse(f"/app/records/{data['id']}", status_code=303)


@app.get("/app/records", response_class=HTMLResponse)
def record_list(request: Request):
    return TEMPLATES.TemplateResponse(request, "list.html", {"records": store.list("restore-check", 40)})


@app.get("/app/records/{record_id}.md", response_class=PlainTextResponse)
def export_md(record_id: str):
    rec = store.get(record_id)
    if rec is None:
        return PlainTextResponse("记录不存在", status_code=404)
    return PlainTextResponse(_markdown(rec), media_type="text/markdown; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="{record_id}.md"'})


@app.get("/app/records/{record_id}.csv", response_class=PlainTextResponse)
def export_csv(record_id: str):
    rec = store.get(record_id)
    if rec is None:
        return PlainTextResponse("记录不存在", status_code=404)
    content = rec["result"].get("artifact", {}).get("content", "")
    if not content:
        rows = [{"label": m["label"], "value": m["value"]} for m in rec["result"].get("metrics", [])]
        out = io.StringIO()
        w = csv.DictWriter(out, fieldnames=["label", "value"])
        w.writeheader()
        w.writerows(rows)
        content = out.getvalue()
    return PlainTextResponse(content, media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="{record_id}.csv"'})


@app.get("/app/records/{record_id}/download.zip")
def download_zip(record_id: str):
    rec = store.get(record_id)
    if rec is None or rec["result"].get("kind") != "restore-report":
        return PlainTextResponse("恢复副本不存在", status_code=404)
    path = Path(rec["fields"].get("artifact_path", ""))
    if not path.is_file():
        return PlainTextResponse("恢复副本文件已丢失", status_code=404)
    return FileResponse(path, media_type="application/zip", filename="restored-files.zip")


@app.get("/files/{path:path}")
def serve_file(path: str):
    base = (ROOT / "data").resolve()
    target = (base / path).resolve()
    if not target.is_relative_to(base) or not target.is_file():
        return PlainTextResponse("文件不存在", status_code=404)
    return FileResponse(target)


@app.get("/app/records/{record_id}/review", response_class=HTMLResponse)
def review_page(request: Request, record_id: str):
    rec = store.get(record_id)
    if rec is None or rec["result"].get("kind") != "restore-report":
        return PlainTextResponse("恢复记录不存在", status_code=404)
    return _review_view(request, rec, None)


@app.post("/app/records/{record_id}/review")
def review_run(request: Request, record_id: str, confirm_send: str = Form(""), config_fingerprint: str = Form("")):
    rec = store.get(record_id)
    if rec is None or rec["result"].get("kind") != "restore-report":
        return PlainTextResponse("恢复记录不存在", status_code=404)
    if confirm_send != "1":
        return _review_view(request, rec, None, error="请先勾选确认发送范围，再让模型复核。", status_code=400)
    config = settings_store.ai_config()
    if config is None or config_fingerprint != review_task.config_fingerprint(config):
        return PlainTextResponse("确认页已过期；请重新打开确认页后再发送。", status_code=409)
    if config is None:
        return _review_view(
            request, rec, None,
            error="尚未保存完整的 Base URL、模型名和 Key；请先到模型设置，或继续手工核对。",
        )
    try:
        token = str(rec.get("created_at") or record_id)
        state = review_task.new_task(rec, config, f"review:{record_id}:{token}", token)
        state, _created = review_task.create_task(state)
        if state["status"] != "done":
            state = _drive_task(state, rec, config)
        if state["status"] != "done":
            return RedirectResponse(f"/app/review-tasks/{state['task_id']}", status_code=303)
        return RedirectResponse(f"/app/reviews/{_save_completed_review(state)}", status_code=303)
    except (ModelError, ReviewError, SettingsError) as exc:
        message = exc.message if isinstance(exc, ModelError) else str(exc)
        return _review_view(request, rec, None, error=message, status_code=400)


def _drive_task(state: dict[str, Any], rec: dict[str, Any], config: dict[str, str]) -> dict[str, Any]:
    def save(st: dict[str, Any], expected: int) -> None:
        review_task.save_task(st, expected)

    state = review_task.drive(state, rec, build_model_client(config), config, save)
    if state["status"] == "done" and not state.get("review_id"):
        _save_completed_review(state)
        return state
    expected = int(state["version"])
    state["version"] = expected + 1
    review_task.save_task(state, expected)
    return state


def _save_completed_review(state: dict[str, Any]) -> str:
    if state.get("review_id"):
        return str(state["review_id"])
    review = dict(state.get("result") or {})
    review_id = f"review-{state['task_id']}"
    store.save(
        "restore-review", "draft",
        {"source_record_id": state["run_id"], "revision": 1},
        review, review_id,
    )
    expected = int(state["version"])
    state["version"] = expected + 1
    state["review_id"] = review_id
    review_task.save_task(state, expected)
    return review_id


@app.get("/app/review-tasks/{task_id}", response_class=HTMLResponse)
def review_task_page(request: Request, task_id: str):
    state = review_task.get_task(task_id)
    if state is None:
        return PlainTextResponse("复核任务不存在", status_code=404)
    return TEMPLATES.TemplateResponse(request, "review_task.html", {"task": state})


@app.post("/app/review-tasks/{task_id}/advance")
def review_task_advance(task_id: str):
    state = review_task.get_task(task_id)
    if state is None:
        return RedirectResponse("/app/records", status_code=303)
    rec = store.get(str(state["run_id"]))
    config = settings_store.ai_config()
    if rec is None or config is None:
        return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)
    if state["status"] == "done":
        return RedirectResponse(f"/app/reviews/{_save_completed_review(state)}", status_code=303)
    if state["status"] in ("paused", "failed"):
        try:
            review_task.resume_task(state)
        except review_task.TaskConflict:
            pass
        state = review_task.get_task(task_id) or state
    try:
        state = _drive_task(state, rec, config)
    except review_task.TaskConflict:
        state = review_task.get_task(task_id) or state
    if state["status"] == "done":
        return RedirectResponse(f"/app/reviews/{_save_completed_review(state)}", status_code=303)
    return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)


@app.post("/app/review-tasks/{task_id}/cancel")
def review_task_cancel(task_id: str):
    state = review_task.get_task(task_id)
    if state is not None and state["status"] in ("running", "paused", "failed"):
        try:
            review_task.cancel_task(state, int(state["version"]))
        except review_task.TaskConflict:
            pass
    return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)


@app.post("/app/review-tasks/{task_id}/reconfirm")
def review_task_reconfirm(task_id: str, config_fingerprint: str = Form("")):
    state = review_task.get_task(task_id)
    if state is None:
        return RedirectResponse("/app/records", status_code=303)
    config = settings_store.ai_config()
    if config is None:
        return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)
    if state["status"] != "config_changed":
        return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)
    if config_fingerprint != review_task.config_fingerprint(config):
        return PlainTextResponse("确认页已过期；请重新打开任务页后再确认。", status_code=409)
    expected = int(state["version"])
    state["version"] = expected + 1
    state["status"] = "running"
    state["config_fingerprint"] = review_task.config_fingerprint(config)
    state["destination"] = review_task.destination_label(config)
    state["model_label"] = config["model"]
    state["deadline_at"] = (datetime.now(timezone.utc) + review_task.TASK_TTL).isoformat()
    state["last_error"] = ""
    review_task.save_task(state, expected)
    return RedirectResponse(f"/app/review-tasks/{task_id}", status_code=303)


@app.post("/app/review-tasks/{task_id}/resume")
def review_task_resume(task_id: str):
    state = review_task.get_task(task_id)
    if state is not None:
        try:
            review_task.resume_task(state)
        except review_task.TaskConflict:
            pass
    return review_task_advance(task_id)


@app.get("/app/reviews/{review_id}.md", response_class=PlainTextResponse)
def review_export_md(review_id: str):
    review = store.get(review_id)
    if review is None or review["kind"] != "restore-review":
        return PlainTextResponse("AI 复核记录不存在", status_code=404)
    return PlainTextResponse(review_markdown(review), media_type="text/markdown; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="{review_id}.md"'})


@app.get("/app/reviews/{review_id}", response_class=HTMLResponse)
def review_detail(request: Request, review_id: str, saved: int = 0):
    review = store.get(review_id)
    if review is None or review["kind"] != "restore-review":
        return PlainTextResponse("AI 复核记录不存在", status_code=404)
    rec = store.get(str(review["result"].get("source_record_id", "")))
    if rec is None:
        return PlainTextResponse("原恢复记录不存在", status_code=404)
    return _review_view(request, rec, review, saved=bool(saved))


@app.post("/app/reviews/{review_id}/memo")
def review_save_memo(request: Request, review_id: str, memo_body: str = Form(""), expected_revision: int = Form(...)):
    review = store.get(review_id)
    if review is None or review["kind"] != "restore-review":
        return PlainTextResponse("AI 复核记录不存在", status_code=404)
    body = memo_body.strip()
    if not body:
        return PlainTextResponse("恢复备忘录不能为空", status_code=400)
    result = review["result"]
    result["memo"]["body"] = body[:6000]
    result["memo"]["edited_at"] = datetime.now(timezone.utc).isoformat()
    result["revision"] = int(result.get("revision", 1)) + 1
    try:
        store.update(review_id, expected_revision, "draft", review["fields"], result)
    except RevisionConflict as exc:
        current = store.get(review_id)
        if current is None or current["kind"] != "restore-review":
            return PlainTextResponse("AI 复核记录不存在", status_code=404)
        rec = store.get(str(current["result"].get("source_record_id", "")))
        if rec is None:
            return PlainTextResponse("原恢复记录不存在", status_code=404)
        # 不覆盖已保存版本；把本次编辑挂回当前 revision，用户可直接再次保存。
        current["result"]["memo"]["body"] = body[:6000]
        return _review_view(
            request, rec, current,
            error=f"{exc}；你刚才的编辑已保留，可直接再次保存。",
            status_code=409,
        )
    return RedirectResponse(f"/app/reviews/{review_id}?saved=1", status_code=303)


@app.get("/app/records/{record_id}", response_class=HTMLResponse)
def record_detail(request: Request, record_id: str):
    rec = store.get(record_id)
    if rec is None:
        return PlainTextResponse("记录不存在", status_code=404)
    template = "restore_record.html" if rec["result"].get("kind") == "restore-report" else "record.html"
    return TEMPLATES.TemplateResponse(request, template, {"rec": rec})


def _markdown(rec: dict[str, Any]) -> str:
    lines = [f"# {rec['result']['title']}", "", rec["result"]["summary"], ""]
    for m in rec["result"].get("metrics", []):
        lines.append(f"- **{m['label']}**：{m['value']}")
    for section in rec["result"].get("sections", []):
        lines += ["", f"## {section['heading']}"]
        if section.get("type") == "table":
            lines.append("| " + " | ".join(section["columns"]) + " |")
            lines.append("| " + " | ".join("---" for _ in section["columns"]) + " |")
            for row in section["rows"]:
                lines.append("| " + " | ".join(str(v) for v in row) + " |")
        elif section.get("type") == "list":
            for item in section.get("items", []):
                lines.append(f"- {item}")
        else:
            lines.append(section.get("text", ""))
    return "\n".join(lines) + "\n"


@app.get("/app/assistant")
def assistant_page(request: Request):
    return TEMPLATES.TemplateResponse(request, "assistant.html", {"p": PRODUCT, "ai": settings_store.ai_view(), "text": "", "proposal": None, "draft_id": "", "error": ""})


@app.post("/app/assistant")
def assistant_run(request: Request, text: str = Form("")):
    ai = settings_store.ai_view()
    try:
        draft = _save_draft(text)
    except SettingsError as exc:
        return TEMPLATES.TemplateResponse(request, "assistant.html", {"p": PRODUCT, "ai": ai, "text": text, "proposal": None, "draft_id": "", "error": str(exc)})
    except ModelError as exc:
        return TEMPLATES.TemplateResponse(request, "assistant.html", {"p": PRODUCT, "ai": ai, "text": text, "proposal": None, "draft_id": "", "error": exc.message})
    return TEMPLATES.TemplateResponse(request, "assistant.html", {"p": PRODUCT, "ai": ai, "text": text, "proposal": draft, "draft_id": draft["draft_id"], "error": ""})


@app.get("/app/me", response_class=HTMLResponse)
def me(request: Request):
    return TEMPLATES.TemplateResponse(request, "me.html", {"settings": load_settings()})


@app.get("/app/settings")
def settings_page(request: Request):
    return TEMPLATES.TemplateResponse(request, "settings.html", {"p": PRODUCT, "settings": load_settings(), "ai": settings_store.ai_view()})


@app.post("/app/settings")
def save_profile(display_name: str = Form("本机用户"), unit: str = Form("件")):
    save_settings(display_name, unit)
    return RedirectResponse("/app/settings", status_code=303)


@app.get("/app/settings/ai")
def ai_settings_page(request: Request, saved: int = 0):
    return TEMPLATES.TemplateResponse(request, "settings_ai.html", {"p": PRODUCT, "ai": settings_store.ai_view(), "error": "", "saved": bool(saved)})


@app.post("/app/settings/ai")
def save_ai(base_url: str = Form(""), model: str = Form(""), api_key: str = Form("")):
    settings_store.save_ai(base_url, model, api_key)
    return RedirectResponse("/app/settings/ai?saved=1", status_code=303)


@app.post("/app/settings/ai/test")
def test_ai(request: Request):
    config = settings_store.ai_config()
    if config is None:
        return TEMPLATES.TemplateResponse(request, "settings_ai.html", {"p": PRODUCT, "ai": settings_store.ai_view(), "error": "先保存 Base URL、模型名和 Key，再测试", "saved": False})
    try:
        build_model_client(config).test_connection()
    except (ModelError, SettingsError) as exc:
        message = exc.message if isinstance(exc, ModelError) else str(exc)
        settings_store.mark_test(False, message)
        return TEMPLATES.TemplateResponse(request, "settings_ai.html", {"p": PRODUCT, "ai": settings_store.ai_view(), "error": message, "saved": False})
    settings_store.mark_test(True)
    return RedirectResponse("/app/settings/ai?saved=1", status_code=303)


@app.post("/app/settings/ai/delete-key")
def delete_ai_key():
    settings_store.delete_key()
    return RedirectResponse("/app/settings/ai?saved=1", status_code=303)


@app.get("/help", response_class=HTMLResponse)
def help_page(request: Request):
    return TEMPLATES.TemplateResponse(request, "help.html", {})


