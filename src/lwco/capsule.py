from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
import hashlib
import json


CAPSULE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "schema_version": {"type": "string"},
        "generated_at": {"type": "string"},
        "workspace": {
            "type": "object",
            "properties": {
                "root": {"type": "string"},
                "file_count": {"type": "integer"},
                "total_bytes": {"type": "integer"},
                "dominant_languages": {"type": "array", "items": {"type": "string"}},
                "ignored_summary": {"type": "array", "items": {"type": "string"}},
            },
            "required": [
                "root",
                "file_count",
                "total_bytes",
                "dominant_languages",
                "ignored_summary",
            ],
            "additionalProperties": False,
        },
        "sources": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "name": {"type": "string"},
                    "kind": {"type": "string"},
                    "status": {"type": "string"},
                    "file_count": {"type": "integer"},
                    "total_bytes": {"type": "integer"},
                    "notes": {"type": "string"},
                },
                "required": [
                    "id",
                    "name",
                    "kind",
                    "status",
                    "file_count",
                    "total_bytes",
                    "notes",
                ],
                "additionalProperties": False,
            },
        },
        "architecture": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "kind": {"type": "string"},
                    "language": {"type": "string"},
                    "notes": {"type": "string"},
                },
                "required": ["path", "kind", "language", "notes"],
                "additionalProperties": False,
            },
        },
        "recent_changes": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "change_type": {"type": "string"},
                    "evidence": {"type": "string"},
                },
                "required": ["path", "change_type", "evidence"],
                "additionalProperties": False,
            },
        },
        "hotspots": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "reason": {"type": "string"},
                },
                "required": ["path", "reason"],
                "additionalProperties": False,
            },
        },
        "risks": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "area": {"type": "string"},
                    "risk": {"type": "string"},
                    "mitigation": {"type": "string"},
                },
                "required": ["area", "risk", "mitigation"],
                "additionalProperties": False,
            },
        },
        "suggested_cache_keys": {"type": "array", "items": {"type": "string"}},
        "summary": {"type": "string"},
    },
    "required": [
        "schema_version",
        "generated_at",
        "workspace",
        "sources",
        "architecture",
        "recent_changes",
        "hotspots",
        "risks",
        "suggested_cache_keys",
        "summary",
    ],
    "additionalProperties": False,
}


IMPORTANT_FILENAMES = {
    "README.md": "project overview",
    "pyproject.toml": "python package metadata",
    "package.json": "node package metadata",
    "Cargo.toml": "rust package metadata",
    "go.mod": "go module metadata",
    "Dockerfile": "container entrypoint",
    "Makefile": "task runner",
}

