import csv
import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory

from cephbenchlens.cli import main

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class CLI(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def call(self, *args, fail=False):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(list(map(str, args)))
        self.assertEqual(code, int(fail), err.getvalue())
        if fail:
            self.assertEqual(out.getvalue(), "")
            self.assertIn("cephbenchlens:", err.getvalue())
            return err.getvalue()
        self.assertEqual(err.getvalue(), "")
        return out.getvalue()

    def test_example(self):
        result = self.call("analyze", EXAMPLES / "baseline")
        self.assertIn("CephBenchLens", result)
        self.assertIn("30,000", result)
        self.assertIn("12,200", result)

    def test_csv(self):
        text = self.call("compare", EXAMPLES / "baseline", EXAMPLES / "tuned", "--format", "csv")
        rows = list(csv.DictReader(io.StringIO(text)))
        self.assertEqual(len(rows), 10)
        self.assertAlmostEqual(float(rows[0]["Delta %"]), 22.6666667)
        self.assertAlmostEqual(float(rows[3]["Candidate"]), 1.85)

    def test_comparing_different_file_names(self):
        file = self.root / "single.json"
        file.write_bytes((EXAMPLES / "baseline/mixed-4k.json").read_bytes())
        text = self.call("compare", file, EXAMPLES / "tuned/mixed-4k.json", "--format", "markdown")
        self.assertIn("| +22.67% |", text)

    def test_new_html_and_no_overwrite(self):
        output = self.root / "output.html"
        self.call("report", EXAMPLES / "tuned", "-o", output)
        previous = output.read_bytes()
        self.assertIn(b"<!doctype html>", previous)
        self.assertIn(b"<title>CephBenchLens", previous)
        self.call("report", EXAMPLES / "baseline", "-o", output, fail=True)
        self.assertEqual(output.read_bytes(), previous)

    def test_untrusted_labels(self):
        f = self.root / "=1+1<script>.json"
        f.write_text(
            json.dumps({"jobs": [{"jobname": "private-label", "read": {"iops": 12, "bw": 24}}]})
        )
        text = self.call("report", f)
        self.assertNotIn("<script>", text)
        self.assertNotIn("private-label", text)
        self.assertIn("&lt;script&gt;", text)
        self.assertIn("'=1+1", self.call("analyze", f, "--format", "csv"))

    def test_no_partial_result(self):
        self.call("analyze", self.root, fail=True)
        (self.root / "a.json").write_bytes((EXAMPLES / "baseline/mixed-4k.json").read_bytes())
        (self.root / "b.json").write_text("truncated")
        self.call("analyze", self.root, "-o", self.root / "r", fail=True)
        self.assertFalse((self.root / "r").exists())

    def test_slowops(self):
        raw = self.call("slowops", EXAMPLES / "historic-ops.json", "--format", "csv")
        self.assertEqual(list(csv.reader(io.StringIO(raw)))[1][1:], ["4", "2", "2.19"])
        self.call("slowops", EXAMPLES / "baseline", fail=True)
        self.call("slowops", EXAMPLES / "historic-ops.json", "--min-seconds", "-1", fail=True)
