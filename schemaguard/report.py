"""Atomic local JSON and escaped, standalone HTML report export."""
from html import escape
from pathlib import Path
import json
import os
import tempfile

def atomic_write(path, content):
    """Replace report only after complete write; no partial reports on failure."""
    path = Path(path)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise
    try:
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise

def json_report(report):
    return json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n"

def html_report(report):
    scan = report["current"] if report.get("kind") == "comparison" else report
    drift = report.get("drift", {})
    def cell(value):
        if value is None:
            return "—"
        if isinstance(value, float):
            return escape(f"{value:.5g}")
        return escape(str(value))
    def table(headers, rows):
        head = "".join(f"<th>{cell(x)}</th>" for x in headers)
        body = "".join("<tr>" + "".join(f"<td>{cell(x)}</td>" for x in row) + "</tr>" for row in rows)
        return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"
    cards = "".join(f'<article><span>{label}</span><strong>{cell(value)}</strong></article>'
                    for label, value in [("Rows", scan["rows"]), ("Invalid rows", scan["invalid_rows"]),
                    ("Violations", scan["error_count"]), ("Drift flags", drift.get("flagged_count"))])
    profile = table(["Column", "Type", "Valid", "Missing", "Invalid", "Mean", "Std. dev."],
                    [(name, p["type"], p["valid"], p["missing"], p["invalid"],
                     p.get("numeric", {}).get("mean"), p.get("numeric", {}).get("stddev"))
                     for name, p in scan["profiles"].items()])
    diagnostics = table(["Data row", "Column", "Code", "Detail"], [
        (d["row"], d["column"], d["code"], d["detail"]) for d in scan["diagnostics"]])
    metrics = table(["Column", "Metric", "Value", "Threshold", "Flag", "Note"],
                    [(m["column"], m["metric"], m["value"], m["threshold"],
                      "YES" if m["flagged"] else "no", m["note"]) for m in drift.get("metrics", [])])
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>SchemaGuard data-quality report</title>
<style>
*{{box-sizing:border-box}}body{{font-family:system-ui,sans-serif;background:#f4f7fb;color:#173047;margin:0}}
main{{max-width:1120px;margin:auto;padding:2rem}}h1{{margin-bottom:.25rem}}p{{color:#526b7d}}
.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:1rem}}
article{{background:white;padding:1rem;border-left:4px solid #0a8b83;border-radius:8px}}
article span{{display:block;color:#557}}article strong{{display:block;font-size:2rem}}
section{{background:white;margin-top:1.25rem;padding:1rem;overflow-x:auto;border-radius:8px}}
table{{border-collapse:collapse;width:100%;font-size:.9rem}}th,td{{padding:.65rem;text-align:left;border-bottom:1px solid #dbe4ec}}
th{{background:#eaf4f5}}code{{word-break:break-all}}
</style></head><body><main><h1>SchemaGuard / quality workbench</h1>
<p>Dataset: {cell(scan["dataset"])} · {cell(scan["created_at"])} · Gate: {cell(report.get("gate", {}).get("passed"))}</p>
<div class="cards">{cards}</div>
<section><h2>Column profiles</h2>{profile}</section>
<section><h2>Violation details</h2><p>Omitted diagnostics: {cell(scan["omitted_diagnostics"])}. Values are not included.</p>{diagnostics}</section>
<section><h2>Baseline drift</h2>{metrics}</section>
<p>Schema fingerprint: <code>{cell(scan["schema_fingerprint"])}</code></p></main></body></html>\n"""
