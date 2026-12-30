"""Strict JSON schema loading, typed field conversion and rule validation."""
from dataclasses import dataclass
from datetime import date
from hashlib import sha256
from pathlib import Path
import json
import math
import re

KINDS = {"string", "integer", "number", "date", "boolean"}
NUMERIC = {"integer", "number"}
OPERATORS = {"lt", "le", "eq", "ne", "ge", "gt"}
FIELD_KEYS = {"type", "nullable", "min", "max", "pattern", "allowed", "profile_categories"}

class SchemaError(ValueError):
    pass

class FieldError(ValueError):
    def __init__(self, code):
        super().__init__(code)
        self.code = code

def strict_json(path):
    def pairs(items):
        out = {}
        for key, value in items:
            if key in out:
                raise SchemaError(f"duplicate JSON key: {key}")
            out[key] = value
        return out
    def constant(value):
        raise SchemaError(f"non-finite JSON constant: {value}")
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"),
                          object_pairs_hook=pairs, parse_constant=constant)
    except json.JSONDecodeError as exc:
        raise SchemaError(f"invalid JSON: {exc.msg}") from exc

def _keys(mapping, allowed, label):
    if not isinstance(mapping, dict):
        raise SchemaError(f"{label} must be an object")
    unknown = set(mapping) - allowed
    if unknown:
        raise SchemaError(f"{label} has unknown keys: {sorted(unknown)}")

def _flag(obj, key, default=False):
    value = obj.get(key, default)
    if type(value) is not bool:
        raise SchemaError(f"{key} must be boolean")
    return value

def typed_value(kind, raw):
    """Parse a CSV cell. Blanks are handled separately; no loose coercion."""
    text = raw.strip()
    try:
        if kind == "string":
            return text
        if kind == "integer":
            if re.fullmatch(r"[+-]?[0-9]+", text) is None:
                raise ValueError
            value = int(text)
            if abs(value) > 10**100:
                raise ValueError
            return value
        if kind == "number":
            if re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?", text) is None:
                raise ValueError
            value = float(text)
            if not math.isfinite(value) or abs(value) > 1e100:
                raise ValueError
            return value
        if kind == "boolean":
            if text.lower() in {"true", "1"}:
                return True
            if text.lower() in {"false", "0"}:
                return False
            raise ValueError
        if kind == "date":
            if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text) is None:
                raise ValueError
            return date.fromisoformat(text)
    except (ValueError, OverflowError) as exc:
        raise FieldError("TYPE") from exc
    raise SchemaError(f"unrecognized type: {kind}")

@dataclass(frozen=True)
class Field:
    name: str
    kind: str
    nullable: bool
    minimum: int | float | None = None
    maximum: int | float | None = None
    pattern: re.Pattern | None = None
    allowed: frozenset | None = None
    profile_categories: bool = False

    def validate(self, raw):
        value = typed_value(self.kind, raw)
        errors = []
        if self.minimum is not None and value < self.minimum:
            errors.append("MIN")
        if self.maximum is not None and value > self.maximum:
            errors.append("MAX")
        if self.pattern is not None and self.pattern.fullmatch(value) is None:
            errors.append("PATTERN")
        if self.allowed is not None and value not in self.allowed:
            errors.append("ALLOWED")
        return value, errors

@dataclass(frozen=True)
class Relationship:
    left: str
    right: str
    operator: str

@dataclass(frozen=True)
class Schema:
    fields: tuple[Field, ...]
    unique_keys: tuple[tuple[str, ...], ...]
    relationships: tuple[Relationship, ...]
    allow_extra_columns: bool
    fingerprint: str

    @property
    def names(self):
        return tuple(field.name for field in self.fields)

