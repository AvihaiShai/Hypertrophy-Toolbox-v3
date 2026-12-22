"""Local xdist scheduling for the guard-hook tests (#1014).

``--dist loadfile`` keeps a file on one worker, so the guard-hook file alone set
the length of a full Windows run. It shares no state between tests, so each
PowerShell host's cases get their own worker. They stay together per host because
CI saw pwsh crash when several workers ran it at once under one profile.

``_split_scope`` is private to xdist. tests/test_guard_scheduling.py drives the real
scheduler, so an upgrade that stops calling it fails there.
"""
from xdist.scheduler import LoadFileScheduling

GUARD_FILE = "tests/test_guard_destructive_command.py"


class GuardHostScheduling(LoadFileScheduling):
    def _split_scope(self, nodeid: str) -> str:
        scope = super()._split_scope(nodeid)
        # The host is the last parameter. Commands earlier in an id can also name pwsh.
        if scope == GUARD_FILE and nodeid.endswith(("[pwsh]", "-pwsh]")):
            return f"{scope}::pwsh"
        return scope
