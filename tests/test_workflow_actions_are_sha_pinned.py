# SPDX-License-Identifier: BSD-3-Clause
"""Every GitHub Action a workflow uses is pinned to a full commit SHA.

A tag such as ``@v7`` can be moved by whoever controls the action's repository,
so a workflow that names one runs whatever the tag points at on the day. A
40-character SHA cannot move. Each pin carries the release it came from as a
trailing comment (``# v7.0.1``), which is what Dependabot's github-actions entry
reads to keep the pins current.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

from tests._repo import repo_only

_REPO_ROOT = Path(__file__).resolve().parents[1]
_WORKFLOWS = _REPO_ROOT / ".github" / "workflows"
#: The workflows the release builder ships as the public tree's .github/workflows. They run
#: only on the public repository, so this sweep is the one check they get before they do.
_SHIPPED_WORKFLOWS = _REPO_ROOT / "release" / "workflows"
_USES = re.compile(r"^\s*-?\s*uses:\s*(\S+)(.*)$")
_PINNED = re.compile(r"^[\w.-]+/[\w./-]+@[0-9a-f]{40}$")
_VERSION_COMMENT = re.compile(r"#\s*v\d+(\.\d+)*\s*$")


def _uses_lines() -> list[tuple[str, int, str, str]]:
    found = []
    paths = sorted(_WORKFLOWS.glob("*.y*ml")) + sorted(_SHIPPED_WORKFLOWS.glob("*.y*ml"))
    for path in paths:
        name = path.relative_to(_REPO_ROOT).as_posix()
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            match = _USES.match(line)
            if match and not match.group(1).startswith("./"):
                found.append((name, number, match.group(1), match.group(2)))
    return found


@repo_only  # .github/ is not in the sdist
class WorkflowActionsAreShaPinned(unittest.TestCase):
    def test_there_are_actions_to_check(self) -> None:
        self.assertTrue(_uses_lines(), f"no `uses:` lines found under {_WORKFLOWS}")

    def test_every_action_is_pinned_to_a_commit_sha(self) -> None:
        bad = [f"{name}:{number} {ref}" for name, number, ref, _ in _uses_lines()
               if not _PINNED.match(ref)]
        self.assertEqual(bad, [], "pin each action to its 40-character commit SHA")

    def test_every_pin_names_its_release(self) -> None:
        bad = [f"{name}:{number} {ref}" for name, number, ref, rest in _uses_lines()
               if not _VERSION_COMMENT.search(rest)]
        self.assertEqual(bad, [], "follow each SHA with its release as a comment, e.g. # v7.0.1")

    def test_the_shipped_workflows_are_swept_where_they_exist(self) -> None:
        if not _SHIPPED_WORKFLOWS.is_dir():
            self.skipTest("no release/workflows here: the public tree's own .github is swept")
        names = {name for name, *_ in _uses_lines()}
        self.assertTrue(any(n.startswith("release/workflows/") for n in names),
                        f"no `uses:` line read from {_SHIPPED_WORKFLOWS}")

    def test_the_check_fires_on_a_tag(self) -> None:
        self.assertIsNone(_PINNED.match("actions/checkout@v7"))
        self.assertIsNotNone(_PINNED.match("actions/checkout@" + "a" * 40))


if __name__ == "__main__":
    unittest.main()
