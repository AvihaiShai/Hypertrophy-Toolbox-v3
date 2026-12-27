"""The shared project settings alone must activate database isolation (#1031)."""

import json
import tomllib

import pytest

from tests.app_factory_support import ROOT
from tests.isolation_support import Installation
from utils import db_isolation


@pytest.mark.parametrize("provider", ["claude", "codex"])
def test_project_setting_alone_refuses_personal_database(tmp_path, provider):
    if provider == "claude":
        settings = json.loads((ROOT / ".claude/settings.json").read_text(encoding="utf-8"))
        environment = settings["env"]
    else:
        settings = tomllib.loads((ROOT / ".codex/config.toml").read_text(encoding="utf-8"))
        environment = settings["shell_environment_policy"]["set"]

    # Installation strips pytest's run and both native agent markers.
    installation = Installation(tmp_path)
    result = installation.run(
        'iso.activate(); Path(sys.argv[1]).write_bytes(b"overwritten")', installation.database,
        env={"HT_DB_ISOLATION": environment.get("HT_DB_ISOLATION", "")},
        expect=db_isolation.REFUSED_EXIT_CODE,
    )
    assert "it is personal data" in result.stderr
    installation.assert_untouched()
