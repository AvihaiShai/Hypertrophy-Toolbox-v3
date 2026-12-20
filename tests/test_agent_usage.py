"""Offline contract checks for the local usage report."""

import json
import stat
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import agent_usage as au


START = "2026-12-20T05:00:00+02:00"
END = "2026-12-20T14:44:31.798+02:00"
WINDOW = au.timestamp(START), au.timestamp(END)


def write_rows(path, *rows):
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf8")
    return path


def claude(key, at=START, reads=12, writes=10, ttl="5m"):
    return {
        "type": "assistant", "timestamp": at, "requestId": key,
        "message": {
            "id": key, "model": "claude-opus-5-5", "content": "PRIVATE",
            "usage": {
                "input_tokens": 2, "output_tokens": 3, "cache_read_input_tokens": reads,
                "cache_creation_input_tokens": writes,
                "cache_creation": {f"ephemeral_{ttl}_input_tokens": writes},
            },
        },
    }


def codex(key, **changes):
    usage = dict(input_tokens=40, cached_input_tokens=31, output_tokens=9, reasoning_output_tokens=5)
    usage.update(changes)
    return {
        "type": "token_usage_record", "timestamp": START,
        "payload": {
            "thread_id": "thread", "response_id": key, "model": "gpt-6.2-sol", "usage": usage,
            "turn_token_usage": {"input_tokens": 1000}, "thread_token_usage": {"input_tokens": 2000},
        },
    }


def meta(**kwargs):
    return {"type": "session_meta", "payload": dict(id="thread", **kwargs)}


def test_claude_window_dedup_lead_worker_and_redaction(tmp_path):
    lead = write_rows(tmp_path / "PRIVATE.jsonl", claude("a", ttl="1h"), claude("a"), claude("b", END))
    child = write_rows(tmp_path / "PRIVATE/subagents/agent-PRIVATE.jsonl", claude("c"))
    write_rows(child.with_suffix(".meta.json"), {"agentType": "senior-developer", "description": "PRIVATE"})
    result = au.report(*WINDOW, claude=[("977", lead), ("977", lead)])
    assert result["warnings"] == {}
    assert "PRIVATE" not in json.dumps(result)
    vendor = result["claude"]
    assert vendor["total"]["requests"] == 2
    assert vendor["by_kind"]["lead"]["input_tokens"] == 24
    assert vendor["by_kind"]["worker"]["uncached_input_tokens"] == 12
    issue = vendor["issues"]["977"]
    assert issue["total"]["output_tokens"] == 6
    assert [(a["role"], a["cache_lifetime"]) for a in issue["by_role_model_lifetime"]] == [
        ("lead", "1h"), ("senior-developer", "5m")
    ]
    assert result["codex"]["total"] is None


@pytest.mark.parametrize(("ttl", "reads", "writes", "expected"), [
    ("5m", 0, 425151, 1), ("5m", 2700, 164060, 1), ("5m", 14504, 150000, 0),
    ("1h", 0, 425151, 0), ("5m", 0, 100000, 0), ("other", 0, 150000, None),
])
def test_rebuild_heuristic_uses_previous_response_before_start(tmp_path, ttl, reads, writes, expected):
    source = write_rows(tmp_path / "lead.jsonl", claude("a", "2026-12-20T02:50:00Z"),
                        claude("b", reads=reads, writes=writes, ttl=ttl))
    totals = au.report(*WINDOW, claude=[("1", source)])["claude"]["total"]
    assert totals["requests"] == 1
    assert totals["estimated_rebuilds"] == expected
    assert totals["estimated_rebuild_tokens"] == (None if expected is None else writes * expected)


def test_first_request_and_short_gap_are_not_rebuilds(tmp_path):
    source = write_rows(tmp_path / "lead.jsonl", claude("x", reads=0, writes=500000),
                        claude("y", "2026-12-20T03:00:30Z", reads=0, writes=400000))
    totals = au.report(*WINDOW, claude=[("1", source)])["claude"]["total"]
    assert totals["estimated_rebuilds"] == 0
    assert totals["peak_input_tokens"] == 500002


def test_codex_counts_response_once_and_ignores_cumulative_events(tmp_path):
    lead = write_rows(tmp_path / "lead.jsonl", meta(), codex("a", cache_write_input_tokens=0),
                      {"type": "event_msg", "payload": {"type": "token_count", "info": {"total": 5000}}})
    worker = write_rows(tmp_path / "worker.jsonl", meta(source={"subagent": {}}), codex("b"), codex("b"))
    result = au.report(*WINDOW, codex=[("956", lead), ("unassigned", worker)])
    assert result["warnings"] == {}
    vendor = result["codex"]
    assert vendor["by_kind"]["lead"]["cache_write_tokens"] == 0
    assert vendor["by_kind"]["worker"]["uncached_input_tokens"] == 9
    assert vendor["total"]["requests"] == 2
    assert vendor["total"]["cache_write_tokens"] is None
    assert vendor["total"]["output_tokens"] == 18
    assert vendor["total"]["input_tokens"] == 80
    assert vendor["total"]["estimated_rebuilds"] is None
    assert vendor["issues"]["unassigned"]["by_role_model_lifetime"][0]["cache_lifetime"] is None


def test_one_agent_switching_models_keeps_one_peak(tmp_path):
    second = claude("second", reads=50)
    second["message"]["model"] = "claude-sonnet-5-5"
    path = write_rows(tmp_path / "lead.jsonl", claude("first"), second)
    issue = au.report(*WINDOW, claude=[("1", path)])["claude"]["issues"]["1"]
    agent, = issue["agents"]
    assert agent["peak_input_tokens"] == 62
    assert len(issue["by_role_model_lifetime"]) == 2


