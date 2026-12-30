"""Online column profiling and baseline drift comparisons."""
from collections import Counter
import math

CATEGORY_LIMIT = 100

class ColumnProfile:
    def __init__(self, field):
        self.field = field
        self.valid = self.missing = self.invalid = 0
        self.mean = self.m2 = 0.0
        self.minimum = self.maximum = None
        self.categories = Counter()
        self.category_overflow = False

    def update(self, value, state):
        if state == "missing":
            self.missing += 1
            return
        if state == "invalid":
            self.invalid += 1
            return
        self.valid += 1
        if self.field.kind in {"number", "integer"}:
            value_float = float(value)
            delta = value_float - self.mean
            self.mean += delta / self.valid
            self.m2 += delta * (value_float - self.mean)
            self.minimum = value_float if self.minimum is None else min(self.minimum, value_float)
            self.maximum = value_float if self.maximum is None else max(self.maximum, value_float)
        if self.field.profile_categories and not self.category_overflow:
            if isinstance(value, bool):
                key = "true" if value else "false"
            else:
                key = str(value)
            if key not in self.categories and len(self.categories) >= CATEGORY_LIMIT:
                self.category_overflow = True
                self.categories.clear()
            else:
                self.categories[key] += 1

    def finish(self):
        total = self.valid + self.missing + self.invalid
        result = {
            "type": self.field.kind, "valid": self.valid, "missing": self.missing,
            "invalid": self.invalid, "missing_rate": self.missing / total if total else None,
            "invalid_rate": self.invalid / total if total else None,
        }
        if self.field.kind in {"number", "integer"}:
            result["numeric"] = {"mean": self.mean if self.valid else None,
                "stddev": math.sqrt(max(0.0, self.m2) / self.valid) if self.valid else None,
                "min": self.minimum, "max": self.maximum}
        if self.field.profile_categories:
            result["categories"] = None if self.category_overflow else dict(sorted(self.categories.items()))
            result["category_overflow"] = self.category_overflow
        return result

def _rate(value, label):
    if value is None:
        return None
    if type(value) not in (int, float) or not 0 <= value <= 1 or not math.isfinite(value):
        raise ValueError(f"invalid baseline {label}")
    return value

def _distribution(counts):
    if not isinstance(counts, dict) or any(type(x) is not int or x <= 0 for x in counts.values()):
        raise ValueError("invalid category counts")
    total = sum(counts.values())
    return {key: value / total for key, value in counts.items()} if total else {}

def compare_profiles(baseline, current, *, rate_threshold=0.10, mean_threshold=2.0, category_threshold=0.20):
    """Compare compatible baseline reports with current reports.

    Threshold equality flags a shift; empty comparisons are explicitly skipped.
    Numeric mean score is standardized by baseline population standard deviation
    with a drift floor for constant/near-constant baselines.
    """
    if baseline.get("report_version") != 1 or baseline.get("kind") != "scan":
        raise ValueError("baseline must be a version-1 scan report")
    if baseline.get("schema_fingerprint") != current.get("schema_fingerprint"):
        raise ValueError("baseline schema fingerprint differs; capture a new baseline")
    prior = baseline.get("profiles")
    latest = current.get("profiles")
    if not isinstance(prior, dict) or not isinstance(latest, dict) or set(prior) != set(latest):
        raise ValueError("baseline profiles do not match current columns")
    for value, label, upper in ((rate_threshold, "rate threshold", 1),
                                (mean_threshold, "mean threshold", math.inf),
                                (category_threshold, "category threshold", 1)):
        if not math.isfinite(value) or not 0 < value <= upper:
            raise ValueError(f"{label} must be positive and within range")
    metrics = []
    def add(column, name, value, threshold, detail=None):
        metrics.append({"column": column, "metric": name, "value": value,
                        "threshold": threshold,
                        "flagged": value is not None and (value >= threshold or math.isclose(value, threshold, rel_tol=1e-12, abs_tol=0)),
                        "note": detail})
    for name, now in latest.items():
        old = prior[name]
        if not isinstance(old, dict) or old.get("type") != now.get("type"):
            raise ValueError(f"invalid baseline profile for {name}")
        for metric in ("missing_rate", "invalid_rate"):
            if metric not in old:
                raise ValueError(f"baseline profile lacks {metric}")
            before, after = _rate(old[metric], metric), now[metric]
            score = abs(after - before) if before is not None and after is not None else None
            add(name, metric + "_delta", score, rate_threshold,
                "empty comparison" if score is None else None)
        if "numeric" in now:
            a, b = old.get("numeric"), now["numeric"]
            if not isinstance(a, dict) or any(k not in a for k in ("mean", "stddev")):
                raise ValueError(f"invalid baseline numeric profile for {name}")
            for k in ("mean", "stddev"):
                v = a[k]
                if v is not None and (type(v) not in (int, float) or abs(v) > 1e101
                                      or not math.isfinite(v) or (k == "stddev" and v < 0)):
                    raise ValueError(f"invalid numeric {k} for {name}")
            score = None
            if a["mean"] is not None and a["stddev"] is not None and b["mean"] is not None:
                denominator = max(a["stddev"], abs(a["mean"]) * 1e-6, 1e-6)
                score = abs(b["mean"] - a["mean"]) / denominator
            add(name, "mean_shift", score, mean_threshold,
                "empty comparison" if score is None else None)
        if "categories" in now:
            if "categories" not in old:
                raise ValueError(f"baseline lacks categories for {name}")
            score, note = None, "category cap exceeded or empty comparison"
            if old["categories"] is not None and now["categories"] is not None:
                a, b = _distribution(old["categories"]), _distribution(now["categories"])
                if a and b:
                    score = 0.5 * math.fsum(abs(a.get(k, 0) - b.get(k, 0)) for k in set(a) | set(b))
                    score = min(1.0, score)
                    note = None
            add(name, "category_tv", score, category_threshold, note)
    return {"flagged_count": sum(int(metric["flagged"]) for metric in metrics),
            "metrics": metrics}
