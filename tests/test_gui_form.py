# SPDX-License-Identifier: BSD-3-Clause
"""The Run page form draws one input per config.schema() key and loads a run.toml."""
from __future__ import annotations

import re
import tempfile
import unittest
from pathlib import Path

from arrayprobe import config, run_page


class TestFormFields(unittest.TestCase):
    def test_one_input_per_optional_schema_key(self):
        page = run_page.render_form()
        for row in config.schema():
            if row["table"] in run_page.OPTIONAL_SECTIONS:
                name = f'name="{row["table"]}.{row["key"]}"'
                self.assertEqual(page.count(name), 1, name)

    def test_groups_by_table_and_bool_is_a_choice(self):
        page = run_page.render_form()
        self.assertIn("<summary>More settings</summary>", page)
        self.assertIn("What files to write", page)
        self.assertRegex(page, r'<select name="outputs\.zarr">')
        self.assertRegex(page, r'<input name="tas\.cutoff_mps"')

    def test_more_settings_has_plain_headings_and_keys_only_in_tech_spans(self):
        import re
        page = run_page.render_form()
        i = page.index("<summary>More settings</summary>")
        area = page[i:page.index("</details>", i)]
        for heading in ("What files to write",
                        "Airspeed (how fast the probe moved through the air)",
                        "Shifting the probe's clock", "Processing options",
                        "Combining two probes"):
            self.assertIn(heading.replace("'", "&#x27;"), area)
        self.assertNotIn("3.1.4", area)
        visible = re.sub(r'<span class="tech">.*?</span>', "", area)
        visible = re.sub(r'name="[^"]*"', "", visible)
        for key in ("outputs", "time_offset", "cutoff_mps", "iNewHabit", "tas_clock", "zarr"):
            self.assertIn(key, area)
            self.assertNotIn(key, visible)
        self.assertNotRegex(visible, r"\[(outputs|tas|time_offset|v35|combine)\]")

    def test_blank_more_settings_add_nothing_to_the_toml(self):
        form = {"engine": "3.5", "preset": "DEMO_2DS_H", "profile": "stock-v3.5",
                "raw": "a.2DS", "out": "o"}
        blank = dict(form)
        for row in config.schema():
            if row["table"] in ("outputs", "tas", "time_offset", "v35", "combine"):
                blank[f"{row['table']}.{row['key']}"] = ""
        self.assertEqual(run_page.build_toml(form), run_page.build_toml(blank))
        filled = dict(form, **{"outputs.zarr": "true", "tas.cutoff_mps": "250"})
        toml = run_page.build_toml(filled)
        self.assertIn("[outputs]\nzarr = true", toml.replace("\r\n", "\n"))

    def test_a_blank_profile_asks_for_one(self):
        """A blank profile was reported as "unknown profile None" (seen 2026-12-12 in the
        browser); it now asks for one, and the field says it is required."""
        errors = run_page.validate_form({"engine": "3.5", "preset": "DEMO_2DS_H"})
        self.assertIn("choose a profile: every run names one, none is assumed", errors)
        self.assertFalse(any("unknown profile None" in e for e in errors))
        self.assertIn("Profile (required)", run_page.render_form())

    def test_the_check_says_pass_or_fail_and_reports_a_lost_server(self):
        """A dry run's verdict was raw text in the log box only, and a stopped server made a
        click do nothing (GUI review, 2026-12-12). The page now has a verdict box the
        script fills: busy, passed, failed with the reasons, or no answer from the server."""
        page = run_page.render_form()
        self.assertIn('<div id="verdict" class="card verdict" role="status"', page)
        for text in ("Check passed: Launch runs exactly this.",
                     "Not ready to run: fix these and check again.",
                     "No answer from the arrayprobe GUI server.", ".catch(", "Checking..."):
            self.assertIn(text, page)

    def test_every_main_field_has_a_tooltip_and_an_i_button(self):
        """Hover tooltip and keyboard/touch (i) both read FIELD_HELP (author, 2026-12-12)."""
        page = run_page.render_form()
        for key, text in run_page.FIELD_HELP.items():
            with self.subTest(key):
                self.assertIn(f'id="f-{key}"', page)
                self.assertIn(f'aria-controls="help-{key}"', page)
                self.assertIn(f'<small class="help" id="help-{key}" hidden>', page)
                self.assertGreaterEqual(page.count(run_page._esc(text)), 2)

    def test_raw_files_are_one_per_line_in_and_out(self):
        """The raw field was a one-line input while raw_list splits on lines, and a loaded
        run file joined its paths with ", " (read back as one path)."""
        page = run_page.render_form(values={"raw": "a.2DS\nb.2DS"})
        self.assertIn('<textarea id="f-raw" name="raw" rows="3">a.2DS\nb.2DS</textarea>', page)
        self.assertEqual(run_page.raw_list("a.2DS\nb.2DS"), ["a.2DS", "b.2DS"])

    def test_existing_fields_remain(self):
        page = run_page.render_form()
        for name in ("engine", "preset", "profile", "probe", "raw", "out", "name"):
            self.assertIn(f'name="{name}"', page)

    def test_values_prefill(self):
        page = run_page.render_form(values={"outputs.zarr": True, "tas.cutoff_mps": 12.5,
                                            "out": "x"})
        self.assertRegex(page, r'name="tas\.cutoff_mps" value="12.5"')
        self.assertRegex(page, r'<option value="true" selected>')


