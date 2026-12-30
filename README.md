# SchemaGuard Data Quality Workbench

[![Tests](https://github.com/niketansorte2005-sketch/schemaguard-data-quality-workbench/actions/workflows/ci.yml/badge.svg)](https://github.com/niketansorte2005-sketch/schemaguard-data-quality-workbench/actions/workflows/ci.yml)

[Verified GitHub Actions run](https://github.com/niketansorte2005-sketch/schemaguard-data-quality-workbench/actions/runs/52763929858) · Workflow runs the repository's documented tests and demo.

**Local, explainable CSV validation and drift monitoring for data pipelines.**

SchemaGuard helps developers check whether incoming tabular data follows a contract *before* sending it to a dashboard, analytical model or downstream process. It detects invalid types, missing fields, out-of-range values, duplicate keys and cross-field inconsistencies, profiles accepted values, compares them with a reference snapshot, and exports a portable HTML quality report plus aggregate SQLite run history.

This is an original, AI-assisted portfolio project; it is a functional prototype, not a certified production data-governance product. All included inspection records are synthetic.

## Highlights

- Declarative JSON data contracts, typed parsing and validated schema configuration.
- String, integer, finite number, ISO date and boolean field types.
- Required/nullable fields, numeric bounds, regex full-match and allowed-value constraints.
- Composite uniqueness and compatible cross-field comparison rules.
- Streaming CSV scan with exact total violations and a capped diagnostic sample (no cell values in diagnostics).
- Online numeric mean, population standard deviation, minimum and maximum; missing/invalid rates.
- Opt-in categorical distributions, capped at 100 distinct values per column.
- Baseline drift scores, configurable quality gates, JSON export, escaped standalone HTML and optional local SQLite history.
- No third-party runtime dependencies or network access.

## Quick start (Linux/macOS/PowerShell)

Requires Python **3.10+**. Clone this repository and run from its root; no dependency installation is required.

```bash
python -m unittest discover -s tests -v
python -m schemaguard --help
python examples/run_demo.py
```

The demo creates `reports/` with a baseline JSON, comparison JSON, standalone HTML report and SQLite ledger. It deliberately introduces invalid and shifted data, so the comparison's quality gate fails; the demo runner verifies that expected exit status and exits successfully.

Open `reports/comparison.html` locally to inspect the report. The verified demo result is **6 records scanned, 4 invalid rows, 9 rule violations and 11 drift flags**.

### Manual workflow / CI usage

```bash
mkdir reports
python -m schemaguard baseline examples/reference.csv --schema examples/schema.json --output reports/baseline.json --history reports/runs.sqlite
python -m schemaguard compare examples/incoming.csv --schema examples/schema.json --baseline reports/baseline.json --output reports/comparison.json --html reports/comparison.html --history reports/runs.sqlite
python -m schemaguard history reports/runs.sqlite
```

Use `validate` when no reference dataset exists. Output is JSON to standard output unless `--output` is supplied. `--html` and `--history` are optional. Existing files at report output paths are replaced atomically; input/output path overlaps are rejected. Create the report directory first.

The comparison command intentionally returns exit code **1** on the example dataset:

| Exit | Meaning |
| --- | --- |
| 0 | Input processed; quality gate passed |
| 1 | Input processed and report produced; quality gate failed |
| 2 | Invalid schema, input/report error, baseline mismatch or argument error |

Examples of tuning: `--max-invalid-rate 0.05` allows at most 5% invalid rows; `--max-diagnostics 10` limits diagnostic examples without hiding total counts; `--allow-drift` records drift but does not fail the quality gate; `--allow-empty` explicitly permits header-only files. By default any invalid row, detected drift or empty dataset fails the corresponding gate.

Optional installation if setuptools is available: `python -m pip install --no-build-isolation .`. The module invocation works without packaging tools.

## Recorded demo results

![Actual quality metrics from the synthetic example](docs/demo/report-summary.png)

*These values come from the actual included example pipeline: 6 records, 4 invalid rows, 9 violations and 11 drift flags. The intentionally bad incoming data correctly failed the quality gate.*

- [Generated comparison report (HTML, download and open locally)](docs/demo/comparison.html)
- [Generated comparison data (JSON)](docs/demo/comparison.json)

Reproduce with `python examples/run_demo.py`. The artifacts contain synthetic example records and aggregate metrics only.

## Data contract

A versioned JSON contract lists column names and their rules. All contract columns must be present in the header, regardless of nullable settings, and unexpected headers fail unless `allow_extra_columns` is true. Column order is flexible.

```json
{
  "version": 1,
  "columns": {
    "sample_id": {"type": "string", "pattern": "S-[0-9]+"},
    "batch_id": {"type": "integer", "min": 1},
    "reading": {"type": "number", "min": 0, "max": 100},
    "limit": {"type": "number", "min": 0, "max": 100},
    "status": {"type": "string", "allowed": ["PASS", "FAIL"], "profile_categories": true},
    "notes": {"type": "string", "nullable": true}
  },
  "unique_keys": [["sample_id", "batch_id"]],
  "relationships": [{"left": "reading", "operator": "le", "right": "limit"}]
}
```

Full details, including drift formulas and rule semantics: [Contract and algorithms](docs/CONTRACT.md).

## Architecture

```mermaid
flowchart TD
    A[JSON contract] --> B[Strict schema loader]
    C[UTF-8 CSV] --> D[Streaming row scanner]
    B --> D
    D --> E[Typed parsing and field constraints]
    E --> F[Unique keys and relationships]
    E --> G[Online column profiles]
    F --> H[Scan report and rule counts]
    G --> H
    I[Baseline JSON] --> J[Drift comparator]
    H --> J
    J --> K[Quality gate]
    H --> K
    K --> L[JSON and local HTML]
    K --> M[(SQLite aggregate ledger)]
```

| Component | Responsibility |
| --- | --- |
| `schema.py` | Validate contract syntax, typed parsing and constraints; fingerprint schema |
| `scan.py` | Stream CSV, check header/row shape, count violations, run relational rules |
| `profile.py` | Online numeric/categorical profile; baseline comparison |
| `report.py` | Atomic UTF-8 JSON and escaped offline HTML renderer |
| `history.py` | Parameterized SQLite aggregate run recording/query |
| `cli.py` | Orchestration, thresholds, exit codes and overwrite protection |
| `tests/` | Unit, CLI and integration coverage |
| `examples/` | Synthetic manufacturing-quality records and reproducible demo |

No network, AI-model APIs or external credentials are required. A standalone HTML file contains the report only: no JavaScript, tracking or remote assets.

## Practical applications

- Block invalid telemetry exports before operational analytics.
- Validate CSV ingestion contracts for inventory, sales or quality-control systems.
- Detect changes in model-feature distributions before retraining on incoming batches.
- Produce auditable, aggregate quality summaries for lightweight ETL workflows.
- Learn streaming statistics, schema validation and testable architecture without heavyweight libraries.

## Testing and verification

**19 automated test cases passed** using `python -m unittest discover -s tests -v`. Coverage includes strict schema parsing, typed values, row-width errors, uniqueness, cross-column constraints, category caps, numeric/categorical drift, invalid baseline handling, gate exits, escaped HTML and SQLite history. The real CLI demo also passed, with its expected failed data-quality comparison.

See [test results](docs/TEST_RESULTS.md) for the exact commands, measurements and tested environment. Runtime behavior was verified on the development machine; Windows and macOS were not separately tested.

## Privacy and limitations

Quality reports contain field names and dataset filenames, aggregates, rule codes and row numbers. **Opt-in category profiles contain category values**, so do not enable them on sensitive identifiers or free text. Unique key sets are retained in RAM during a scan. No raw row content is included in diagnostics or the SQLite ledger. Baseline files and reports may still reveal business statistics; keep them private.

The scanner performs a single pass but exact uniqueness requires memory proportional to distinct keys. Category drift is skipped once either profile exceeds the cap or has no valid categories. Numeric mean shifts are heuristic, not statistical hypothesis tests; a constant baseline uses a small denominator floor, which can make scores large. Empty or absent observations are represented by null. Regex patterns are trusted local configuration; pathological regexes can consume time. For large/untrusted data, validate contracts and impose external resource limits. No distributed execution, automatic remediation, authentication or remote server is provided.

## Future scope

- Streaming approximate uniqueness/cardinality sketches and optional disk-backed keys.
- Quantile sketches and distribution-sensitive numeric change metrics.
- Parquet/JSON adapters and incremental dataset lineage.
- Rule versioning, alerting and pipeline integrations.
- Property-based testing, performance benchmarking and independent production validation.

## License and provenance

MIT, see [LICENSE](LICENSE). Original implementation and synthetic examples created with AI assistance for this portfolio. No existing GitHub repository was cloned or republished.
