from __future__ import annotations

from argparse import ArgumentParser, Namespace
from pathlib import Path
from typing import Any
import importlib.util
import os
import shutil
import sys

from .anthropic_api import AnthropicGateway
from .capsule import build_local_capsule, validate_capsule_shape
from .config import ensure_sync_dir, env_source, load_config, write_default_config
from .io import read_json, write_json
from .metrics import append_usage_event, format_usage_report, load_usage_events, summarize_usage
from .scanner import scan_workspace
from .sources import add_context_source, list_context_sources, remove_context_source, resolve_source_path
from .ui import run_ui
from .watcher import run_polling_watch


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not hasattr(args, "handler"):
        parser.print_help()
        return 2
    try:
        return int(args.handler(args))
    except KeyboardInterrupt:
        print("\nStopped.")
        return 130
    except Exception as exc:
        message = format_known_error(exc)
        if message is None:
            raise
        print(message, file=sys.stderr)
        return 1


def build_parser() -> ArgumentParser:
    parser = ArgumentParser(
        prog="lwco",
        description="Local Workspace Context Optimizer for Claude prompt-cached workflows.",
    )
    parser.add_argument("--root", default=".", help="Workspace root to scan. Defaults to cwd.")
    subcommands = parser.add_subparsers(dest="command")

    init = subcommands.add_parser("init", help="Create .lwco.json and .sync/ scaffolding.")
    init.add_argument("--force", action="store_true", help="Overwrite an existing .lwco.json.")
    init.set_defaults(handler=command_init)

    scan = subcommands.add_parser("scan", help="Scan the workspace into .sync/context_snapshot.json.")
    scan.add_argument("--out", help="Optional snapshot output path.")
    scan.set_defaults(handler=command_scan)

    capsule = subcommands.add_parser("capsule", help="Build .sync/context_capsule.json.")
    capsule.add_argument("--claude", action="store_true", help="Use Claude strict tool output.")
    capsule.add_argument("--max-tokens", type=int, default=4096, help="Claude max output tokens.")
    capsule.set_defaults(handler=command_capsule)

    warm = subcommands.add_parser("warm", help="Warm Claude prompt cache and write a capsule.")
    warm.add_argument("--max-tokens", type=int, default=4096, help="Claude max output tokens.")
    warm.set_defaults(handler=command_warm)

    ask = subcommands.add_parser("ask", help="Ask Claude using the cached context capsule.")
    ask.add_argument("prompt", help="Question or instruction to send to Claude.")
    ask.add_argument("--max-tokens", type=int, default=2048, help="Claude max output tokens.")
    ask.set_defaults(handler=command_ask)

    watch = subcommands.add_parser("watch", help="Poll for local changes and refresh context files.")
    watch.add_argument("--interval", type=float, default=2.0, help="Polling interval in seconds.")
    watch.add_argument("--once", action="store_true", help="Run one scan cycle and exit.")
    watch.add_argument("--claude", action="store_true", help="Use Claude for capsule refreshes.")
    watch.add_argument("--max-tokens", type=int, default=4096, help="Claude max output tokens.")
    watch.set_defaults(handler=command_watch)

    metrics = subcommands.add_parser("metrics", help="Show token, cache-hit, and cost savings proof.")
    metrics.add_argument("--json", action="store_true", help="Print the summarized metrics as JSON.")
    metrics.set_defaults(handler=command_metrics)

    sources = subcommands.add_parser("sources", help="Add, list, or remove extra cached context sources.")
    source_commands = sources.add_subparsers(dest="source_command")

    sources_add = source_commands.add_parser("add", help="Add a repo, directory, Markdown file, or other file.")
    sources_add.add_argument("path", help="Path to a repo/directory/file to include in cached context.")
    sources_add.add_argument("--name", help="Stable short name for this source.")
    sources_add.add_argument(
        "--kind",
        choices=["auto", "repo", "markdown", "file"],
        default="auto",
        help="Source kind. Defaults to auto-detect.",
    )
    sources_add.set_defaults(handler=command_sources_add)

    sources_list = source_commands.add_parser("list", help="List configured context sources.")
    sources_list.set_defaults(handler=command_sources_list)

    sources_remove = source_commands.add_parser("remove", help="Remove a configured context source by name.")
    sources_remove.add_argument("name", help="Source name to remove.")
    sources_remove.set_defaults(handler=command_sources_remove)

    ui = subcommands.add_parser("ui", help="Run the local web UI.")
    ui.add_argument("--host", default="127.0.0.1", help="Host to bind. Defaults to 127.0.0.1.")
    ui.add_argument("--port", type=int, default=8765, help="Port to bind. Defaults to 8765.")
    ui.set_defaults(handler=command_ui)

    doctor = subcommands.add_parser("doctor", help="Check local setup and Anthropic readiness.")
    doctor.set_defaults(handler=command_doctor)

    clear = subcommands.add_parser(
        "clear",
        help="Delete all generated .sync/ state and start fresh.",
    )
    clear.add_argument(
        "--uploads",
        action="store_true",
        help="Also delete uploaded Markdown files stored under .sync/uploads/.",
    )
    clear.add_argument(
        "--yes",
        action="store_true",
        help="Skip the confirmation prompt.",
    )
    clear.set_defaults(handler=command_clear)

    return parser


