from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lwco.capsule import build_local_capsule, snapshot_fingerprint, validate_capsule_shape


class CapsuleTests(unittest.TestCase):
    def test_local_capsule_matches_required_shape(self) -> None:
        snapshot = {
            "schema_version": "snapshot.v1",
            "generated_at": "2026-05-22T00:00:00+00:00",
            "root": "/tmp/demo",
            "stats": {"file_count": 1, "total_bytes": 7, "skipped": {}},
            "files": [
                {
                    "path": "README.md",
                    "size": 7,
                    "mtime_ns": 1,
                    "sha256": "abc",
                    "language": "markdown",
                    "text_excerpt": "# Demo",
                    "truncated": False,
                    "skipped_reason": "",
                }
            ],
        }

        capsule = build_local_capsule(snapshot)

        validate_capsule_shape(capsule)
        self.assertEqual(capsule["workspace"]["file_count"], 1)
        self.assertTrue(capsule["architecture"])
        self.assertTrue(snapshot_fingerprint(snapshot))


if __name__ == "__main__":
    unittest.main()
