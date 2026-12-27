"""Source contracts for the E2E static-asset replay (#565, ADR-014).

Replay only lowers connection pressure if every browser-driving spec gets its
`test` from a module built on `e2e/static-replay.ts`. A spec that imports
`test` straight from `@playwright/test`, or builds its own contexts, silently
falls back to one connection per asset. These tests bind the wiring and name
the two deliberate exceptions.
"""
from __future__ import annotations

import posixpath
import re
from pathlib import Path, PurePosixPath

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
E2E = REPO_ROOT / "e2e"

REPLAY_FIXTURE_MODULES = ("./fixtures", "./console-guard", "./strict-fixtures")

# Spec -> why it stays on the native network.
NATIVE_EXCEPTIONS = {
    "api-integration.spec.ts": "uses only the `request` fixture and opens no browser page",
    "visual-baseline-thumbnails.spec.ts": "builds its own 18 contexts in the visual partition",
}

TEST_IMPORT = re.compile(r"import\s*\{([^}]*)\}\s*from\s*'([^']+)'")


def _read(name: str) -> str:
    path = E2E / name
    assert path.is_file(), f"{name} is missing from e2e/"
    return path.read_text(encoding="utf-8")


def _test_sources(source: str) -> set[str]:
    return {
        module
        for names, module in TEST_IMPORT.findall(source)
        if re.search(r"(^|[\s,])test([\s,]|$)", names)
    }


# Browser tools that node starts, never Playwright. They define no test, and no file of a test
# session may load one. tests/test_run_server.py checks that their contexts name the run.
STANDALONE_TOOLS = {
    "scripts/contrast/contrast-paint.cjs": "part of contrast-probe.cjs",
    "scripts/contrast/contrast-probe.cjs": "started by run-contrast.py",
    "scripts/integrated_review/matrix-preparation/glyphs.cjs": "part of matrix.cjs",
    "scripts/integrated_review/matrix-preparation/matrix.cjs": "the integrated review matrix",
    "scripts/integrated_review/matrix-preparation/routes.cjs": "part of matrix.cjs",
    "scripts/integrated_review/matrix-preparation/source-audit.cjs": "reads source files for the matrix",
    "scripts/integrated_review/matrix-preparation/witnesses.cjs": "part of matrix.cjs",
    "scripts/integrated_review/ordinary-browser.cjs": "the ordinary browser review",
    "scripts/motion/capture.cjs": "the motion capture",
}
# What test sessions load from outside e2e/. None of these defines a test.
LOADED_FROM_OUTSIDE = {"../playwright.config", "../scripts/playwright-run.cjs", "../scripts/run-identity.cjs"}

# The only files that take `test` from Playwright. The second one only asks which test is running.
DIRECT = {"run-guard.ts", "visual-helpers.ts"}
GUARDED = {"fixtures", "console-guard", "strict-fixtures", "static-replay", "run-guard"}
# The second one is a configuration. The guard adds its arguments to those.
SETS_LAUNCH_OPTIONS = {"run-guard.ts", "playwright.frame.config.ts"}

# A module of Playwright, and the two ways to take one that _test_sources() or the types account for.
PLAYWRIGHT = re.compile(
    r"\b(?:from|import|require)\s*\(?\s*['\"`](?:@playwright/test|playwright(?:-core)?)(?:/[\w/.-]+)?['\"`]"
)
KNOWN_FORM = re.compile(
    r"\bimport(?:\s+type)?\s*\{[^}]*\}\s*from\s*'@playwright/test'|\bimport\('@playwright/test'\)\.[A-Z]\w*"
)
# How a standalone tool takes the browser, and the picture library that comes with Playwright.
TOOL_FORM = re.compile(r"\{([^{}]*)\}\s*=\s*require\('@playwright/test'\)|=\s*require\('playwright-core/lib/utilsBundle'\)")
RELATIVE_IMPORT = re.compile(r"\b(?:from|import|require(?:\.resolve)?)\s*\(?\s*['\"`](\.{1,2}/[^'\"`]*)['\"`]")
OWN_BROWSER = re.compile(r"\blaunchOptions\b|\.(?:launch|launchServer|launchPersistentContext|connect|connectOverCDP)\(")
GUARD_FIXTURE = re.compile(r"\b(?:ownServer|onlyOwnServer|ownReplies)\b")


