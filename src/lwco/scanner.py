from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from fnmatch import fnmatch
from pathlib import Path
from typing import Iterable
import hashlib
import os

from .config import OptimizerConfig
from .sources import resolve_source_path


LANGUAGE_BY_SUFFIX = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".json": "json",
    ".toml": "toml",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".md": "markdown",
    ".rst": "restructuredtext",
    ".html": "html",
    ".css": "css",
    ".scss": "scss",
    ".sh": "shell",
    ".bash": "shell",
    ".zsh": "shell",
    ".go": "go",
    ".rs": "rust",
    ".java": "java",
    ".kt": "kotlin",
    ".rb": "ruby",
    ".php": "php",
    ".c": "c",
    ".h": "c",
    ".cpp": "cpp",
    ".hpp": "cpp",
    ".cs": "csharp",
    ".sql": "sql",
}

SAFE_ENV_TEMPLATES = {".env.example", ".env.sample", ".env.template"}


@dataclass(frozen=True)
class FileRecord:
    path: str
    source_id: str
    source_name: str
    source_kind: str
    source_root: str
    size: int
    mtime_ns: int
    sha256: str
    language: str
    text_excerpt: str
    truncated: bool
    skipped_reason: str

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def infer_language(path: Path) -> str:
    if path.name in {"Dockerfile", "Makefile"}:
        return path.name.lower()
    return LANGUAGE_BY_SUFFIX.get(path.suffix.lower(), "unknown")


def is_binary_sample(sample: bytes) -> bool:
    if b"\x00" in sample:
        return True
    if not sample:
        return False
    control = sum(1 for byte in sample if byte < 9 or (13 < byte < 32))
    return control / len(sample) > 0.20


def path_matches_secret(relative_path: str, patterns: Iterable[str]) -> bool:
    name = Path(relative_path).name
    if name in SAFE_ENV_TEMPLATES:
        return False
    return any(fnmatch(name, pattern) or fnmatch(relative_path, pattern) for pattern in patterns)


def unsafe_env_template(path: Path) -> bool:
    if path.name not in SAFE_ENV_TEMPLATES:
        return False
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return True
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        _, value = line.split("=", 1)
        value = value.strip().strip("'\"")
        if value and value.lower() not in {
            "example",
            "placeholder",
            "changeme",
            "your-key",
            "your-api-key",
            "sk-ant-...",
        }:
            return True
    return False


def iter_candidate_files(root: Path, config: OptimizerConfig) -> Iterable[Path]:
    ignore_names = set(config.ignore_names)
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [
            dirname
            for dirname in dirnames
            if dirname not in ignore_names and not _is_inside_sync(Path(dirpath) / dirname, config)
        ]
        for filename in filenames:
            if filename in ignore_names:
                continue
            path = Path(dirpath) / filename
            if _is_inside_sync(path, config):
                continue
            yield path


def _is_inside_sync(path: Path, config: OptimizerConfig) -> bool:
    try:
        path.resolve().relative_to(config.resolved_sync_dir)
        return True
    except ValueError:
        return False


def build_file_record(
    path: Path,
    config: OptimizerConfig,
    *,
    source_root: Path,
    source_id: str,
    source_name: str,
    source_kind: str,
) -> FileRecord:
    rel = path.resolve().relative_to(source_root).as_posix()
    display_path = rel if source_id == "workspace" else f"sources/{source_id}/{rel}"
    stat = path.stat()
    language = infer_language(path)

    if path_matches_secret(rel, config.secret_globs) or unsafe_env_template(path):
        return FileRecord(
            path=display_path,
            source_id=source_id,
            source_name=source_name,
            source_kind=source_kind,
            source_root=str(source_root),
            size=stat.st_size,
            mtime_ns=stat.st_mtime_ns,
            sha256="",
            language=language,
            text_excerpt="",
            truncated=False,
            skipped_reason="secret",
        )

    hasher = hashlib.sha256()
    excerpt = bytearray()
    first_chunk = b""
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(64 * 1024)
            if not chunk:
                break
            if not first_chunk:
                first_chunk = chunk[:4096]
            hasher.update(chunk)
            if len(excerpt) < config.max_file_bytes:
                excerpt.extend(chunk[: config.max_file_bytes - len(excerpt)])

    if is_binary_sample(first_chunk):
        return FileRecord(
            path=display_path,
            source_id=source_id,
            source_name=source_name,
            source_kind=source_kind,
            source_root=str(source_root),
            size=stat.st_size,
            mtime_ns=stat.st_mtime_ns,
            sha256=hasher.hexdigest(),
            language=language,
            text_excerpt="",
            truncated=False,
            skipped_reason="binary",
        )

    text = bytes(excerpt).decode("utf-8", errors="replace")
    if len(text) > config.max_excerpt_chars:
        text = text[: config.max_excerpt_chars]
    truncated = stat.st_size > len(excerpt) or len(text) >= config.max_excerpt_chars
    return FileRecord(
        path=display_path,
        source_id=source_id,
        source_name=source_name,
        source_kind=source_kind,
        source_root=str(source_root),
        size=stat.st_size,
        mtime_ns=stat.st_mtime_ns,
        sha256=hasher.hexdigest(),
        language=language,
        text_excerpt=text,
        truncated=truncated,
        skipped_reason="",
    )


def scan_workspace(config: OptimizerConfig) -> dict[str, object]:
    files = []
    skipped: dict[str, int] = {}
    total_bytes = 0
    source_summaries: list[dict[str, object]] = []
    for source in active_scan_sources(config):
        source_root = Path(str(source["root"]))
        source_status = "ok" if source_root.exists() else "missing"
        source_file_count = 0
        source_bytes = 0
        if source_status == "ok":
            for path in sorted(iter_source_files(source_root, config)):
                if not path.is_file():
                    continue
                record = build_file_record(
                    path,
                    config,
                    source_root=source_root if source_root.is_dir() else source_root.parent,
                    source_id=str(source["id"]),
                    source_name=str(source["name"]),
                    source_kind=str(source["kind"]),
                )
                total_bytes += record.size
                source_bytes += record.size
                source_file_count += 1
                if record.skipped_reason:
                    skipped[record.skipped_reason] = skipped.get(record.skipped_reason, 0) + 1
                files.append(record.to_dict())
        source_summaries.append(
            {
                "id": source["id"],
                "name": source["name"],
                "kind": source["kind"],
                "root": str(source_root),
                "status": source_status,
                "file_count": source_file_count,
                "total_bytes": source_bytes,
            }
        )

    return {
        "schema_version": "snapshot.v1",
        "generated_at": utc_now_iso(),
        "root": str(config.resolved_root),
        "sources": source_summaries,
        "stats": {
            "file_count": len(files),
            "total_bytes": total_bytes,
            "source_count": len(source_summaries),
            "skipped": skipped,
        },
        "files": files,
    }


def active_scan_sources(config: OptimizerConfig) -> list[dict[str, object]]:
    sources: list[dict[str, object]] = [
        {
            "id": "workspace",
            "name": "workspace",
            "kind": "repo",
            "root": config.resolved_root,
        }
    ]
    for source in config.context_sources:
        if not source.enabled:
            continue
        resolved = resolve_source_path(config.resolved_root, source)
        sources.append(
            {
                "id": source.name,
                "name": source.name,
                "kind": source.kind,
                "root": resolved,
            }
        )
    return sources


def iter_source_files(source_root: Path, config: OptimizerConfig) -> Iterable[Path]:
    if source_root.is_file():
        yield source_root
        return
    yield from iter_candidate_files(source_root, config)
