"""Концовка: своего ли типа (лиги у классики, места у остальных) и из актуального ли шаблона —
у «живого» слайда лиги или места есть интрига (видео, клики) и музыка выхода."""

from __future__ import annotations

from ..finding import Finding
from ..reading import slide_stats, spans
from .required import ending_start, find_marker, slide_texts

CHECK = "ending"


def weak(stats, full: dict) -> bool:
    return any(getattr(stats, key) < need for key, need in full.items())


def run(pkg, rules) -> list:
    if not rules.ending:
        return []
    texts, start, out = slide_texts(pkg), ending_start(pkg), []
    foreign = sorted({n for m in rules.foreign_ending for n in find_marker(texts, m, start)})
    if foreign:
        own = ", ".join(e.name for e in rules.ending)
        out.append(Finding(CHECK, rules.sev(CHECK), f"Концовка не своего типа: слайды {spans(foreign)} — у типа "
                           f"«{rules.kind_name}» в конце должны быть {own}", tuple(foreign), "не своего типа"))
    old = [(n, e.name) for e in rules.ending for n in find_marker(texts, e.marker, start)
           if weak(slide_stats(pkg.deck, pkg.order[n - 1]), rules.full_slide)]
    if old:
        slides = sorted({n for n, _ in old})
        names = ", ".join(dict.fromkeys(name for _, name in sorted(old)))
        out.append(Finding(CHECK, rules.sev(CHECK), f"Слайды {spans(slides)} ({names}) — из старого шаблона: "
                           f"нет интриги и музыки выхода", tuple(slides), "старый шаблон"))
    return out
