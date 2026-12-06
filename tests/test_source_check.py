from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"


class SourceCheckTests(unittest.TestCase):
    def test_normalize_and_substring(self) -> None:
        sys.path.insert(0, str(SCRIPTS))
        import source_check

        self.assertTrue(source_check.check_quote("hello world", "xx hello   world yy")[0])
        self.assertFalse(source_check.check_quote("missing line", "hello world")[0])
        self.assertFalse(source_check.check_quote("   ", "hello world")[0])

    def test_stub_pipeline_drops_failing_quote(self) -> None:
        with tempfile.TemporaryDirectory() as raw:
            work = Path(raw)
            note_dir = work / "digests"
            log_path = work / "source-check-2026-01-15.json"
            proc = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPTS / "run_digest.py"),
                    "--stub",
                    "--feeds",
                    "fixtures/sample-feeds.txt",
                    "--date",
                    "2026-01-15",
                    "--out-dir",
                    str(note_dir),
                    "--log",
                    str(log_path),
                ],
                cwd=ROOT,
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
            note = (note_dir / "2026-01-15.md").read_text(encoding="utf-8")
            log = json.loads(log_path.read_text(encoding="utf-8"))
            self.assertEqual(log["lines_checked"], 4)
            self.assertEqual(log["lines_flagged"], 1)
            self.assertIn("citation-survey", log["first_flagged_line"])
            self.assertIn("This quoted passage does not appear in the fetched source text.", log["first_flagged_line"])
            self.assertIn("Analysis:", note)
            self.assertNotIn("My take:", note)
            self.assertIn("Open models get a smaller on-device runtime", note)
            self.assertIn("Labs publish a shared eval for tool-using agents", note)
            self.assertIn("Cloud providers drop a new context-caching option", note)
            self.assertNotIn("A survey of citation practices in generated briefs", note)
            self.assertIn("a compact runtime that runs a 3B open model", note)
            self.assertEqual(note.count("^## ") if False else note.count("\n## "), 3)


if __name__ == "__main__":
    unittest.main()
