import pytest

from teztap_check.checks import run_all
from teztap_check.fixes import apply, fixed_path
from teztap_check.package import load
from teztap_check.rules import load_rules

from factory import classic, effect_group, make_pptx, media_timing, timing, where


def broken(tmp_path):
    """Исправный пакет с тремя починяемыми ошибками: надпись раунда, выделение ответа, таймер без звука."""
    slides = classic()
    slides[where(slides, 2, 4)].texts[0] = "6-КЕЗЕҢ"
    i = where(slides, 5, 2)
    slides[i].timing_xml = timing(effect_group(0, slides[i].sid(slides[i].texts[1]), "emph")
                                  + effect_group(1, "2"))
    j = where(slides, 1, 3)
    slides[j].videos = ["30 sec"]
    sid = slides[j].sid("30 sec")
    slides[j].timing_xml = media_timing([(sid, "video")], [[("clickEffect", sid, 0, 33000)]], {sid: "mute"})
    return make_pptx(tmp_path, slides)


def checks_of(path):
    with load(path) as pkg:
        return sorted(f.check for f in run_all(pkg, load_rules("classic")))


def test_original_is_untouched_and_copy_is_clean(tmp_path):
    src = broken(tmp_path)
    before = src.read_bytes()
    assert checks_of(src) == ["highlights", "labels", "timers"]
    out, done = apply(src, {"labels"})
    assert src.read_bytes() == before and out.name.endswith("түзетілді.pptx") and len(done) == 1
    assert checks_of(out) == ["highlights", "timers"]


def test_all_three_fixes(tmp_path):
    out, done = apply(broken(tmp_path), {"labels", "highlights", "timers"})
    assert checks_of(out) == [] and len(done) == 3


def test_highlight_fix_keeps_other_animation(tmp_path):
    out, _ = apply(broken(tmp_path), {"highlights"})
    with load(out) as pkg:
        xml = pkg.xml(where(classic(), 5, 2) + 1)
    assert 'presetClass="emph"' not in xml and 'presetClass="entr"' in xml


def test_second_fix_does_not_overwrite_first(tmp_path):
    src = broken(tmp_path)
    first, _ = apply(src, {"labels"})
    second, _ = apply(src, {"labels"})
    assert first != second and second.name.endswith("түзетілді 2.pptx") and first.exists()


def test_fixing_a_fixed_copy_does_not_pile_up_the_suffix(tmp_path):
    first, _ = apply(broken(tmp_path), {"labels"})
    assert fixed_path(first).name == "TT_900_классика_ХХ_010127 түзетілді 2.pptx"


def test_unknown_fix_name_is_rejected(tmp_path):
    src = broken(tmp_path)
    with pytest.raises(ValueError):
        apply(src, {"labels", "skeleton"})
    assert [p.name for p in tmp_path.glob("*.pptx")] == [src.name]


def test_nothing_to_fix_makes_no_copy(tmp_path):
    src = make_pptx(tmp_path, classic())
    out, done = apply(src, {"labels", "highlights", "timers"})
    assert out is None and done == [] and [p.name for p in tmp_path.glob("*.pptx")] == [src.name]
