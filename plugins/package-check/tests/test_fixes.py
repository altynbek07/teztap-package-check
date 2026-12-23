import pytest

from teztap_check.checks import run_all
from teztap_check.fixes import apply, fixed_path
from teztap_check.package import load
from teztap_check.rules import load_rules

from factory import classic, effect_group, make_pptx, media_timing, question, question_text, timing, where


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


# ---------- титульник ----------

def test_title_number_and_date_are_taken_from_the_file_name(tmp_path):
    slides = classic()
    slides[1].texts = ["№211", "09.07.2026"]
    src = make_pptx(tmp_path, slides)
    assert checks_of(src) == ["title", "title"]
    out, done = apply(src, {"title"})
    assert checks_of(out) == []
    assert "№211 → №900" in " ".join(done) and "09.07.2026 → 01.01.2027" in " ".join(done)


def test_replace_in_text_split_into_runs():
    from lxml import etree
    from teztap_check.fixes import replace_span
    a = "http://schemas.openxmlformats.org/drawingml/2006/main"
    p = etree.fromstring(f'<a:p xmlns:a="{a}"><a:r><a:t>№2</a:t></a:r><a:r><a:t>11 куиз</a:t></a:r></a:p>')
    replace_span(list(p.iter(f"{{{a}}}t")), 1, 4, "900")
    assert [t.text for t in p.iter(f"{{{a}}}t")] == ["№900", " куиз"]


# ---------- повтор ----------

def repeat_twice(tmp_path):
    """В повторе 4-го раунда вместо вопроса 2 ещё раз стоит вопрос 3. Возвращает файл и номер этого слайда."""
    slides = classic()
    i = where(slides, 4, 2, 1)
    slides[i] = question(4, 3, 9)
    return make_pptx(tmp_path, slides), i + 1


def test_missing_question_is_put_into_the_repeat(tmp_path):
    from teztap_check.reading import question_id
    src, slide = repeat_twice(tmp_path)
    before = src.read_bytes()
    assert "repeat" in checks_of(src)
    out, done = apply(src, set(), [(4, 2, slide)])
    assert src.read_bytes() == before and checks_of(out) == [] and f"слайд {slide}" in done[0]
    with load(out) as pkg:
        assert question_id(pkg.xml(slide)) == (2,) and question_text(4, 2) in pkg.xml(slide)


def test_repeat_fix_refuses_a_slide_outside_the_repeat(tmp_path):
    src, slide = repeat_twice(tmp_path)
    with pytest.raises(ValueError):
        apply(src, set(), [(4, 2, slide + 30)])
    assert [p.name for p in tmp_path.glob("*.pptx")] == [src.name]


def test_repeat_fix_refuses_a_question_with_several_text_blocks(tmp_path):
    slides = classic()
    slides[where(slides, 4, 2)].texts.insert(2, "A) один B) два")
    i = where(slides, 4, 2, 1)
    slides[i] = question(4, 3, 9)
    with pytest.raises(ValueError, match="вручную"):
        apply(make_pptx(tmp_path, slides), set(), [(4, 2, i + 1)])


# ---------- лишний таймер на слайде ответа ----------

def test_timer_left_on_an_answer_slide_is_removed(tmp_path):
    slides = classic()
    a = where(slides, 1, 3, 2)
    slides[a].videos = ["30 sec"]
    sid = slides[a].sid("30 sec")
    slides[a].timing_xml = media_timing([(sid, "video")], [[("clickEffect", sid, 0, 33000)]])
    src = make_pptx(tmp_path, slides)
    assert checks_of(src) == ["timers"]
    out, done = apply(src, {"answer_timers"})
    assert checks_of(out) == [] and f"слайд {a + 1}" in done[0]
    with load(out) as pkg:
        xml = pkg.xml(a + 1)
    assert "30 sec" not in xml and f'spid="{sid}"' not in xml and "Ответ1х3" in xml
