"""Черточки пропуска против ответа: под каждое слово — группа, в группе столько «_», сколько букв."""

import pytest

from teztap_check import fixes
from teztap_check.checks import blanks, run_all
from teztap_check.package import load
from teztap_check.reading import shapes
from teztap_check.rules import load_rules

from factory import answer_key, classic, make_docx, make_pptx, where

LYRICS = "Мені мейлі жек көрсең де, кек аламын деп келсең де"
COUNTS = [7, 7, 7, 9, 4, 7]


def deck(tmp_path, blank, answer, r=3, q=7, key=None, full=None, repeat=True):
    """Пакет, где вопрос r-q — строка песни с пропуском blank, ответ на слайде — answer (None — надписи нет),
    key — строка файла ответов, full — полный текст на слайде ответа."""
    slides = classic()
    text = f"{LYRICS} {blank}"
    ask, again, reply = (where(slides, r, q, which) for which in (0, 1, 2))   # вопрос, повтор, ответ
    for i in (ask, again, reply) if repeat else (ask, reply):
        slides[i].texts[1] = text
    shown = slides[reply].texts
    if answer is None:
        del shown[2]
    else:
        shown[2] = answer
    if full:
        shown[1] = full
    pptx = make_pptx(tmp_path, slides)
    docx = None
    if key is not None:
        lines = answer_key(COUNTS)
        lines[r][q - 1] = key
        docx = make_docx(tmp_path, lines)
    return pptx, docx


def found(tmp_path, *args, **kwargs):
    pptx, docx = deck(tmp_path, *args, **kwargs)
    with load(pptx, docx) as pkg:
        return [f for f in run_all(pkg, load_rules(pkg.kind)) if f.check == "blanks"]


@pytest.mark.parametrize("blank, answer", [
    ("________", "Шыдаймын"),
    ("_____ ______", "Қазақ отбасы"),
    ("________ _______ – ________.", "Сезімнің патшасы – махаббат."),
    ("_____ _____-__, _______", "Арман қуған-ей, Алтынай"),
    ("___________, _____ _______?!", "Кішкентайым, қайда асықтың?!"),
    ("_________", "Президент (Қасым-Жомарт Тоқаев)"),            # пояснение в скобках — не часть ответа
    ("_______дың үлгісі", "Бас қару / басқару"),                 # варианты через «/»: подошёл один
    ("____ мен _____, ____ мен _____", "Еділ, Жайық"),           # ответ стоит в пропуске дважды
    ("_____. Ал ақын айтады: «_____»", "Сүйем"),                 # одно слово в двух местах (TT_241 IV-6)
])
def test_matching_blanks_are_not_findings(tmp_path, blank, answer):
    assert found(tmp_path, blank, answer) == []


def test_wrong_length_names_all_three_slides_and_the_right_blank(tmp_path):
    """TT_259 III-7: «________________» (16), ответ «Шыдаймын» — 8 букв; та же надпись в повторе и на слайде ответа."""
    slides = classic()
    q, r, a = (where(slides, 3, 7, which) + 1 for which in (0, 1, 2))
    [f] = found(tmp_path, "_" * 16, "Шыдаймын")
    assert f.slides == (q, r, a) and f.detail == "3-7" and f.fix == "blanks" and f.severity == "important"
    assert "черточек 16, букв в ответе 8" in f.text and "должно быть «________»" in f.text


def test_solid_line_instead_of_words(tmp_path):
    """TT_209 III-1: ответ из четырёх слов, в вопросе одна длинная черта."""
    [f] = found(tmp_path, "_" * 33, "Ашқан есік жабылмасын қатты")
    assert "одна сплошная черта (33 знаков)" in f.text and "слов 4" in f.text
    assert "«_____ ____ __________ _____»" in f.text


def test_wrong_number_of_groups(tmp_path):
    [f] = found(tmp_path, "_____ ______ ___", "Қазақ отбасы")
    assert "черточек 5 6 3, букв в ответе 5 6" in f.text


def test_answer_comes_from_the_key_when_the_slide_shows_none(tmp_path):
    assert found(tmp_path, "________", None, key="Шыдаймын") == []
    [f] = found(tmp_path, "_" * 16, None, key="Шыдаймын")
    assert "«Шыдаймын»" in f.text


def test_no_answer_anywhere_is_not_a_finding(tmp_path):
    assert found(tmp_path, "_" * 16, None) == []


def test_blanks_scattered_in_the_text_are_checked_only_against_the_full_text(tmp_path):
    """TT_242 V-4: куплет с пропусками, ответ — название песни. Полный куплет на слайде ответа — сверяем по нему;
    нет его — ответ не про пропуски, молчим."""
    verse = "_____ мейлі жек ______ де"
    assert found(tmp_path, verse, "Диалог") == []
    assert found(tmp_path, verse, "Диалог", full=f"{LYRICS} Маған мейлі жек көрсең де") == []
    [f] = found(tmp_path, verse, "Диалог", full=f"{LYRICS} Маған мейлі жек көрмесең де")
    assert f.fix is None and "«көрмесең» — букв 8, черточек 6" in f.text and "Маған" not in f.text


def test_single_underscore_is_not_a_blank(tmp_path):
    assert found(tmp_path, "qangybas_astana", "Шыдаймын") == []


def test_fix_puts_the_blank_by_the_answer_on_every_slide(tmp_path):
    pptx, docx = deck(tmp_path, "_" * 22, "Ертістің жағасында", key="Ертістің жағасында")
    target, done = fixes.apply(pptx, {"blanks"}, docx=docx)
    assert len(done) == 3 and all("«________ _________»" in line for line in done)
    with load(target, docx) as pkg:
        assert [f for f in run_all(pkg, load_rules(pkg.kind)) if f.check == "blanks"] == []
        rnd = pkg.rounds[2]
        for n in (rnd.questions[6], rnd.repeats[6], rnd.answers[6]):
            assert any(s.text == f"{LYRICS} ________ _________" for s in shapes(pkg.xml(n)))
    with load(pptx, docx) as pkg:                              # исходный файл не тронут
        assert any("_" * 22 in s.text for s in shapes(pkg.xml(pkg.rounds[2].questions[6])))


def test_fix_skips_what_the_editor_confirmed(tmp_path):
    pptx, docx = deck(tmp_path, "_" * 16, "Шыдаймын")
    with load(pptx, docx) as pkg:
        slides = blanks.wrong(pkg)[0][2].slides
    assert fixes.apply(pptx, {"blanks"}, skip={"blanks": frozenset(slides)}, docx=docx) == (None, [])
