"""隔离目录恢复：拒绝路径穿越，按实际文件计算 SHA-256。"""
from __future__ import annotations

import hashlib
import re
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any

MAX_FILES = 200
MAX_BYTES = 50 * 1024 * 1024
WINDOWS_DRIVE = re.compile(r"^[A-Za-z]:")


def _safe_name(raw: str) -> str:
    original = raw
    if raw.startswith(("/", "\\")) or WINDOWS_DRIVE.match(raw):
        raise ValueError(f"ZIP 路径不安全：{original}")
    name = raw.replace("\\", "/")
    parts = PurePosixPath(name).parts
    if not parts or PurePosixPath(name).is_absolute() or any(part in ("..", "") for part in parts):
        raise ValueError(f"ZIP 路径不安全：{original}")
    if name.startswith("__MACOSX/") or name.endswith(".DS_Store"):
        return ""
    return name


def inspect_zip(path: str | Path) -> list[dict[str, Any]]:
    """只在内存里预检，不写盘。"""
    with zipfile.ZipFile(path) as zf:
        if zf.testzip() is not None:
            raise ValueError("ZIP 完整性检查失败")
        files: list[dict[str, Any]] = []
        seen: set[str] = set()
        total = 0
        for info in zf.infolist():
            if info.is_dir():
                continue
            name = _safe_name(info.filename)
            if not name:
                continue
            if name in seen:
                raise ValueError(f"ZIP 有重复路径：{name}")
            mode = (info.external_attr >> 16) & 0o170000
            if mode == 0o120000:
                raise ValueError(f"ZIP 含符号链接：{name}")
            seen.add(name)
            total += info.file_size
            files.append({"path": name, "size": info.file_size, "compressed": info.compress_size})
        if not files:
            raise ValueError("ZIP 没有可恢复的文件")
        if len(files) > MAX_FILES:
            raise ValueError(f"ZIP 超过 {MAX_FILES} 个文件限制")
        if total > MAX_BYTES:
            raise ValueError(f"ZIP 解压后超过 {MAX_BYTES // (1024 * 1024)} MB 限制")
        return files


def safe_extract(path: str | Path, destination: str | Path) -> list[dict[str, Any]]:
    files = inspect_zip(path)
    root = Path(destination)
    root.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path) as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            name = _safe_name(info.filename)
            if not name:
                continue
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info) as src, target.open("wb") as out:
                while True:
                    chunk = src.read(1024 * 256)
                    if not chunk:
                        break
                    out.write(chunk)
    return files


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 256), b""):
            digest.update(chunk)
    return digest.hexdigest()


def hash_tree(root: str | Path) -> list[dict[str, Any]]:
    base = Path(root)
    rows: list[dict[str, Any]] = []
    for path in sorted(p for p in base.rglob("*") if p.is_file()):
        if path.is_symlink():
            raise ValueError(f"恢复目录出现符号链接：{path}")
        relative = path.relative_to(base).as_posix()
        rows.append({"path": relative, "sha256": sha256_file(path), "size": path.stat().st_size})
    return rows


def create_zip(root: str | Path, destination: str | Path) -> dict[str, Any]:
    base = Path(root)
    out = Path(destination)
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(p for p in base.rglob("*") if p.is_file()):
            zf.write(path, path.relative_to(base).as_posix())
    return {"bytes": out.stat().st_size, "files": len(hash_tree(base))}


__all__ = ["inspect_zip", "safe_extract", "hash_tree", "create_zip", "sha256_file", "MAX_FILES", "MAX_BYTES"]
