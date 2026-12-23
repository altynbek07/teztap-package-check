"""Случаи из независимого ревью (14.12.2026): починки не должны менять лишнее, проверки — молчать о пустом."""

import pytest

from teztap_check import acks
from teztap_check.answers import SlideAnswer, agrees
from teztap_check.checks import run_all
from teztap_check.cli import main
from teztap_check.fixes import apply
from teztap_check.finding import Finding
from teztap_check.package import load
from teztap_check.rules import load_rules

from factory import (LEAGUES, Slide, chance, classic, closing, effect_group, find, make_pptx, music, opening,
                     timing, where)


def found(path, kind="classic"):
    with load(path) as pkg:
        return run_all(pkg, load_rules(kind))


def test_labels_of_a_whole_round_are_not_renumbered(tmp_path):
    """Пропала заставка 2-го раунда — его слайды попали в 1-й. Надписи «2-КЕЗЕҢ» правильные, менять нельзя."""
    slides = classic()
    a = where(slides, 2, 1)
    del slides[a - 3:a]
    src = make_pptx(tmp_path, slides)
    labels = [f for f in found(src) if f.check == "labels"]
    assert labels and labels[0].fix is None and "заставк" in labels[0].text
    assert apply(src, {"labels"}) == (None, [])


def test_shazam_answer_slide_is_not_a_question(tmp_path):
    slides = music()
    a, b = where(slides, 6, 1) - 2, where(slides, 7, 1) - 3
    body = [Slide(["VI КЕЗЕҢ SHAZAM", "сұрақ", "15"]), Slide(["VI КЕЗЕҢ SHAZAM", "Бір әншінің үш әні қойылады"])]
    for song in range(1, 6):
        reveal = chance(6, song, 3)
        reveal.timing_xml = timing(effect_group(0, reveal.sid(reveal.texts[2]), "emph"))
        body += [chance(6, song, n) for n in (1, 2, 3)] + [Slide(["ДҰРЫС ЖАУАБЫ"]), reveal]
    slides[a:b] = body
    src = make_pptx(tmp_path, slides, "TT_900_әнменәнші_ХХ_010127.pptx")
    assert [f.check for f in found(src, "music") if f.check != "round_titles"] == []
    assert apply(src, {"highlights"}) == (None, [])


def test_title_ignores_numbers_on_other_slides(tmp_path):
    slides = classic()
    slides[2].texts += ["Шарт №17", "23.02.2020"]
    assert [f.check for f in found(make_pptx(tmp_path, slides))] == []


def test_title_fix_touches_only_the_title_slide(tmp_path):
    slides = classic()
    slides[1].texts = ["№211", "09.07.2026"]
    slides[2].texts += ["Шарт №17", "23.02.2020"]
    out, done = apply(make_pptx(tmp_path, slides), {"title"})
    with load(out) as pkg:
        assert "№17" in pkg.xml(3) and "23.02.2020" in pkg.xml(3) and "№900" in pkg.xml(2)
    assert len(done) == 2


def test_repeat_fix_refuses_when_question_numbers_have_a_gap(tmp_path):
    slides = classic()
    del slides[where(slides, 4, 2)]
    i = where(slides, 4, 3, 1)
    with pytest.raises(ValueError, match="вручную"):
        apply(make_pptx(tmp_path, slides), set(), [(4, 2, i + 1)])


def test_fix_skips_what_the_editor_confirmed(tmp_path, capsys):
    slides = classic()
    slides[where(slides, 2, 4)].texts[0] = "6-КЕЗЕҢ"
    src = make_pptx(tmp_path, slides)
    key = next(f.key for f in found(src) if f.check == "labels")
    assert main(["ack", str(src), key, "--reason", "так задумано", "--kind", "classic"]) == 0
    assert main(["fix", str(src), "--only", "labels"]) == 0
    assert "Чинить нечего" in capsys.readouterr().out


def test_package_without_rounds_is_not_clean(tmp_path):
    src = make_pptx(tmp_path, opening() + closing(LEAGUES))
    skeleton = [f for f in found(src) if f.check == "skeleton"]
    assert skeleton and skeleton[0].severity == "critical" and "раунд" in skeleton[0].text.lower()


def test_round_without_questions_is_reported(tmp_path):
    slides = classic()
    del slides[where(slides, 6, 1):where(slides, 6, 7, 1) + 1]
    assert any(f.check == "skeleton" and "6-й раунд" in f.text and "нет вопросов" in f.text
               for f in found(make_pptx(tmp_path, slides)))


def test_repeat_block_without_slides_is_reported(tmp_path):
    slides = classic()
    del slides[where(slides, 1, 1, 1):where(slides, 1, 7, 1) + 1]
    assert any(f.check == "repeat" and "повтор" in f.text.lower() and "нет" in f.text
               for f in found(make_pptx(tmp_path, slides)))


