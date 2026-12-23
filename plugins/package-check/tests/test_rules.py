import json
from pathlib import Path

import pytest

from teztap_check.rules import RULES_DIR, load_rules


def test_every_rules_file_parses():
    files = sorted(RULES_DIR.glob("*.json"))
    assert [f.stem for f in files] == ["classic", "common", "final", "music", "themed"]
    for f in files:
        json.loads(f.read_text(encoding="utf-8"))


def test_skeletons():
    assert load_rules("classic").rounds == [7, 7, 7, 9, 4, 7]
    assert load_rules("final").rounds == [7, 7, 7, 9, 4, 8]
    assert load_rules("music").rounds == [10] * 7
    assert load_rules("themed").rounds_severity == "important"
    assert load_rules("music").round_titles == "bare"


@pytest.mark.parametrize("kind", ["classic", "themed", "music", "final", None])
def test_aralyq_upailar_is_required_everywhere(kind):
    got = {r.marker: r.severity for r in load_rules(kind).required}
    assert got["аралық ұпайлар"] == "critical" and len(got) == 8


def test_unknown_kind_has_only_common():
    rules = load_rules(None)
    assert rules.rounds is None and rules.ending == [] and rules.promo_count == 2
    assert rules.full_slide == {"shapes": 9, "videos": 2, "audios": 1, "clicks": 3}


def test_date_comes_from_version_file():
    assert load_rules("classic").date == (Path(RULES_DIR).parent / "VERSION").read_text().strip()


def test_severity_of_check():
    assert load_rules("classic").sev("promo") == "minor"