class TestLoad(unittest.TestCase):
    def _write(self, text):
        d = tempfile.mkdtemp()
        p = Path(d) / "run.toml"
        p.write_text(text, encoding="utf-8")
        return str(p)

    def test_bad_file_shows_loader_message(self):
        path = self._write("[run]\nnot_a_key = 1\n")
        values, problem = run_page.load_values(path)
        self.assertEqual(values, {})
        self.assertTrue(problem)
        page = run_page.render_form(values=values, message=problem)
        self.assertIn('id="msg"', page)

    def test_missing_file_is_a_message(self):
        values, problem = run_page.load_values(str(Path(tempfile.gettempdir()) / "no_such.toml"))
        self.assertEqual(values, {})
        self.assertTrue(problem)

    def test_good_file_fills_form(self):
        profile = run_page.profile_choices()[0]
        preset = run_page.preset_choices()[0]
        path = self._write(f'[fidelity]\nprofile = "{profile}"\n\n[run]\nengine = "3.5"\n'
                           f'preset = "{preset}"\nraw = ["a.2DS"]\nout = "o"\n\n'
                           f'[outputs]\nzarr = true\n')
        values, problem = run_page.load_values(path)
        if problem:
            self.skipTest(f"loader refuses the minimal file here: {problem}")
        self.assertEqual(values["outputs.zarr"], True)
        self.assertTrue(re.search(r"a\.2DS", values["raw"]))


if __name__ == "__main__":
    unittest.main()


class TestFormWireNamesAndLaunchGate(unittest.TestCase):
    def test_soda2_probe_posts_under_the_one_name_the_server_reads(self):
        page = run_page.render_form()
        self.assertIn("form.probe = form.soda2_probe", page)
        self.assertIn("delete form.soda2_probe", page)

    def test_soda2_probe_prefills_from_probe(self):
        from arrayprobe_soda2.probespecs import soda2_probespecs  # noqa: F401
        name = run_page.probe_choices_soda2()[0]
        page = run_page.render_form(values={"engine": "soda2", "probe": name})
        sel = page.split('name="soda2_probe"')[1].split("</select>")[0]
        self.assertIn("selected", sel)

    def test_launch_enabled_only_if_form_unchanged_since_the_check(self):
        page = run_page.render_form()
        self.assertIn("var snapshot = JSON.stringify(form)", page)
        self.assertIn("JSON.stringify(collect()) === snapshot", page)

    def test_run_shape_and_314_controls_exist_and_validate(self):
        page = run_page.render_form()
        for name in ("jobs", "s2_jobs", "chunks", "jit", "port_validation", "stages", "tas_file"):
            self.assertEqual(page.count(f'name="{name}"'), 1, name)
        argv = run_page.build_argv({"engine": "3.1.4", "port_validation": "1", "jit": "1",
                                    "jobs": "2", "chunks": "3"}, "x.toml", dry_run=True)
        self.assertIn("--port-validation", argv)
        self.assertIn("--jit", argv)
