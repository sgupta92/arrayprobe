# SPDX-License-Identifier: BSD-3-Clause
"""The particle page's keys overlay is drawn from the same map the key handler reads."""
from __future__ import annotations

import json
import re
import unittest

from arrayprobe.triage_server import _PAGE_KEYS, TriageServer


def widget() -> tuple[str, str]:
    return TriageServer._verdict_widget(  # type: ignore[arg-type]
        None, flight_raw="base170707102822.H", idx=1, current=None)


class TestKeysOverlay(unittest.TestCase):
    def test_overlay_and_link_are_on_the_page(self) -> None:
        actions, _ = widget()
        self.assertIn("id='keys-overlay'", actions)
        self.assertIn("id='keys-link'", actions)
        self.assertIn("Keys (<kbd>?</kbd>)", actions)

    def test_the_map_in_the_script_is_the_served_map(self) -> None:
        _, script = widget()
        m = re.search(r"var KEYMAP = (\{.*?\});\n", script)
        self.assertIsNotNone(m)
        self.assertEqual(json.loads(m.group(1)), _PAGE_KEYS)

    def test_every_listed_key_is_acted_on_by_the_handler(self) -> None:
        _, script = widget()
        handler = script[script.index("document.addEventListener('keydown'"):]
        comment = script[script.index("commentBox.addEventListener('keydown'"):]
        for key, spec in _PAGE_KEYS.items():
            with self.subTest(key=key):
                action = spec["action"]
                self.assertTrue(spec["text"])
                where = comment if action == "save-comment" else handler
                self.assertIn(f"'{action}'", where)

    def test_overlay_is_built_from_the_map_and_the_buttons(self) -> None:
        _, script = widget()
        draw = script[script.index("function drawKeys"):script.index("function toggleKeys")]
        self.assertIn("Object.keys(KEYMAP)", draw)
        self.assertIn("button[data-key]", draw)

    def test_the_help_key_is_in_the_map(self) -> None:
        self.assertEqual(_PAGE_KEYS["?"]["action"], "help")


if __name__ == "__main__":
    unittest.main()
