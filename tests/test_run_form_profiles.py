# SPDX-License-Identifier: BSD-3-Clause
"""The Run form lists each profile once, with the value ``--profile`` accepts, and shows only
the probe list of the chosen engine."""
import re
import unittest

from arrayprobe import config, profiles, run_page


def _options(html: str, name: str) -> list[tuple[str, str]]:
    sel = re.search(rf'<select id="f-{name}" name="{name}">(.*?)</select>', html, re.S).group(1)
    return re.findall(r'<option value="([^"]*)"[^>]*>([^<]*)</option>', sel)


class TestProfileOptions(unittest.TestCase):
    def test_each_profile_once_with_a_value_the_cli_accepts(self):
        opts = [o for o in _options(run_page.render_form(), "profile") if o[0]]
        values = [v for v, _ in opts]
        self.assertEqual(len(values), len(set(values)))
        self.assertEqual(sorted(values), sorted(profiles.PROFILES))
        for v in values:
            self.assertIn(v, config.PROFILES)
            self.assertIs(config.PROFILES[v], profiles.PROFILES[v])
        labels = [lab for _, lab in opts]
        self.assertEqual(len(labels), len(set(labels)))

    def test_python_name_is_in_the_title_attribute(self):
        html = run_page.render_form()
        for value, _label, py in run_page.profile_options():
            self.assertIn(f'<option value="{value}" title="{py}"', html)
            self.assertEqual(config._ALIASES.get(py, value), value)

    def test_loaded_constant_spelling_selects_its_entry(self):
        html = run_page.render_form(values={"profile": "STOCK_V35"})
        self.assertIn('value="stock-v3.5" title="STOCK_V35" selected', html)


class TestEngineFields(unittest.TestCase):
    def _hidden(self, html, key):
        return f'id="field-{key}" hidden' in html

    def test_default_engine_hides_the_soda2_probe(self):
        html = run_page.render_form()
        self.assertTrue(self._hidden(html, "soda2_probe"))
        self.assertFalse(self._hidden(html, "probe"))
        self.assertIn('id="check-port_validation" hidden', html)

    def test_soda2_hides_the_v35_probe(self):
        html = run_page.render_form(values={"engine": "soda2"})
        self.assertTrue(self._hidden(html, "probe"))
        self.assertFalse(self._hidden(html, "soda2_probe"))

    def test_314_shows_port_validation(self):
        html = run_page.render_form(values={"engine": "3.1.4"})
        self.assertNotIn('id="check-port_validation" hidden', html)


if __name__ == "__main__":
    unittest.main()