def _sources() -> dict[str, str]:
    """Every JavaScript and TypeScript file below e2e/, by its path in there."""
    return {
        path.relative_to(E2E).as_posix(): path.read_text(encoding="utf-8")
        for path in E2E.rglob("*")
        if re.search(r"\.[cm]?[jt]sx?\Z", path.name, re.IGNORECASE) and path.is_file()
    }


def _playwright_runs(name: str) -> bool:
    """Whether Playwright 1.66.0 runs this file by default (tests/test_playwright_output_contracts.py pins it).

    It walks every folder, hidden ones too. The extension must be lowercase
    (collectFilesForProject in lib/runner/index.js). The default testMatch,
    **/*.@(spec|test).?(c|m)[jt]s?(x), ignores case (createFileMatcher in lib/util.js).
    """
    return bool(
        re.fullmatch(r"\.[cm]?[jt]sx?", PurePosixPath(name).suffix)
        and re.search(r"\.(?:spec|test)\.\w+\Z", name, re.IGNORECASE)
    )


def _module(name: str, target: str) -> str:
    """The file that *name* loads by the relative path *target*, seen from e2e/ and without a source extension."""
    path = posixpath.normpath(posixpath.join(posixpath.dirname(name), target))
    return path if path in LOADED_FROM_OUTSIDE else re.sub(r"\.[cm]?[jt]sx?\Z", "", path, flags=re.IGNORECASE)


def _problems(files: dict[str, str]) -> list[str]:
    """How the files of e2e/ could run a test, or start a browser, without the run guard."""
    problems = []
    tools = {_module("", name) for name in STANDALONE_TOOLS}
    for name, source in files.items():
        # The other contracts, the runner and its shards know only such names.
        if _playwright_runs(name) and not re.fullmatch(r"[\w.-]+\.spec\.ts", name):
            problems.append(f"{name}: Playwright runs it. Name a spec e2e/<name>.spec.ts")
        if name in STANDALONE_TOOLS:
            taken = {part.strip() for names in TOOL_FORM.findall(source) for part in names.split(",") if part.strip()}
            if not taken <= {"chromium", "expect"} or PLAYWRIGHT.search(TOOL_FORM.sub("", source)):
                problems.append(f"{name}: a standalone tool takes only chromium and expect from Playwright")
            continue

        if PLAYWRIGHT.search(KNOWN_FORM.sub("", source)):
            problems.append(
                f"{name}: takes Playwright in a form that this test cannot follow; "
                "write import { ... } from '@playwright/test'"
            )
        takes = _test_sources(source)
        if name not in DIRECT and not {_module(name, module) for module in takes} <= GUARDED:
            problems.append(f"{name}: takes `test` from {sorted(takes)}, which is without the guard")
        for target in RELATIVE_IMPORT.findall(source):
            module = _module(name, target)
            if module in tools:
                problems.append(f"{name}: loads the standalone tool {target}")
            elif module.startswith("../") and module not in LOADED_FROM_OUTSIDE:
                problems.append(f"{name}: loads {target}, which no contract reads")
        # A fixture of the same name in a spec would replace the guard's own.
        if name != "run-guard.ts" and GUARD_FIXTURE.search(source):
            problems.append(f"{name}: names a fixture of the guard")
        if name not in SETS_LAUNCH_OPTIONS and OWN_BROWSER.search(source):
            problems.append(f"{name}: starts or configures a browser that could leave its server")
        for names, module in TEST_IMPORT.findall(source):
            if module == "@playwright/test" and re.search(r"\b(?:chromium|firefox|webkit|_electron|_android)\b", names):
                problems.append(f"{name}: imports a browser that the guard does not start")
    return problems


SPECS = sorted(name for name in _sources() if _playwright_runs(name))


@pytest.mark.parametrize("spec", SPECS)
def test_every_spec_takes_test_from_a_replay_module_or_is_a_named_exception(spec: str) -> None:
    sources = _test_sources(_read(spec))
    assert sources, f"{spec} imports no `test`"
    if spec in NATIVE_EXCEPTIONS:
        return
    assert sources <= set(REPLAY_FIXTURE_MODULES), (
        f"{spec} takes `test` from {sorted(sources)}; use one of {REPLAY_FIXTURE_MODULES} "
        "or add it to NATIVE_EXCEPTIONS with the reason it must stay native"
    )


