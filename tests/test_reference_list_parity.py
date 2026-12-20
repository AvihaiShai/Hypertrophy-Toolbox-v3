"""The JavaScript reference-lift lists must mirror the Python source of truth (#978)."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from utils.profile_estimator import (
    ACCURACY_MAJOR_MUSCLE_GROUPS,
    KEY_LIFT_LABELS,
    MUSCLE_TO_KEY_LIFT,
)

ROOT = Path(__file__).resolve().parents[1]
BODYMAP = ROOT / "static" / "js" / "modules" / "bodymap-svg.js"
PROFILE_DATA = ROOT / "static" / "js" / "modules" / "user-profile-data.js"

_STRING = re.compile(r"'([^']*)'")


def _block(path: Path, name: str, opener: str, closer: str) -> str:
    text = path.read_text(encoding="utf-8")
    start = text.index(f"{name} = {opener}") + len(f"{name} = {opener}")
    depth = 1
    for index in range(start, len(text)):
        if text[index] == opener:
            depth += 1
        elif text[index] == closer:
            depth -= 1
            if depth == 0:
                return text[start:index]
    raise AssertionError(f"unterminated {name}")


def _strip_comments(block: str) -> str:
    return re.sub(r"//[^\n]*", "", block)


def _js_chains(path: Path = BODYMAP) -> dict[str, list[str]]:
    block = _strip_comments(_block(path, "COVERAGE_MUSCLE_CHAIN", "{", "}"))
    return {
        muscle: _STRING.findall(keys)
        for muscle, keys in re.findall(r"'([^']+)':\s*\[([^\]]*)\]", block)
    }


def _js_labels(path: Path = BODYMAP) -> dict[str, str]:
    block = _strip_comments(_block(path, "COVERAGE_LIFT_LABELS", "{", "}"))
    return dict(re.findall(r"(\w+):\s*'([^']*)'", block))


def _js_major_groups(path: Path = PROFILE_DATA) -> list[tuple[str, list[str]]]:
    block = _strip_comments(_block(path, "ACCURACY_MAJOR_MUSCLE_GROUPS", "[", "]"))
    return [
        (name, _STRING.findall(keys))
        for name, keys in re.findall(r"\[\s*'([^']+)',\s*\[([^\]]*)\]\s*\]", block)
    ]


def test_coverage_chains_equal_python_chains():
    chains = _js_chains()
    assert chains
    for muscle, keys in chains.items():
        assert keys == MUSCLE_TO_KEY_LIFT[muscle], muscle


def test_coverage_labels_equal_python_labels():
    assert _js_labels() == KEY_LIFT_LABELS


def test_major_groups_equal_python_groups():
    assert _js_major_groups() == [(name, list(keys)) for name, keys in ACCURACY_MAJOR_MUSCLE_GROUPS]


def test_parser_reads_every_list_it_compares():
    assert len(_js_major_groups()) == len(ACCURACY_MAJOR_MUSCLE_GROUPS) == 6
    assert "Chest" in _js_chains() and "Quadriceps" in _js_chains()
    assert len(_js_labels()) > 60
