"""Source contracts for the E2E static-asset replay (#565, ADR-014).

Replay only lowers connection pressure if every browser-driving spec gets its
`test` from a module built on `e2e/static-replay.ts`. A spec that imports
`test` straight from `@playwright/test`, or builds its own contexts, silently
falls back to one connection per asset. These tests bind the wiring and name
the two deliberate exceptions.
"""
from __future__ import annotations

import re
from pathlib import Path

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


# A module of Playwright, and the two ways to take one that _test_sources() or the types account for.
PLAYWRIGHT = re.compile(r"\b(?:from|import|require)\s*\(?\s*['\"`](?:@playwright/test|playwright(?:-core)?(?:/[\w/.-]+)?)['\"`]")
KNOWN_FORM = re.compile(
    r"\bimport(?:\s+type)?\s*\{[^}]*\}\s*from\s*'@playwright/test'|\bimport\('@playwright/test'\)\.[A-Z]\w*"
)


def _session_files() -> dict[str, str]:
    """Every source file of a test session. The launchers in e2e/scripts/ have contracts of their own."""
    return {
        name: path.read_text(encoding="utf-8")
        for path in E2E.rglob("*")
        if re.search(r"\.[cm]?[jt]sx?$", path.name) and path.is_file()
        and not (name := path.relative_to(E2E).as_posix()).startswith("scripts/")
    }


SPECS = sorted(path.name for path in E2E.glob("*.spec.ts"))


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
    """Without the guard, a test would send its writes to whatever server answers (#1031)."""
    # What Playwright runs, by its default testMatch. The checks above read only SPECS.
    runs = {
        path.relative_to(E2E).as_posix() for path in E2E.rglob("*")
        if re.search(r"\.(?:spec|test)\.[cm]?[jt]sx?$", path.name)
    }
    assert runs == set(SPECS), "Playwright also runs files that no contract reads. Name a spec e2e/<name>.spec.ts"

    files = _session_files()
    for name, source in files.items():
        assert not PLAYWRIGHT.search(KNOWN_FORM.sub("", source)), (
            f"{name} takes Playwright in a form that this test cannot follow; "
            "write import { ... } from '@playwright/test'"
        )
    direct = {name for name, source in files.items() if "@playwright/test" in _test_sources(source)}
    # The second one defines no test. It only asks which test is running.
    assert direct == {"run-guard.ts", "visual-helpers.ts"}
    assert set(re.findall(r"(?<!\.)\btest\b(?:\.\w+)?\(", _read("visual-helpers.ts"))) == {"test.info("}
    assert _test_sources(_read("static-replay.ts")) == {"./run-guard"}
    guarded = {*REPLAY_FIXTURE_MODULES, "./static-replay", "./run-guard"}
    for name in files.keys() - direct:
        assert _test_sources(files[name]) <= guarded, f"{name} takes `test` from a module without the guard"
    for spec in NATIVE_EXCEPTIONS:
        assert _test_sources(_read(spec)) == {"./run-guard"}
    # A fixture of the same name in a spec would replace the guard's own.
    overriding = {name for name, source in files.items() if re.search(r"\b(?:ownServer|onlyOwnServer|ownReplies)\b", source)}
    assert overriding == {"run-guard.ts"}


def test_no_test_starts_a_browser_that_could_leave_its_server() -> None:
    """run-guard.ts keeps the browser at the run's own server through launchOptions (#1031)."""
    own_browser = re.compile(r"\blaunchOptions\b|\.(?:launch|launchServer|launchPersistentContext|connect|connectOverCDP)\(")
    files = _session_files()
    found = {name for name, source in files.items() if own_browser.search(source)}
    # The second one is a configuration. The guard adds its arguments to those.
    assert found == {"run-guard.ts", "playwright.frame.config.ts"}
    for name, source in files.items():
        for names, module in TEST_IMPORT.findall(source):
            assert module != "@playwright/test" or not re.search(r"\b(?:chromium|firefox|webkit|_electron|_android)\b", names), (
                f"{name} imports a browser that the guard does not start"
            )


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
