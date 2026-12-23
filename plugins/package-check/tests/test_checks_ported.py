import pytest

from teztap_check.checks import run_all
from teztap_check.package import load
from teztap_check.rules import load_rules

from factory import (Slide, answer_key, classic, effect_group, make_docx, make_pptx, media_timing, music, themed,
                     timing, where)

COUNTS = [7, 7, 7, 9, 4, 7]
PORTED = ("repeat", "answer_key", "highlights", "timers", "media", "labels", "round_titles")


def ported(tmp_path, slides, docx=None, kind="classic"):
    with load(make_pptx(tmp_path, slides), docx) as pkg:
        return [f for f in run_all(pkg, load_rules(kind)) if f.check in PORTED]


def one(found):
    assert len(found) == 1, [f.text for f in found]
    return found[0]


def test_clean_classic_has_no_findings(tmp_path):
    with load(make_pptx(tmp_path, classic())) as pkg:
        assert run_all(pkg, load_rules("classic")) == []


def test_clean_classic_agrees_with_its_answer_key(tmp_path):
    assert ported(tmp_path, classic(), make_docx(tmp_path, answer_key(COUNTS))) == []


def test_unreadable_package_gives_no_content_findings(tmp_path):
    with load(make_pptx(tmp_path, [Slide(["I КЕЗЕҢ ЖАТТЫҒУ"]), Slide(["мем"])])) as pkg:
        found = run_all(pkg, load_rules("themed"))
    assert [f for f in found if f.check in ("repeat", "answer_key", "highlights")] == []


def test_wrong_round_label(tmp_path):
    slides = classic()
    i = where(slides, 2, 4)
    slides[i].texts[0] = "6-КЕЗЕҢ"
    f = one(ported(tmp_path, slides))
    assert (f.check, f.severity, f.slides, f.fix) == ("labels", "important", (i + 1,), "labels")


def test_intro_of_another_round_inside_a_round(tmp_path):
    slides = classic()
    i = where(slides, 3, 1) - 1                       # слайд правил III раунда
    slides[i].texts[0] = "II КЕЗЕҢ МЕДИА"
    f = one(ported(tmp_path, slides))
    assert (f.check, f.slides, f.fix) == ("labels", (i + 1,), None)


def test_answer_highlighted_on_question_slide(tmp_path):
    slides = classic()
    i = where(slides, 5, 2)
    slides[i].timing_xml = timing(effect_group(0, slides[i].sid(slides[i].texts[1]), "emph"))
    f = one(ported(tmp_path, slides))
    assert (f.check, f.severity, f.slides, f.fix) == ("highlights", "critical", (i + 1,), "highlights")


def test_highlight_on_answer_slide_is_fine(tmp_path):
    slides = classic()
    i = where(slides, 5, 2, 2)
    slides[i].timing_xml = timing(effect_group(0, "3", "emph"))
    assert ported(tmp_path, slides) == []


def test_question_missing_in_repeat(tmp_path):
    slides = classic()
    question = where(slides, 4, 2)
    del slides[where(slides, 4, 2, 1)]
    f = one(ported(tmp_path, slides))
    assert (f.check, f.severity, f.slides, f.fix) == ("repeat", "critical", (question + 1,), None)
    assert "в повторе нет вопроса 2" in f.text


def test_extra_question_in_repeat(tmp_path):
    slides = classic()
    i = where(slides, 1, 7, 1) + 1
    slides.insert(i, Slide(["1-КЕЗЕҢ", "Совсем другой вопрос которого в раунде не было"]))
    f = one(ported(tmp_path, slides))
    assert (f.check, f.slides) == ("repeat", (i + 1,)) and "лишний" in f.text


def test_answers_out_of_order(tmp_path):
    slides = classic()
    a, b = where(slides, 2, 3, 2), where(slides, 2, 4, 2)
    slides[a], slides[b] = slides[b], slides[a]
    f = one(ported(tmp_path, slides))
    assert (f.check, f.severity, f.slides) == ("repeat", "critical", (b + 1,))