@pytest.mark.parametrize("spec", sorted(NATIVE_EXCEPTIONS))
def test_native_exceptions_still_exist_and_still_need_it(spec: str) -> None:
    sources = _test_sources(_read(spec))
    assert not sources <= set(REPLAY_FIXTURE_MODULES), (
        f"{spec} now uses a replay fixture module; remove it from NATIVE_EXCEPTIONS"
    )


@pytest.mark.parametrize("module", ["fixtures.ts", "console-guard.ts"])
def test_fixture_modules_extend_the_replay_base(module: str) -> None:
    source = _read(module)
    assert re.search(r"import \{ test as base \} from '\./static-replay';", source), (
        f"{module} must build its `test` on static-replay's base"
    )
    assert not re.search(r"\btest as base\b[^;]*from '@playwright/test'", source), (
        f"{module} takes its base from @playwright/test, bypassing replay"
    )


def test_every_test_is_built_on_the_run_guard() -> None:
    """Without the guard, a test would send its writes to whatever server answers (#1031).

    run-guard.ts also keeps the browser at the run's own server, through launchOptions.
    """
    files = _sources()
    assert not _problems(files)

    # Every exception is still needed.
    assert STANDALONE_TOOLS.keys() <= files.keys(), "remove a tool that is gone from STANDALONE_TOOLS"
    assert {name for name, source in files.items() if "@playwright/test" in _test_sources(source)} == DIRECT
    session = files.keys() - STANDALONE_TOOLS.keys()
    assert {name for name in session if OWN_BROWSER.search(files[name])} == SETS_LAUNCH_OPTIONS
    outside = {_module(name, target) for name in session for target in RELATIVE_IMPORT.findall(files[name])}
    assert {module for module in outside if module.startswith("../")} == LOADED_FROM_OUTSIDE

    assert GUARD_FIXTURE.search(files["run-guard.ts"])
    assert set(re.findall(r"(?<!\.)\btest\b(?:\.\w+)?\(", files["visual-helpers.ts"])) == {"test.info("}
    assert _test_sources(files["static-replay.ts"]) == {"./run-guard"}
    for spec in NATIVE_EXCEPTIONS:
        assert _test_sources(files[spec]) == {"./run-guard"}


@pytest.mark.parametrize(("name", "runs"), [
    ("a.spec.ts", True), ("a.test.mjs", True), ("a.spec.cjsx", True), ("deep/er/a.spec.ts", True), ("scripts/a.spec.ts", True),
    ("a.SPEC.ts", True), ("scripts/a.Test.ts", True), (".hidden/.spec.ts", True),
    ("a.spec.TS", False), ("a.check.ts", False), ("a-spec.ts", False), ("a.spec.ts.txt", False), ("a.spec.json", False),
])
def test_discovery_follows_the_rules_of_playwright(name: str, runs: bool) -> None:
    assert _playwright_runs(name) is runs


def test_the_config_leaves_discovery_at_its_default() -> None:
    config = (REPO_ROOT / "playwright.config.ts").read_text(encoding="utf-8")
    assert re.findall(r"\btest(?:Dir|Match|Ignore)\s*:.*", config) == ["testDir: './e2e',"]


UNGUARDED = "import { test } from '@playwright/test';\ntest('synthetic', () => {});\n"
GUARDED_SPEC = "import { test } from './fixtures';\ntest('synthetic', () => {});\n"


