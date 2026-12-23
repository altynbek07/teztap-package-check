"""Надпись поверх слова в тексте стоит не на своём слове (TT_262: красное «сусын» левее слова «сусынды» на 6 пт,
красное «шаршы» — на словах «жасырып отырған»). Место слова считается по ширинам букв Gilroy."""

import json
from xml.sax.saxutils import escape

from lxml import etree

from teztap_check.checks import overlays
from teztap_check.checks.overlays import FONTS, misplaced
from teztap_check.deck import Deck
from teztap_check.fixes import apply
from teztap_check.package import load
from teztap_check.reading import A, P
from teztap_check.rules import load_rules

from factory import Slide, make_pptx

GILROY = json.loads((FONTS / "gilroy.json").read_text(encoding="utf-8"))
PT, SIZE = 12700, 32
X, Y, CX, CY = 1_000_000, 1_000_000, 9_000_000, 600_000
TEXT = "альфа бетагамма дельта"


def width(text: str) -> float:
    return sum(GILROY["regular"][ch] for ch in text) * SIZE / GILROY["units"] * PT


def sp(sid: int, text: str, x: float, y: float = Y, cx: int = CX, algn: str = "l", face: str = "Gilroy",
       sz: int = SIZE * 100, fill: str = "<a:noFill/>") -> str:
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="{sid}" name="TextBox {sid}"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr>'
            f'<p:spPr><a:xfrm><a:off x="{round(x)}" y="{round(y)}"/><a:ext cx="{cx}" cy="{CY}"/></a:xfrm>'
            f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>{fill}</p:spPr><p:txBody><a:bodyPr wrap="square">'
            f'<a:spAutoFit/></a:bodyPr><a:lstStyle/><a:p><a:pPr algn="{algn}"/><a:r><a:rPr lang="kk-KZ" sz="{sz}">'
            f'<a:latin typeface="{face}"/></a:rPr><a:t>{escape(text)}</a:t></a:r></a:p></p:txBody></p:sp>')


def slide(*shapes) -> Slide:
    return Slide(raw=list(shapes))


def found(tmp_path, slides):
    with load(make_pptx(tmp_path, slides)) as pkg:
        return overlays.run(pkg, load_rules("classic"))


ON_WORD = X + width("альфа ")                       # «бетагамма» в тексте слева: поля у надписей одинаковые


def test_word_on_its_place_is_fine(tmp_path):
    assert found(tmp_path, [slide(sp(10, TEXT, X), sp(11, "бета", ON_WORD, cx=2_000_000))]) == []


def test_word_a_little_aside_doubles_letters(tmp_path):
    """TT_262, слайд 39: «сусын» на 6 пт левее своего слова."""
    out = found(tmp_path, [slide(sp(10, TEXT, X), sp(11, "бета", ON_WORD - 6 * PT, cx=2_000_000))])
    assert [(f.slides, f.severity, f.fix) for f in out] == [((1,), "important", "overlays")]
    assert "на 6 пт левее" in out[0].text and "двоятся" in out[0].text


def test_word_on_other_words_names_them(tmp_path):
    """TT_262, слайд 125: «шаршы» лежит на «жасырып отырған»."""
    out = found(tmp_path, [slide(sp(10, TEXT, X), sp(11, "дельта", ON_WORD, cx=2_000_000))])
    assert len(out) == 1 and "лежит на «бетагамма»" in out[0].text and "«дельта»" in out[0].text


def test_centered_text_is_measured_from_the_middle(tmp_path):
    room = CX - 2 * 91440
    left = X + 91440 + (room - width(TEXT)) / 2 + width("альфа ") - 91440
    assert found(tmp_path, [slide(sp(10, TEXT, X, algn="ctr"), sp(11, "бета", left, cx=2_000_000))]) == []
    assert len(found(tmp_path, [slide(sp(10, TEXT, X, algn="ctr"), sp(11, "бета", ON_WORD, cx=2_000_000))])) == 1


