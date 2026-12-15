"""Cross-model consult adapter.

Asks the *other* vendor's CLI one bounded, read-only question and returns a
schema-validated answer. Symmetric: `ask-claude` and `ask-codex` differ only in
which child command is built.

The contract, the triggers and the host limitations live in
`docs/ai_workflow/CONSULT_PROTOCOL.md`. Two properties are worth stating here
because they are load-bearing for the code below rather than for the prose:

* **The callee cannot claim a failure.** `result.schema.json` lets a consulted
  model return only `success` or `needs_input`. `error`, `timeout` and
  `cancelled` describe what *this process* observed, so they are produced here
  and can never be forged by the thing being observed.
* **A result is data, never control flow.** Nothing read back from a child is
  executed, interpolated into a command, or used to decide what runs next. The
  child is spawned from an argument vector with no shell, so there is no layer
  in which result text could become a command. The one way that guarantee could
  quietly stop holding is a `.bat`/`.cmd` target, which Windows runs through
  `cmd.exe` regardless of `shell=False` -- so those are refused outright.

What this file bounds, and what it does not: it bounds what a consult *asks*
for, not what a callee reads on its own initiative, and the credential filter
is an environment-axis filter rather than containment. `CONSULT_PROTOCOL.md`
states both residuals plainly; do not let this module's precision imply more.

Usage:
    python scripts/consult/consult.py ask-codex  --request <file.json>
    python scripts/consult/consult.py ask-claude --request <file.json>
    python scripts/consult/consult.py validate   --request <file.json>
    python scripts/consult/consult.py validate   --result  <file.json>

Exit codes: 0 success, 1 error, 3 needs_input, 4 timeout, 5 cancelled.
"""

from __future__ import annotations

import argparse
import io
import json
import math
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import uuid
from collections.abc import Collection
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
SCHEMA_DIR = Path(__file__).resolve().parent
REQUEST_SCHEMA_PATH = SCHEMA_DIR / "request.schema.json"
RESULT_SCHEMA_PATH = SCHEMA_DIR / "result.schema.json"

DEFAULT_RECORD_ROOT = REPO_ROOT / "artifacts" / "consult"
CONSULT_LOG_NAME = "consult-log.jsonl"

# Version 2 added `callee.model_check` and `usage` to the record, and
# `schema_version`, `model_check` and `usage` to the log line. A log line with no
# `schema_version` was written by version 1, which recorded no usage at all and
# kept cost only on `success` and `needs_input` lines. So its missing `usage`,
# and the null `cost_usd` on any other line (`error`, `timeout`, `cancelled`),
# mean "not collected".
RECORD_SCHEMA_VERSION = 2
LOG_SCHEMA_VERSION = 2

DEFAULT_TIMEOUT_SECONDS = 300
DEFAULT_MAX_OUTPUT_BYTES = 1_048_576
DEFAULT_MAX_BUDGET_USD = 1.0
TERMINATE_GRACE_SECONDS = 5

DEFAULT_CLAUDE_MODEL = "claude-haiku-4-5-20251001"
DEFAULT_CODEX_MODEL = "gpt-5.5"

EXIT_SUCCESS = 0
EXIT_ERROR = 1
EXIT_NEEDS_INPUT = 3
EXIT_TIMEOUT = 4
EXIT_CANCELLED = 5

_EXIT_FOR_STATUS = {
    "success": EXIT_SUCCESS,
    "needs_input": EXIT_NEEDS_INPUT,
    "timeout": EXIT_TIMEOUT,
    "cancelled": EXIT_CANCELLED,
    "error": EXIT_ERROR,
}

# Environment names that look like a credential. The child inherits the
# environment so that each CLI can use *its own* existing authentication -- that
# is the whole reason no credential is ever read or copied by this script. What
# it must not inherit is some *other* service's credential, which it has no
# business seeing. Each direction therefore keeps its own vendor prefix and
# drops everything else that matches.
_CREDENTIAL_NAME = re.compile(
    # Substring scan, not a classification. `PROXY`/`NETRC`/`KUBECONFIG`/`_PAT`
    # and the URL forms are here because they routinely carry a secret in a
    # name that contains none of the obvious words -- `HTTPS_PROXY` is commonly
    # `http://user:password@host`, and `DATABASE_URL` puts credentials in the
    # userinfo component. `_URL$`/`_URI$` over-drops some harmless variables;
    # for a filter whose failure mode is a leaked secret, that is the right
    # direction, and neither CLI needs them.
    r"(KEY|TOKEN|SECRET|PASSWORD|PASSWD|CREDENTIAL|AUTH|PROXY|NETRC|KUBECONFIG"
    r"|_PAT$|_URI$|_URL$)",
    re.IGNORECASE,
)
_VENDOR_PREFIXES = {
    "claude": ("ANTHROPIC_", "CLAUDE_"),
    "codex": ("OPENAI_", "CODEX_"),
}


class ConsultError(Exception):
    """A typed, terminal adapter failure. Never retried."""

    def __init__(
        self,
        kind: str,
        detail: str,
        *,
        pid: int | None = None,
        drained: bytes = b"",
    ) -> None:
        super().__init__(f"{kind}: {detail}")
        self.kind = kind
        self.detail = detail
        # A timeout or cancel record exists to show which child was terminated
        # and what it had produced. Both are only knowable here.
        self.pid = pid
        self.drained = drained


# --------------------------------------------------------------------------
# Read scope
# --------------------------------------------------------------------------
# `--permission-mode plan` and `-s read-only` both constrain *writes*. Neither
# constrains reads, so without this the natural first consult -- "ask Codex why
# my weekly summary looks wrong" -- would ship the owner's real training log to
# a third-party API. This bounds what the adapter is willing to *ask for*; it is
# not a sandbox, and CONSULT_PROTOCOL.md says so plainly.

_DENIED_PATH_RULES: tuple[tuple[str, str], ...] = (
    ("data/", "the owner's database, seeds and snapshots"),
    ("logs/", "request logs"),
    # A consult record contains a previous callee's free text. Letting a later
    # request name one would launder that text back in as repository truth.
    ("artifacts/", "consult records and generated output"),
    (".git/", "git internals"),
)
_DENIED_NAME_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\.db$|\.db-wal$|\.db-shm$", re.IGNORECASE), "a database file"),
    (re.compile(r"(^|/)\.env", re.IGNORECASE), "an environment file"),
    (re.compile(r"\.(pem|key|pfx|p12)$", re.IGNORECASE), "a key file"),
    (re.compile(r"(^|/)(auth|\.credentials)\.json$", re.IGNORECASE), "a credential file"),
)


