from __future__ import annotations

from pathlib import Path
import json
import re

from .config import ContextSource, default_config, load_config


def add_context_source(
    root: str | Path,
    source_path: str | Path,
    *,
    name: str | None = None,
    kind: str = "auto",
) -> ContextSource:
    base = Path(root).expanduser().resolve()
    config = load_config(base)
    resolved = resolve_user_path(base, source_path)
    if not resolved.exists():
        raise ValueError(f"Context source does not exist: {resolved}")
    if resolved == config.resolved_root:
        raise ValueError("The workspace root is already scanned as the primary source.")

    source_kind = infer_source_kind(resolved) if kind == "auto" else kind
    source_name = slugify_name(name or resolved.stem or resolved.name)
    if not source_name:
        raise ValueError("Context source name cannot be empty.")
    if any(source.name == source_name for source in config.context_sources):
        raise ValueError(f"Context source already exists: {source_name}")

    source = ContextSource(
        name=source_name,
        path=stored_path(base, resolved),
        kind=source_kind,
        enabled=True,
    )
    payload = load_config_payload(base)
    payload["context_sources"] = [
        *payload.get("context_sources", []),
        source.to_jsonable(),
    ]
    write_config_payload(base, payload)
    return source


def remove_context_source(root: str | Path, name: str) -> bool:
    base = Path(root).expanduser().resolve()
    payload = load_config_payload(base)
    sources = list(payload.get("context_sources", []))
    kept = [source for source in sources if source.get("name") != name]
    if len(kept) == len(sources):
        return False
    payload["context_sources"] = kept
    write_config_payload(base, payload)
    return True


def list_context_sources(root: str | Path) -> list[ContextSource]:
    return list(load_config(root).context_sources)


def resolve_source_path(root: str | Path, source: ContextSource) -> Path:
    return resolve_user_path(Path(root).expanduser().resolve(), source.path)


def resolve_user_path(root: Path, path: str | Path) -> Path:
    candidate = Path(path).expanduser()
    if not candidate.is_absolute():
        candidate = root / candidate
    return candidate.resolve()


def infer_source_kind(path: Path) -> str:
    if path.is_dir():
        return "repo"
    if path.suffix.lower() in {".md", ".markdown", ".mdx"}:
        return "markdown"
    return "file"


def slugify_name(value: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9_.-]+", "-", value.strip().lower())
    return slug.strip("-._")


def stored_path(root: Path, path: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return str(path)


def load_config_payload(root: Path) -> dict[str, object]:
    config_path = root / ".lwco.json"
    if config_path.exists():
        payload = json.loads(config_path.read_text(encoding="utf-8"))
    else:
        payload = default_config(root).to_jsonable()
        payload["root"] = "."
    payload.setdefault("context_sources", [])
    return payload


def write_config_payload(root: Path, payload: dict[str, object]) -> Path:
    config_path = root / ".lwco.json"
    config_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return config_path
