from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lwco.capsule import build_local_capsule, stable_context_json, validate_capsule_shape
from lwco.config import load_config
from lwco.scanner import scan_workspace
from lwco.sources import add_context_source, list_context_sources, remove_context_source


class SourcesTests(unittest.TestCase):
    def test_add_markdown_source_is_scanned_and_capsuled(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            parent = Path(tmp)
            root = parent / "workspace"
            root.mkdir()
            (root / "README.md").write_text("# Workspace\n", encoding="utf-8")
            doc = parent / "handbook.md"
            doc.write_text("# Handbook\nShared project context.\n", encoding="utf-8")

            source = add_context_source(root, doc, name="handbook")
            config = load_config(root)
            snapshot = scan_workspace(config)
            paths = {file["path"] for file in snapshot["files"]}
            capsule = build_local_capsule(snapshot)
            stable_context = stable_context_json(snapshot)

            self.assertEqual(source.kind, "markdown")
            self.assertIn("sources/handbook/handbook.md", paths)
            self.assertEqual(snapshot["stats"]["source_count"], 2)
            self.assertEqual(capsule["sources"][1]["name"], "handbook")
            self.assertIn("sources/handbook/handbook.md", stable_context)
            validate_capsule_shape(capsule)

    def test_remove_context_source(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            root.mkdir()
            repo = Path(tmp) / "library"
            repo.mkdir()
            (repo / "README.md").write_text("# Library\n", encoding="utf-8")

            add_context_source(root, repo, name="library")
            self.assertEqual(len(list_context_sources(root)), 1)

            removed = remove_context_source(root, "library")

            self.assertTrue(removed)
            self.assertEqual(list_context_sources(root), [])


if __name__ == "__main__":
    unittest.main()
