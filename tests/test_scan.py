from pathlib import Path
import tempfile
import unittest
import json
from schemaguard.schema import load_schema
from schemaguard.scan import scan_csv, InputError

class ScanTests(unittest.TestCase):
    def setUp(self):
        self.schema = load_schema("examples/schema.json")

    def test_baseline_clean(self):
        report = scan_csv("examples/reference.csv", self.schema)
        self.assertEqual(report["rows"], 6)
        self.assertEqual(report["invalid_rows"], 0)
        self.assertEqual(report["profiles"]["note"]["missing"], 5)
        self.assertAlmostEqual(report["profiles"]["temperature_c"]["numeric"]["mean"], 23.5)
        self.assertEqual(report["profiles"]["device_id"]["categories"], {
            "DEVICE-A": 3, "DEVICE-B": 2, "DEVICE-C": 1})
        self.assertNotIn("categories", report["profiles"]["inspection_id"])

    def test_incoming_multiple_rules_and_limit(self):
        report = scan_csv("examples/incoming.csv", self.schema, max_diagnostics=2)
        self.assertEqual(report["rows"], 6)
        self.assertEqual(report["invalid_rows"], 4)
        self.assertEqual(report["rule_counts"], {
            "ALLOWED": 1, "DUPLICATE": 1, "MIN": 2,
            "PATTERN": 1, "RELATIONSHIP": 2, "TYPE": 2})
        self.assertEqual(report["error_count"], 9)
        self.assertEqual(len(report["diagnostics"]), 2)
        self.assertEqual(report["omitted_diagnostics"], 7)
        self.assertNotIn("DEVICE-X", json.dumps(report["diagnostics"]))

    def test_header_and_width(self):
        with tempfile.TemporaryDirectory() as root:
            p = Path(root) / "data.csv"
            p.write_text("a,a\n1,2\n")
            with self.assertRaises(InputError):
                scan_csv(p, self.schema)
            p.write_text(",".join(self.schema.names) + "\n1,2\n")
            report = scan_csv(p, self.schema)
            self.assertEqual(report["rule_counts"], {"ROW_WIDTH": 1})
            self.assertEqual(report["profiled_rows"], 0)
            p.write_text("wrong\n1\n")
            with self.assertRaises(InputError):
                scan_csv(p, self.schema)
            p.write_text(",".join(self.schema.names) + ',extra\n')
            with self.assertRaises(InputError):
                scan_csv(p, self.schema)

    def test_required_and_malformed_csv(self):
        with tempfile.TemporaryDirectory() as root:
            p = Path(root) / "data.csv"
            p.write_text(",".join(self.schema.names) + "\n" + "," * 9 + "\n")
            report = scan_csv(p, self.schema)
            self.assertEqual(report["rule_counts"], {"REQUIRED": 9})
            self.assertEqual(report["profiles"]["inspection_id"]["missing"], 1)
            p.write_text(",".join(self.schema.names) + '\n"unfinished\n')
            with self.assertRaises(InputError):
                scan_csv(p, self.schema)

    def test_reorder_and_composite_keys(self):
        with tempfile.TemporaryDirectory() as root:
            sp = Path(root) / "schema.json"
            sp.write_text(json.dumps({"version":1,"allow_extra_columns":True,
                "columns":{"a":{"type":"integer"},"b":{"type":"integer"}},
                "unique_keys":[["a","b"]]}))
            p = Path(root) / "data.csv"
            p.write_text("b,extra,a\n01,x,2\n1,y,2\n1,z,3\n")
            report = scan_csv(p, load_schema(sp))
            self.assertEqual(report["rule_counts"], {"DUPLICATE": 1})
            self.assertEqual(report["diagnostics"][0]["row"], 2)
            self.assertEqual(report["diagnostics"][0]["detail"], "first seen at row 1")

    def test_category_cap(self):
        with tempfile.TemporaryDirectory() as root:
            sp = Path(root) / "s.json"
            sp.write_text('{"version":1,"columns":{"x":{"type":"string","profile_categories":true}}}')
            p = Path(root) / "d.csv"
            p.write_text("x\n"+"\n".join(str(i) for i in range(101)))
            report = scan_csv(p, load_schema(sp))
            self.assertIsNone(report["profiles"]["x"]["categories"])
            self.assertTrue(report["profiles"]["x"]["category_overflow"])
