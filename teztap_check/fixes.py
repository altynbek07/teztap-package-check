"""Починки, которые плагин делает сам: надписи раундов, выделение ответа на слайде вопроса, таймеры, номер и дата
на титульнике; по слову редактора — вопрос со своего слайда на слайд повтора.

Исходный файл не меняется никогда: исправления пишутся в копию «<имя> түзетілді.pptx» рядом, после записи копия
проверяется на целостность архива."""

from __future__ import annotations

import copy
import re
from pathlib import Path

from lxml import etree

from .acks import base_stem
from .checks.highlights import lit
from .checks.title import FIRST, file_date
from .deck import Deck
from .finding import FIXES
from .package import detect_kind
from .reading import A, LABEL, P, highlighted, label, question_count, rounds, shapes, spans, visible_text
from .timers import timer_changes


def fix_round_labels(deck: Deck) -> list[str]:
    """Надпись «N-КЕЗЕҢ» не своего раунда → номер раунда. Меняется только цифра в первом куске текста надписи."""
    order, fixed = deck.slide_order(), []
    for rnd in rounds(deck):
        changed: dict[int, list[int]] = {}
        for n in rnd.questions + rnd.repeats + rnd.answers:
            part = order[n - 1]
            got = label(shapes(deck.text(part)))
            if got in (None, rnd.number):
                continue

            def fix(sp: re.Match) -> str:
                body = sp.group(0)
                text = "".join(re.findall(r"<a:t>([^<]*)</a:t>", body)).replace(" ", "")
                if not LABEL.fullmatch(text):
                    return body
                return re.sub(rf"(<a:t>\s*){got}", rf"\g<1>{rnd.number}", body, count=1)

            deck.write(part, re.sub(r"<p:sp\b.*?</p:sp>", fix, deck.text(part), flags=re.S))
            changed.setdefault(got, []).append(n)
        fixed += [f"{rnd.number}-й раунд, слайды {spans(ns)}: «{got}-КЕЗЕҢ» → «{rnd.number}-КЕЗЕҢ»"
                  for got, ns in changed.items()]
    return fixed


def drop_answer_highlights(deck: Deck) -> list[str]:
    """Выделение анимацией (presetClass="emph") на слайде вопроса или повтора выдаёт ответ до показа — убрать.
    Удаляется сам эффект, опустевшие группы кликов — за ним; остальная анимация слайда (звук, появления) остаётся."""
    order, gone = deck.slide_order(), []
    for rnd in rounds(deck):
        for n in rnd.questions + rnd.repeats:
            part = order[n - 1]
            xml = deck.text(part)
            if not highlighted(xml):
                continue
            shown = lit(xml)
            root = etree.fromstring(xml.encode())
            for ctn in [c for c in root.iter(f"{P}cTn") if c.get("presetClass") == "emph"]:
                node = ctn.getparent()                       # p:par эффекта
                while node.tag == f"{P}par":
                    holder = node.getparent()                # p:childTnLst
                    holder.remove(node)
                    if len(holder) or holder.getparent().get("nodeType") == "mainSeq":
                        break
                    node = holder.getparent().getparent()    # cTn → p:par группы
            animated = {t.get("spid") for t in root.iter(f"{P}spTgt")}
            for bld in list(root.iter(f"{P}bldP")):
                if bld.get("spid") not in animated:
                    bld.getparent().remove(bld)
            deck.write(part, _dump(root))
            gone.append(f"слайд {n} ({rnd.number}-й раунд): «{' / '.join(shown)}»")
    return gone


def fix_timers(deck: Deck) -> list[str]:
    return [f"слайд {n}: {change.done}" for n, change in timer_changes(deck, write=True)]


def _dump(root) -> str:
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True).decode()


def replace_span(texts: list, start: int, end: int, new: str) -> None:
    """Заменить символы [start, end) текста, разбитого на куски a:t: новое — в первый задетый кусок."""
    at, placed = 0, False
    for node in texts:
        text = node.text or ""
        lo, hi = max(start - at, 0), min(end - at, len(text))
        at += len(text)
        if lo < hi or (not placed and lo == hi == len(text) and at == start == end):
            node.text = text[:lo] + ("" if placed else new) + text[hi:]
            placed = True


def fix_title(deck: Deck, pptx: Path) -> list[str]:
    """Номер «№211» и дата на титульнике → номер и дата из имени файла (TT_259_…_101226)."""
    number, date = detect_kind(Path(pptx).name)[1], file_date(Path(pptx).name)
    fixed = []
    if number is None:
        return fixed
    for n, part in enumerate(deck.slide_order()[:FIRST], 1):
        if not re.search(r"№\s*\d+", visible_text(deck, part)):
            continue
        root, before = etree.fromstring(deck.text(part).encode()), len(fixed)
        for par in root.iter(f"{A}p"):
            for pattern, want in ((r"№\s*(\d+)", str(number)), (r"()(\d{2}\.\d{2}\.\d{4})", date)):
                texts = list(par.iter(f"{A}t"))
                m = re.search(pattern, "".join(x.text or "" for x in texts))
                got = m.group(m.lastindex) if m else None
                if got and want and got != want:
                    replace_span(texts, m.start(m.lastindex), m.end(m.lastindex), want)
                    mark = "№" if m.lastindex == 1 else ""
                    fixed.append(f"слайд {n}: {mark}{got} → {mark}{want}")
        if len(fixed) > before:
            deck.write(part, _dump(root))
    return fixed


