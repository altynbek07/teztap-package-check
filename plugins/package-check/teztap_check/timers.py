"""Таймер вопроса — видео «20 сек», «30 sec», «60 сек» со своим звуком.

- Идёт вместе с медиа со звуком (песня, видео) — без звука и запускается тем же кликом, что и медиа.
- Идёт один (текстовый вопрос или после медиа) — со звуком.
- Запускается сам при открытии слайда, а медиа — потом по клику — ошибка: таймер переносится в клик первого медиа.

Время считается с задержками: таймер «с предыдущим» через 19 с после видео в 16,8 с идёт один.
Таймер на последних 30 с длинного видео идёт вместе с ним — без звука, это правильно.
Медиа без звука (у видео выключен звук или нет дорожки) — не в счёт: таймер тогда звучит.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable

from lxml import etree

from .deck import Deck
from .reading import media_has_sound, rounds, shape_media

P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
TIMER = re.compile(r"^(\d+\s*(сек|sec)|time)(\s*\(\d+\))?$", re.I)
LONG = 10 ** 9        # «пауза/продолжить» без длительности: считаем, что медиа играет долго
LOUD = "80000"        # громкость таймеров франшизы


@dataclass(frozen=True)
class Change:
    timer: str      # имя фигуры таймера
    kind: str       # "start" | "silent" | "loud"
    problem: str    # что не так — для отчёта
    done: str       # что сделано — для починки


@dataclass
class Play:
    group: int                  # клик-группа главной последовательности
    start: int                  # мс от начала группы
    end: int
    sid: str
    auto: bool                  # группа начинается сама, без клика
    effect: etree._Element      # p:par эффекта


def _delay(ctn: etree._Element) -> int:
    cond = ctn.find(f"{P}stCondLst/{P}cond")
    value = cond.get("delay", "0") if cond is not None else "0"
    return int(value) if value.isdigit() else 0


def _plays(root: etree._Element) -> list[Play]:
    seq = next((c for c in root.iter(f"{P}cTn") if c.get("nodeType") == "mainSeq"), None)
    groups = seq.find(f"{P}childTnLst") if seq is not None else None
    out: list[Play] = []
    for g, group in enumerate(groups.findall(f"{P}par") if groups is not None else []):
        first = next((c for c in group.iter(f"{P}cTn") if (c.get("nodeType") or "").endswith("Effect")), None)
        auto = first is not None and first.get("nodeType") != "clickEffect"
        for sub in group.findall(f"{P}cTn/{P}childTnLst/{P}par"):
            offset = _delay(sub.find(f"{P}cTn"))
            for effect in sub.findall(f"{P}cTn/{P}childTnLst/{P}par"):
                ctn = effect.find(f"{P}cTn")
                cmd = ctn.find(f".//{P}cmd")
                if cmd is None or not (cmd.get("cmd", "").startswith("playFrom") or cmd.get("cmd") == "togglePause"):
                    continue
                start = offset + _delay(ctn)
                dur = cmd.find(f"{P}cBhvr/{P}cTn")
                dur = int(dur.get("dur", "0")) if dur is not None and (dur.get("dur") or "").isdigit() else 0
                out.append(Play(g, start, start + (dur if dur > 1 else LONG),
                                cmd.find(f".//{P}spTgt").get("spid"), auto, effect))
    return out


def _move(effect: etree._Element, target: Play) -> None:
    """Эффект таймера — в под-группу медиа, «с предыдущим» и с той же задержкой; опустевшие группы — прочь."""
    node = effect.getparent()
    node.remove(effect)
    while len(node) == 0:
        par = node.getparent().getparent()
        up = par.getparent()
        up.remove(par)
        if up.getparent().get("nodeType") == "mainSeq":
            break
        node = up
    ctn = effect.find(f"{P}cTn")
    ctn.set("nodeType", "withEffect")
    ctn.find(f"{P}stCondLst/{P}cond").set("delay", str(_delay(target.effect.find(f"{P}cTn"))))
    target.effect.addnext(effect)


class _Slide:
    """Медиа одного слайда: имена фигур, узлы громкости, кто звучит."""

    def __init__(self, xml: str, has_sound: Callable[[str], bool]):
        self.root = etree.fromstring(xml.encode())
        self.names = {}
        for pic in self.root.iter(f"{P}pic"):
            if pic.find(f".//{A}videoFile") is not None or pic.find(f".//{A}audioFile") is not None:
                nv = pic.find(f".//{P}cNvPr")
                self.names[nv.get("id")] = (nv.get("name") or "").strip()
        self.timers = [sid for sid, name in self.names.items() if TIMER.match(name)]
        self.nodes = {cm.find(f".//{P}spTgt").get("spid"): cm for cm in self.root.iter(f"{P}cMediaNode")}
        self.has_sound = has_sound

    def muted(self, sid: str) -> bool:
        cm = self.nodes.get(sid)
        return cm is not None and (cm.get("mute") == "1" or cm.get("vol") == "0")

    def loud(self, p: Play) -> bool:
        """Звучит ли запуск: не таймер, звук не выключен, в файле есть звук."""
        return (p.sid in self.names and p.sid not in self.timers and not self.muted(p.sid)
                and self.has_sound(self.names[p.sid]))

    def together(self, mine: Play, plays: list[Play]) -> list[Play]:
        """Звучащие медиа, которые играют одновременно с mine (та же клик-группа, время пересекается)."""
        return [p for p in plays if p.sid != mine.sid and self.loud(p) and p.group == mine.group
                and p.start < mine.end and mine.start < p.end]

    def xml(self) -> str:
        return etree.tostring(self.root, xml_declaration=True, encoding="UTF-8", standalone=True).decode()


def fix_slide(xml: str, has_sound: Callable[[str], bool]) -> tuple[str, list[Change]]:
    """Правила таймера на одном слайде. has_sound(имя фигуры) — есть ли у медиа звук в файле."""
    sl = _Slide(xml, has_sound)
    if not sl.timers:
        return xml, []
    lines = []
    for t in sl.timers:
        plays = _plays(sl.root)
        mine = next((p for p in plays if p.sid == t), None)
        if not mine or mine.group != 0 or not mine.auto or any(sl.loud(p) and p.group == 0 for p in plays):
            continue
        target = next((p for p in plays if sl.loud(p) and p.group > 0), None)
        if target:
            _move(mine.effect, target)
            lines.append(Change(sl.names[t], "start", f"таймер «{sl.names[t]}» запускается сам до клика, а «{sl.names[target.sid]}» — по клику",
                                f"таймер «{sl.names[t]}» запускался сам до клика — теперь вместе с «{sl.names[target.sid]}»"))

    plays = _plays(sl.root)
    for t in sl.timers:
        mine = next((p for p in plays if p.sid == t), None)
        if not mine or t not in sl.nodes:
            continue
        together = sl.together(mine, plays)
        if sl.muted(t) and not together:
            sl.nodes[t].attrib.pop("mute", None)
            if sl.nodes[t].get("vol") == "0":
                sl.nodes[t].set("vol", LOUD)
            lines.append(Change(sl.names[t], "silent", f"таймер «{sl.names[t]}» идёт один, а звук у него выключен",
                                f"таймер «{sl.names[t]}» идёт один — включён звук"))
        elif not sl.muted(t) and together:
            sl.nodes[t].set("mute", "1")
            lines.append(Change(sl.names[t], "loud", f"таймер «{sl.names[t]}» звучит одновременно с «{sl.names[together[0].sid]}»",
                                f"таймер «{sl.names[t]}» идёт вместе с «{sl.names[together[0].sid]}» — выключен звук"))
    return (sl.xml(), lines) if lines else (xml, [])


IDLE = "не запускается ни кликом, ни сам"
SILENT = "выключен звук, а вместе ничего не звучит"


def media_slide_problems(xml: str, has_sound: Callable[[str], bool]) -> list[tuple[str, str]]:
    """(имя медиа, IDLE | SILENT) для медиа слайда, кроме таймеров. Песня с беззвучным видео под ней — правильно."""
    sl = _Slide(xml, has_sound)
    started = {t.get("spid") for cmd in sl.root.iter(f"{P}cmd") for t in cmd.iter(f"{P}spTgt")}
    plays, out = _plays(sl.root), []
    for sid, name in sl.names.items():
        if sid in sl.timers:
            continue
        mine = next((p for p in plays if p.sid == sid), None)
        if sid not in started:
            out.append((name, IDLE))
        elif mine and sl.muted(sid) and has_sound(name) and not sl.together(mine, plays):
            out.append((name, SILENT))
    return out


def shape_sound(deck: Deck, part: str, name: str) -> bool:
    try:
        return media_has_sound(deck, shape_media(deck, part, name))
    except LookupError:
        return True               # файла не нашли — считаем, что звучит: таймер тогда не трогаем зря


def timer_changes(deck: Deck, write: bool = False, skip: frozenset = frozenset()) -> list[tuple[int, Change]]:
    """(слайд, что не так) по всем слайдам с таймером. write=True — исправить в deck; слайды из skip не трогать."""
    out = []
    answers = {n for rnd in rounds(deck) for n in rnd.answers + rnd.inline_answers}   # там таймер лишний: не чинить, а убрать
    for n, part in enumerate(deck.slide_order(), 1):
        xml = deck.text(part)
        if "<a:videoFile" not in xml or n in skip or n in answers:
            continue
        new, changes = fix_slide(xml, lambda name, part=part: shape_sound(deck, part, name))
        if changes and write:
            deck.write(part, new)
        out += [(n, c) for c in changes]
    return out
