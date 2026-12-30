# Contract semantics and algorithms

## Schema
A UTF-8 JSON object with `version: 1`, nonempty `columns`, optional `unique_keys`, `relationships`, and boolean `allow_extra_columns`. Unknown keys and duplicate JSON keys are rejected. A stable SHA-256 fingerprint covers the canonical contract JSON; changed rules invalidate a baseline, even if current CSV column names match.

| Type | Accepted nonblank values |
| --- | --- |
| string | Whitespace-trimmed text |
| integer | Signed decimal digits, within magnitude 10^100 |
| number | Finite decimal/scientific notation, magnitude <= 10^100 |
| date | Calendar-valid YYYY-MM-DD |
| boolean | true/false or 1/0, case-insensitive |

Blank cells are missing. `nullable: true` permits them; otherwise a REQUIRED error is recorded. Numeric min/max are inclusive. Pattern uses Python's full-match semantics and applies only to strings. Allowed sets are declared as **CSV strings**, parsed using the same type conversion. Profiles use only nonblank values that pass field-level constraints.

Every `unique_keys` group must reference existing distinct fields. A key is tracked only when all its fields passed validation; a duplicate records the original record number. Relationships use left/right field names and one of lt/le/eq/ne/ge/gt, applied only when both fields passed validation. Ordered operators require dates or numeric fields; equality and inequality support compatible types.

## Scan output

- `rows`: data records, excluding header (not physical line count for quoted multiline cells).
- `invalid_rows`: records with at least one violation, not sum of violations.
- `rule_counts`: exact total per violation code. `diagnostics` holds bounded, value-free examples.
- `profiled_rows`: records of expected width; malformed-width rows fail but are excluded from profile rates.
- Each profile's valid + missing + invalid equals profiled_rows. Required blanks are counted as missing and make the row invalid. Uniqueness/relationship violations invalidate rows independently of field validity.

Header errors, invalid UTF-8 and malformed CSV parsing are input failures (exit 2); a row-width mismatch is a quality violation (exit 1 by default). The CSV reader accepts standard comma-separated files and an optional UTF-8 BOM.

Diagnostic codes: REQUIRED, TYPE, MIN, MAX, PATTERN, ALLOWED, ROW_WIDTH, DUPLICATE and RELATIONSHIP. Numeric and categorical profiles do not contain per-row values except that explicitly selected category values are retained with counts.

## Streaming profile

For each valid numeric value x, Welford updates running mean and sum of squared deviations:
```text
n ← n + 1
delta ← x - mean
mean ← mean + delta / n
M2 ← M2 + delta * (x - mean)
stddev ← sqrt(M2 / n)          # population, not sample
```

No list of numeric observations is stored. A column with zero valid numbers has null statistics. A categorical profile stores at most 100 distinct categories; reaching a 101st makes the full distribution unavailable instead of publishing a misleading truncated distribution.

## Drift metrics

A compatible version-1 scan report is required as reference.

| Metric | Formula | Default threshold |
| --- | --- | --- |
| Missing-rate delta | abs(current missing fraction − baseline missing fraction) | 0.10 |
| Invalid-rate delta | abs(current invalid fraction − baseline invalid fraction) | 0.10 |
| Mean shift | abs(current mean − baseline mean) / max(baseline population stddev, abs(baseline mean) × 1e-6, 1e-6) | 2.0 |
| Category total variation | 0.5 × sum of abs(p_base(category) − p_current(category)) over union of category sets | 0.20 |

Rates are based on profiled rows. Categorical probabilities use valid counts only. Empty or capped profile comparisons return null with an explanatory note, without implying stability. Threshold equality counts as flagged, using a very small relative tolerance to accommodate floating-point representation. Mean shift can be large for constant baselines: interpret the denominator floor as a heuristic, not a confidence level or p-value.

## Operational gate
A scan fails when invalid-row rate exceeds its gate threshold or the dataset is empty without explicit permission. A comparison also fails if any drift flag is raised, unless drift is explicitly allowed. An exit-1 report is still usable. Capture a clean reference batch with exit 0; storing a failed scan does not make it a trusted reference.

The SQLite ledger stores aggregate metrics only. Database creation is opt-in during scans. The read command is read-only. JSON/HTML exports use an atomic replacement for an individual report file; the JSON, HTML and database are not a single atomic transaction.