def _field(name, spec):
    _keys(spec, FIELD_KEYS, f"column {name}")
    kind = spec.get("type")
    if not isinstance(kind, str) or kind not in KINDS:
        raise SchemaError(f"{name}: type must be one of {sorted(KINDS)}")
    nullable = _flag(spec, "nullable")
    profile = _flag(spec, "profile_categories")
    bounds = []
    for key in ("min", "max"):
        value = spec.get(key)
        if key in spec:
            if kind not in NUMERIC or type(value) not in (int, float):
                raise SchemaError(f"{name}: {key} requires a numeric field and numeric bound")
            if kind == "integer" and type(value) is not int:
                raise SchemaError(f"{name}: integer bounds must be integers")
            if abs(value) > 10**100 or not math.isfinite(value):
                raise SchemaError(f"{name}: {key} is out of supported range")
        bounds.append(value)
    lo, hi = bounds
    if lo is not None and hi is not None and lo > hi:
        raise SchemaError(f"{name}: min exceeds max")
    pattern = None
    if "pattern" in spec:
        if kind != "string" or not isinstance(spec["pattern"], str):
            raise SchemaError(f"{name}: pattern requires string type")
        try:
            pattern = re.compile(spec["pattern"])
        except re.error as exc:
            raise SchemaError(f"{name}: invalid pattern") from exc
    allowed = None
    if "allowed" in spec:
        items = spec["allowed"]
        if not isinstance(items, list) or not items or not all(isinstance(x, str) and x.strip() for x in items):
            raise SchemaError(f"{name}: allowed must be a nonempty list of nonblank CSV strings")
        try:
            allowed = frozenset(typed_value(kind, item) for item in items)
        except FieldError as exc:
            raise SchemaError(f"{name}: allowed contains a value of wrong type") from exc
    return Field(name, kind, nullable, lo, hi, pattern, allowed, profile)

def load_schema(path):
    obj = strict_json(path)
    _keys(obj, {"version", "columns", "unique_keys", "relationships", "allow_extra_columns"}, "schema")
    if type(obj.get("version")) is not int or obj["version"] != 1:
        raise SchemaError("schema version must be 1")
    columns = obj.get("columns")
    if not isinstance(columns, dict) or not columns:
        raise SchemaError("columns must be a nonempty object")
    if not all(name.strip() and name == name.strip() for name in columns):
        raise SchemaError("column names must be nonblank and have no edge whitespace")
    fields = tuple(_field(name, spec) for name, spec in columns.items())
    kinds = {field.name: field.kind for field in fields}
    unique = obj.get("unique_keys", [])
    if not isinstance(unique, list):
        raise SchemaError("unique_keys must be an array")
    keys_seen = set()
    keys = []
    for group in unique:
        if (not isinstance(group, list) or not group
                or not all(isinstance(x, str) and x in kinds for x in group)
                or len(set(group)) != len(group)):
            raise SchemaError("each unique key must name distinct existing columns")
        canonical = tuple(sorted(group))
        if canonical in keys_seen:
            raise SchemaError("duplicate unique key")
        keys_seen.add(canonical)
        keys.append(tuple(group))
    relationships = obj.get("relationships", [])
    if not isinstance(relationships, list):
        raise SchemaError("relationships must be an array")
    rels = []
    for rel in relationships:
        _keys(rel, {"left", "right", "operator"}, "relationship")
        left, right, op = (rel.get(x) for x in ("left", "right", "operator"))
        if not all(isinstance(x, str) for x in (left, right, op)) or left not in kinds or right not in kinds or op not in OPERATORS:
            raise SchemaError("relationship references unknown columns or operator")
        if kinds[left] != kinds[right] and not ({kinds[left], kinds[right]} <= NUMERIC):
            raise SchemaError("relationship column types must be compatible")
        if op not in {"eq", "ne"} and kinds[left] not in NUMERIC | {"date"}:
            raise SchemaError("ordered relationships require numeric or date fields")
        rels.append(Relationship(left, right, op))
    fingerprint = sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()
    return Schema(fields, tuple(keys), tuple(rels), _flag(obj, "allow_extra_columns"), fingerprint)
