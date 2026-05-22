from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lwco.metrics import append_usage_event, format_usage_report, load_usage_events, summarize_usage


class MetricsTests(unittest.TestCase):
    def test_usage_summary_quantifies_cache_hits_and_savings(self) -> None:
        events = [
            {
                "command": "warm",
                "model": "claude-sonnet-4-6",
                "usage": {
                    "input_tokens": 20,
                    "cache_creation_input_tokens": 1000,
                    "cache_read_input_tokens": 0,
                    "output_tokens": 50,
                    "cache_creation": {"ephemeral_5m_input_tokens": 1000},
                },
            },
            {
                "command": "ask",
                "model": "claude-sonnet-4-6",
                "usage": {
                    "input_tokens": 30,
                    "cache_creation_input_tokens": 0,
                    "cache_read_input_tokens": 1000,
                    "output_tokens": 40,
                },
            },
        ]

        summary = summarize_usage(events)
        report = format_usage_report(summary)

        self.assertEqual(summary["calls"], 2)
        self.assertEqual(summary["cache_read_input_tokens"], 1000)
        self.assertGreater(summary["pricing"]["estimated_savings_usd"], 0)
        self.assertIn("Cache read tokens: 1,000", report)
        self.assertIn("Estimated saved:", report)

    def test_append_and_load_usage_events(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ledger_path = Path(tmp) / "usage_ledger.jsonl"

            append_usage_event(
                ledger_path,
                command="ask",
                model="claude-sonnet-4-6",
                usage={"input_tokens": 1, "output_tokens": 2},
            )

            events = load_usage_events(ledger_path)
            self.assertEqual(events[0]["command"], "ask")
            self.assertEqual(events[0]["usage"]["output_tokens"], 2)


if __name__ == "__main__":
    unittest.main()
