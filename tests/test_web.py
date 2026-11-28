import io
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient

from restore_check.iface.config import PRODUCT
from restore_check.iface.web import app

ROOT = Path(__file__).resolve().parents[1]


def _sample_files():
    backup = (ROOT / "static/samples/restore-backup.zip").read_bytes()
    manifest = (ROOT / "static/samples/restore-manifest.csv").read_bytes()
    return [
        ("backup", ("restore-backup.zip", backup, "application/zip")),
        ("manifest", ("restore-manifest.csv", manifest, "text/csv")),
    ]


def test_landing_and_workbench():
    client = TestClient(app)
    home = client.get("/")
    assert home.status_code == 200
    assert "Restore Check" in home.text
    workbench = client.get("/app")
    assert workbench.status_code == 200
    assert "把备份真正解开一次" in workbench.text
    assert "data/restores/" in workbench.text


def test_upload_runs_real_restore_and_reports_four_statuses():
    client = TestClient(app)
    response = client.post("/app/run", files=_sample_files(), follow_redirects=False)
    assert response.status_code == 303
    url = response.headers["location"]
    page = client.get(url)
    assert page.status_code == 200
    assert "4 个一致" in page.text
    assert "内容变更" in page.text
    assert "缺失" in page.text
    assert "额外" in page.text
    assert "restored-files.zip" in page.text


def test_download_restored_zip_contains_actual_file():
    client = TestClient(app)
    response = client.post("/app/run", files=_sample_files(), follow_redirects=False)
    record_url = response.headers["location"]
    payload = client.get(record_url + "/download.zip")
    assert payload.status_code == 200
    with zipfile.ZipFile(io.BytesIO(payload.content)) as zf:
        assert "app/main.py" in zf.namelist()
        assert zf.read("app/main.py") == b'print("restore ok")\n'


def test_detail_exports_and_settings():
    client = TestClient(app)
    response = client.post("/app/run", files=_sample_files(), follow_redirects=False)
    url = response.headers["location"]
    assert client.get(url + ".csv").status_code == 200
    assert client.get(url + ".md").status_code == 200
    assert client.get("/app/me").status_code == 200
    assert client.get("/app/settings").status_code == 200


def test_missing_files_return_form_error():
    client = TestClient(app)
    response = client.post("/app/run", data={f["name"]: "" for f in PRODUCT["fields"]})
    assert response.status_code == 400
    assert "alert" in response.text


def test_zip_slip_is_rejected(tmp_path):
    client = TestClient(app)
    path = tmp_path / "evil.zip"
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("../evil.txt", b"no")
    payload = path.read_bytes()
    response = client.post("/app/run", files=[
        ("backup", ("evil.zip", payload, "application/zip")),
        ("manifest", ("m.csv", b"path,sha256\n", "text/csv")),
    ])
    assert response.status_code == 400
    assert "ZIP 无法恢复" in response.text
