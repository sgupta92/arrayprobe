# SPDX-License-Identifier: BSD-3-Clause
"""Plain one-line explanations of the terms the GUI shows, for a reader new to optical array
probes. ``term()`` wraps a word in an ``<abbr>`` so the browser shows the explanation on hover."""

from __future__ import annotations

import html
import re

GLOSSARY: dict[str, str] = {
    "shattering": "An ice crystal hitting the probe tips breaks into fragments that arrive in "
                  "a burst and would be counted as many small particles.",
    "inter-arrival time": "The time between one particle and the next; very short gaps are "
                          "how shattered fragments are recognised.",
    "short-gap mode": "Particles that follow the previous one very closely: shattered "
                      "fragments in cloud, or a stuck or streaking diode where few "
                      "particles arrive.",
    "hollow particle": "A particle whose image has an empty middle, as an out-of-focus drop "
                       "gives; the reject step can remove these.",
    "aspect ratio": "Image length along the flight direction divided by its width across the "
                    "diodes; too far from 1 either way, the particle is rejected.",
    "area ratio": "Image area divided by the area of a circle of the particle's size (minR "
                  "diameter); the sizing step drops images below a set value.",
    "shadowed fraction": "Shadowed pixels divided by the area of the image's bounding box; "
                         "the reject step discards images below a set value.",
    "area / circle area": "The written percent shadow area: image area over the area of a "
                          "circle whose diameter is the image's longer side.",
    "reject code": "A one-character code given to each particle that decides whether it is "
                   "accepted into the size distribution.",
    "accepted": "A particle whose reject code lets it into the size distribution.",
    "size distribution": "How many particles of each size were counted per volume of air, "
                         "second by second.",
    "number concentration": "The number of particles per unit volume of air, per size bin.",
    "true airspeed": "The aircraft's speed through the air, which sets how much air the "
                     "probe samples each second.",
    "sample volume": "The volume of air the probe sampled: sample area times true airspeed "
                     "times the time it could record.",
    "diode": "One light sensor in the probe's row; a particle's shadow is read across "
             "these diodes.",
    "shadow image": "The pattern of shadowed diodes a particle leaves as it passes through "
                    "the probe's laser beam.",
    "engine": "The version of the processing code that made the output, such as UIOOPS "
              "v3.5 or SODA-2.",
    "decision record": "An optional extra file written beside a run's particle file that "
                       "keeps every test each particle failed, not only the first one.",
    "elongation": "How stretched a particle's image is: its length divided by its width "
                  "(the aspect ratio); the reject step removes images that are too elongated.",
    "re-acceptance": "Letting a particle back in after the shattering cut had flagged it, "
                     "by a size-dependent rule; the settings page counts gaps before this.",
    "particle file": "The file a run writes with one row per particle: its time, size, "
                     "image properties and reject code, before the size distribution is made.",
    "run record": "The run.json file saved for each run launched here: its command, settings "
                  "file, log, output folder, engine and start time.",
}


def slug(word: str) -> str:
    """The anchor id of a term on the glossary page: lower case, other characters as hyphens."""
    return re.sub(r"[^a-z0-9]+", "-", word.lower()).strip("-")


def term(word: str, label: str | None = None) -> str:
    """``<abbr class="term" title="explanation">label</abbr>``, both parts escaped. An unknown
    word gives the plain escaped label."""
    text = html.escape(label if label is not None else word)
    expl = GLOSSARY.get(word.lower())
    if expl is None:
        return text
    return (f'<abbr class="term" title="{html.escape(expl, quote=True)}">'
            f'<a href="/glossary#{slug(word)}">{text}</a></abbr>')
