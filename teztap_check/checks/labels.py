"""Надписи раунда на слайдах: «6-КЕЗЕҢ» во II раунде, заставка чужого раунда."""

from __future__ import annotations

from ..finding import Finding
from ..reading import label, shapes, spans

CHECK = "labels"


def wrong_labels(pkg) -> list:
    """(раунд, надпись, слайды) — слайды раунда с надписью не своего раунда."""
    out = []
    for rnd in pkg.rounds:
        wrong: dict = {}
        for n in rnd.slides:
            got = label(shapes(pkg.xml(n)))
            if got != rnd.number:
                wrong.setdefault(got, []).append(n)
        out += [(rnd.number, got, sorted(numbers)) for got, numbers in wrong.items()]
    return out


def run(pkg, rules) -> list:
    sev = rules.sev(CHECK)
    out = [Finding(CHECK, sev, f"{r}-й раунд: на слайдах {spans(numbers)} надпись «{got}-КЕЗЕҢ»",
                   tuple(numbers), f"{r}:{got}-кезең", fix="labels") for r, got, numbers in wrong_labels(pkg)]
    out += [Finding(CHECK, sev, text, (n,), "заставка") for n, text in pkg.notes]
    return out
