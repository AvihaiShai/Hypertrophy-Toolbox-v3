"""Require matching, successful environment preflight cases on both Windows hosts."""
from __future__ import annotations

import re
import sys
import xml.etree.ElementTree as ET

from tests.worktree_cleanup.support import HOSTS

MODULE = "tests.test_worktree_environment_preflight"
HOST_PARAMETER = re.compile(r"(?<=[\[-])(" + "|".join(HOSTS) + r")(?=[\]-])")


def verify(root: ET.Element) -> int:
    by_host: dict[str, set[str]] = {host: set() for host in HOSTS}
    for case in root.iter("testcase"):
        name = case.get("name", "")
        if case.get("classname") != MODULE:
            raise ValueError(f"Unexpected module for {name}")
        if any(case.find(tag) is not None for tag in ("skipped", "failure", "error")):
            raise ValueError(f"Preflight case skipped, failed or errored: {name}")
        hosts = HOST_PARAMETER.findall(name)
        if len(hosts) != 1:
            raise ValueError(f"Expected one PowerShell host for {name}")
        cases = by_host[hosts[0]]
        identity = HOST_PARAMETER.sub("HOST", name)
        if identity in cases:
            raise ValueError(f"Duplicate preflight case: {name}")
        cases.add(identity)

    if not by_host["powershell"] or by_host["powershell"] != by_host["pwsh"]:
        raise ValueError("Missing or unequal PowerShell host coverage")
    return len(by_host["pwsh"])


if __name__ == "__main__":
    print(f"{verify(ET.parse(sys.argv[1]).getroot())} preflight cases passed per host")
