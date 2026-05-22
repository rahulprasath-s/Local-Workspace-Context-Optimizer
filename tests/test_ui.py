from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lwco.config import load_config
from lwco.scanner import scan_workspace
from lwco.ui import add_uploaded_markdown, build_state, run_capsule_action, run_scan_action


class UiTests(unittest.TestCase):
    def test_uploaded_markdown_becomes_context_source(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "README.md").write_text("# Workspace\n", encoding="utf-8")

            source = add_uploaded_markdown(
                root,
                filename="Product Spec.md",
                content="# Product Spec\nUse this for planning.\n",
                name="product-spec",
            )
            config = load_config(root)
            snapshot = scan_workspace(config)
            paths = {file["path"] for file in snapshot["files"]}

            self.assertEqual(source.name, "product-spec")
            self.assertIn("sources/product-spec/product-spec.md", paths)

    def test_state_and_local_actions_return_dashboard_data(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "README.md").write_text("# Workspace\n", encoding="utf-8")

            scan_result = run_scan_action(root)
            capsule_result = run_capsule_action(root, use_claude=False)
            state = build_state(root)

            self.assertTrue(scan_result["ok"])
            self.assertTrue(capsule_result["ok"])
            self.assertEqual(state["snapshot"]["file_count"], 1)
            self.assertIn("Workspace contains", state["capsule"]["summary"])


if __name__ == "__main__":
    unittest.main()
