"""Run one Deep Gate Chromium group and reconcile its report with the selected files."""

import json
import re
import subprocess
import sys
from pathlib import Path

E2E = Path("e2e")
VISUAL = {"visual.spec.ts", "visual-baseline-thumbnails.spec.ts", "workout-plan-desktop-contract.spec.ts"}
ISOLATED = {"program-backup.spec.ts": "backup", "erase-flow.spec.ts": "erase"}


def select_specs(group: str) -> list[str]:
    specs = {path.relative_to(E2E).as_posix() for path in E2E.rglob("*.spec.ts") if path.is_file()}
    missing = (VISUAL | ISOLATED.keys()) - specs
    if missing:
        raise SystemExit(f"Missing required Playwright specs: {sorted(missing)}")

    selected = []
    for spec in sorted(specs - VISUAL):
        initial = Path(spec).name[0].lower()
        regular = "R-Z" if "r" <= initial <= "z" else "A-Q"
        if ISOLATED.get(spec, regular) == group:
            selected.append(spec)
    if not selected:
        raise SystemExit(f"No functional Playwright specs selected for {group}")
    return selected


def playwright_command(selected: list[str]) -> list[str]:
    # Playwright treats positional filters as regexes and test-list delimiters as title separators.
    filters = [f"/^{re.escape((E2E / spec).absolute().as_posix())}$/" for spec in selected]
    return ["npx", "playwright", "test", "--project=chromium", *filters]


def run(group: str) -> None:
    selected = select_specs(group)
    subprocess.run(playwright_command(selected), check=True)
    report = json.loads(Path("artifacts/playwright/results.json").read_text(encoding="utf-8"))
    actual = sorted(suite["file"] for suite in report["suites"])
    if actual != selected:
        raise SystemExit(f"Weekly spec mismatch. Expected {selected!r}, reported {actual!r}")


if __name__ == "__main__":
    run(sys.argv[1])
