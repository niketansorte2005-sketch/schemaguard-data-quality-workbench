import json
from pathlib import Path
import tempfile
import unittest
from datetime import date
from schemaguard.schema import FieldError, SchemaError, load_schema, typed_value

class SchemaTests(unittest.TestCase):
    def test_values(self):
        self.assertEqual(typed_value("integer", " +12 "), 12)
        self.assertEqual(typed_value("number", "-2.5e1"), -25.0)
        self.assertEqual(typed_value("date", "2024-02-29"), date(2024, 2, 29))
        self.assertIs(typed_value("boolean", "FALSE"), False)
        self.assertIs(typed_value("boolean", "1"), True)
        self.assertEqual(typed_value("string", " hello "), "hello")

    def test_reject_bad_values(self):
        for kind, value in [("integer", "2.0"), ("integer", "1_0"), ("number", "NaN"),
            ("number", "inf"), ("number", "1e101"), ("number", "1_000"),
            ("number", "∞"), ("date", "2023-02-29"), ("date", "20240229"),
            ("boolean", "yes")]:
            with self.subTest(kind=kind, value=value), self.assertRaises(FieldError):
                typed_value(kind, value)

    def test_schema_constraints(self):
        path = Path("examples/schema.json")
        schema = load_schema(path)
        field = next(x for x in schema.fields if x.name == "temperature_c")
        self.assertEqual(field.validate("22"), (22.0, []))
        self.assertEqual(field.validate("101")[-1], ["MAX"])
        field = next(x for x in schema.fields if x.name == "device_id")
        self.assertEqual(field.validate("DEVICE-X")[-1], ["PATTERN", "ALLOWED"])
        self.assertEqual(len(schema.relationships), 2)

    def test_schema_errors(self):
        with tempfile.TemporaryDirectory() as root:
            p = Path(root) / "schema.json"
            cases = [
                '{"version":1,"version":1,"columns":{}}',
                '{"version":1,"columns":{"x":{"type":"number","min":NaN}}}',
                '{"version":1,"columns":{"x":{"type":"number","wat":1}}}',
                '{"version":1,"columns":{"x":{"type":"integer","min":2.5}}}',
                '{"version":1,"columns":{"x":{"type":"date","pattern":"x"}}}',
                '{"version":1,"columns":{"x":{"type":"string","pattern":"["}}}',
                '{"version":1,"columns":{"x":{"type":"string","nullable":"yes"}}}',
                '{"version":1,"columns":{"x":{"type":"number","min":5,"max":1}}}',
                '{"version":1,"columns":{"x":{"type":"integer","allowed":["bad"]}}}',
                '{"version":1,"columns":{"x":{"type":"integer"}},"unique_keys":[["z"]]}',
                '{"version":1,"columns":{"x":{"type":"string"}},"relationships":[{"left":"x","right":"x","operator":"lt"}]}'
            ]
            for content in cases:
                p.write_text(content)
                with self.subTest(content=content), self.assertRaises(SchemaError):
                    load_schema(p)

    def test_fingerprint_order_independence(self):
        obj = json.loads(Path("examples/schema.json").read_text())
        with tempfile.TemporaryDirectory() as root:
            p = Path(root) / "schema.json"
            p.write_text(json.dumps(obj, sort_keys=True))
            self.assertEqual(load_schema(p).fingerprint, load_schema("examples/schema.json").fingerprint)
