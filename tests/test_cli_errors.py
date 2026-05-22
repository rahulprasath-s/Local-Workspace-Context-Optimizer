from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lwco.cli import format_known_error


class FakeAnthropicAuthenticationError(Exception):
    pass


FakeAnthropicAuthenticationError.__name__ = "AuthenticationError"
FakeAnthropicAuthenticationError.__module__ = "anthropic"


class CliErrorTests(unittest.TestCase):
    def test_formats_anthropic_authentication_error(self) -> None:
        message = format_known_error(FakeAnthropicAuthenticationError("invalid x-api-key"))

        self.assertIsNotNone(message)
        assert message is not None
        self.assertIn("ANTHROPIC_API_KEY", message)
        self.assertIn("unset ANTHROPIC_API_KEY", message)
        self.assertIn("lwco warm", message)


if __name__ == "__main__":
    unittest.main()
