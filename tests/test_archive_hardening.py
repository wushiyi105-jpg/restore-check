import hashlib
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from restore_check.adapters import archive
from restore_check.app import service
from restore_check.domain.reconcile import DomainError
from restore_check.iface import web


def _zip(tmp_path: Path, files: dict[str, bytes]) -> Path:
    path = tmp_path / "hardening.zip"
    with zipfile.ZipFile(path, "w") as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return path


def test_windows_case_and_file_directory_collisions_are_rejected(tmp_path):
    with pytest.raises(archive.ArchiveError, match="Windows 目标"):
        archive.inspect_zip(_zip(tmp_path, {"A.txt": b"a", "a.txt": b"b"}))

    path = tmp_path / "file-dir.zip"
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("docs", b"file")
        zf.writestr("docs/readme.txt", b"child")
    with pytest.raises(archive.ArchiveError, match="文件与目录冲突"):
        archive.inspect_zip(path)


def test_windows_reserved_name_is_rejected(tmp_path):
    path = _zip(tmp_path, {"CON.txt": b"x"})
    with pytest.raises(archive.ArchiveError, match="保留名"):
        archive.inspect_zip(path)


def test_quota_is_checked_before_testzip(tmp_path, monkeypatch):
    path = _zip(tmp_path, {"big.bin": b"1234"})
    monkeypatch.setattr(archive, "MAX_BYTES", 1)

    def fail(_self):
        raise AssertionError("testzip must not run before quota checks")

    monkeypatch.setattr(zipfile.ZipFile, "testzip", fail)
    with pytest.raises(archive.ArchiveError, match="超过"):
        archive.inspect_zip(path)


def test_traversal_is_rejected_before_testzip(tmp_path, monkeypatch):
    path = _zip(tmp_path, {"../evil.txt": b"x"})

    def fail(_self):
        raise AssertionError("testzip must not run before path checks")

    monkeypatch.setattr(zipfile.ZipFile, "testzip", fail)
    with pytest.raises(archive.ArchiveError, match="不安全"):
        archive.inspect_zip(path)


def test_invalid_manifest_does_not_create_restore_or_artifact(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "RESTORE_DIR", tmp_path / "restores")
    monkeypatch.setattr(service, "ARTIFACT_DIR", tmp_path / "artifacts")
    files = {"a.txt": b"alpha\n"}
    zip_path = _zip(tmp_path, files)
    good = "path,sha256\n" + "".join(
        f"{name},{hashlib.sha256(data).hexdigest()}\n" for name, data in files.items()
    )
    first = service.restore(zip_path, good, zip_path.name)
    first_root = Path(first["fields"]["restore_root"])

    with pytest.raises(DomainError, match="64 位"):
        service.restore(zip_path, "path,sha256\na.txt,not-a-hash\n", zip_path.name)

    assert first_root.is_dir()
    assert list((tmp_path / "restores").iterdir()) == [first_root.parent]
    assert list((tmp_path / "artifacts").iterdir()) == [Path(first["fields"]["artifact_path"])]


def test_invalid_zip_removes_restore_and_artifact(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "RESTORE_DIR", tmp_path / "restores")
    monkeypatch.setattr(service, "ARTIFACT_DIR", tmp_path / "artifacts")
    evil = _zip(tmp_path, {"../evil.txt": b"x"})
    manifest = "path,sha256\na.txt," + "a" * 64 + "\n"
    with pytest.raises(archive.ArchiveError):
        service.restore(evil, manifest, evil.name)
    assert not (tmp_path / "restores").exists()
    assert not (tmp_path / "artifacts").exists()


def test_web_invalid_manifest_leaves_no_upload(tmp_path, monkeypatch):
    upload = tmp_path / "uploads"
    upload.mkdir()
    monkeypatch.setattr(web, "UPLOAD_DIR", upload)
    backup = (Path(__file__).resolve().parents[1] / "static/samples/restore-backup.zip").read_bytes()
    client = TestClient(web.app)
    response = client.post("/app/run", files=[
        ("backup", ("restore-backup.zip", backup, "application/zip")),
        ("manifest", ("manifest.csv", b"path,sha256\nbroken,not-a-hash\n", "text/csv")),
    ])
    assert response.status_code == 400
    assert "64 位" in response.text
    assert list(upload.iterdir()) == []