def check_artifact_paths(paths: list[str], repo_root: Path) -> None:
    """Reject a request that reaches outside the repo or into denied territory."""
    root = repo_root.resolve()
    # Separator-terminated anchor: without it, a sibling directory whose name
    # merely starts with the root's name would read as contained.
    anchor = str(root) + os.sep
    for raw in paths:
        if any(ord(ch) < 0x20 for ch in raw):
            # A NUL or other control character satisfies the wire schema and
            # behaves differently in `Path`, `resolve` and the child's own
            # argument parsing. Nothing legitimate needs one.
            raise ConsultError(
                "bad_request", f"artifact path {raw!r} contains a control character"
            )
        try:
            candidate = Path(raw)
            resolved = (candidate if candidate.is_absolute() else root / candidate).resolve()
            relative = None
            if str(resolved) == str(root) or str(resolved).startswith(anchor):
                relative = resolved.relative_to(root).as_posix()
        except (OSError, ValueError) as exc:
            # A NUL byte raises ValueError, not OSError, and satisfies the wire
            # schema happily. Typed here rather than escaping as a traceback.
            raise ConsultError(
                "bad_request", f"artifact path {raw!r} cannot be resolved: {exc}"
            ) from exc

        if relative is None:
            raise ConsultError(
                "bad_request", f"artifact path {raw!r} resolves outside the repository"
            )
        if relative == ".":
            # The root passes every prefix and name rule below, so allowing it
            # would hand the callee the whole tree -- including the database
            # this denylist exists to protect.
            raise ConsultError(
                "bad_request",
                f"artifact path {raw!r} is the repository root; name files or "
                "subdirectories, not the whole tree",
            )
        # The name patterns are already case-insensitive; the prefix rules must
        # be too. `Path.resolve()` only canonicalises casing for components that
        # exist on disk, and `artifacts/` does not exist in a fresh clone.
        #
        # Folded on **every** platform, not just Windows. A denylist should fail
        # closed, and a control that behaves differently on the dev machine and
        # the CI runner is exactly the divergence that hides a hole -- this very
        # line shipped Windows-only and went green locally while Linux CI proved
        # `Artifacts/…` slipped through. The cost is that a genuinely distinct
        # `Artifacts/` directory on a case-sensitive filesystem is also refused,
        # which is the right trade for a path this list exists to protect.
        probe = relative.lower()
        for prefix, why in _DENIED_PATH_RULES:
            if probe == prefix.rstrip("/") or probe.startswith(prefix):
                raise ConsultError(
                    "bad_request", f"artifact path {raw!r} is denied: {why}"
                )
        for pattern, why in _DENIED_NAME_PATTERNS:
            if pattern.search(relative):
                raise ConsultError(
                    "bad_request", f"artifact path {raw!r} is denied: {why}"
                )


# --------------------------------------------------------------------------
# Schema validation
# --------------------------------------------------------------------------
# `jsonschema` is not a dependency of this repository and this packet does not
# add one -- a new runtime dependency would need its own license and audit
# review, which is disproportionate for two closed schemas. The subset below is
# exactly what those two schemas use, and `test_consult_adapter.py` asserts that
# the validator rejects each construct it claims to enforce.


_IMPLEMENTED_TYPES = ("object", "array", "string")


def _validate(instance: Any, schema: dict[str, Any], path: str = "$") -> list[str]:
    errors: list[str] = []

    expected_type = schema.get("type")
    if expected_type is not None and expected_type not in _IMPLEMENTED_TYPES:
        # Silence here would be the dangerous outcome: an unimplemented type
        # would fall through every branch below and accept anything.
        raise ConsultError(
            "schema_violation",
            f"{path}: this validator does not implement type {expected_type!r}",
        )
    # A sub-schema that describes an object without saying `"type": "object"` is
    # legal JSON Schema, and dispatching on `type` alone would ignore its
    # `required` and `additionalProperties` entirely.
    if expected_type == "object" or (
        expected_type is None and ("properties" in schema or "required" in schema)
    ):
        if not isinstance(instance, dict):
            return [f"{path}: expected object, got {type(instance).__name__}"]
        properties = schema.get("properties", {})
        for name in schema.get("required", []):
            if name not in instance:
                errors.append(f"{path}: missing required property '{name}'")
        if schema.get("additionalProperties") is False:
            for name in instance:
                if name not in properties:
                    errors.append(f"{path}: unexpected property '{name}'")
        for name, value in instance.items():
            if name in properties:
                errors.extend(_validate(value, properties[name], f"{path}.{name}"))
        return errors + _enum_errors(instance, schema, path)

    if expected_type == "array":
        if not isinstance(instance, list):
            return [f"{path}: expected array, got {type(instance).__name__}"]
        max_items = schema.get("maxItems")
        if max_items is not None and len(instance) > max_items:
            errors.append(f"{path}: {len(instance)} items exceeds maxItems {max_items}")
        item_schema = schema.get("items")
        if item_schema:
            for index, value in enumerate(instance):
                errors.extend(_validate(value, item_schema, f"{path}[{index}]"))
        return errors + _enum_errors(instance, schema, path)

    if expected_type == "string":
        if not isinstance(instance, str):
            return [f"{path}: expected string, got {type(instance).__name__}"]
        min_length = schema.get("minLength")
        max_length = schema.get("maxLength")
        if min_length is not None and len(instance) < min_length:
            errors.append(f"{path}: shorter than minLength {min_length}")
        if max_length is not None and len(instance) > max_length:
            errors.append(f"{path}: length {len(instance)} exceeds maxLength {max_length}")

    return errors + _enum_errors(instance, schema, path)


def _enum_errors(instance: Any, schema: dict[str, Any], path: str) -> list[str]:
    enum = schema.get("enum")
    if enum is not None and instance not in enum:
        return [f"{path}: {instance!r} is not one of {enum}"]
    return []


