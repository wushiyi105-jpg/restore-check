import hashlib
import json
import zipfile
from pathlib import Path

import pytest

from restore_check.adapters.archive import safe_extract
from restore_check.domain.engine import parse_manifest, run
from restore_check.domain.reconcile import DomainError
from restore_check.iface.config import PRODUCT


def _zip(tmp_path, files: dict[str, bytes]) -> Path:
    path = tmp_path / "backup.zip"
    with zipfile.ZipFile(path, "w") as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return path


def test_sample_reports_consistent_changed_missing_and_extra():
    result = run(PRODUCT["sample"])
    assert result["status"] == "partial"
    text = json.dumps(result, ensure_ascii=False)
    assert "4 个一致" in text
    assert "1 个内容变更" in text
    assert "1 个缺失" in text
    assert "1 个额外文件" in text
    assert result["metrics"][1]["value"] == "4"


def test_manifest_rejects_bad_hash_and_path_traversal():
    with pytest.raises(DomainError, match="64 位"):
        parse_manifest("path,sha256\napp.py,aaa")
    with pytest.raises(DomainError, match="不安全"):
        parse_manifest("path,sha256\n../app.py," + "a" * 64)


@pytest.mark.parametrize("name", ["../evil.txt", "/etc/passwd", "C:\\Windows\\evil.txt"])
def test_safe_extract_rejects_unsafe_paths(tmp_path, name):
    path = _zip(tmp_path, {name: b"no"})
    with pytest.raises(ValueError, match="不安全"):
        safe_extract(path, tmp_path / "root")


def test_restore_hashes_actual_files(tmp_path, monkeypatch):
    from restore_check.app import service

    monkeypatch.setattr(service, "RESTORE_DIR", tmp_path / "restores")
    monkeypatch.setattr(service, "ARTIFACT_DIR", tmp_path / "artifacts")
    files = {"a.txt": b"alpha\n", "dir/b.txt": b"beta\n"}
    zip_path = _zip(tmp_path, files)
    manifest = "path,sha256\n" + "".join(
        f"{name},{hashlib.sha256(data).hexdigest()}\n" for name, data in files.items()
    )
    data = service.restore(zip_path, manifest, zip_path.name)
    assert data["status"] == "ok"
    assert data["result"]["metrics"][1]["value"] == "2"
    root = Path(data["fields"]["restore_root"])
    assert (root / "a.txt").read_text() == "alpha\n"
    assert data["result"]["restore"]["files"][0]["sha256"] == hashlib.sha256(b"alpha\n").hexdigest()
    assert Path(data["fields"]["artifact_path"]).is_file()
