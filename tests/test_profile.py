from copy import deepcopy
import unittest
from schemaguard.scan import scan_csv
from schemaguard.schema import load_schema
from schemaguard.profile import compare_profiles

class DriftTests(unittest.TestCase):
    def setUp(self):
        schema = load_schema("examples/schema.json")
        self.base = scan_csv("examples/reference.csv", schema)
        self.now = scan_csv("examples/incoming.csv", schema)

    def test_real_shift(self):
        drift = compare_profiles(self.base, self.now)
        metrics = {(m["column"], m["metric"]): m for m in drift["metrics"]}
        self.assertTrue(metrics[("temperature_c", "mean_shift")]["flagged"])
        self.assertTrue(metrics[("device_id", "category_tv")]["flagged"])
        self.assertTrue(metrics[("passed", "invalid_rate_delta")]["flagged"])
        self.assertGreater(drift["flagged_count"], 3)

    def test_identical(self):
        drift = compare_profiles(self.base, self.base)
        self.assertEqual(drift["flagged_count"], 0)
        self.assertTrue(all(m["value"] == 0 for m in drift["metrics"]))

    def test_mismatch_and_bad_input(self):
        other = deepcopy(self.base)
        other["schema_fingerprint"] = "wrong"
        with self.assertRaisesRegex(ValueError, "fingerprint"):
            compare_profiles(other, self.now)
        other = deepcopy(self.base)
        other["profiles"]["device_id"]["categories"] = {"x": -1}
        with self.assertRaises(ValueError):
            compare_profiles(other, self.now)
        with self.assertRaises(ValueError):
            compare_profiles(self.base, self.now, mean_threshold=0)

    def test_empty_comparison(self):
        empty = deepcopy(self.base)
        p = empty["profiles"]["temperature_c"]
        p["numeric"] = {"mean": None, "stddev": None, "min": None, "max": None}
        p["missing_rate"] = None
        p["invalid_rate"] = None
        result = compare_profiles(empty, self.now)
        self.assertTrue(all(m["value"] is None for m in result["metrics"] if m["column"] == "temperature_c"))
