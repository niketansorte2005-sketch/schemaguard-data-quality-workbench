"""Run a reproducible local quality pipeline and verify expected outcomes."""
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports"

def run(expected, *args):
    result = subprocess.run([sys.executable, "-m", "schemaguard", *map(str, args)], cwd=ROOT)
    if result.returncode != expected:
        raise RuntimeError(f"expected exit {expected}, got {result.returncode}: {args}")

def main():
    OUT.mkdir(exist_ok=True)
    baseline = OUT / "baseline.json"
    compared = OUT / "comparison.json"
    ledger = OUT / "runs.sqlite"
    schema = "examples/schema.json"
    run(0, "baseline", "examples/reference.csv", "--schema", schema,
        "--output", baseline, "--history", ledger)
    run(1, "compare", "examples/incoming.csv", "--schema", schema,
        "--baseline", baseline, "--output", compared, "--html",
        OUT / "comparison.html", "--history", ledger)
    report = json.loads(compared.read_text(encoding="utf-8"))
    actual = (report["current"]["rows"], report["current"]["invalid_rows"],
              report["current"]["error_count"], report["drift"]["flagged_count"])
    if actual != (6, 4, 9, 11):
        raise RuntimeError(f"unexpected demo results: {actual}")
    print("Demo verified: 6 rows, 4 invalid rows, 9 violations, 11 drift flags.")
    print("Open reports/comparison.html to view the offline dashboard.")

if __name__ == "__main__":
    main()
