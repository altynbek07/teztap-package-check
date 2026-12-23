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


# ---------- края: чтобы не было ложных находок и починка не задела лишнего ----------

def test_note_in_brackets_does_not_become_a_second_word(tmp_path):
    assert found(tmp_path, "_____ _____", "Сүйем (қайталау)") == []


def test_template_matching_does_not_hang_on_a_long_text():
    import time
    question = "__ а " * 40 + "б"
    start = time.monotonic()
    assert blanks.filled(question, ["а" * 4000, "а " * 2000]) is None
    assert time.monotonic() - start < 1


def test_bare_blank_is_not_matched_against_any_text():
    """Голый пропуск без слов вопроса не «находит» первое слово чужой надписи."""
    assert blanks.filled("________", ["Қазақ отбасы"]) is None
    assert blanks.filled("жек көрсең де ________", ["Мені мейлі жек көрсең де шыдаймын деп"]) == ["шыдаймын"]
    assert blanks.filled("еді. ______ның алысқан", ["дүлдүл еді. Аламанның алысқан думанында"]) == ["Аламан"]


def test_words_on_two_lines_are_two_groups():
    par = ('<a:p xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><a:r><a:t>____</a:t></a:r><a:br/>'
           '<a:r><a:t>_____</a:t></a:r></a:p>')
    from lxml import etree
    assert blanks.groups(blanks.line(etree.fromstring(par))) == [4, 5]


@pytest.mark.parametrize("answer, extra", [("Бас қару / басқару", None), ("Шыдаймын", "Мақсат Жұбаниязов")])
def test_fix_is_not_offered_when_the_answer_is_not_single(tmp_path, answer, extra):
    """Варианты через «/» или несколько коротких надписей (исполнитель, название): какая из них ответ — знает редактор."""
    slides = classic()
    ask, reply = where(slides, 3, 7, 0), where(slides, 3, 7, 2)
    slides[ask].texts[1] = slides[reply].texts[1] = f"{LYRICS} {'_' * 20}"
    slides[reply].texts[2] = answer
    if extra:
        slides[reply].texts.insert(3, extra)
    pptx = make_pptx(tmp_path, slides)
    with load(pptx) as pkg:
        [f] = [f for f in run_all(pkg, load_rules(pkg.kind)) if f.check == "blanks"]
    assert f.fix is None and "должно быть" not in f.text
    assert fixes.apply(pptx, {"blanks"}) == (None, [])


def test_fix_keeps_the_marks_around_and_other_blanks(tmp_path):
    """Знаки вокруг пропуска остаются свои, чужой абзац с такими же черточками не трогается."""
    slides = classic()
    ask, reply = where(slides, 3, 7, 0), where(slides, 3, 7, 2)
    slides[ask].texts[1] = slides[reply].texts[1] = f"{LYRICS} — {'_' * 16}?!"
    slides[reply].texts[2] = "Шыдаймын!"
    other = where(slides, 3, 6, 0)
    slides[other].texts[1] = f"Чужой вопрос {'_' * 16} мен"
    pptx = make_pptx(tmp_path, slides)
    docx = make_docx(tmp_path, {**answer_key(COUNTS), 3: [f"Ответ3х{q}" for q in range(1, 6)] + ["Шестнадцатьбуквв", "Шыдаймын!"]})
    target, done = fixes.apply(pptx, {"blanks"}, docx=docx)
    assert len(done) == 2
    with load(target, docx) as pkg:
        rnd = pkg.rounds[2]
        assert f"{LYRICS} — ________?!" in blanks.texts(pkg.xml(rnd.questions[6]))
        assert f"Чужой вопрос {'_' * 16} мен" in blanks.texts(pkg.xml(rnd.questions[5]))