@pytest.mark.parametrize("written, slide, same", [
    ("1991", {"1992"}, False), ("10", {"100"}, False), ("1991", {"1991", "жыл"}, True),
    ("Абай Құнанбайұлы", {"абай"}, True), ("Сен ұйықтап жатқанда – Пока ты спишь", {"сен", "ұйықтап", "жатқанда", "эмодзи"}, True),
    ("Мұхтар Әуезов", {"әуезов"}, True), ("Қыз Жібек (фильм)", {"қыз", "жібек"}, True)])
def test_answer_agreement(written, slide, same):
    assert agrees(written, SlideAnswer(words=slide)) is same


def test_old_ack_does_not_hide_a_new_error():
    old = Finding("answer_key", "critical", "в файле «Алматы», на слайде 4 — астана", (4,), "1-1:не сходится")
    new = Finding("answer_key", "critical", "в файле «Орал», на слайде 4 — ақтау", (4,), "1-1:не сходится")
    saved = {old.key: {"ключ": old.key, "находка": old.text}}
    assert acks.split([old], saved) == ([], [old]) and acks.split([new], saved) == ([new], [])


def test_pairs_does_not_crash_without_answers(tmp_path, capsys):
    slides = music()
    a = find(slides, "ДҰРЫС ЖАУАПТАР")
    del slides[a:where(slides, 1, 10, 1) + 1]
    assert main(["pairs", str(make_pptx(tmp_path, slides, "TT_900_әнменәнші_ХХ_010127.pptx"))]) == 0


def test_timer_that_never_starts(tmp_path):
    """На слайде вопроса — критично (отсчёта не будет); на слайде ответа — мелочь: лишний таймер, убрать."""
    slides = classic()
    q, a = where(slides, 1, 3), where(slides, 1, 3, 2)
    slides[q].videos = ["30 sec"]
    slides[a].videos = ["30 sec"]
    timers = {f.slides[0]: f for f in found(make_pptx(tmp_path, slides)) if f.check == "timers"}
    assert timers[q + 1].severity == "critical" and "не запускается" in timers[q + 1].text
    assert timers[a + 1].severity == "minor" and "убрать" in timers[a + 1].text


def test_answer_letter_shown_as_a_second_copy_of_the_option():
    """TT_241 I-1: на слайде ответа буква «А» (кириллицей) стоит ещё раз поверх вариантов — это и есть ответ."""
    from factory import HEIGHT, _slide_parts
    from teztap_check.answers import slide_answer
    q = Slide(["1-КЕЗЕҢ", "Нешінші рет атап өтілуде?", "А", "B", "C", "D"])
    a = Slide(q.texts + ["А", "1995-2008 жылдар аралығында және 2022 жылдан бері"])
    got = slide_answer(_slide_parts(1, q)[0], _slide_parts(2, a)[0], HEIGHT)
    assert got.choice == "A" and agrees("A) 19", got) is True


@pytest.mark.parametrize("written, choice, same", [
    ("B, 2020", "B", True), ("C, 2017", "C", True), ("C, 2017", "B", False), ("A, C", "AC", True)])
def test_letter_with_comma_and_option_text(written, choice, same):
    """TT_261 VII-5, VII-8: в файле ответов «B, 2020» — буква и текст варианта через запятую, на слайде выделена B."""
    assert agrees(written, SlideAnswer(choice=choice)) is same


@pytest.mark.parametrize("written, slide, same", [
    ("A, B (оба)", SlideAnswer(choice="A"), False), ("А, (Москва)", SlideAnswer(words={"астана"}), False)])
def test_comma_does_not_hide_a_wrong_answer(written, slide, same):
    """Ревью 17.12.2026: «A, B (оба)» — две буквы, а не буква и текст; пустой текст после буквы — не совпадение."""
    assert agrees(written, slide) is same


def test_title_fix_changes_only_the_first_number_on_the_slide(tmp_path):
    """Второй «№…» на титульнике (номер договора, сезона) — не номер игры: починка его не трогает."""
    slides = classic()
    slides[1].texts = ["№211", "01.01.2027", "Келісім №17"]
    out, done = apply(make_pptx(tmp_path, slides), {"title"})
    assert len([line for line in done if "№" in line]) == 1
    with load(out) as pkg:
        assert "№17" in pkg.xml(2)


@pytest.mark.parametrize("written, slide", [("1991 год", {"1992", "год"}), ("25 декабря", {"26", "декабря"})])
def test_different_numbers_do_not_agree_because_of_a_common_word(written, slide):
    assert agrees(written, SlideAnswer(words=slide)) is False
    assert agrees(written, SlideAnswer(words=set(written.split()))) is True
