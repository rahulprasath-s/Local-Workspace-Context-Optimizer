from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
import json


@dataclass(frozen=True)
class ModelPricing:
    family: str
    base_input_per_mtok: float
    cache_write_5m_per_mtok: float
    cache_write_1h_per_mtok: float
    cache_read_per_mtok: float
    output_per_mtok: float


PRICING_BY_FAMILY = {
    "sonnet": ModelPricing(
        family="sonnet",
        base_input_per_mtok=3.00,
        cache_write_5m_per_mtok=3.75,
        cache_write_1h_per_mtok=6.00,
        cache_read_per_mtok=0.30,
        output_per_mtok=15.00,
    ),
    "opus": ModelPricing(
        family="opus",
        base_input_per_mtok=15.00,
        cache_write_5m_per_mtok=18.75,
        cache_write_1h_per_mtok=30.00,
        cache_read_per_mtok=1.50,
        output_per_mtok=75.00,
    ),
    "haiku": ModelPricing(
        family="haiku",
        base_input_per_mtok=0.80,
        cache_write_5m_per_mtok=1.00,
        cache_write_1h_per_mtok=1.60,
        cache_read_per_mtok=0.08,
        output_per_mtok=4.00,
    ),
}


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def append_usage_event(
    ledger_path: Path,
    *,
    command: str,
    model: str,
    usage: dict[str, Any],
) -> None:
    if not usage:
        return
    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "schema_version": "usage_event.v1",
        "created_at": utc_now_iso(),
        "command": command,
        "model": model,
        "usage": usage,
    }
    with ledger_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, sort_keys=True) + "\n")


def load_usage_events(ledger_path: Path) -> list[dict[str, Any]]:
    if not ledger_path.exists():
        return []
    events = []
    for line in ledger_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        events.append(json.loads(line))
    return events


def summarize_usage(events: list[dict[str, Any]]) -> dict[str, Any]:
    totals = {
        "calls": len(events),
        "input_tokens": 0,
        "cache_creation_input_tokens": 0,
        "cache_creation_5m_input_tokens": 0,
        "cache_creation_1h_input_tokens": 0,
        "cache_read_input_tokens": 0,
        "output_tokens": 0,
    }
    by_command: dict[str, int] = {}
    models: dict[str, int] = {}

    for event in events:
        usage = dict(event.get("usage", {}))
        command = str(event.get("command", "unknown"))
        model = str(event.get("model", "unknown"))
        by_command[command] = by_command.get(command, 0) + 1
        models[model] = models.get(model, 0) + 1

        cache_creation = usage.get("cache_creation") or {}
        creation_5m = int(cache_creation.get("ephemeral_5m_input_tokens", 0) or 0)
        creation_1h = int(cache_creation.get("ephemeral_1h_input_tokens", 0) or 0)
        creation_total = int(usage.get("cache_creation_input_tokens", 0) or 0)
        if creation_total and not (creation_5m or creation_1h):
            creation_5m = creation_total

        totals["input_tokens"] += int(usage.get("input_tokens", 0) or 0)
        totals["cache_creation_input_tokens"] += creation_total or creation_5m + creation_1h
        totals["cache_creation_5m_input_tokens"] += creation_5m
        totals["cache_creation_1h_input_tokens"] += creation_1h
        totals["cache_read_input_tokens"] += int(usage.get("cache_read_input_tokens", 0) or 0)
        totals["output_tokens"] += int(usage.get("output_tokens", 0) or 0)

    total_input_equivalent = (
        totals["input_tokens"]
        + totals["cache_creation_input_tokens"]
        + totals["cache_read_input_tokens"]
    )
    totals["total_input_equivalent_tokens"] = total_input_equivalent
    totals["cache_hit_ratio"] = (
        totals["cache_read_input_tokens"] / total_input_equivalent
        if total_input_equivalent
        else 0.0
    )
    totals["by_command"] = by_command
    totals["models"] = models
    totals["pricing"] = estimate_costs(totals, dominant_model(models))
    return totals


def dominant_model(models: dict[str, int]) -> str:
    if not models:
        return ""
    return max(models.items(), key=lambda item: item[1])[0]


def estimate_costs(summary: dict[str, Any], model: str) -> dict[str, Any]:
    pricing = pricing_for_model(model)
    if pricing is None:
        return {"model": model, "available": False}

    input_tokens = int(summary["input_tokens"])
    creation_5m = int(summary["cache_creation_5m_input_tokens"])
    creation_1h = int(summary["cache_creation_1h_input_tokens"])
    cache_read = int(summary["cache_read_input_tokens"])
    output_tokens = int(summary["output_tokens"])
    creation_total = int(summary["cache_creation_input_tokens"])

    actual = (
        input_tokens * pricing.base_input_per_mtok
        + creation_5m * pricing.cache_write_5m_per_mtok
        + creation_1h * pricing.cache_write_1h_per_mtok
        + cache_read * pricing.cache_read_per_mtok
        + output_tokens * pricing.output_per_mtok
    ) / 1_000_000
    no_cache = (
        (input_tokens + creation_total + cache_read) * pricing.base_input_per_mtok
        + output_tokens * pricing.output_per_mtok
    ) / 1_000_000
    savings = no_cache - actual
    return {
        "available": True,
        "model": model,
        "pricing_family": pricing.family,
        "actual_cached_cost_usd": actual,
        "baseline_no_cache_cost_usd": no_cache,
        "estimated_savings_usd": savings,
        "estimated_savings_percent": savings / no_cache if no_cache else 0.0,
    }


def pricing_for_model(model: str) -> ModelPricing | None:
    lower = model.lower()
    if "sonnet" in lower:
        return PRICING_BY_FAMILY["sonnet"]
    if "opus" in lower:
        return PRICING_BY_FAMILY["opus"]
    if "haiku" in lower:
        return PRICING_BY_FAMILY["haiku"]
    return None


def format_usage_report(summary: dict[str, Any]) -> str:
    pricing = dict(summary.get("pricing", {}))
    lines = [
        "--- Metrics ---",
        f"Calls: {summary['calls']}",
        f"Tokens Saved (Cache Hits): {summary['cache_read_input_tokens']:,} ({summary['cache_hit_ratio']:.1%})",
    ]
    if pricing.get("available"):
        lines.append(
            f"Money Saved: ${pricing['estimated_savings_usd']:.6f} ({pricing['estimated_savings_percent']:.1%})"
        )
    else:
        lines.append(f"No built-in pricing for model: {pricing.get('model', 'unknown')}")
    return "\n".join(lines)
