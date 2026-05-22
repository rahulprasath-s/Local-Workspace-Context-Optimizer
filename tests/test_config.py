from pathlib import Path
import os
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lwco.config import env_source, load_config, parse_dotenv


class ConfigTests(unittest.TestCase):
    def test_load_config_reads_dotenv_without_overriding_shell(self) -> None:
        old_key = os.environ.pop("ANTHROPIC_API_KEY", None)
        old_model = os.environ.get("ANTHROPIC_MODEL")
        os.environ["ANTHROPIC_MODEL"] = "shell-model"
        try:
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / ".env").write_text(
                    "ANTHROPIC_API_KEY='sk-ant-test'\nANTHROPIC_MODEL=env-model\n",
                    encoding="utf-8",
                )

                config = load_config(root)

                self.assertEqual(os.environ["ANTHROPIC_API_KEY"], "sk-ant-test")
                self.assertEqual(env_source("ANTHROPIC_API_KEY"), ".env")
                self.assertEqual(config.anthropic_model, "shell-model")
                self.assertEqual(env_source("ANTHROPIC_MODEL"), "shell env (.env was skipped)")
        finally:
            if old_key is None:
                os.environ.pop("ANTHROPIC_API_KEY", None)
            else:
                os.environ["ANTHROPIC_API_KEY"] = old_key
            if old_model is None:
                os.environ.pop("ANTHROPIC_MODEL", None)
            else:
                os.environ["ANTHROPIC_MODEL"] = old_model

    def test_parse_dotenv_uses_last_duplicate_value(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env_path = Path(tmp) / ".env"
            env_path.write_text(
                "ANTHROPIC_API_KEY=old\nANTHROPIC_API_KEY=new\n",
                encoding="utf-8",
            )

            values = parse_dotenv(env_path)

            self.assertEqual(values["ANTHROPIC_API_KEY"], "new")


if __name__ == "__main__":
    unittest.main()
