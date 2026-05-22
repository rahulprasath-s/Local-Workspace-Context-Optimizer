from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
import json
import os
import re


DEFAULT_IGNORE_NAMES = (
    ".git",
    ".hg",
    ".svn",
    ".sync",
    ".venv",
    "venv",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "node_modules",
    "dist",
    "build",
    "coverage",
    ".next",
    ".turbo",
    ".cache",
)

DEFAULT_SECRET_GLOBS = (
    ".env",
    ".env.*",
    "*.pem",
    "*.key",
    "*.p12",
    "*.pfx",
    "id_rsa",
    "id_ed25519",
    "*credentials*.json",
    "*secret*.json",
)

DOTENV_LOADED_KEYS: set[str] = set()
DOTENV_SKIPPED_KEYS: set[str] = set()


@dataclass(frozen=True)
class ContextSource:
    name: str
    path: str
    kind: str = "auto"
    enabled: bool = True

    def to_jsonable(self) -> dict[str, object]:
        return asdict(self)


@dataclass(frozen=True)
class OptimizerConfig:
    root: Path
    sync_dir: Path = Path(".sync")
    max_file_bytes: int = 200_000
    max_excerpt_chars: int = 12_000
    ignore_names: tuple[str, ...] = DEFAULT_IGNORE_NAMES
    secret_globs: tuple[str, ...] = DEFAULT_SECRET_GLOBS
    anthropic_model: str = "claude-sonnet-4-6"
    context_sources: tuple[ContextSource, ...] = ()

    @property
    def resolved_root(self) -> Path:
        return self.root.expanduser().resolve()

    @property
    def resolved_sync_dir(self) -> Path:
        if self.sync_dir.is_absolute():
            return self.sync_dir
        return self.resolved_root / self.sync_dir

    @property
    def snapshot_path(self) -> Path:
        return self.resolved_sync_dir / "context_snapshot.json"

    @property
    def capsule_path(self) -> Path:
        return self.resolved_sync_dir / "context_capsule.json"

    @property
    def usage_path(self) -> Path:
        return self.resolved_sync_dir / "last_anthropic_usage.json"

    @property
    def usage_ledger_path(self) -> Path:
        return self.resolved_sync_dir / "usage_ledger.jsonl"

    def to_jsonable(self) -> dict[str, object]:
        data = asdict(self)
        data["root"] = str(self.root)
        data["sync_dir"] = str(self.sync_dir)
        data["ignore_names"] = list(self.ignore_names)
        data["secret_globs"] = list(self.secret_globs)
        data["context_sources"] = [source.to_jsonable() for source in self.context_sources]
        return data


def default_config(root: str | os.PathLike[str] = ".") -> OptimizerConfig:
    load_dotenv(Path(root).expanduser().resolve() / ".env")
    return OptimizerConfig(
        root=Path(root),
        anthropic_model=os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-6"),
    )


def load_dotenv(path: Path, *, override: bool = False) -> None:
    if not path.exists():
        return
    values = parse_dotenv(path)
    for key, value in values.items():
        if not override and key in os.environ:
            DOTENV_SKIPPED_KEYS.add(key)
            continue
        os.environ[key] = value
        DOTENV_LOADED_KEYS.add(key)


def parse_dotenv(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
            continue
        values[key] = _clean_env_value(value)
    return values


def _clean_env_value(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
        return value[1:-1]
    return value


def env_source(key: str) -> str:
    if key in DOTENV_LOADED_KEYS:
        return ".env"
    if key in DOTENV_SKIPPED_KEYS:
        return "shell env (.env was skipped)"
    if key in os.environ:
        return "shell env"
    return "missing"


def load_config(root: str | os.PathLike[str] = ".") -> OptimizerConfig:
    base = Path(root).expanduser().resolve()
    config_path = base / ".lwco.json"
    config = default_config(base)
    if not config_path.exists():
        return config

    data = json.loads(config_path.read_text(encoding="utf-8"))
    sync_dir = Path(data.get("sync_dir", config.sync_dir))
    context_sources = tuple(
        ContextSource(
            name=str(source.get("name", "")),
            path=str(source.get("path", "")),
            kind=str(source.get("kind", "auto")),
            enabled=bool(source.get("enabled", True)),
        )
        for source in data.get("context_sources", [])
        if isinstance(source, dict) and source.get("name") and source.get("path")
    )
    return OptimizerConfig(
        root=base,
        sync_dir=sync_dir,
        max_file_bytes=int(data.get("max_file_bytes", config.max_file_bytes)),
        max_excerpt_chars=int(data.get("max_excerpt_chars", config.max_excerpt_chars)),
        ignore_names=tuple(data.get("ignore_names", config.ignore_names)),
        secret_globs=tuple(data.get("secret_globs", config.secret_globs)),
        anthropic_model=os.getenv(
            "ANTHROPIC_MODEL",
            str(data.get("anthropic_model", config.anthropic_model)),
        ),
        context_sources=context_sources,
    )


def write_default_config(root: str | os.PathLike[str], force: bool = False) -> Path:
    base = Path(root).expanduser().resolve()
    config_path = base / ".lwco.json"
    if config_path.exists() and not force:
        return config_path

    config = default_config(base)
    payload = config.to_jsonable()
    payload["root"] = "."
    config_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return config_path


def ensure_sync_dir(config: OptimizerConfig) -> Path:
    sync_dir = config.resolved_sync_dir
    sync_dir.mkdir(parents=True, exist_ok=True)
    gitignore = sync_dir / ".gitignore"
    if not gitignore.exists():
        gitignore.write_text("*\n!.gitignore\n", encoding="utf-8")
    return sync_dir
