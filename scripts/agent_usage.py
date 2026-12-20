"""Report local Claude Code and Codex response usage from explicitly assigned sessions."""

from __future__ import annotations

import argparse
import json
import re
import stat
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


ROLES = {
    "manager", "product-manager", "senior-developer", "automation-qa", "code-reviewer",
    "architecture-reviewer", "manual-qa-reviewer", "test-strategist", "product-risk-reviewer",
    "unslop-reviewer", "general-purpose", "Explore", "Plan",
}


def timestamp(value):
    if not isinstance(value, str):
        raise ValueError
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError
    return dt.astimezone(timezone.utc)


def count(data, key):
    n = data.get(key)
    return n if type(n) is int and n >= 0 else None


def model_name(value):
    if isinstance(value, str) and re.fullmatch(r"(?:claude|gpt)-[a-zA-Z0-9.-]{1,64}", value):
        return value
    return None


@dataclass(frozen=True)
class Usage:
    input_tokens: int | None
    uncached_input_tokens: int | None
    cache_read_tokens: int | None
    cache_write_tokens: int | None
    output_tokens: int | None
    ttl: str | None = None

    @classmethod
    def claude(cls, data):
        direct = count(data, "input_tokens")
        reads = count(data, "cache_read_input_tokens")
        writes = count(data, "cache_creation_input_tokens")
        cold = direct + writes if direct is not None and writes is not None else None
        total = cold + reads if cold is not None and reads is not None else None
        cache = data.get("cache_creation")
        ttl = None
        if writes and isinstance(cache, dict):
            for label in ("5m", "1h"):
                if count(cache, f"ephemeral_{label}_input_tokens") == writes:
                    ttl = label
        return cls(total, cold, reads, writes, count(data, "output_tokens"), ttl)

    @classmethod
    def codex(cls, data):
        total = count(data, "input_tokens")
        reads = count(data, "cached_input_tokens")
        if total is not None and reads is not None and reads > total:
            raise ValueError
        cold = total - reads if total is not None and reads is not None else None
        return cls(total, cold, reads, count(data, "cache_write_input_tokens"), count(data, "output_tokens"))


@dataclass(frozen=True)
class Sample:
    issue: str
    agent: int
    kind: str
    role: str
    model: str | None
    usage: Usage
    rebuild: bool | None


def metrics(rows):
    result: dict[str, int | None] = {"requests": len(rows)}
    for field in ("input_tokens", "uncached_input_tokens", "cache_read_tokens", "cache_write_tokens", "output_tokens"):
        values = [getattr(r.usage, field) for r in rows]
        result[field] = None if None in values else sum(values)
    contexts = [r.usage.input_tokens for r in rows]
    result["peak_input_tokens"] = None if None in contexts else max(contexts)
    known = all(r.rebuild is not None for r in rows)
    result["estimated_rebuilds"] = sum(1 for r in rows if r.rebuild) if known else None
    result["estimated_rebuild_tokens"] = sum(r.usage.cache_write_tokens for r in rows if r.rebuild) if known else None
    return result


def grouped(rows):
    groups = defaultdict(list)
    for r in rows:
        groups[r.kind].append(r)
    return {
        "total": metrics(rows) if rows else None,
        "by_kind": {k: metrics(v) for k, v in groups.items()},
    }


def breakdown(rows):
    agents = defaultdict(list)
    segments = defaultdict(list)
    for r in rows:
        agents[r.agent].append(r)
        segments[r.kind, r.role, r.model, r.usage.ttl].append(r)
    return {
        **grouped(rows),
        "agents": [
            dict(agent=a, kind=samples[0].kind, role=samples[0].role, **metrics(samples))
            for a, samples in agents.items()
        ],
        "by_role_model_lifetime": [
            dict(kind=k, role=role, model=m, cache_lifetime=ttl, **metrics(samples))
            for (k, role, m, ttl), samples in segments.items()
        ],
    }


def aggregate(rows):
    issues = defaultdict(list)
    for row in rows:
        issues[row.issue].append(row)
    return {
        **grouped(rows),
        "issues": {issue: breakdown(items) for issue, items in issues.items()},
    }


def estimated_rebuild(usage, previous, at):
    """Estimate large near-total rewrites after an observed idle gap."""
    if usage.cache_write_tokens is None or usage.cache_read_tokens is None:
        return None
    writes = usage.cache_write_tokens
    if writes <= 100_000 or usage.cache_read_tokens * 20 >= writes:
        return False
    if usage.ttl is None:
        return None
    seconds = 300 if usage.ttl == "5m" else 3600
    return previous is not None and (at - previous).total_seconds() > seconds


def objects(path, warnings, *, single=False):
    try:
        with path.open("rb") as stream:
            for raw in ([stream.read()] if single else stream):
                try:
                    obj = json.loads(raw)
                    if not isinstance(obj, dict):
                        raise ValueError
                except (ValueError, RecursionError):
                    warnings["invalid_json"] += 1
                    continue
                yield obj
    except OSError:
        warnings["unreadable_source"] += 1


def linked(path):
    """Check implicit children without following symlinks or Windows junctions."""
    info = path.lstat()
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def sessions(vendor, path, warnings):
    yield path, "lead", "lead"
    if vendor != "claude":
        return
    directory = path.with_suffix("") / "subagents"
    try:
        if linked(directory.parent) or linked(directory):
            warnings["skipped_link"] += 1
            return
        children = sorted(p for p in directory.iterdir() if p.match("agent-*.jsonl"))
    except FileNotFoundError:
        return
    except OSError:
        warnings["unreadable_source"] += 1
        return
    for sub in children:
        metadata = sub.with_suffix(".meta.json")
        meta = {}
        try:
            if linked(sub):
                warnings["skipped_link"] += 1
                continue
        except OSError:
            warnings["unreadable_source"] += 1
            continue
        try:
            if linked(metadata):
                warnings["skipped_link"] += 1
            else:
                meta = next(objects(metadata, warnings, single=True), {})
        except OSError:
            warnings["unreadable_source"] += 1
        role = meta.get("agentType")
        yield sub, "worker", role if isinstance(role, str) and role in ROLES else "worker"


