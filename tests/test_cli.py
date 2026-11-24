import csv
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


def run(*args):
    return subprocess.run([sys.executable, "-m", "splitwitness", *map(str, args)],
                          capture_output=True, text=True, encoding="utf-8")


class CliTests(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.root = Path(self.scratch.name)

    def test_demo_reports_and_ci_fail(self):
        report = self.root / "report.json"
        demo = run("demo", "--out", report, "--fail-on-findings")
        self.assertEqual(demo.returncode, 1, demo.stderr)
        r = json.loads(report.read_text("utf-8"))
        self.assertEqual((r["flagged_rows"], r["test_rows"], r["train_rows"]), (5, 8, 6))
        self.assertEqual([c["flagged_rows"] for c in r["checks"]], [1, 2, 2, 2])
        self.assertEqual(r["checks"][1]["witnesses"][1], {"test_row": 2, "train_row": 2, "shared": 8, "union": 9})
        page = self.root / "portable.html"
        self.assertEqual(run("demo", "--out", page).returncode, 0)
        self.assertIn("5 of 8", page.read_text("utf-8"))

    def test_multiline_bom_csv_record_numbers(self):
        train, test = (self.root / name for name in ("train.csv", "test.csv"))
        for path, words in ((train, ["one\nline", "two,three"]), (test, ["different", "two,three"])):
            with path.open("w", newline="", encoding="utf-8-sig") as f:
                writer = csv.writer(f)
                writer.writerow(["note"])
                for text in words:
                    writer.writerow([text])
        out = self.root / "result.json"
        self.assertEqual(run("audit", train, test, "--key", "note", "--out", out).returncode, 0)
        self.assertEqual(json.loads(out.read_text("utf-8"))["checks"][0]["witnesses"], [{"train_row": 2, "test_row": 2}])

    def test_strict_exit_codes_and_preserve_existing_report_on_error(self):
        a, b, out = (self.root / s for s in ("a.csv", "b.csv", "existing.html"))
        a.write_text("g,h\nA,1\n", encoding="utf-8")
        out.write_text("previous", encoding="utf-8")
        def check():
            return run("audit", a, b, "--group", "g", "--out", out, "--fail-on-findings")
        for content in ("g,g\nA,A\n", "other\nx\n", 'g,h\n"unterminated,x\n', "g,h\nx\n"):
            b.write_text(content, encoding="utf-8")
            self.assertEqual(check().returncode, 2)
            self.assertEqual(out.read_text("utf-8"), "previous")
        b.write_text("g,h\nB,2\n", encoding="utf-8")
        self.assertEqual(check().returncode, 0)
        b.write_text("g,h\n,2\n", encoding="utf-8")
        self.assertEqual(check().returncode, 2)
        self.assertIn("Coverage is incomplete", out.read_text("utf-8"))
        b.write_text("g,h\nA,2\n", encoding="utf-8")
        self.assertEqual(check().returncode, 1)
        self.assertEqual(run("audit", a, b, "--key", "g", "--out", a).returncode, 2)
        self.assertEqual(a.read_text("utf-8"), "g,h\nA,1\n")
