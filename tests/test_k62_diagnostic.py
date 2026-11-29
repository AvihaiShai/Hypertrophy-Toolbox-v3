"""Archive and report integrity checks that require no app, database or browser."""

from hashlib import sha1
from zipfile import ZipFile

import pytest

from scripts import collect_k62 as diagnostic


@pytest.mark.parametrize("line_end", [b"\n", b"\r\n"], ids=["exact-blob", "windows-archive"])
def test_archive_checks_commit_and_git_blob_before_writing(tmp_path, line_end):
    archive = tmp_path / "source.zip"
    source = tmp_path / "source"
    source.mkdir()
    data = b"committed application bytes\n"
    manifest = {
        "app.py": sha1(b"blob " + str(len(data)).encode() + b"\0" + data, usedforsecurity=False).hexdigest(),
    }
    archived = data.replace(b"\n", line_end)
    with ZipFile(archive, "w") as bundle:
        bundle.comment = diagnostic.CONTROL.encode()
        bundle.writestr("app.py", archived)
    with pytest.raises(ValueError, match="commit identity"):
        diagnostic.extract_archive(archive, source, "a" * 40, manifest)
    with pytest.raises(ValueError, match="Archive blob differs"):
        diagnostic.extract_archive(archive, source, diagnostic.CONTROL, {"app.py": "a" * 40})
    assert not list(source.iterdir())
    diagnostic.extract_archive(archive, source, diagnostic.CONTROL, manifest)
    assert (source / "app.py").read_bytes() == archived


def test_manifest_refuses_a_runtime_database_inside_static(monkeypatch, tmp_path):
    entry = ("100644 blob " + "a" * 40 + "\tstatic/database.db\0").encode()
    monkeypatch.setattr(diagnostic, "git", lambda *_: entry)
    with pytest.raises(ValueError, match="Unsafe archive source entry"):
        diagnostic.source_manifest(tmp_path, diagnostic.CONTROL)


def test_reconciliation_requires_fresh_fixtures_and_equivalent_readiness():
    before = {
        "mode": "historical",
        "source": {"revision": diagnostic.CONTROL},
        "fixture": {"id": "1", "readiness": {"records": [1, 2, 3]}, **diagnostic.SEED_HASHES},
        "method": {"collector_sha256": "same"},
        "routes_sha256": diagnostic.FROZEN_ROUTES_SHA256,
        "counts": diagnostic.FROZEN_COUNTS,
    }
    after = {**before, "mode": "candidate", "source": {"revision": "a" * 40}}
    with pytest.raises(ValueError, match="independently prepared fixtures"):
        diagnostic.reconcile(before, after)
    after["fixture"] = {**after["fixture"], "id": "2", "readiness": {"records": [4, 5, 6]}}
    with pytest.raises(ValueError, match="Semantic fixture readiness differs"):
        diagnostic.reconcile(before, after)
    after["fixture"]["readiness"] = before["fixture"]["readiness"]
    result = diagnostic.reconcile(before, after)
    assert result["matches_frozen_history"]
    assert [run["fixture"]["id"] for run in result["runs"]] == ["1", "2"]


def test_route_digest_canonicalizes_keys_and_preserves_sample_order():
    routes = {"/one": {"rows": [{"id": "a"}, {"id": "b"}]}, "/two": {"rows": []}}
    reordered_keys = dict(reversed(list(routes.items())))
    assert diagnostic.route_digest(reordered_keys) == diagnostic.route_digest(routes)
    reordered_keys["/one"] = {"rows": [{"id": "b"}, {"id": "a"}]}
    assert diagnostic.route_digest(reordered_keys) != diagnostic.route_digest(routes)