def _text(sp) -> str:
    return "".join(x.text or "" for x in sp.iter(f"{A}t"))


def _blocks(root) -> "tuple[list, dict]":
    """Фигуры слайда вопроса: блоки текста вопроса и кружки номеров {цифра: фигура}."""
    content, circles = [], {}
    for sp in root.iter(f"{P}sp"):
        text = _text(sp).strip()
        if text.isdigit():
            circles[text] = sp
        elif text and not LABEL.fullmatch(text.replace(" ", "")):
            content.append(sp)
    return content, circles


def fix_repeat(deck: Deck, r: int, q: int, slide: int) -> str:
    """Поставить вопрос q раунда r на слайд повтора slide: текст вопроса и ряд номеров — со слайда вопроса.
    Переносится только текст; сам вопрос не меняется. Неоднозначный случай — ValueError «вручную»."""
    rnd = next((x for x in rounds(deck) if x.number == r), None)
    if not rnd:
        raise ValueError(f"раунда {r} в пакете нет")
    if slide not in rnd.repeats:
        raise ValueError(f"слайд {slide} не из повтора {r}-го раунда (повтор — слайды {spans(rnd.repeats)})")
    order = deck.slide_order()
    if question_count(lambda n: deck.text(order[n - 1]), rnd.questions) != len(rnd.questions) \
            or not 1 <= q <= len(rnd.questions):
        raise ValueError(f"вопрос {q} в {r}-м раунде не находится на одном своём слайде — поправить вручную")
    source = rnd.questions[q - 1]
    src, dst = (etree.fromstring(deck.text(order[n - 1]).encode()) for n in (source, slide))
    (src_text, src_circles), (dst_text, dst_circles) = _blocks(src), _blocks(dst)
    if len(src_text) != 1 or len(dst_text) != 1:
        raise ValueError(f"на слайде {source if len(src_text) != 1 else slide} текст вопроса не одним блоком "
                         f"(варианты, пары, подписи) — перенести вручную")

    def body(sp):
        return [child for child in sp if child.tag != f"{P}nvSpPr"]

    old = dst_text[0].find(f"{P}txBody")
    dst_text[0].replace(old, copy.deepcopy(src_text[0].find(f"{P}txBody")))
    for digit, sp in dst_circles.items():
        if digit in src_circles:                       # жирность и цвет кружка — как на слайде вопроса
            for child in body(sp):
                sp.remove(child)
            sp.extend(copy.deepcopy(child) for child in body(src_circles[digit]))
    deck.write(order[slide - 1], _dump(dst))

    def pictures(root):
        return sum(1 for pic in root.iter(f"{P}pic") if not pic.findall(f".//{A}videoFile")
                   and not pic.findall(f".//{A}audioFile"))

    note = " На слайде вопроса есть картинка — перенесён только текст, картинку добавить вручную." \
        if pictures(src) > pictures(dst) else ""
    return f"повтор {r}-го раунда — слайд {slide}: поставлен вопрос {q} (текст со слайда {source}).{note}"


APPLY = {"labels": fix_round_labels, "highlights": drop_answer_highlights, "timers": fix_timers}
TITLES = {"labels": "надписи раундов", "highlights": "убрано выделение ответа", "timers": "таймеры",
          "title": "титульник"}


def fixed_path(pptx: Path) -> Path:
    """«<имя> түзетілді.pptx» рядом с исходным; занято — «түзетілді 2», «3»…"""
    pptx = Path(pptx)
    n = 1
    while True:
        target = pptx.with_name(f"{base_stem(pptx)} түзетілді{'' if n == 1 else f' {n}'}.pptx")
        if not target.exists():
            return target
        n += 1


def apply(pptx: Path, only: set, repeats: "list[tuple[int, int, int]]" = ()) -> "tuple[Path | None, list[str]]":
    """Сделать починки из only и переносы вопросов в повтор (раунд, вопрос, слайд повтора) в одной копии.
    Возвращает путь копии и что сделано; чинить нечего — (None, [])."""
    unknown = set(only) - set(FIXES)
    if unknown:
        raise ValueError(f"нет такой починки: {', '.join(sorted(unknown))}; есть: {', '.join(FIXES)}")
    fixers = {**APPLY, "title": lambda deck: fix_title(deck, pptx)}
    with Deck(pptx) as deck:
        done = [fix_repeat(deck, *item) for item in repeats]
        done += [f"{TITLES[name]} — {line}" for name in FIXES if name in only for line in fixers[name](deck)]
        if not done:
            return None, []
        target = deck.save(fixed_path(pptx))
    with Deck(target) as saved:
        broken = saved.broken_parts()
    if broken:
        target.unlink()
        raise RuntimeError(f"копия получилась повреждённой ({', '.join(broken[:3])}) и удалена; исходный файл цел")
    return target, done