def test_word_on_the_second_line(tmp_path):
    """Узкая надпись: «дельта» уходит на вторую строку — надпись в первой строке не на месте."""
    narrow = round(width("альфа бетагамма") + 2 * 91440 + PT)
    line = SIZE * GILROY["line"] * PT
    base = sp(10, TEXT, X, cx=narrow)
    assert found(tmp_path, [slide(base, sp(11, "дельта", X, Y + line, cx=2_000_000))]) == []
    out = found(tmp_path, [slide(base, sp(11, "дельта", X + width("альфа бетагамма "), cx=2_000_000))])
    assert len(out) == 1


def test_unknown_font_is_not_judged(tmp_path):
    assert found(tmp_path, [slide(sp(10, TEXT, X, face="Arial"), sp(11, "бета", X, cx=2_000_000, face="Arial"))]) == []


def test_answer_pill_over_the_comment_is_not_an_overlay(tmp_path):
    """Плашка ответа с заливкой поверх комментария — не надпись на слове."""
    pill = '<a:solidFill><a:srgbClr val="92D050"/></a:solidFill>'
    assert found(tmp_path, [slide(sp(10, TEXT, X), sp(11, "бета", X, cx=2_000_000, fill=pill))]) == []


def test_bigger_word_is_not_an_overlay(tmp_path):
    assert found(tmp_path, [slide(sp(10, TEXT, X), sp(11, "бета", X, cx=3_000_000, sz=5400))]) == []


def test_space_before_the_word_moves_its_letters(tmp_path):
    """« бета» в надписи: буквы начинаются после пробела — это не сдвиг."""
    left = ON_WORD - width(" ")
    assert found(tmp_path, [slide(sp(10, TEXT, X), sp(11, " бета", left, cx=2_000_000))]) == []


def test_zero_line_spacing_is_not_judged(tmp_path):
    base = sp(10, TEXT, X).replace('<a:pPr algn="l"/>', '<a:pPr algn="l"><a:lnSpc><a:spcPct val="0"/></a:lnSpc></a:pPr>')
    assert found(tmp_path, [slide(base, sp(11, "бета", X, cx=2_000_000))]) == []


def test_caption_in_the_empty_part_of_the_frame_is_not_an_overlay(tmp_path):
    """Рамка текста высокая, а строка одна: подпись ниже строки — своя надпись, не подсветка слова."""
    tall = sp(10, TEXT, X).replace(f'cy="{CY}"', 'cy="3000000"')
    assert found(tmp_path, [slide(tall, sp(11, "бета", X, Y + 2_000_000, cx=2_000_000))]) == []


def test_word_on_its_place_in_one_of_two_texts(tmp_path):
    """Два текста с этим словом лежат друг на друге — надпись на слове второго, всё в порядке."""
    other = sp(9, "бета альфа гамма", X)
    assert found(tmp_path, [slide(other, sp(10, TEXT, X), sp(11, "бета", ON_WORD, cx=2_000_000))]) == []


def test_fix_shows_only_the_word_in_a_copy_of_the_text(tmp_path):
    """Починка: надпись становится копией текста на его месте, видно только слово в цвете надписи —
    так она ложится на текст точно при любом шрифте и кернинге."""
    red = '<a:solidFill><a:srgbClr val="FF0000"/></a:solidFill>'
    word = sp(11, "бета", ON_WORD - 40 * PT, Y + 8 * PT, cx=2_000_000).replace(
        '<a:latin typeface="Gilroy"/>', red + '<a:latin typeface="Gilroy"/>')
    path = make_pptx(tmp_path, [slide(sp(10, TEXT, X), word)])
    target, done = apply(path, {"overlays"})
    assert done == ["надпись поверх слова — слайд 1: «бета» — точно на своём слове"]
    with Deck(target) as deck:
        root = etree.fromstring(deck.read(deck.slide_order()[0]))
    fixed = [s for s in root.iter(f"{P}sp") if s.find(f"{P}nvSpPr/{P}cNvPr").get("id") == "11"][0]
    runs = [("".join(r.itertext()), r.find(f"{A}rPr/{A}solidFill") is not None, r.find(f"{A}rPr/{A}noFill") is not None)
            for r in fixed.iter(f"{A}r")]
    assert runs == [("альфа ", False, True), ("бета", True, False), ("гамма дельта", False, True)]
    assert fixed.find(f".//{A}off").get("x") == str(X) and fixed.find(f".//{A}srgbClr").get("val") == "FF0000"
    assert misplaced(etree.tostring(root).decode()) == []