def responses(vendor, path, kind, role, warnings):
    thread = None
    for row in objects(path, warnings):
        try:
            if vendor == "claude":
                if row.get("type") != "assistant":
                    continue
                message = row["message"]
                if not isinstance(message, dict) or not isinstance(message.get("usage"), dict):
                    raise ValueError
                identity = (message["id"], row["requestId"])
                usage = Usage.claude(message["usage"])
                model = message.get("model")
            else:
                if row.get("type") == "session_meta":
                    meta = row["payload"]
                    thread = meta["id"]
                    if not isinstance(thread, str):
                        thread = None
                        raise ValueError
                    source = meta.get("source")
                    if meta.get("parent_thread_id") or (isinstance(source, dict) and "subagent" in source):
                        kind = role = "worker"
                    continue
                if row.get("type") != "token_usage_record":
                    continue
                record = row["payload"]
                if not thread or record["thread_id"] != thread:
                    raise ValueError
                identity = (record["response_id"],)
                if not isinstance(record["usage"], dict):
                    raise ValueError
                usage = Usage.codex(record["usage"])
                model = record.get("model")
            if not all(isinstance(i, str) and i for i in identity):
                raise ValueError
            at = timestamp(row["timestamp"])
        except (KeyError, TypeError, ValueError, OverflowError):
            warnings["invalid_response"] += 1
            continue
        yield at, identity, kind, role, model_name(model), usage


def report_sessions(vendor, sources, start, end, warnings):
    seen = {}
    rows = []
    agent = 0
    for issue, source in sources:
        for path, default_kind, default_role in sessions(vendor, source, warnings):
            agent += 1
            previous = None
            local = set()
            for at, identity, kind, role, model, usage in responses(vendor, path, default_kind, default_role, warnings):
                if identity in local:
                    continue
                local.add(identity)
                prior, previous = previous, at
                if not start <= at < end:
                    continue
                if identity in seen:
                    if seen[identity] != issue:
                        raise ValueError("A response was assigned to two issues")
                    continue
                seen[identity] = issue
                rebuild = estimated_rebuild(usage, prior, at) if vendor == "claude" else None
                rows.append(Sample(issue, agent, kind, role, model, usage, rebuild))
                if None in (usage.input_tokens, usage.uncached_input_tokens, usage.output_tokens):
                    warnings["incomplete_usage"] += 1
            if not local:
                warnings["no_supported_responses"] += 1
    return aggregate(rows)


def consultations(sources, start, end, warnings):
    """Keep consult envelopes separate because their requests may already appear in sessions."""
    seen = {}
    entries = []
    for issue, path in sources:
        for row in objects(path, warnings, single=path.suffix == ".json"):
            try:
                at = timestamp(row.get("at", row.get("started_at")))
                if not start <= at < end:
                    continue
                key = row["consult_id"]
                vendor = {"claude->codex": "codex", "codex->claude": "claude"}[row["direction"]]
                if not isinstance(key, str) or not key:
                    raise ValueError
            except (KeyError, TypeError, ValueError, OverflowError):
                warnings["invalid_consult"] += 1
                continue
            if key in seen:
                if seen[key] != issue:
                    raise ValueError("A consultation was assigned to two issues")
                continue
            seen[key] = issue
            data = row.get("usage")
            callee = row.get("callee")
            model = callee.get("model_answered") if isinstance(callee, dict) else row.get("model_answered")
            counts = Usage.claude(data) if vendor == "claude" and isinstance(data, dict) else None
            entries.append(dict(issue=issue, vendor=vendor, model=model_name(model),
                                usage=vars(counts) if counts else None))
    return entries


def report(start, end, *, claude=(), codex=(), consult=()):
    if start >= end:
        raise ValueError("The start must precede the exclusive end")
    warnings = Counter()
    return {
        "start": start.isoformat(), "end_exclusive": end.isoformat(),
        "claude": report_sessions("claude", claude, start, end, warnings),
        "codex": report_sessions("codex", codex, start, end, warnings),
        "consultations_excluded_from_totals": consultations(consult, start, end, warnings),
        "warnings": dict(warnings),
    }


def assignment(value):
    issue, sep, path = value.partition("=")
    if not re.fullmatch(r"[1-9][0-9]*|unassigned", issue) or not sep or not path:
        raise argparse.ArgumentTypeError("expected ISSUE=PATH or unassigned=PATH")
    return issue, Path(path)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, epilog="Times require a UTC offset. The end is exclusive.")
    parser.add_argument("--start", required=True, type=timestamp)
    parser.add_argument("--end", required=True, type=timestamp)
    for name, description in (
        ("claude", "Claude lead JSONL and its sibling subagent folder"),
        ("codex", "one Codex rollout JSONL per lead or worker"),
        ("consult", "existing consultation log JSONL or record.json, reported separately"),
    ):
        parser.add_argument("--" + name, type=assignment, action="append", default=[],
                            metavar="ISSUE=PATH", help=description + " (repeatable)")
    args = parser.parse_args(argv)
    if not (args.claude or args.codex or args.consult):
        parser.error("select at least one source")
    try:
        result = report(**vars(args))
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2))
    return 1 if result["warnings"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
