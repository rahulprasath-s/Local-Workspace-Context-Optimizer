from __future__ import annotations

from copy import deepcopy
from typing import Any
import json
import os

from .capsule import CAPSULE_SCHEMA, stable_context_json, validate_capsule_shape


SYSTEM_INSTRUCTIONS = """You are Local Workspace Context Optimizer.

Your job is to turn a local workspace snapshot into a compact, accurate context capsule for developer-agent workflows. Preserve architecture, entrypoints, recent changes, risks, and cache-key hints. Do not invent files or dependencies that are not supported by the snapshot.
"""


def capsule_tool() -> dict[str, Any]:
    return {
        "name": "write_context_capsule",
        "description": (
            "Write the complete Context Capsule for the scanned workspace. "
            "Use this tool exactly once when asked to compress a workspace snapshot. "
            "Every field must be grounded in the provided snapshot; use empty arrays "
            "when there is no evidence for a section."
        ),
        "strict": True,
        "input_schema": deepcopy(CAPSULE_SCHEMA),
        "cache_control": {"type": "ephemeral", "ttl": "1h"},
    }


def build_cached_system_blocks(stable_context: str) -> list[dict[str, Any]]:
    return [
        {"type": "text", "text": SYSTEM_INSTRUCTIONS},
        {
            "type": "text",
            "text": stable_context,
            "cache_control": {"type": "ephemeral", "ttl": "1h"},
        },
    ]


class AnthropicGateway:
    def __init__(self, model: str | None = None, api_key: str | None = None) -> None:
        try:
            import anthropic
        except ImportError as exc:
            raise RuntimeError(
                "The Anthropic SDK is not installed. Install it with "
                "`python -m pip install 'local-workspace-context-optimizer[anthropic]'` "
                "or `python -m pip install anthropic`."
            ) from exc

        self.model = model or os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-6")
        self.client = anthropic.Anthropic(api_key=api_key) if api_key else anthropic.Anthropic()

    def create_context_capsule(
        self,
        snapshot: dict[str, Any],
        *,
        max_tokens: int = 4096,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        response = self.client.messages.create(
            model=self.model,
            max_tokens=max_tokens,
            system=build_cached_system_blocks(stable_context_json(snapshot)),
            tools=[capsule_tool()],
            tool_choice={"type": "tool", "name": "write_context_capsule"},
            messages=[
                {
                    "role": "user",
                    "content": (
                        "Distill the cached workspace snapshot into a Context Capsule. "
                        "Call write_context_capsule with the full capsule payload."
                    ),
                }
            ],
        )
        capsule = _extract_tool_input(response, "write_context_capsule")
        validate_capsule_shape(capsule)
        return capsule, _usage_to_dict(response)

    def ask(
        self,
        capsule: dict[str, Any],
        question: str,
        *,
        max_tokens: int = 2048,
    ) -> tuple[str, dict[str, Any]]:
        stable_context = json.dumps(capsule, indent=2, sort_keys=True)
        response = self.client.messages.create(
            model=self.model,
            max_tokens=max_tokens,
            system=build_cached_system_blocks(stable_context),
            messages=[
                {
                    "role": "user",
                    "content": question,
                }
            ],
        )
        return _extract_text(response), _usage_to_dict(response)


def _extract_tool_input(response: Any, tool_name: str) -> dict[str, Any]:
    for block in getattr(response, "content", []):
        block_type = _block_get(block, "type")
        name = _block_get(block, "name")
        if block_type == "tool_use" and name == tool_name:
            value = _block_get(block, "input")
            if isinstance(value, dict):
                return value
    raise RuntimeError(f"Claude did not return a {tool_name} tool_use block.")


def _extract_text(response: Any) -> str:
    chunks: list[str] = []
    for block in getattr(response, "content", []):
        if _block_get(block, "type") == "text":
            text = _block_get(block, "text")
            if isinstance(text, str):
                chunks.append(text)
    return "\n".join(chunks).strip()


def _block_get(block: Any, key: str) -> Any:
    if isinstance(block, dict):
        return block.get(key)
    return getattr(block, key, None)


def _usage_to_dict(response: Any) -> dict[str, Any]:
    usage = getattr(response, "usage", None)
    if usage is None:
        return {}
    if hasattr(usage, "model_dump"):
        return usage.model_dump()
    if isinstance(usage, dict):
        return usage
    return {
        key: getattr(usage, key)
        for key in dir(usage)
        if not key.startswith("_") and isinstance(getattr(usage, key), (int, str, float, type(None)))
    }