IMPORTANT_SUFFIXES = {".py", ".ts", ".tsx", ".js", ".jsx", ".go", ".rs", ".java"}


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def snapshot_fingerprint(snapshot: dict[str, Any]) -> str:
    stable_files = [
        {
            "path": file.get("path", ""),
            "size": file.get("size", 0),
            "sha256": file.get("sha256", ""),
            "mtime_ns": file.get("mtime_ns", 0),
            "source_id": file.get("source_id", "workspace"),
        }
        for file in snapshot.get("files", [])
    ]
    payload = json.dumps(stable_files, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def stable_context_json(snapshot: dict[str, Any]) -> str:
    files = []
    for file in snapshot.get("files", []):
        files.append(
            {
                "path": file.get("path", ""),
                "source_id": file.get("source_id", "workspace"),
                "source_name": file.get("source_name", "workspace"),
                "source_kind": file.get("source_kind", "repo"),
                "size": file.get("size", 0),
                "sha256": file.get("sha256", ""),
                "language": file.get("language", "unknown"),
                "truncated": file.get("truncated", False),
                "skipped_reason": file.get("skipped_reason", ""),
                "text_excerpt": file.get("text_excerpt", ""),
            }
        )
    payload = {
        "schema_version": snapshot.get("schema_version", "snapshot.v1"),
        "root": snapshot.get("root", ""),
        "sources": snapshot.get("sources", []),
        "stats": snapshot.get("stats", {}),
        "files": files,
    }
    return json.dumps(payload, indent=2, sort_keys=True)


def build_local_capsule(snapshot: dict[str, Any]) -> dict[str, Any]:
    files = list(snapshot.get("files", []))
    stats = snapshot.get("stats", {})
    sources = _source_capsules(snapshot)
    language_counts = Counter(
        str(file.get("language", "unknown"))
        for file in files
        if not file.get("skipped_reason") and file.get("language") != "unknown"
    )
    dominant_languages = [name for name, _ in language_counts.most_common(6)]
    ignored_summary = [
        f"{reason}: {count}"
        for reason, count in sorted(dict(stats.get("skipped", {})).items())
    ]

    architecture = [_architecture_entry(file) for file in _important_files(files)]
    recent_changes = [
        {
            "path": str(file.get("path", "")),
            "change_type": "present",
            "evidence": f"mtime_ns={file.get('mtime_ns', 0)} sha256={file.get('sha256', '')[:12]}",
        }
        for file in sorted(files, key=lambda item: int(item.get("mtime_ns", 0)), reverse=True)[:12]
    ]
    hotspots = [
        {
            "path": str(file.get("path", "")),
            "reason": _hotspot_reason(file),
        }
        for file in _hotspot_files(files)
    ]
    risks = _risk_notes(snapshot, files)
    fingerprint = snapshot_fingerprint(snapshot)
    summary = _summary(snapshot, dominant_languages, architecture)

    return {
        "schema_version": "capsule.v1",
        "generated_at": utc_now_iso(),
        "workspace": {
            "root": str(snapshot.get("root", "")),
            "file_count": int(stats.get("file_count", len(files))),
            "total_bytes": int(stats.get("total_bytes", 0)),
            "dominant_languages": dominant_languages,
            "ignored_summary": ignored_summary,
        },
        "sources": sources,
        "architecture": architecture,
        "recent_changes": recent_changes,
        "hotspots": hotspots,
        "risks": risks,
        "suggested_cache_keys": [
            "tool:write_context_capsule:v1",
            f"snapshot:{fingerprint[:16]}",
            f"workspace:{Path(str(snapshot.get('root', 'workspace'))).name}",
        ],
        "summary": summary,
    }


def validate_capsule_shape(capsule: dict[str, Any]) -> None:
    missing = [key for key in CAPSULE_SCHEMA["required"] if key not in capsule]
    if missing:
        raise ValueError(f"Capsule is missing required keys: {', '.join(missing)}")


def _important_files(files: list[dict[str, Any]]) -> list[dict[str, Any]]:
    selected = []
    for file in files:
        path = str(file.get("path", ""))
        name = Path(path).name
        suffix = Path(path).suffix
        if name in IMPORTANT_FILENAMES or suffix in IMPORTANT_SUFFIXES:
            selected.append(file)
    selected.sort(key=lambda item: (0 if Path(str(item.get("path", ""))).name in IMPORTANT_FILENAMES else 1, str(item.get("path", ""))))
    return selected[:40]


def _architecture_entry(file: dict[str, Any]) -> dict[str, str]:
    path = str(file.get("path", ""))
    name = Path(path).name
    suffix = Path(path).suffix
    if name in IMPORTANT_FILENAMES:
        kind = "metadata"
        notes = IMPORTANT_FILENAMES[name]
    elif "/tests/" in f"/{path}" or path.startswith("tests/"):
        kind = "test"
        notes = "test or verification code"
    elif name in {"__main__.py", "cli.py", "main.py", "index.ts", "index.js", "app.py"}:
        kind = "entrypoint"
        notes = "likely execution entrypoint"
    elif suffix in IMPORTANT_SUFFIXES:
        kind = "source"
        notes = "source file included in local context"
    else:
        kind = "asset"
        notes = "supporting project file"
    return {
        "path": path,
        "kind": kind,
        "language": str(file.get("language", "unknown")),
        "notes": _source_note(file, notes),
    }


def _source_capsules(snapshot: dict[str, Any]) -> list[dict[str, Any]]:
    capsules = []
    for source in snapshot.get("sources", []):
        if not isinstance(source, dict):
            continue
        status = str(source.get("status", "unknown"))
        notes = "included in cacheable context" if status == "ok" else "source path was not found"
        capsules.append(
            {
                "id": str(source.get("id", "")),
                "name": str(source.get("name", "")),
                "kind": str(source.get("kind", "auto")),
                "status": status,
                "file_count": int(source.get("file_count", 0) or 0),
                "total_bytes": int(source.get("total_bytes", 0) or 0),
                "notes": notes,
            }
        )
    return capsules


def _source_note(file: dict[str, Any], notes: str) -> str:
    source_name = str(file.get("source_name", "workspace"))
    if source_name == "workspace":
        return notes
    return f"{notes}; from context source {source_name}"


def _hotspot_files(files: list[dict[str, Any]]) -> list[dict[str, Any]]:
    candidates = [
        file
        for file in files
        if not file.get("skipped_reason")
        and (
            int(file.get("size", 0)) > 50_000
            or bool(file.get("truncated"))
            or Path(str(file.get("path", ""))).name in IMPORTANT_FILENAMES
        )
    ]
    return sorted(candidates, key=lambda item: int(item.get("size", 0)), reverse=True)[:12]


def _hotspot_reason(file: dict[str, Any]) -> str:
    path = str(file.get("path", ""))
    name = Path(path).name
    if name in IMPORTANT_FILENAMES:
        return f"{name} controls project setup or developer orientation"
    if file.get("truncated"):
        return "large file was truncated in the raw context payload"
    return "large file may dominate token usage if sent repeatedly"


def _risk_notes(snapshot: dict[str, Any], files: list[dict[str, Any]]) -> list[dict[str, str]]:
    risks: list[dict[str, str]] = []
    skipped = dict(snapshot.get("stats", {}).get("skipped", {}))
    if skipped.get("secret"):
        risks.append(
            {
                "area": "privacy",
                "risk": "secret-like files were detected and excluded from context",
                "mitigation": "keep secret patterns current in .lwco.json before enabling API calls",
            }
        )
    if any(file.get("truncated") for file in files):
        risks.append(
            {
                "area": "compression",
                "risk": "some large text files are represented by excerpts only",
                "mitigation": "raise max_file_bytes for critical large files or add targeted summaries",
            }
        )
    if not files:
        risks.append(
            {
                "area": "coverage",
                "risk": "workspace scan found no files",
                "mitigation": "check the root path and ignore settings",
            }
        )
    missing_sources = [
        str(source.get("name", "unknown"))
        for source in snapshot.get("sources", [])
        if isinstance(source, dict) and source.get("status") != "ok"
    ]
    if missing_sources:
        risks.append(
            {
                "area": "sources",
                "risk": f"configured context sources are missing: {', '.join(missing_sources)}",
                "mitigation": "run `lwco sources list` and remove or fix stale source paths",
            }
        )
    return risks


def _summary(
    snapshot: dict[str, Any],
    dominant_languages: list[str],
    architecture: list[dict[str, str]],
) -> str:
    stats = snapshot.get("stats", {})
    source_count = len(snapshot.get("sources", []))
    language_text = ", ".join(dominant_languages) if dominant_languages else "no dominant language yet"
    arch_text = ", ".join(entry["path"] for entry in architecture[:5]) or "no key files identified"
    return (
        f"Workspace contains {stats.get('file_count', 0)} scanned files across {source_count} source(s) "
        f"({stats.get('total_bytes', 0)} bytes). Dominant languages: {language_text}. "
        f"Key context files: {arch_text}."
    )
