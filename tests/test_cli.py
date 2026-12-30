import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from schemaguard.report import html_report
from schemaguard.scan import scan_csv
from schemaguard.schema import load_schema

def command(*args):
    return subprocess.run([sys.executable, "-m", "schemaguard", *map(str,args)],
                          text=True, capture_output=True)

class CliTests(unittest.TestCase):
    def test_end_to_end(self):
        with tempfile.TemporaryDirectory() as root:
            base, result, html, db = [Path(root) / x for x in ("base.json", "report.json", "report.html", "runs.db")]
            run = command("baseline","examples/reference.csv","--schema","examples/schema.json",
                          "--output",base,"--history",db)
            self.assertEqual(run.returncode, 0, run.stderr)
            run = command("compare","examples/incoming.csv","--schema","examples/schema.json",
                          "--baseline",base,"--output",result,"--html",html,"--history",db)
            self.assertEqual(run.returncode, 1, run.stderr)
            report = json.loads(result.read_text())
            self.assertFalse(report["gate"]["passed"])
            self.assertIn("baseline drift detected", report["gate"]["reasons"])
            self.assertIn("SchemaGuard / quality workbench", html.read_text())
            run = command("history",db)
            self.assertEqual(run.returncode,0,run.stderr)
            ledger = json.loads(run.stdout)["runs"]
            self.assertEqual([x["passed"] for x in ledger], [0,1])
            self.assertEqual([x["kind"] for x in ledger], ["comparison","scan"])

    def test_gate_and_invalid_input(self):
        run = command("validate","examples/incoming.csv","--schema","examples/schema.json","--max-invalid-rate","0.7")
        self.assertEqual(run.returncode,0,run.stderr)
        self.assertTrue(json.loads(run.stdout)["gate"]["passed"])
        run = command("validate","not-a-file","--schema","examples/schema.json")
        self.assertEqual(run.returncode,2)
        run = command("validate","examples/reference.csv","--schema","examples/schema.json","--output","examples/reference.csv")
        self.assertEqual(run.returncode,2)
        self.assertIn("must not overwrite inputs",run.stderr)

    def test_empty_gate(self):
        with tempfile.TemporaryDirectory() as root:
            p = Path(root) / "empty.csv"
            fields = load_schema("examples/schema.json").names
            p.write_text(",".join(fields)+"\n")
            self.assertEqual(command("validate",p,"--schema","examples/schema.json").returncode, 1)
            self.assertEqual(command("validate",p,"--schema","examples/schema.json","--allow-empty").returncode, 0)

    def test_html_escape(self):
        report = scan_csv("examples/reference.csv", load_schema("examples/schema.json"))
        report["dataset"] = "<script>alert(1)</script>"
        report["diagnostics"] = [{"row": 1, "column": "<img src=x>", "code": "TEST", "detail": "<script>"}]
        html = html_report(report)
        self.assertNotIn("<script>", html)
        self.assertNotIn("<img src=x>", html)
        self.assertIn("&lt;script&gt;", html)