def command_init(args: Namespace) -> int:
    config_path = write_default_config(args.root, force=args.force)
    config = load_config(args.root)
    ensure_sync_dir(config)
    print(f"Config ready: {config_path}")
    print(f"Sync directory ready: {config.resolved_sync_dir}")
    return 0


def command_scan(args: Namespace) -> int:
    config = load_config(args.root)
    ensure_sync_dir(config)
    snapshot = scan_workspace(config)
    output = Path(args.out).expanduser().resolve() if args.out else config.snapshot_path
    write_json(output, snapshot)
    stats = snapshot["stats"]
    print(
        f"Scanned {stats['file_count']} files across {stats['source_count']} source(s) "
        f"({stats['total_bytes']} bytes)."
    )
    print(f"Snapshot written: {output}")
    return 0


def command_capsule(args: Namespace) -> int:
    config = load_config(args.root)
    ensure_sync_dir(config)
    snapshot = scan_workspace(config)
    write_json(config.snapshot_path, snapshot)

    if args.claude:
        gateway = AnthropicGateway(model=config.anthropic_model)
        capsule, usage = gateway.create_context_capsule(snapshot, max_tokens=args.max_tokens)
        record_usage(config, command=args.command or "capsule", usage=usage)
    else:
        capsule = build_local_capsule(snapshot)
    validate_capsule_shape(capsule)
    write_json(config.capsule_path, capsule)
    print(f"Capsule written: {config.capsule_path}")
    return 0


def command_warm(args: Namespace) -> int:
    args.claude = True
    return command_capsule(args)


def command_ask(args: Namespace) -> int:
    config = load_config(args.root)
    if not config.capsule_path.exists():
        print("No context capsule found; building a local capsule first.")
        snapshot = scan_workspace(config)
        ensure_sync_dir(config)
        write_json(config.snapshot_path, snapshot)
        write_json(config.capsule_path, build_local_capsule(snapshot))

    capsule = read_json(config.capsule_path)
    validate_capsule_shape(capsule)
    gateway = AnthropicGateway(model=config.anthropic_model)
    answer, usage = gateway.ask(capsule, args.prompt, max_tokens=args.max_tokens)
    print(answer)
    if usage:
        record_usage(config, command="ask", usage=usage)
    return 0


def command_watch(args: Namespace) -> int:
    config = load_config(args.root)
    ensure_sync_dir(config)
    gateway = AnthropicGateway(model=config.anthropic_model) if args.claude else None

    def refresh(snapshot: dict[str, Any]) -> None:
        write_json(config.snapshot_path, snapshot)
        if gateway is None:
            capsule = build_local_capsule(snapshot)
        else:
            capsule, usage = gateway.create_context_capsule(snapshot, max_tokens=args.max_tokens)
            record_usage(config, command="watch", usage=usage)
        validate_capsule_shape(capsule)
        write_json(config.capsule_path, capsule)
        stats = snapshot["stats"]
        print(f"Refreshed capsule from {stats['file_count']} files.")

    run_polling_watch(
        config,
        refresh,
        interval_seconds=args.interval,
        once=args.once,
    )
    return 0


def command_metrics(args: Namespace) -> int:
    config = load_config(args.root)
    events = load_usage_events(config.usage_ledger_path)
    if not events:
        print("No Anthropic usage events recorded yet. Run `lwco warm` and `lwco ask ...` first.")
        return 0
    summary = summarize_usage(events)
    if args.json:
        print_json(summary)
    else:
        print(format_usage_report(summary))
        print(f"\nLedger: {config.usage_ledger_path}")
    return 0


def command_sources_add(args: Namespace) -> int:
    source = add_context_source(
        args.root,
        args.path,
        name=args.name,
        kind=args.kind,
    )
    config = load_config(args.root)
    resolved = resolve_source_path(config.resolved_root, source)
    print(f"Added context source: {source.name}")
    print(f"Kind: {source.kind}")
    print(f"Path: {resolved}")
    print("Run `lwco warm` to cache it with the rest of the workspace.")
    return 0


def command_sources_list(args: Namespace) -> int:
    config = load_config(args.root)
    sources = list_context_sources(args.root)
    print(f"Primary source: workspace -> {config.resolved_root}")
    if not sources:
        print("No extra context sources configured.")
        return 0
    for source in sources:
        resolved = resolve_source_path(config.resolved_root, source)
        status = "ok" if resolved.exists() else "missing"
        enabled = "enabled" if source.enabled else "disabled"
        print(f"{source.name}\t{source.kind}\t{enabled}\t{status}\t{resolved}")
    return 0


