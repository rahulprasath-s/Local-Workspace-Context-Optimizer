from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lwco.anthropic_api import build_cached_system_blocks, capsule_tool


class AnthropicPayloadTests(unittest.TestCase):
    def test_capsule_tool_is_strict_and_cacheable(self) -> None:
        tool = capsule_tool()

        self.assertTrue(tool["strict"])
        self.assertEqual(tool["cache_control"], {"type": "ephemeral"})
        self.assertEqual(tool["input_schema"]["additionalProperties"], False)

    def test_system_context_has_explicit_cache_breakpoint(self) -> None:
        blocks = build_cached_system_blocks("{}")

        self.assertEqual(blocks[-1]["cache_control"], {"type": "ephemeral"})


if __name__ == "__main__":
    unittest.main()