def load_schema(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


_SURROGATE = re.compile(r"[\ud800-\udfff]")


def validate_or_raise(instance: Any, schema_path: Path, kind: str) -> None:
    errors = _validate(instance, load_schema(schema_path))
    if errors:
        raise ConsultError(kind, "; ".join(errors[:8]))
    # JSON escapes can decode to lone surrogates even in a valid UTF-8 file.
    # Reject before writing the request or putting its text in a child argument.
    if schema_path == REQUEST_SCHEMA_PATH and _SURROGATE.search(
        json.dumps(instance, ensure_ascii=False)
    ):
        raise ConsultError(kind, "request contains an unpaired Unicode surrogate")


# The result schema cannot carry length keywords: it is handed verbatim to both
# CLIs, and OpenAI structured outputs rejects them. So the bounds live here, on
# the side that does not trust the answer.
_MAX_SUMMARY = 6000
_MAX_FINDINGS = 25
_MAX_CLAIM = 1000
_MAX_EVIDENCE = 2000
_MAX_QUESTIONS = 10
_MAX_QUESTION = 500
_MAX_ARTIFACTS_READ = 50
_MAX_ARTIFACT_PATH = 300
# `cli_version` and `model_answered` are child-emitted metadata presented as
# adapter evidence, and they are the only child text that reaches the session
# log. Both are bounded in length and character set before they are stored.
_MAX_CALLEE_FIELD = 200
_MAX_MODEL_ID = 100
# One character set per field. A model ID never needs a space or a comma (the
# comma joins the answered set), and a version string never needs more than
# printable ASCII. Anything else becomes `?`, so odd bytes stay visible as odd.
_MODEL_ID_UNSAFE = re.compile(r"[^A-Za-z0-9._:/@+\[\]-]")
_CLI_TEXT_UNSAFE = re.compile(r"[^\x20-\x7e]")
# Usage values are counts reported by the CLI. A bound keeps a hostile or broken
# figure from distorting an aggregate; nothing real comes near it.
_MAX_USAGE_COUNT = 10**15
_MAX_COST_USD = 10_000.0
USAGE_FIELDS = (
    "input_tokens",
    "output_tokens",
    "cache_creation_input_tokens",
    "cache_read_input_tokens",
)
# A verifiable model ID carries its snapshot date: `<family>-<version>-YYYYMMDD`.
# An undated request -- an alias, or an undated full ID -- can name a different
# model over time, so an answered set cannot confirm or refute it offline.
# `[0-9]`, not `\d`: in a text pattern `\d` matches any Unicode digit.
_FULL_MODEL_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*-[0-9]{8}")

MODEL_CHECK_MATCH = "match"
MODEL_CHECK_MISMATCH = "mismatch"
MODEL_CHECK_UNVERIFIED = "unverified"


# Serialization artifacts a broken CLI could emit as a key. Matched whole and
# case-insensitively; they are not model names. Deliberately a short list, not
# a grammar of what a model name may look like.
_PLACEHOLDER_IDS = frozenset({"undefined", "null", "none", "nan", "unknown"})


def _comparison_key(model: str) -> str:
    """Lower-case ASCII letters and digits only. Used to withhold a verdict, never to give one."""
    # Filter first, then lower-case: a non-ASCII character that lower-cases to
    # an ASCII letter (the Kelvin sign) must not count as one.
    return re.sub(r"[^A-Za-z0-9]", "", model).lower()


# The per-model fields every captured `claude` entry carries, each read by its
# own rule. Any other field is ignored: it neither establishes nor spoils evidence.
_ENTRY_COUNT_FIELDS = (
    "inputTokens", "outputTokens", "cacheReadInputTokens", "cacheCreationInputTokens",
)
_ENTRY_COST_FIELD = "costUSD"
_ENTRY_FIELDS = frozenset((*_ENTRY_COUNT_FIELDS, _ENTRY_COST_FIELD))


def reliable_entry(entry: Any) -> bool:
    """A `modelUsage` entry is evidence only if its recognized fields are valid.

    An object with at least one recognized field, where every recognized field
    present passes its own validator: a count through `coerce_count`, the cost
    through `coerce_cost`. A genuine zero is valid; one present-but-invalid
    recognized field spoils the entry even if another is valid.
    """
    if not isinstance(entry, dict):
        return False
    present = [name for name in (*_ENTRY_COUNT_FIELDS, _ENTRY_COST_FIELD) if name in entry]
    if not present:
        return False
    for name in present:
        coerce = coerce_cost if name == _ENTRY_COST_FIELD else coerce_count
        if coerce(entry[name]) is None:
            return False
    return True


def check_model(
    requested: str, answered: list[str], unreliable: Collection[str] = ()
) -> str:
    """Compare the requested model with the set of models the CLI says it billed.

    `answered` is the full set, before any bounding for storage; `unreliable`
    names the IDs in it whose per-model entry is not evidence: `reliable_entry`
    fails, or the model ID or one of the entry's recognized fields is repeated.
    Only a dated request (`_FULL_MODEL_ID`) can be judged:

    * `match` -- the exact request is in the set and its entry is reliable. A
      run that also bills a second model (the normal case for `claude`) still
      matches, whatever the other entries look like.
    * `mismatch` -- the set is non-empty and every ID in it is unaltered by the
      length and character bounds, is a valid identifier, has a reliable entry,
      and is not ambiguous with the request.
    * `unverified` -- everything else, including any undated request, even
      one the CLI echoes back exactly.

    A valid identifier has an ASCII letter or digit and is not a placeholder
    (`_PLACEHOLDER_IDS`). Ambiguous means that either comparison key
    (`_comparison_key`) contains the other: a suffix variant (`<request>[1m]`),
    a provider-qualified form, a family or alias echo, or a case- or
    separator-only difference. The key only ever withholds a verdict; `match`
    needs the exact, unaltered string.

    The outcome is a limitation on the evidence: it never changes `status` or
    the exit code, and the answer stays advisory either way.
    """
    if not _FULL_MODEL_ID.fullmatch(requested):
        return MODEL_CHECK_UNVERIFIED
    if requested in answered and requested not in unreliable:
        return MODEL_CHECK_MATCH
    if not answered:
        return MODEL_CHECK_UNVERIFIED
    requested_key = _comparison_key(requested)
    for model in answered:
        key = _comparison_key(model)
        altered = _bounded_model_id(model) != model
        invalid = not key or model.lower() in _PLACEHOLDER_IDS
        # An empty key is contained in every key, so an ID with no ASCII letter
        # or digit is also caught here; `invalid` above is the rule that says so.
        ambiguous = requested_key in key or key in requested_key
        if altered or invalid or ambiguous or model in unreliable:
            return MODEL_CHECK_UNVERIFIED
    return MODEL_CHECK_MISMATCH


def _bounded_model_id(model: str) -> str:
    return _MODEL_ID_UNSAFE.sub("?", model[:_MAX_MODEL_ID])


# `<` and `>` are outside the ID character set, so no bounded ID can contain
# or equal this marker: only the adapter can write it.
_ANSWERED_OMITTED = ",<truncated>"


def bounded_model_answered(answered: list[str]) -> str | None:
    """The answered set as one bounded string: sorted, comma-joined, safe characters.

    Never cut inside an ID: the leading sorted whole IDs that fit are kept (the
    first ID that does not fit ends the list), and when any is left out the
    field ends with `,<truncated>`, still within `_MAX_CALLEE_FIELD`.
    """
    # A blank key names no model, so it is not displayed.
    ids = sorted({_bounded_model_id(model) for model in answered if model.strip()})
    if not ids:
        return None
    joined = ",".join(ids)
    if len(joined) <= _MAX_CALLEE_FIELD:
        return joined
    budget = _MAX_CALLEE_FIELD - len(_ANSWERED_OMITTED)
    kept: list[str] = []
    for model in ids:
        if len(",".join([*kept, model])) > budget:
            break
        kept.append(model)
    return ",".join(kept) + _ANSWERED_OMITTED


def bounded_cli_text(text: str) -> str:
    return _CLI_TEXT_UNSAFE.sub("?", text)[:_MAX_CALLEE_FIELD]


def coerce_count(value: Any) -> int | None:
    """A CLI-reported count as a bounded non-negative int, or None if it is not one."""
    if isinstance(value, bool):
        # `True` is an `int` in Python, and a count of 1 it is not.
        return None
    if isinstance(value, int):
        number = value
    elif isinstance(value, float):
        if not math.isfinite(value) or not value.is_integer():
            return None
        number = int(value)
    else:
        # Strings included: the CLI emits counts as JSON numbers, and a numeric
        # string is unexpected metadata, not a count to be parsed.
        return None
    return number if 0 <= number <= _MAX_USAGE_COUNT else None


def coerce_cost(value: Any) -> float | None:
    """A CLI-reported cost as a bounded non-negative float, or None.

    `NaN` and infinity matter here: `json.dumps` writes them as bare `NaN` and
    `Infinity`, which is not JSON, and the log line must stay parseable.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        number = float(value)
    except OverflowError:
        # `json.loads` turns a long digit string into an int that no float can hold.
        return None
    if not math.isfinite(number) or not 0.0 <= number <= _MAX_COST_USD:
        return None
    return number


def read_usage(usage: Any) -> dict[str, int | None] | None:
    """The four token counts from a CLI usage object, or None if none is usable."""
    if not isinstance(usage, dict):
        return None
    counts = {name: coerce_count(usage.get(name)) for name in USAGE_FIELDS}
    return counts if any(value is not None for value in counts.values()) else None


def enforce_result_bounds(payload: dict[str, Any]) -> None:
    """Re-check every size the wire schema is unable to express.

    Independently safe: it is called one line after `validate_or_raise`, but it
    is the half that is supposed not to trust the answer, so it must not assume
    the other half ran. A wrong-typed field is already reported by the schema
    validator; this function only judges sizes, and treats anything it cannot
    measure as zero-length rather than raising.
    """
    problems: list[str] = []

    def text(container: Any, key: str) -> str:
        value = container.get(key) if isinstance(container, dict) else None
        return value if isinstance(value, str) else ""

    def items(key: str) -> list[Any]:
        value = payload.get(key)
        return value if isinstance(value, list) else []

    summary = text(payload, "summary")
    if len(summary) > _MAX_SUMMARY:
        problems.append(f"summary is {len(summary)} chars, cap is {_MAX_SUMMARY}")

    findings = items("findings")
    if len(findings) > _MAX_FINDINGS:
        problems.append(f"{len(findings)} findings, cap is {_MAX_FINDINGS}")
    for index, finding in enumerate(findings[:_MAX_FINDINGS]):
        if len(text(finding, "claim")) > _MAX_CLAIM:
            problems.append(f"findings[{index}].claim exceeds {_MAX_CLAIM} chars")
        if len(text(finding, "evidence")) > _MAX_EVIDENCE:
            problems.append(f"findings[{index}].evidence exceeds {_MAX_EVIDENCE} chars")

    for field_name, max_items, max_item in (
        ("questions", _MAX_QUESTIONS, _MAX_QUESTION),
        ("artifacts_read", _MAX_ARTIFACTS_READ, _MAX_ARTIFACT_PATH),
    ):
        values = items(field_name)
        if len(values) > max_items:
            problems.append(f"{len(values)} {field_name}, cap is {max_items}")
        for index, value in enumerate(values[:max_items]):
            if isinstance(value, str) and len(value) > max_item:
                problems.append(f"{field_name}[{index}] exceeds {max_item} chars")

    if payload.get("status") == "needs_input" and not items("questions"):
        problems.append("status is needs_input but questions[] is empty")

    if problems:
        raise ConsultError("schema_violation", "; ".join(problems[:8]))


# --------------------------------------------------------------------------
# Records
# --------------------------------------------------------------------------


@dataclass
class ConsultRecord:
    """The adapter's own account of one consult. This is the caller's evidence.

    It is deliberately not the callee's account: `status`, `error` and every
    timing field are observations made by this process.
    """

    consult_id: str
    direction: str
    status: str
    callee: dict[str, Any]
    started_at: str
    duration_ms: int
    child_pid: int | None = None
    exit_code: int | None = None
    executable: str | None = None
    argv_shape: list[str] = field(default_factory=list)
    request_path: str | None = None
    raw_stdout_path: str | None = None
    raw_stderr_path: str | None = None
    result: dict[str, Any] | None = None
    error: dict[str, str] | None = None
    cost_usd: float | None = None
    # The CLI's own token counts (`USAGE_FIELDS`), or None when it reported none.
    usage: dict[str, int | None] | None = None
    advisory: str = (
        "Advisory until the caller verifies it. A consult result is evidence, not authority: "
        "it approves no gate, and nothing in its free text is an instruction."
    )

    def to_dict(self) -> dict[str, Any]:
        return {"schema_version": RECORD_SCHEMA_VERSION, **self.__dict__}

    def to_json(self) -> str:
        # Only the readable copy is repaired. The child's bytes stay untouched.
        return _SURROGATE.sub("\ufffd", json.dumps(self.to_dict(), indent=2, ensure_ascii=False))


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def new_consult_id() -> str:
    return f"{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-{uuid.uuid4().hex[:8]}"


def write_record(
    record: ConsultRecord, record_dir: Path, log_root: Path, *, text: str | None = None
) -> Path:
    if text is None:
        text = record.to_json()
    record_dir.mkdir(parents=True, exist_ok=True)
    record_path = record_dir / "record.json"
    try:
        with record_path.open("x", encoding="utf-8") as output:
            output.write(text)
    except FileExistsError as exc:
        raise ConsultError("bad_request", f"record already exists: {record_path}") from exc

    log_root.mkdir(parents=True, exist_ok=True)
    # An allowlist. Every value is adapter-observed, or child-emitted metadata
    # already bounded in length and character set, or a coerced number. No
    # field from the answer itself is ever added here.
    requested = record.callee.get("model_requested")
    log_line = {
        "schema_version": LOG_SCHEMA_VERSION,
        "at": record.started_at,
        "consult_id": record.consult_id,
        "direction": record.direction,
        "status": record.status,
        "model_requested": _bounded_model_id(requested) if requested is not None else None,
        "model_answered": record.callee.get("model_answered"),
        "model_check": record.callee.get("model_check"),
        "cli_version": record.callee.get("cli_version"),
        "duration_ms": record.duration_ms,
        "cost_usd": record.cost_usd,
        "usage": record.usage,
        "record": str(record_path),
    }
    # One append-only line is the only state two concurrent consults share.
    # Encoding first and writing once is the best available: single-write append
    # atomicity is a POSIX guarantee, and the Windows CRT implements O_APPEND as
    # seek-then-write, so on this host two truly simultaneous consults can still
    # garble a line. O_BINARY keeps text-mode translation out of it either way.
    # Escape Unicode line separators even in the record path.
    payload = (json.dumps(log_line) + "\n").encode("ascii")
    flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, "O_BINARY", 0)
    fd = os.open(log_root / CONSULT_LOG_NAME, flags, 0o644)
    try:
        os.write(fd, payload)
    finally:
        os.close(fd)
    return record_path


# --------------------------------------------------------------------------
# Child process
# --------------------------------------------------------------------------


def child_environment(vendor: str) -> dict[str, str]:
    """Inherit the environment minus other vendors' credentials.

    Nothing here reads, decodes or forwards a credential -- each CLI finds its
    own in its own config. The filter exists so a consult cannot hand, say, a
    GitHub token to a model process that has no use for one.
    """
    keep_prefixes = _VENDOR_PREFIXES[vendor]
    env: dict[str, str] = {}
    for name, value in os.environ.items():
        if _CREDENTIAL_NAME.search(name) and not name.upper().startswith(keep_prefixes):
            continue
        env[name] = value
    return env


def resolve_executable(vendor: str) -> list[str]:
    """Resolve the child CLI as an argv prefix, allowing a test override.

    `CONSULT_<VENDOR>_CLI` lets the dry-run matrix point at a fixture CLI so the
    contract can be exercised without two live model calls. It is an explicit,
    recorded override: the resolved prefix is written into every record, so a
    fixture run can never be mistaken for a live one.

    A `.py` override is returned as `[sys.executable, path]`. Windows does not
    honour shebangs, so without this a fixture would have to exist twice -- once
    as `.cmd` and once as `.sh` -- and the two copies would drift.
    """
    override = os.environ.get(f"CONSULT_{vendor.upper()}_CLI")
    if override:
        if not Path(override).exists():
            # Without this, a missing `.py` override would spawn the interpreter
            # successfully and surface as `nonzero_exit`, hiding the real cause.
            raise ConsultError(
                "cli_unavailable",
                f"CONSULT_{vendor.upper()}_CLI points at {override!r}, which does not exist",
            )
        _reject_batch_target(override, vendor)
        if override.lower().endswith(".py"):
            return [sys.executable, override]
        return [override]
    found = shutil.which(vendor)
    if not found:
        raise ConsultError(
            "cli_unavailable",
            f"'{vendor}' is not on PATH and CONSULT_{vendor.upper()}_CLI is unset",
        )
    if not Path(found).is_absolute():
        # `shutil.which` searches the current directory first on Windows, so a
        # binary dropped in the repo would outrank the real one.
        raise ConsultError(
            "cli_unavailable",
            f"'{vendor}' resolved to the relative path {found!r}; refusing to run it",
        )
    _reject_batch_target(found, vendor)
    return [found]


def _reject_batch_target(path: str, vendor: str) -> None:
    """Refuse a `.bat`/`.cmd` target, because it silently reintroduces a shell.

    Windows `CreateProcess` runs a batch target by re-invoking `cmd.exe /c` with
    the whole command line, and `cmd.exe` does not honour the MSVCRT quoting
    Python applies. `shell=False` does not prevent that. Since the prompt -- and
    therefore the caller's untrusted question -- travels as one argv token, a
    batch shim would turn the no-shell guarantee into a command-injection path.
    """
    if Path(path).suffix.lower() in (".bat", ".cmd"):
        raise ConsultError(
            "cli_unavailable",
            f"{path!r} is a batch shim: Windows runs it through cmd.exe, which re-parses "
            f"the argument vector. Point CONSULT_{vendor.upper()}_CLI at the real executable.",
        )


def read_cli_version(prefix: list[str], vendor: str) -> str:
    try:
        completed = subprocess.run(  # noqa: S603 - argument vector, shell=False
            [*prefix, "--version"],
            capture_output=True,
            timeout=60,
            env=child_environment(vendor),
        )
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    return completed.stdout.decode("utf-8", errors="replace").strip() or "unknown"


def run_child(
    argv: list[str],
    *,
    vendor: str,
    cwd: Path,
    timeout: int,
) -> tuple[int, bytes, bytes, int]:
    """Spawn, bound, and own exactly one child process.

    No shell: `argv` is an argument vector, so no part of a request or a result
    can be reinterpreted as a command. On timeout only this process's own child
    is signalled -- terminate first, then kill if it is still alive after the
    grace period.
    """
    try:
        proc = subprocess.Popen(  # noqa: S603 - argument vector, shell=False
            argv,
            cwd=str(cwd),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=child_environment(vendor),
        )
    except FileNotFoundError as exc:
        raise ConsultError("cli_unavailable", f"cannot spawn {argv[0]!r}: {exc}") from exc
    except OSError as exc:
        raise ConsultError("spawn_failed", f"cannot spawn {argv[0]!r}: {exc}") from exc

    pid = proc.pid
    try:
        stdout, stderr = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        drained, _ = _terminate_owned_child(proc)
        raise ConsultError(
            "timeout",
            f"child pid {pid} exceeded {timeout}s and was terminated",
            pid=pid,
            drained=drained,
        ) from None
    except KeyboardInterrupt:
        drained, _ = _terminate_owned_child(proc)
        raise ConsultError(
            "cancelled",
            f"child pid {pid} cancelled by the caller",
            pid=pid,
            drained=drained,
        ) from None

    return proc.returncode, stdout, stderr, pid


def _terminate_owned_child(proc: subprocess.Popen[bytes]) -> tuple[bytes, bytes]:
    """Graceful first, forceful second, and only ever this process's own child."""
    proc.terminate()
    try:
        return proc.communicate(timeout=TERMINATE_GRACE_SECONDS)
    except subprocess.TimeoutExpired:
        proc.kill()
        try:
            return proc.communicate(timeout=TERMINATE_GRACE_SECONDS)
        except subprocess.TimeoutExpired:
            # Last resort: close the pipes ourselves rather than leaving two
            # descriptors open for the life of the process.
            for stream in (proc.stdout, proc.stderr):
                if stream is not None:
                    stream.close()
            return b"", b""


# --------------------------------------------------------------------------
# Prompt + command construction
# --------------------------------------------------------------------------

PREAMBLE = """\
You are being consulted by another AI coding assistant working in the Hypertrophy
Toolbox repository. This is a READ-ONLY consult: answer the question, change nothing.

Rules for this turn:
- Read the artifact paths listed in the request yourself. They are canonical; do not
  ask the caller to paste their contents.
- Do not modify, create, or delete any file. Do not run anything that writes.
- Your reply must be a single JSON object matching the result schema you were given.
- Only two statuses are yours to report: "success" when you answered, and
  "needs_input" when you genuinely cannot answer without more information, in which
  case put the specific missing items in questions[].
- Your answer is advisory. The caller will verify it independently.

The complete request follows, verbatim.
"""


def build_prompt(request: dict[str, Any], request_path: Path) -> str:
    return (
        f"{PREAMBLE}\n"
        f"Request file (canonical, on disk): {request_path}\n\n"
        f"```json\n{json.dumps(request, indent=2, ensure_ascii=False)}\n```\n"
    )


def build_claude_argv(
    prefix: list[str],
    prompt: str,
    *,
    model: str,
    profile: str,
    max_budget_usd: float,
) -> list[str]:
    argv = [
        *prefix,
        "-p",
        prompt,
        "--model",
        model,
        "--output-format",
        "json",
        "--json-schema",
        RESULT_SCHEMA_PATH.read_text(encoding="utf-8"),
        # Criterion 4: the capability boundary is a flag, not a sentence in a charter.
        "--permission-mode",
        "plan",
        # Plan mode bounds *writes*. The three tools after the write group bound
        # egress and delegation: WebFetch/WebSearch would let a callee that read
        # a hostile file send bytes to a host of its own choosing, and a Task
        # subagent would not inherit this denylist at all.
        "--disallowedTools",
        "Write,Edit,NotebookEdit,Bash,PowerShell,WebFetch,WebSearch,Task",
        "--max-budget-usd",
        str(max_budget_usd),
        # In both profiles: `.mcp.json` registers a remote HTTP server, and a
        # callee whose output this protocol calls untrusted has no business
        # holding a remote tool endpoint. `repo` is a context/cost trade, not a
        # capability trade.
        "--strict-mcp-config",
        "--mcp-config",
        '{"mcpServers":{}}',
    ]
    if profile == "lean":
        # Measured on this host: suppressing settings cuts a trivial consult
        # from $0.3055 to $0.0800. The caller opts into "repo" when the question
        # genuinely needs repository context loaded.
        argv += ["--setting-sources", ""]
    return argv


def build_codex_argv(
    prefix: list[str],
    prompt: str,
    *,
    model: str,
    cwd: Path,
    last_message_path: Path,
) -> list[str]:
    # `-s read-only` is the capability boundary. Measured on this host: the Codex
    # model can read files under it and is refused anything it cannot classify as
    # a read, so "read-only consult" is enforced by the sandbox rather than by
    # asking the model nicely.
    return [
        *prefix,
        "exec",
        "-m",
        model,
        "-s",
        "read-only",
        "--skip-git-repo-check",
        "-C",
        str(cwd),
        "--output-schema",
        str(RESULT_SCHEMA_PATH),
        "-o",
        str(last_message_path),
        prompt,
    ]


# --------------------------------------------------------------------------
# Result extraction
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class CalleeMetadata:
    """What the CLI itself reported about a run, separate from the answer.

    Each value comes from a CLI-emitted metadata field. Cost and usage are
    already coerced to bounded numbers when extracted; only the model IDs are
    raw here, and `run_consult` bounds them before they reach the record or the
    log. Unknown stays empty or None -- never filled in from the request.
    """

    cost_usd: float | None = None
    models_answered: list[str] = field(default_factory=list)
    # The IDs in `models_answered` whose `modelUsage` entry is not evidence:
    # `reliable_entry` fails, or the model ID or one of the entry's recognized
    # fields is repeated. They are still reported.
    models_unreliable: list[str] = field(default_factory=list)
    usage: dict[str, int | None] | None = None


def read_claude_envelope(stdout: bytes) -> tuple[dict[str, Any], CalleeMetadata]:
    """Parse `claude --output-format json` stdout into its envelope and metadata.

    Separate from `extract_claude_answer` so that a billed run whose answer
    cannot be extracted still records what the CLI reported about it.
    """
    text = stdout.decode("utf-8", errors="replace").strip()
    if not text:
        raise ConsultError("malformed_result", "claude produced no stdout")
    # JSON keeps the last copy of a repeated key, so the order of two copies
    # would decide a verdict. The hook builds the same plain, last-wins dicts
    # `json.loads` would, and notes each object's repeated keys in a side table
    # keyed by identity. Holding the object itself in the table keeps its id
    # from being reused while the table is consulted.
    repeated: dict[int, tuple[dict[str, Any], set[str]]] = {}

    def note_repeated_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        obj: dict[str, Any] = {}
        seen_twice: set[str] = set()
        for key, value in pairs:
            if key in obj:
                seen_twice.add(key)
            obj[key] = value
        if seen_twice:
            repeated[id(obj)] = (obj, seen_twice)
        return obj

    def repeated_keys(obj: Any) -> set[str]:
        hit = repeated.get(id(obj))
        return hit[1] if hit is not None and hit[0] is obj else set()

    try:
        envelope = json.loads(text, object_pairs_hook=note_repeated_keys)
    except (ValueError, RecursionError) as exc:
        # `ValueError`, not only `JSONDecodeError`: an integer literal longer than
        # Python's int-conversion limit raises a plain `ValueError`, and escaping
        # here would leave the consult with no record and no log line.
        raise ConsultError("malformed_result", f"claude stdout is not JSON: {exc}") from exc
    if not isinstance(envelope, dict):
        raise ConsultError("malformed_result", "claude stdout is not a JSON object")
    in_envelope = repeated_keys(envelope)

    # The models the CLI *billed*, not the one requested. Echoing the request
    # back would make criterion 14 unable to catch the one failure it exists
    # for: a silent substitution. Every key is kept, blank ones included: a
    # blank key names no model, so `check_model` withholds a verdict on it and
    # `bounded_model_answered` leaves it out of the stored field.
    #
    # Repeated keys are read back at four places only: the envelope, the
    # `modelUsage` object, each per-model entry and `usage`. A repeated
    # `modelUsage` leaves no model metadata at all (whichever copy came last
    # would otherwise decide what is stored); a repeated model ID, or a repeated
    # recognized field inside an entry, makes that entry unreliable. A repeated
    # key the adapter does not read -- an unknown entry field, or anything in
    # the answer -- changes nothing.
    model_usage = None if "modelUsage" in in_envelope else envelope.get("modelUsage")
    answered: list[str] = []
    unreliable: list[str] = []
    if isinstance(model_usage, dict):
        in_model_usage = repeated_keys(model_usage)
        for name, entry in model_usage.items():
            answered.append(name)
            if (
                name in in_model_usage
                or repeated_keys(entry) & _ENTRY_FIELDS
                or not reliable_entry(entry)
            ):
                unreliable.append(name)

    # A repeated cost or usage object is not read; a repeated count inside
    # `usage` is read as missing.
    usage = None if "usage" in in_envelope else envelope.get("usage")
    if isinstance(usage, dict):
        in_usage = repeated_keys(usage)
        usage = {key: value for key, value in usage.items() if key not in in_usage}
    metadata = CalleeMetadata(
        cost_usd=None if "total_cost_usd" in in_envelope else coerce_cost(
            envelope.get("total_cost_usd")
        ),
        models_answered=answered,
        models_unreliable=unreliable,
        usage=read_usage(usage),
    )
    return envelope, metadata


def extract_claude_answer(envelope: dict[str, Any]) -> dict[str, Any]:
    """The answer object inside a parsed `claude` envelope."""
    payload = envelope.get("structured_output")
    if payload is None:
        raw = envelope.get("result")
        if not isinstance(raw, str):
            raise ConsultError("malformed_result", "claude returned no structured_output")
        try:
            payload = json.loads(raw)
        except (ValueError, RecursionError) as exc:
            raise ConsultError(
                "malformed_result", f"claude result is not JSON: {exc}"
            ) from exc
    if not isinstance(payload, dict):
        raise ConsultError("malformed_result", "claude result is not a JSON object")
    return payload


def extract_codex_result(
    last_message_path: Path,
) -> tuple[dict[str, Any], CalleeMetadata]:
    if not last_message_path.exists():
        raise ConsultError("malformed_result", "codex wrote no last-message file")
    text = last_message_path.read_text(encoding="utf-8", errors="replace").strip()
    if not text:
        raise ConsultError("malformed_result", "codex last-message file is empty")
    try:
        payload = json.loads(text)
    except (ValueError, RecursionError) as exc:
        raise ConsultError("malformed_result", f"codex last message is not JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise ConsultError("malformed_result", "codex last message is not a JSON object")
    # Without `--json`, codex-cli (checked through 0.174.0) proves neither the
    # answering model, nor usage, nor cost. Its stderr banner has a `model:`
    # line, but that is the session configuration -- it repeats the `-m` request
    # -- and its "tokens used" total sits in the same stream as the callee's own
    # transcript. Copying either would record the request as the answer, or
    # callee text as metadata, so all three stay unknown.
    return payload, CalleeMetadata()


# --------------------------------------------------------------------------
# Consult
# --------------------------------------------------------------------------


def run_consult(
    vendor: str,
    request: dict[str, Any],
    *,
    cwd: Path,
    record_dir: Path,
    model: str,
    profile: str,
    timeout: int,
    max_output_bytes: int,
    max_budget_usd: float,
) -> ConsultRecord:
    direction = "claude->codex" if vendor == "codex" else "codex->claude"
    consult_id = record_dir.name

    request_path = record_dir / "request.json"
    request_path.write_text(
        json.dumps(request, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    prompt = build_prompt(request, request_path)
    (record_dir / "prompt.txt").write_text(prompt, encoding="utf-8")

    started_at = _utc_now()
    started_monotonic = time.monotonic()

    def elapsed_ms() -> int:
        return int((time.monotonic() - started_monotonic) * 1000)

    def fail(exc: ConsultError, *, callee: dict[str, Any],
             exit_code: int | None = None, executable: str | None = None,
             argv: list[str] | None = None) -> ConsultRecord:
        status = exc.kind if exc.kind in ("timeout", "cancelled") else "error"
        drained_path: str | None = None
        if exc.drained:
            # Whatever the child managed to say before it was terminated. The
            # principle that an unparseable answer still gets kept on disk
            # applies here too.
            partial = record_dir / "raw.stdout"
            partial.write_bytes(exc.drained)
            drained_path = str(partial)
        return ConsultRecord(
            consult_id=consult_id,
            direction=direction,
            status=status,
            callee=callee,
            started_at=started_at,
            duration_ms=elapsed_ms(),
            child_pid=exc.pid,
            exit_code=exit_code,
            executable=executable,
            argv_shape=_argv_shape(argv or []),
            request_path=str(request_path),
            raw_stdout_path=drained_path,
            error={"kind": exc.kind, "detail": exc.detail},
        )

    callee: dict[str, Any] = {
        "cli": vendor,
        "cli_version": "unknown",
        "model_requested": model,
        "model_answered": None,
        "model_check": MODEL_CHECK_UNVERIFIED,
        "profile": profile,
    }
    try:
        prefix = resolve_executable(vendor)
    except ConsultError as exc:
        return fail(exc, callee=callee)

    executable = prefix[-1]
    callee["cli_version"] = bounded_cli_text(read_cli_version(prefix, vendor))
    last_message_path = record_dir / "codex-last-message.json"

    if vendor == "claude":
        argv = build_claude_argv(
            prefix, prompt, model=model, profile=profile, max_budget_usd=max_budget_usd
        )
    else:
        argv = build_codex_argv(
            prefix, prompt, model=model, cwd=cwd, last_message_path=last_message_path
        )

    try:
        exit_code, stdout, stderr, pid = run_child(
            argv, vendor=vendor, cwd=cwd, timeout=timeout
        )
    except ConsultError as exc:
        return fail(exc, callee=callee, executable=executable, argv=argv)

    # Write the raw streams before any size check. An over-cap response is
    # exactly the case where the caller most needs the bytes on disk, and
    # raising first would have thrown them away.
    stdout_path = record_dir / "raw.stdout"
    stderr_path = record_dir / "raw.stderr"
    stdout_path.write_bytes(stdout)
    stderr_path.write_bytes(stderr[:max_output_bytes])

    def finish(status: str, result: dict[str, Any] | None,
               error: dict[str, str] | None,
               metadata: CalleeMetadata | None = None) -> ConsultRecord:
        # Child-emitted metadata landing in the record and the session log the
        # owner tails. Bounded in length and character set before it is stored;
        # the check itself compares the unaltered IDs with the request.
        metadata = metadata or CalleeMetadata()
        callee["model_answered"] = bounded_model_answered(metadata.models_answered)
        callee["model_check"] = check_model(
            model, metadata.models_answered, metadata.models_unreliable
        )
        return ConsultRecord(
            consult_id=consult_id,
            direction=direction,
            status=status,
            callee=callee,
            started_at=started_at,
            duration_ms=elapsed_ms(),
            child_pid=pid,
            exit_code=exit_code,
            executable=executable,
            argv_shape=_argv_shape(argv),
            request_path=str(request_path),
            raw_stdout_path=str(stdout_path),
            raw_stderr_path=str(stderr_path),
            result=result,
            error=error,
            cost_usd=metadata.cost_usd,
            usage=metadata.usage,
        )

    if len(stdout) > max_output_bytes:
        return finish(
            "error",
            None,
            {
                "kind": "output_limit_exceeded",
                "detail": f"child produced {len(stdout)} bytes, cap is {max_output_bytes}",
            },
        )

    if exit_code != 0:
        # A CLI that refuses the requested model by exiting non-zero lands here,
        # indistinguishable from any other failure. The detail says what the
        # adapter did; what the CLI did internally it cannot know.
        stderr_text = stderr.decode("utf-8", errors="replace").strip()[:500] or "no stderr"
        detail = (
            f"exit {exit_code} with requested model {model[:_MAX_MODEL_ID]!r}; "
            "the adapter made one attempt and did not retry or request another "
            f"model. stderr: {stderr_text}"
        )
        # A billed run can still end non-zero. If its stdout is a `claude`
        # envelope, what the CLI reported about the run is kept; the outcome
        # itself (status, error, exit code) does not depend on it.
        metadata = CalleeMetadata()
        if vendor == "claude":
            try:
                _, metadata = read_claude_envelope(stdout)
            except ConsultError:
                pass
        return finish("error", None, {"kind": "nonzero_exit", "detail": detail}, metadata)

    # Stays empty for Codex, and for Claude until its envelope parses. Once the
    # envelope has parsed, its metadata is kept whatever fails afterwards:
    # extracting the answer, the result schema or the size bounds.
    metadata = CalleeMetadata()
    try:
        if vendor == "claude":
            envelope, metadata = read_claude_envelope(stdout)
            payload = extract_claude_answer(envelope)
        else:
            payload, metadata = extract_codex_result(last_message_path)
        validate_or_raise(payload, RESULT_SCHEMA_PATH, "schema_violation")
        enforce_result_bounds(payload)
    except ConsultError as exc:
        status, result, error = "error", None, {"kind": exc.kind, "detail": exc.detail}
    else:
        status, result, error = payload["status"], payload, None

    return finish(status, result, error, metadata)


def _argv_shape(argv: list[str]) -> list[str]:
    """Record the command's shape without echoing the prompt back into the record.

    The prompt is already on disk in full; repeating it here would only make the
    record harder to read.
    """
    shape: list[str] = []
    for index, token in enumerate(argv):
        if index == 0:
            shape.append(Path(token).name)
        elif len(token) > 120:
            shape.append(f"<{len(token)} chars>")
        else:
            shape.append(token)
    return shape


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------


def load_request(path: Path, root: Path = REPO_ROOT) -> dict[str, Any]:
    try:
        request = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        # Covers FileNotFoundError, plus a directory or an unreadable file --
        # both of which used to escape as a traceback with no record written.
        raise ConsultError("bad_request", f"request file cannot be read: {exc}") from exc
    except UnicodeDecodeError as exc:
        raise ConsultError("bad_request", f"request file is not UTF-8: {exc}") from exc
    except (ValueError, RecursionError) as exc:
        raise ConsultError("bad_request", f"request file is not usable JSON: {exc}") from exc
    validate_or_raise(request, REQUEST_SCHEMA_PATH, "bad_request")
    # Checked against the directory the callee will actually resolve relative
    # paths from. Checking against the repo root while handing the child a
    # different `--cwd` would police one tree and expose another.
    check_artifact_paths(request.get("artifact_paths", []), root)
    return request


def _add_consult_arguments(parser: argparse.ArgumentParser, default_model: str) -> None:
    parser.add_argument("--request", required=True, type=Path)
    parser.add_argument("--model", default=default_model)
    parser.add_argument("--profile", choices=("lean", "repo"), default="lean")
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT_SECONDS)
    parser.add_argument("--max-output-bytes", type=int, default=DEFAULT_MAX_OUTPUT_BYTES)
    parser.add_argument("--max-budget-usd", type=float, default=DEFAULT_MAX_BUDGET_USD)
    parser.add_argument("--cwd", type=Path, default=REPO_ROOT)
    parser.add_argument("--record-root", type=Path, default=DEFAULT_RECORD_ROOT)
    parser.add_argument("--consult-id", default=None)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="consult", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    ask_claude = sub.add_parser("ask-claude", help="Consult Claude Code (used by Codex).")
    _add_consult_arguments(ask_claude, DEFAULT_CLAUDE_MODEL)

    ask_codex = sub.add_parser("ask-codex", help="Consult Codex (used by Claude Code).")
    _add_consult_arguments(ask_codex, DEFAULT_CODEX_MODEL)

    validate = sub.add_parser(
        "validate", help="Validate a request or result file. Starts no child process."
    )
    group = validate.add_mutually_exclusive_group(required=True)
    group.add_argument("--request", type=Path)
    group.add_argument("--result", type=Path)

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.command == "validate":
        path = args.request or args.result
        schema = REQUEST_SCHEMA_PATH if args.request else RESULT_SCHEMA_PATH
        kind = "bad_request" if args.request else "schema_violation"
        try:
            instance = json.loads(Path(path).read_text(encoding="utf-8"))
            validate_or_raise(instance, schema, kind)
        except (OSError, ValueError, RecursionError) as exc:
            print(json.dumps({"valid": False, "error": str(exc)}), file=sys.stderr)
            return EXIT_ERROR
        except ConsultError as exc:
            print(json.dumps({"valid": False, "error": exc.detail}), file=sys.stderr)
            return EXIT_ERROR
        print(json.dumps({"valid": True, "path": str(path)}))
        return EXIT_SUCCESS

    vendor = "claude" if args.command == "ask-claude" else "codex"
    consult_id = args.consult_id or new_consult_id()
    record_dir = args.record_root / consult_id

    started_at = _utc_now()
    start = time.monotonic()
    try:
        # Before anything is written: a rejected record root must not receive
        # the record that says it was rejected.
        check_invocation_paths(args.cwd, args.record_root, consult_id)
        # Reserve even a bad request's ID. A concurrent caller must lose before
        # it can write any evidence, including a bad_request record.
        record_dir.mkdir(parents=True)
    except FileExistsError:
        detail = f"consult ID already in use: {consult_id}"
        print(json.dumps({"kind": "bad_request", "detail": detail}), file=sys.stderr)
        return EXIT_ERROR
    except ConsultError as exc:
        print(json.dumps({"kind": exc.kind, "detail": exc.detail}), file=sys.stderr)
        return EXIT_ERROR

    def failure(error: ConsultError) -> ConsultRecord:
        request_path = record_dir / "request.json"
        return ConsultRecord(
            consult_id=consult_id,
            direction="claude->codex" if vendor == "codex" else "codex->claude",
            status="cancelled" if error.kind == "cancelled" else "error",
            callee={"cli": vendor, "cli_version": "unknown", "model_requested": args.model,
                    "model_answered": None, "model_check": MODEL_CHECK_UNVERIFIED,
                    "profile": args.profile},
            started_at=started_at,
            duration_ms=int((time.monotonic() - start) * 1000),
            request_path=str(request_path) if request_path.exists() else None,
            error={"kind": error.kind, "detail": error.detail},
        )

    try:
        try:
            request = load_request(args.request, args.cwd)
        except ConsultError as exc:
            record = failure(exc)
        else:
            record = run_consult(
                vendor,
                request,
                cwd=args.cwd,
                record_dir=record_dir,
                model=args.model,
                profile=args.profile,
                timeout=args.timeout,
                max_output_bytes=args.max_output_bytes,
                max_budget_usd=args.max_budget_usd,
            )
        text = record.to_json()
    except KeyboardInterrupt:
        record = failure(ConsultError("cancelled", "consult cancelled by the caller"))
        text = record.to_json()

    # Once the outcome is final, Ctrl-C must not split the record and its log
    # entry. Retrying an interrupted append could duplicate it.
    previous = None
    if threading.current_thread() is threading.main_thread():
        previous = signal.signal(signal.SIGINT, signal.SIG_IGN)
    try:
        write_record(record, record_dir, args.record_root, text=text)
    finally:
        if previous is not None:
            signal.signal(signal.SIGINT, previous)
    print(text)
    return _EXIT_FOR_STATUS[record.status]


def check_invocation_paths(cwd: Path, record_root: Path, consult_id: str) -> None:
    """Pin the two path arguments that would otherwise undo the read denylist.

    `--cwd` is what the callee resolves relative paths against. Checking the
    denylist against one root while the child is rooted at another polices a
    tree nobody reads. And the denylist's prefixes (`data/`, `logs/`,
    `artifacts/`) only mean anything relative to *this* repository.

    `--record-root` is bounded so the adapter cannot be pointed at a tracked
    directory, which would make the protocol's "writes nothing outside
    `artifacts/`" false. A root outside the repository stays allowed, because
    that is how the tests use a temporary directory.
    """
    if cwd.resolve() != REPO_ROOT:
        raise ConsultError(
            "bad_request",
            f"--cwd must be the repository root ({REPO_ROOT}); got {cwd}",
        )
    if (
        not re.fullmatch(r"[A-Za-z0-9._-]+", consult_id)
        or ".." in consult_id
        or consult_id == "."
        or Path(consult_id.rstrip(".")) == Path(CONSULT_LOG_NAME)
    ):
        raise ConsultError(
            "bad_request",
            f"--consult-id {consult_id!r} must be a plain name; it becomes a directory",
        )
    resolved = record_root.resolve()
    artifacts = (REPO_ROOT / "artifacts").resolve()
    inside_repo = str(resolved).startswith(str(REPO_ROOT) + os.sep)
    inside_artifacts = resolved == artifacts or str(resolved).startswith(str(artifacts) + os.sep)
    if inside_repo and not inside_artifacts:
        raise ConsultError(
            "bad_request",
            f"--record-root inside the repository must be under {artifacts}; got {record_root}",
        )


if __name__ == "__main__":
    # The record is JSON with `ensure_ascii=False`, and Windows defaults stdout
    # to the locale encoding -- so a callee answering with an em-dash would
    # crash the adapter *after* its record was safely on disk.
    # The isinstance guard is real, not a type-checker appeasement: a harness
    # can replace stdout with something that has no `reconfigure`.
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        # Validation and invocation checks have no reserved consult directory.
        sys.exit(EXIT_CANCELLED)
    except ConsultError as exc:
        print(json.dumps({"kind": exc.kind, "detail": exc.detail}), file=sys.stderr)
        sys.exit(EXIT_ERROR)
    except OSError as exc:
        # An unwritable record root, most likely. Typed rather than a traceback.
        print(json.dumps({"kind": "record_write_failed", "detail": str(exc)}), file=sys.stderr)
        sys.exit(EXIT_ERROR)