def command_sources_remove(args: Namespace) -> int:
    removed = remove_context_source(args.root, args.name)
    if not removed:
        print(f"No context source named {args.name!r}.")
        return 1
    print(f"Removed context source: {args.name}")
    print("Run `lwco warm` to refresh the cached context.")
    return 0


def command_ui(args: Namespace) -> int:
    run_ui(args.root, host=args.host, port=args.port)
    return 0


_GENERATED_FILES = (
    "context_snapshot.json",
    "context_capsule.json",
    "last_anthropic_usage.json",
    "usage_ledger.jsonl",
)


def command_clear(args: Namespace) -> int:
    config = load_config(args.root)
    sync_dir = config.resolved_sync_dir

    targets: list[Path] = [sync_dir / name for name in _GENERATED_FILES]
    uploads_dir = sync_dir / "uploads"
    if args.uploads and uploads_dir.exists():
        targets.append(uploads_dir)

    existing = [t for t in targets if t.exists()]
    if not existing:
        print("Nothing to clear — no generated files found.")
        return 0

    if not args.yes:
        print("The following will be permanently deleted:")
        for path in existing:
            print(f"  {path}")
        answer = input("Proceed? [y/N] ").strip().lower()
        if answer not in {"y", "yes"}:
            print("Aborted.")
            return 1

    removed: list[str] = []
    for path in existing:
        if path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink()
        removed.append(str(path))

    for r in removed:
        print(f"Deleted: {r}")
    print(
        "\nCache cleared. Run `lwco warm` to rebuild the context capsule from scratch."
    )
    return 0


def command_doctor(args: Namespace) -> int:
    config = load_config(args.root)
    print(f"Python: {sys.version.split()[0]}")
    print(f"Workspace: {config.resolved_root}")
    print(f"Sync dir: {config.resolved_sync_dir}")
    print(f".env: {'found' if (config.resolved_root / '.env').exists() else 'missing'}")
    print(f"Model: {config.anthropic_model}")
    print(f"ANTHROPIC_API_KEY: {_env_health('ANTHROPIC_API_KEY', secret=True)}")
    print(f"ANTHROPIC_MODEL: {_env_health('ANTHROPIC_MODEL')}")
    print(f"Context sources: {len(config.context_sources)} extra")
    print(f"anthropic package: {'installed' if importlib.util.find_spec('anthropic') else 'missing'}")
    return 0


def record_usage(config: Any, *, command: str, usage: dict[str, Any]) -> None:
    ensure_sync_dir(config)
    write_json(config.usage_path, usage)
    append_usage_event(
        config.usage_ledger_path,
        command=command,
        model=config.anthropic_model,
        usage=usage,
    )
    cache_read = int(usage.get("cache_read_input_tokens", 0) or 0)
    cache_write = int(usage.get("cache_creation_input_tokens", 0) or 0)
    print(f"\n[Usage] Saved tokens (cache hit): {cache_read:,} | Written to cache: {cache_write:,}")


def print_json(value: Any) -> None:
    import json

    print(json.dumps(value, indent=2, sort_keys=True))


def _env_health(key: str, *, secret: bool = False) -> str:
    value = os.getenv(key)
    if not value:
        return "missing"

    details = [f"set from {env_source(key)}"]
    if secret:
        details.append(f"{len(value)} chars")
        if value != value.strip():
            details.append("has surrounding whitespace")
        if key == "ANTHROPIC_API_KEY" and not value.strip().startswith("sk-ant-"):
            details.append("does not start with sk-ant-")
    return ", ".join(details)


def format_known_error(exc: Exception) -> str | None:
    class_name = exc.__class__.__name__
    module_name = exc.__class__.__module__
    text = str(exc)

    if class_name == "AuthenticationError" and module_name.startswith("anthropic"):
        return (
            "Anthropic authentication failed: the value in ANTHROPIC_API_KEY was rejected.\n\n"
            "If you rotated the key in .env, your shell may still be overriding it with an older value.\n"
            "Run:\n"
            "  unset ANTHROPIC_API_KEY\n"
            "Or explicitly export the new key:\n"
            "  export ANTHROPIC_API_KEY=\"sk-ant-...\"\n"
            "Then rerun:\n"
            "  lwco doctor\n"
            "  lwco warm"
        )

    if class_name in {"PermissionDeniedError", "NotFoundError"} and module_name.startswith("anthropic"):
        return f"Anthropic API request failed: {text}"

    if class_name == "RateLimitError" and module_name.startswith("anthropic"):
        return (
            "Anthropic rate limit hit while warming the context cache. "
            "Wait a bit, then rerun `lwco warm`."
        )

    if "The Anthropic SDK is not installed" in text:
        return text

    return None
