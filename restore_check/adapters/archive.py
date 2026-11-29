"""隔离目录恢复：先做路径与配额预检，拒绝路径穿越，按实际文件计算 SHA-256。"""
from __future__ import annotations

import hashlib
import re
import shutil
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any

MAX_FILES = 200
MAX_BYTES = 50 * 1024 * 1024
WINDOWS_DRIVE = re.compile(r"^[A-Za-z]:")
WINDOWS_RESERVED = {
    "CON", "PRN", "AUX", "NUL",
    "COM1", "COM2", "COM3", "COM4", "COM5", "COM6", "COM7", "COM8", "COM9",
    "LPT1", "LPT2", "LPT3", "LPT4", "LPT5", "LPT6", "LPT7", "LPT8", "LPT9",
}


class ArchiveError(ValueError):
    """ZIP 预检或解压失败；调用方应清理本次上传和临时目录。"""


def _safe_name(raw: str) -> str:
    original = raw
    if raw.startswith(("/", "\\")) or WINDOWS_DRIVE.match(raw):
        raise ArchiveError(f"ZIP 路径不安全：{original}")
    name = raw.replace("\\", "/")
    parts = PurePosixPath(name).parts
    if not parts or PurePosixPath(name).is_absolute() or any(part in ("..", "") for part in parts):
        raise ArchiveError(f"ZIP 路径不安全：{original}")
    if any(":" in part for part in parts):
        raise ArchiveError(f"ZIP 路径含 Windows 流名：{original}")
    if name.startswith("__MACOSX/") or name.endswith(".DS_Store"):
        return ""
    return name


def _windows_key(name: str) -> str:
    """按 Windows 实际落盘语义生成键：大小写不敏感，去掉尾部点和空格。"""
    parts: list[str] = []
    for part in PurePosixPath(name).parts:
        clean = part.rstrip(" .")
        if not clean:
            raise ArchiveError(f"ZIP 路径在 Windows 下为空：{name}")
        stem = clean.split(".", 1)[0].upper()
        if stem in WINDOWS_RESERVED:
            raise ArchiveError(f"ZIP 路径使用 Windows 保留名：{name}")
        parts.append(clean.casefold())
    return "/".join(parts)


def _validate_entries(infos: list[zipfile.ZipInfo], destination: Path | None) -> list[dict[str, Any]]:
    files: list[dict[str, Any]] = []
    exact: set[str] = set()
    kinds: dict[str, str] = {}
    total = 0
    for info in infos:
        if info.is_dir():
            continue
        if info.flag_bits & 0x1:
            raise ArchiveError(f"ZIP 含加密条目，无法恢复：{info.filename}")
        name = _safe_name(info.filename)
        if not name:
            continue
        if name in exact:
            raise ArchiveError(f"ZIP 有重复路径：{name}")
        exact.add(name)
        mode = (info.external_attr >> 16) & 0o170000
        if mode == 0o120000:
            raise ArchiveError(f"ZIP 含符号链接：{name}")
        key = _windows_key(name)
        if key in kinds:
            raise ArchiveError(f"ZIP 在 Windows 目标上路径冲突：{name}")
        for parent in key.split("/")[:-1]:
            if kinds.get(parent) == "file":
                raise ArchiveError(f"ZIP 文件与目录冲突：{name}")
            kinds[parent] = "dir"
        if any(existing.startswith(key + "/") for existing, kind in kinds.items() if kind == "file"):
            raise ArchiveError(f"ZIP 文件与目录冲突：{name}")
        kinds[key] = "file"
        total += info.file_size
        files.append({"path": name, "size": info.file_size, "compressed": info.compress_size})
    if not files:
        raise ArchiveError("ZIP 没有可恢复的文件")
    if len(files) > MAX_FILES:
        raise ArchiveError(f"ZIP 超过 {MAX_FILES} 个文件限制")
    if total > MAX_BYTES:
        raise ArchiveError(f"ZIP 解压后超过 {MAX_BYTES // (1024 * 1024)} MB 限制")
    if destination is not None:
        root = destination.resolve()
        if root.exists():
            raise ArchiveError("隔离目录已存在，请重试")
        for item in files:
            target = (root / item["path"]).resolve()
            if not target.is_relative_to(root):
                raise ArchiveError(f"ZIP 路径逃出隔离目录：{item['path']}")
    return files


def inspect_zip(path: str | Path, destination: str | Path | None = None) -> list[dict[str, Any]]:
    """只读 ZIP 中央目录预检；路径、冲突、配额全部通过后才 testzip（会解压读取）。"""
    dest = Path(destination) if destination is not None else None
    try:
        with zipfile.ZipFile(path) as zf:
            files = _validate_entries(zf.infolist(), dest)
            bad = zf.testzip()
            if bad is not None:
                raise ArchiveError(f"ZIP 完整性检查失败：{bad}")
            return files
    except zipfile.BadZipFile as exc:
        raise ArchiveError("不是有效的 ZIP 文件") from exc
    except RuntimeError as exc:
        raise ArchiveError(f"ZIP 读取失败：{exc}") from exc


def safe_extract(path: str | Path, destination: str | Path) -> list[dict[str, Any]]:
    """预检通过后解压；失败时移除本次临时恢复目录，不留下半成品。"""
    root = Path(destination)
    files = inspect_zip(path, root)
    root.mkdir(parents=True, exist_ok=False)
    seen = 0
    total = 0
    try:
        with zipfile.ZipFile(path) as zf:
            for info in zf.infolist():
                if info.is_dir():
                    continue
                name = _safe_name(info.filename)
                if not name:
                    continue
                target = (root / name).resolve()
                if not target.is_relative_to(root.resolve()):
                    raise ArchiveError(f"ZIP 路径逃出隔离目录：{name}")
                target.parent.mkdir(parents=True, exist_ok=True)
                if target.exists():
                    raise ArchiveError(f"目标已存在，拒绝覆盖：{name}")
                with zf.open(info) as src, target.open("xb") as out:
                    written = 0
                    while True:
                        chunk = src.read(1024 * 256)
                        if not chunk:
                            break
                        written += len(chunk)
                        total += len(chunk)
                        if written > info.file_size:
                            raise ArchiveError(f"ZIP 条目实际字节超过声明：{name}")
                        if total > MAX_BYTES:
                            raise ArchiveError(f"ZIP 解压后超过 {MAX_BYTES // (1024 * 1024)} MB 限制")
                        out.write(chunk)
                if written != info.file_size:
                    raise ArchiveError(f"ZIP 条目字节数不符：{name}")
                seen += 1
        if seen != len(files):
            raise ArchiveError("ZIP 条目数量与预检不一致")
        return files
    except Exception:
        shutil.rmtree(root, ignore_errors=True)
        raise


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
            raise ArchiveError(f"恢复目录出现符号链接：{path}")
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


__all__ = [
    "ArchiveError", "inspect_zip", "safe_extract", "hash_tree", "create_zip", "sha256_file",
    "MAX_FILES", "MAX_BYTES",
]
