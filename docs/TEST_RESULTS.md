# Verification record

Test date: 30 December 2026. Python 3.12.16; local Linux cloud development environment. Standard-library runtime, no external services contacted.

## Unit and integration suite

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```

Final run: **19 tests, 19 passed, 0 failures/errors**.

| Test module | Cases | Covered behaviors |
| --- | ---: | --- |
| test_schema | 5 | typed parsing, invalid values, constraints, invalid schema, fingerprint |
| test_scan | 6 | clean scan, violation counts, diagnostic clipping, header/width checks, required fields, malformed input, composite keys, category cap |
| test_profile | 4 | real drift, identical profile, malformed/mismatched baseline, empty observations |
| test_cli | 4 | subprocess baseline/compare/history, gate thresholds/input errors, empty gate, HTML injection escaping |

## Real example pipeline

Executed the documented baseline, comparison, HTML export and history workflow using the provided synthetic datasets. Baseline exit **0**, comparison exit **1** (expected data gate failure), and history exit **0**.

| Result | Reference | Incoming |
| --- | ---: | ---: |
| Rows | 6 | 6 |
| Invalid rows | 0 | 4 |
| Rule violations | 0 | 9 |
| Drift flags | — | 11 |

Incoming rule violations: two relationship failures, two below-minimum errors, two type errors, one duplicate, one pattern mismatch and one allowed-value failure.

Selected observed drift metrics: temperature mean shift 12.84693, device-category total variation 0.5, shift-category total variation 0.33333. Generated HTML was 6,162 bytes in the manual run. SQLite ledger contained a passing baseline record and a failing comparison record (no raw CSV values).

## Scope

Tests executed on synthetic data, not on an external production pipeline. No performance/load or independent security audit was performed. Cross-platform commands are documented; only the development machine was tested. Package building/installing is optional and not needed to execute the module.
