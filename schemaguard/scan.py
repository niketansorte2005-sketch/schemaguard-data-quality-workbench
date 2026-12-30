"""Stream CSV rows through typed schema, quality rules and online profiles."""
from collections import Counter
from datetime import datetime, timezone
import csv
import operator
from pathlib import Path
from .schema import FieldError
from .profile import ColumnProfile

class InputError(ValueError):
    pass

COMPARE = {"lt": operator.lt, "le": operator.le, "eq": operator.eq,
           "ne": operator.ne, "ge": operator.ge, "gt": operator.gt}

def scan_csv(path, schema, *, max_diagnostics=100):
    if type(max_diagnostics) is not int or max_diagnostics < 0:
        raise ValueError("max_diagnostics must be a nonnegative integer")
    counts = Counter()
    examples = []
    profilers = {f.name: ColumnProfile(f) for f in schema.fields}
    unique_indexes = [dict() for _ in schema.unique_keys]
    rows = invalid_rows = profiled_rows = 0
    bad = False

    def issue(row, column, code, detail=None):
        nonlocal bad
        bad = True
        counts[code] += 1
        if len(examples) < max_diagnostics:
            examples.append({"row": row, "column": column, "code": code, "detail": detail})

    try:
        with Path(path).open("r", encoding="utf-8-sig", newline="") as stream:
            reader = csv.reader(stream, strict=True)
            header = next(reader, None)
            if header is None:
                raise InputError("CSV must contain a header")
            if not all(name.strip() for name in header) or len(set(header)) != len(header):
                raise InputError("CSV header contains duplicate or blank columns")
            missing = set(schema.names) - set(header)
            extra = set(header) - set(schema.names)
            if missing:
                raise InputError(f"CSV missing columns: {sorted(missing)}")
            if extra and not schema.allow_extra_columns:
                raise InputError(f"CSV unexpected columns: {sorted(extra)}")
            positions = {name: index for index, name in enumerate(header)}
            for row_number, row in enumerate(reader, start=1):
                rows += 1
                bad = False
                if len(row) != len(header):
                    issue(row_number, None, "ROW_WIDTH", f"expected {len(header)}, got {len(row)}")
                else:
                    profiled_rows += 1
                    valid = {}
                    for field in schema.fields:
                        raw = row[positions[field.name]]
                        profile = profilers[field.name]
                        if not raw.strip():
                            if not field.nullable:
                                issue(row_number, field.name, "REQUIRED")
                            profile.update(None, "missing")
                            continue
                        try:
                            value, errors = field.validate(raw)
                        except FieldError as exc:
                            issue(row_number, field.name, exc.code)
                            profile.update(None, "invalid")
                            continue
                        if errors:
                            for code in errors:
                                issue(row_number, field.name, code)
                            profile.update(None, "invalid")
                        else:
                            profile.update(value, "valid")
                            valid[field.name] = value
                    for group, index in zip(schema.unique_keys, unique_indexes):
                        if all(name in valid for name in group):
                            key = tuple(valid[name] for name in group)
                            if key in index:
                                issue(row_number, "+".join(group), "DUPLICATE",
                                      f"first seen at row {index[key]}")
                            else:
                                index[key] = row_number
                    for rel in schema.relationships:
                        if rel.left in valid and rel.right in valid and not COMPARE[rel.operator](valid[rel.left], valid[rel.right]):
                            issue(row_number, rel.left, "RELATIONSHIP",
                                  f"{rel.left} {rel.operator} {rel.right}")
                invalid_rows += int(bad)
    except csv.Error as exc:
        raise InputError(f"malformed CSV: {exc}") from exc
    except UnicodeError as exc:
        raise InputError("CSV must be valid UTF-8") from exc
    total = sum(counts.values())
    return {"report_version": 1, "kind": "scan",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "dataset": Path(path).name, "schema_fingerprint": schema.fingerprint,
            "rows": rows, "invalid_rows": invalid_rows, "valid_rows": rows - invalid_rows,
            "profiled_rows": profiled_rows,
            "invalid_row_rate": invalid_rows / rows if rows else None,
            "error_count": total, "rule_counts": dict(sorted(counts.items())),
            "diagnostics": examples, "omitted_diagnostics": total - len(examples),
            "profiles": {name: profile.finish() for name, profile in profilers.items()}}
