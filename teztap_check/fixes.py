"""Починки, которые плагин делает сам: надписи раундов, выделение ответа на слайде вопроса, таймеры.

Исходный файл не меняется никогда: исправления пишутся в копию «<имя> түзетілді.pptx» рядом, после записи копия
проверяется на целостность архива."""

from __future__ import annotations

import re
from pathlib import Path

from lxml import etree

from .acks import base_stem
from .checks.highlights import lit
from .deck import Deck
from .finding import FIXES
from .reading import LABEL, P, highlighted, label, rounds, shapes, spans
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
            deck.write(part, etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True).decode())
            gone.append(f"слайд {n} ({rnd.number}-й раунд): «{' / '.join(shown)}»")
    return gone


def fix_timers(deck: Deck) -> list[str]:
    return [f"слайд {n}: {change.done}" for n, change in timer_changes(deck, write=True)]


APPLY = {"labels": fix_round_labels, "highlights": drop_answer_highlights, "timers": fix_timers}
TITLES = {"labels": "надписи раундов", "highlights": "убрано выделение ответа", "timers": "таймеры"}


def fixed_path(pptx: Path) -> Path:
    """«<имя> түзетілді.pptx» рядом с исходным; занято — «түзетілді 2», «3»…"""
    pptx = Path(pptx)
    n = 1
    while True:
        target = pptx.with_name(f"{base_stem(pptx)} түзетілді{'' if n == 1 else f' {n}'}.pptx")
        if not target.exists():
            return target
        n += 1


def apply(pptx: Path, only: set) -> "tuple[Path | None, list[str]]":
    """Сделать починки из only в копии. Возвращает путь копии и что сделано; чинить нечего — (None, [])."""
    unknown = set(only) - set(FIXES)
    if unknown:
        raise ValueError(f"нет такой починки: {', '.join(sorted(unknown))}; есть: {', '.join(FIXES)}")
    with Deck(pptx) as deck:
        done = [f"{TITLES[name]} — {line}" for name in FIXES if name in only for line in APPLY[name](deck)]
        if not done:
            return None, []
        target = deck.save(fixed_path(pptx))
    with Deck(target) as copy:
        broken = copy.broken_parts()
    if broken:
        target.unlink()
        raise RuntimeError(f"копия получилась повреждённой ({', '.join(broken[:3])}) и удалена; исходный файл цел")
    return target, done
