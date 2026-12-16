"""Rebuild the trimmed contrast fixture from a retained comparison run (#921).

This records how ``comparison-jgtfsn0o/`` beside it was made. It only reads the
source folder and writes only under the destination given on the command line.

    python -I tests/fixtures/contrast_ci/build_fixture.py <comparison-* folder> tests/fixtures/contrast_ci

What is kept and what is dropped is listed in README.md beside this file.
"""
import json
import re
import sys
from pathlib import Path

CASE_KEEP = ("key", "phase", "width", "theme", "scale", "variant", "focused", "criteria",
             "route", "status", "contrast", "error")
STAGES = ("normal", "selected", "legacy", "restored", "toast")
SOURCE_KEEP = ("head", "phase", "assert_incoming", "seed_sha256", "shared_css_sha256",
               "archived_lock_sha256", "runner_lock_sha256", "tools")
# The same rule as the hygiene test in tests/test_contrast_ci_verify.py. A JSON-escaped
# user folder also matches, through its first backslash.
ABSOLUTE = re.compile(r"[A-Za-z]:[\\/]|Users[\\/]")


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def dump(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    rendered = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    if ABSOLUTE.search(rendered):
        raise SystemExit(f"absolute path left in {path}")
    path.write_text(rendered, encoding="utf-8", newline="\n")


def trim_case(record):
    kept = {name: record[name] for name in CASE_KEEP if name in record}
    for stage in STAGES:
        if isinstance(record.get(stage), dict) and "minimum" in record[stage]:
            kept[stage] = {"minimum": record[stage]["minimum"]}
    return kept


def build(source, destination):
    source, destination = Path(source), Path(destination)
    if not source.name.startswith("comparison-"):
        raise SystemExit(f"not a comparison folder: {source}")
    root = destination / source.name
    dump(root / "comparison.json", load(source / "comparison.json"))
    for phase in ("incoming", "candidate"):
        report = load(source / phase / "report.json")
        dump(root / phase / "report.json", report)
        manifest = load(source / phase / "source.json")
        dump(root / phase / "source.json", {name: manifest[name] for name in SOURCE_KEEP})
        for entry in report["cases"]:
            case = load(source / phase / entry["key"] / "case.json")
            dump(root / phase / entry["key"] / "case.json", trim_case(case))


if __name__ == "__main__":
    build(*sys.argv[1:])