def test_answer_key_differs_from_slide(tmp_path):
    key = answer_key(COUNTS)
    key[3][4] = "Қате жауап"
    slides = classic()
    f = one(ported(tmp_path, slides, make_docx(tmp_path, key)))
    assert (f.check, f.severity, f.slides) == ("answer_key", "critical", (where(slides, 3, 5, 2) + 1,))
    assert "Қате жауап" in f.text


def test_answer_key_misses_a_line(tmp_path):
    key = answer_key(COUNTS)
    del key[1][6]
    f = one(ported(tmp_path, classic(), make_docx(tmp_path, key)))
    assert (f.check, f.severity) == ("answer_key", "critical") and "нет ответа на вопрос 7" in f.text


def test_answer_key_line_count_far_off_is_only_a_look(tmp_path):
    key = answer_key(COUNTS)
    key[4] = key[4][:5]
    f = one(ported(tmp_path, classic(), make_docx(tmp_path, key)))
    assert (f.check, f.severity) == ("answer_key", "minor") and "сверить глазами" in f.text


def test_broken_docx_is_ignored(tmp_path):
    bad = tmp_path / "TT_900_Жауаптар.docx"
    bad.write_bytes(b"not a zip")
    assert ported(tmp_path, classic(), bad) == []


def test_silent_timer_running_alone(tmp_path):
    slides = classic()
    i = where(slides, 1, 3)
    slides[i].videos = ["30 sec"]
    sid = slides[i].sid("30 sec")
    slides[i].timing_xml = media_timing([(sid, "video")], [[("clickEffect", sid, 0, 33000)]], {sid: "mute"})
    f = one(ported(tmp_path, slides))
    assert (f.check, f.severity, f.slides, f.fix) == ("timers", "critical", (i + 1,), "timers")
    assert "идёт один" in f.text


def test_timer_sounding_over_a_song(tmp_path):
    slides = classic()
    i = where(slides, 3, 3)
    slides[i].videos, slides[i].audios = ["30 sec"], ["song"]
    t, s = slides[i].sid("30 sec"), slides[i].sid("song")
    slides[i].timing_xml = media_timing([(t, "video"), (s, "audio")],
                                        [[("clickEffect", s, 0, 30000), ("withEffect", t, 0, 33000)]])
    f = one(ported(tmp_path, slides))
    assert f.check == "timers" and "одновременно" in f.text


def test_media_never_started(tmp_path):
    slides = classic()
    i = where(slides, 3, 2)
    slides[i].videos = ["clip"]
    f = one(ported(tmp_path, slides))
    assert (f.check, f.severity, f.slides, f.fix) == ("media", "critical", (i + 1,), None)


def test_many_silent_media_in_a_round_is_one_question(tmp_path):
    slides = classic()
    for q in (1, 2, 3):
        slides[where(slides, 3, q)].videos = ["clip"]
    f = one(ported(tmp_path, slides))
    assert (f.check, f.severity) == ("media", "minor") and len(f.slides) == 3


def test_round_title_video_missing(tmp_path):
    slides = classic()
    intro = where(slides, 2, 1) - 2
    del slides[intro - 1]
    f = one(ported(tmp_path, slides))
    assert (f.check, f.severity, f.slides, f.fix) == ("round_titles", "important", (intro,), None)


def test_round_title_video_of_another_round(tmp_path):
    slides = classic()
    a, b = where(slides, 2, 1) - 3, where(slides, 4, 1) - 3
    slides[a].video_data, slides[b].video_data = slides[b].video_data, slides[a].video_data
    found = ported(tmp_path, slides)
    assert [f.check for f in found] == ["round_titles"] * 2 and "номер другой" in found[0].text


def test_unknown_title_video_is_not_an_error(tmp_path):
    slides = themed()
    slides[where(slides, 5, 1) - 3].video_data = b"some themed title"
    assert ported(tmp_path, slides, kind="themed") == []


@pytest.mark.parametrize("make, kind", [(themed, "themed"), (music, "music")])
def test_clean_themed_and_music(tmp_path, make, kind):
    assert ported(tmp_path, make(), kind=kind) == []
