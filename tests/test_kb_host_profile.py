"""kb templates: the per-host fields are declared, and TZ is checked.

tests/kb_host_profile.json lists, per kb container, WHICH fields may differ between hosts (names
only). This file proves every Config it names exists in that template, so the list cannot rot, and
that every kb template declares TZ. The TemplateURL form is checked in test_template_invariants.py.
`tz_not_yet_declared` is a ratchet: it names the templates still without TZ and must shrink to
empty; a template that gains TZ must leave the list, and one not listed must already have it.
"""

import json
import pathlib
import xml.etree.ElementTree as ET

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
PROFILE = json.loads((pathlib.Path(__file__).parent / "kb_host_profile.json").read_text())
NAMES = PROFILE["containers"]


def configs(name):
    return ET.parse(ROOT / "templates" / f"{name}.xml").getroot().findall("Config")


def test_every_listed_container_has_a_template():
    assert [n for n in NAMES if not (ROOT / "templates" / f"{n}.xml").is_file()] == []


@pytest.mark.parametrize("name", sorted(PROFILE["per_host"]))
def test_each_per_host_field_exists_and_says_why(name):
    assert name in NAMES
    for field in PROFILE["per_host"][name]:
        assert field["why"].strip(), f"{name} {field['target']}: no reason"
        if field["type"] == "ExtraParams":  # the repo ships ExtraParams empty: nothing to look up
            continue
        found = [c for c in configs(name) if (c.get("Type"), c.get("Target")) == (field["type"], field["target"])]
        assert found, f"{name}: no {field['type']} {field['target']} Config"


@pytest.mark.parametrize("name", NAMES)
def test_tz_is_declared_unless_listed_as_not_yet(name):
    has_tz = any(c.get("Type") == "Variable" and c.get("Target") == "TZ" and (c.get("Default") or "").strip()
                 for c in configs(name))
    assert has_tz != (name in PROFILE["tz_not_yet_declared"]), (
        f"{name}: TZ {'is' if has_tz else 'is not'} declared; tz_not_yet_declared must "
        f"{'not list' if has_tz else 'list'} it"
    )
