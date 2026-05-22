from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lwco.config import OptimizerConfig
from lwco.scanner import scan_workspace


class ScannerTests(unittest.TestCase):
    def test_scan_skips_sync_and_secret_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "README.md").write_text("# Demo\n", encoding="utf-8")
            (root / ".env").write_text("TOKEN=secret\n", encoding="utf-8")
            (root / ".env.example").write_text("TOKEN=\n", encoding="utf-8")
            (root / ".env.sample").write_text("TOKEN=secret\n", encoding="utf-8")
            (root / ".sync").mkdir()
            (root / ".sync" / "context_capsule.json").write_text("{}", encoding="utf-8")

            snapshot = scan_workspace(OptimizerConfig(root=root))
            paths = {file["path"]: file for file in snapshot["files"]}

            self.assertIn("README.md", paths)
            self.assertIn(".env", paths)
            self.assertIn(".env.example", paths)
            self.assertIn(".env.sample", paths)
            self.assertNotIn(".sync/context_capsule.json", paths)
            self.assertEqual(paths[".env"]["skipped_reason"], "secret")
            self.assertEqual(paths[".env.example"]["skipped_reason"], "")
            self.assertEqual(paths[".env.sample"]["skipped_reason"], "secret")
            self.assertEqual(paths["README.md"]["language"], "markdown")


if __name__ == "__main__":
    unittest.main()