@pytest.mark.parametrize("added", [
    # Playwright runs these, whatever they import.
    {"scripts/new.SPEC.ts": UNGUARDED}, {"new.Spec.ts": GUARDED_SPEC}, {"new.TEST.mjs": GUARDED_SPEC},
    {"sub/new.spec.ts": GUARDED_SPEC}, {".hidden/new.spec.ts": GUARDED_SPEC}, {"scripts/new.spec.cjs": "test"},
    # A spec loads these.
    {"scripts/shared-suite.ts": UNGUARDED}, {"scripts/deep/suite.mts": UNGUARDED}, {"sub/Suite.TS": UNGUARDED},
    {"scripts/shared-suite.cjs": "const { test } = require('@playwright/test');\n"},
    {"scripts/shared-suite.ts": "import { test } from '@playwright/test/index.js';\n"},
    {"scripts/shared-suite.ts": "import { test } from './unknown';\n"},
    # The same words as in e2e/, but another module.
    {"scripts/shared-suite.ts": GUARDED_SPEC},
    {"new.spec.ts": GUARDED_SPEC + "import '../tests/shared-suite';\n"},
    {"new.spec.ts": GUARDED_SPEC + "import { settleOrdinary } from './scripts/integrated_review/ordinary-browser.cjs';\n"},
    {"new.spec.ts": GUARDED_SPEC + "const tool = require('./scripts/motion/capture');\n"},
    # The guard's browser rules.
    {"scripts/shared.ts": "export const start = browser => browser.launch();\n"},
    {"scripts/shared.ts": "import { chromium } from '@playwright/test';\n"},
    {"scripts/shared.ts": "export const fixtures = { ownServer: [] };\n"},
    # A listed tool that begins to define tests.
    {"scripts/motion/capture.cjs": "const { chromium, test } = require('@playwright/test');\n"},
    {"scripts/motion/capture.cjs": "const playwright = require('@playwright/test');\n"},
], ids=lambda added: next(iter(added)))
def test_a_file_that_could_avoid_the_guard_is_found_anywhere_in_e2e(added: dict[str, str]) -> None:
    (name,) = added
    problems = _problems({**_sources(), **added})
    assert problems and all(problem.startswith(f"{name}: ") for problem in problems)


@pytest.mark.parametrize("added", [
    {"new.spec.ts": GUARDED_SPEC},
    {"scripts/shared-suite.ts": "import { test } from '../fixtures';\ntest('synthetic', () => {});\n"},
    {"scripts/shared.ts": "import type { Page } from '@playwright/test';\nimport { expect } from '@playwright/test';\n"},
    {"new.spec.ts": GUARDED_SPEC + "import '../scripts/run-identity.cjs';\nimport './scripts/shared';\n"},
    {"scripts/notes.md": UNGUARDED},
], ids=["spec", "guarded suite", "types and expect", "known imports", "no source file"])
def test_an_ordinary_new_file_needs_no_entry(added: dict[str, str], tmp_path, monkeypatch) -> None:
    for name, source in {**_sources(), **added}.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source, encoding="utf-8")
    monkeypatch.setitem(globals(), "E2E", tmp_path)
    test_every_test_is_built_on_the_run_guard()


def test_every_configuration_closes_the_way_to_other_servers_before_a_spec_loads() -> None:
    assert "\nkeepProcessTo(baseURL);\n" in (E2E.parent / "playwright.config.ts").read_text(encoding="utf-8")
    assert "\n  if (baseURL) keepProcessTo(baseURL);\n" in _read("playwright.frame.config.ts")


def test_replay_base_keeps_an_explicit_disable_switch() -> None:
    source = _read("static-replay.ts")
    assert "process.env.PW_STATIC_REPLAY !== '0'" in source
    assert re.search(r"staticReplay: \[[^\]]+\{ option: true \}\]", source)


def test_native_network_selection_runs_with_replay_disabled() -> None:
    source = _read("smoke-navigation.spec.ts")
    block = source.split("test.describe('Native static delivery (replay disabled)'", 1)
    assert len(block) == 2, "the native-network describe block is missing"
    assert "staticReplay: false" in block[1].split("test(", 1)[0]


# The one spec allowed to opt out per block, and to build its own contexts
# beyond the named exceptions: it owns the replay and native-network checks.
REPLAY_CHECKS_SPEC = "smoke-navigation.spec.ts"


@pytest.mark.parametrize("spec", SPECS)
def test_only_the_replay_checks_disable_replay_per_block(spec: str) -> None:
    if spec == REPLAY_CHECKS_SPEC:
        return
    source = _read(spec)
    assert "staticReplay" not in source and "PW_STATIC_REPLAY" not in source, (
        f"{spec} switches static replay itself; native-network coverage belongs in "
        f"{REPLAY_CHECKS_SPEC}, and a whole run uses PW_STATIC_REPLAY=0"
    )


@pytest.mark.parametrize("spec", SPECS)
def test_only_named_exceptions_build_their_own_contexts(spec: str) -> None:
    if spec in NATIVE_EXCEPTIONS or spec == REPLAY_CHECKS_SPEC:
        return
    assert "newContext(" not in _read(spec), (
        f"{spec} builds its own browser context, which bypasses the replay fixture; "
        "use the `context`/`page` fixtures, call installStaticReplay, or add a named exception"
    )