def test_duplicate_assignment_is_an_error(tmp_path):
    source = write_rows(tmp_path / "lead.jsonl", meta(), codex("a"))
    with pytest.raises(ValueError, match="two issues"):
        au.report(*WINDOW, codex=[("1", source), ("2", source)])


@pytest.mark.parametrize("value", [None, -1, False])
def test_unknown_codex_cached_subset_marks_report_partial(tmp_path, value):
    row = codex("a", cached_input_tokens=value)
    if value is None:
        del row["payload"]["usage"]["cached_input_tokens"]
    path = write_rows(tmp_path / "lead.jsonl", meta(), row)
    result = au.report(*WINDOW, codex=[("1", path)])
    assert result["codex"]["total"]["input_tokens"] == 40
    assert result["codex"]["total"]["uncached_input_tokens"] is None
    assert result["warnings"] == {"incomplete_usage": 1}


def test_pre_window_copy_counts_as_local_history_only(tmp_path):
    early = claude("old", "2026-12-20T02:50:00Z")
    a = write_rows(tmp_path / "a.jsonl", early)
    b = write_rows(tmp_path / "b.jsonl", early, claude("new", reads=0, writes=150000))
    result = au.report(*WINDOW, claude=[("1", a), ("2", b)])
    assert result["claude"]["total"]["requests"] == 1
    assert result["claude"]["issues"]["2"]["total"]["estimated_rebuilds"] == 1


@pytest.mark.parametrize("part", ["lead", "lead/subagents", "lead/subagents/agent-x.jsonl"])
def test_implicit_windows_reparse_point_is_not_traversed(tmp_path, monkeypatch, part):
    lead = write_rows(tmp_path / "lead.jsonl", claude("a"))
    write_rows(tmp_path / "lead/subagents/agent-x.jsonl", claude("b"))
    original = Path.lstat

    def reparse(path):
        if path == tmp_path / part:
            return SimpleNamespace(st_mode=stat.S_IFDIR, st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)
        return original(path)

    monkeypatch.setattr(Path, "lstat", reparse)
    result = au.report(*WINDOW, claude=[("1", lead)])
    assert result["warnings"] == {"skipped_link": 1}
    assert result["claude"]["total"]["requests"] == 1


def test_unknown_layout_and_broken_records_are_visible(tmp_path, capsys):
    stale = write_rows(tmp_path / "old.jsonl", {"type": "event_msg", "payload": {"type": "token_count"}})
    foreign = codex("foreign")
    foreign["payload"]["thread_id"] = "other"
    path = write_rows(tmp_path / "PRIVATE.jsonl", meta(), codex("a"), foreign,
                      codex("b", input_tokens=True), codex("c", cached_input_tokens=100))
    with path.open("ab") as stream:
        stream.write(b'{"PRIVATE":')
    status = au.main(["--start", START, "--end", END, "--codex", f"956={path}",
                      "--codex", f"956={stale}", "--claude", f"957={tmp_path / 'PRIVATE-missing'}"])
    assert status == 1
    output = capsys.readouterr().out
    assert "PRIVATE" not in output
    report = json.loads(output)
    assert report["warnings"] == {
        "invalid_json": 1, "invalid_response": 2, "no_supported_responses": 2,
        "unreadable_source": 1, "incomplete_usage": 1,
    }
    assert report["codex"]["total"]["requests"] == 2
    assert report["codex"]["total"]["input_tokens"] is None
    assert report["claude"]["total"] is None


def test_consult_records_and_log_are_deduplicated_and_non_additive(tmp_path):
    data = claude("a")["message"]["usage"]
    record = write_rows(tmp_path / "record.json", {
        "started_at": START, "consult_id": "PRIVATE", "direction": "codex->claude", "usage": data,
        "callee": {"model_answered": "claude-opus-5-5"}, "result": {"answer": "PRIVATE"},
    })
    log = write_rows(tmp_path / "consult-log.jsonl", {
        "at": START, "consult_id": "PRIVATE", "direction": "codex->claude", "usage": data,
    }, {"at": START, "consult_id": "second", "direction": "claude->codex", "usage": None})
    lead = write_rows(tmp_path / "lead.jsonl", claude("a"))
    result = au.report(*WINDOW, claude=[("1", lead)], consult=[("1", record), ("1", log)])
    assert result["warnings"] == {}
    assert "PRIVATE" not in json.dumps(result)
    assert result["claude"]["total"]["input_tokens"] == 24
    assert result["codex"]["total"] is None
    first, second = result["consultations_excluded_from_totals"]
    assert first["usage"]["input_tokens"] == 24
    assert first["model"] == "claude-opus-5-5"
    assert second["vendor"] == "codex" and second["usage"] is None


def test_cli_requires_offset_bounded_window_and_sources(tmp_path, capsys):
    path = write_rows(tmp_path / "lead.jsonl", claude("a"))
    for args in ([], ["--claude", "bad"], ["--claude", f"1={path}", "--start", END],
                 ["--claude", f"1={path}", "--end", "2026-12-20T10:00:00"]):
        with pytest.raises(SystemExit) as error:
            au.main(["--start", START, "--end", END, *args])
        assert error.value.code == 2
    assert au.main(["--start", START, "--end", END, "--claude", f"1={path}"]) == 0
    assert json.loads(capsys.readouterr().out)["claude"]["total"]["requests"] == 1
