"""Надписи раунда на слайдах: «6-КЕЗЕҢ» во II раунде, заставка чужого раунда."""

from __future__ import annotations

from ..finding import Finding
from ..reading import label, shapes, spans

CHECK = "labels"


def whole_block(numbers: list, rnd) -> bool:
    """Чужая надпись больше чем на трети слайдов раунда — это не опечатка, а пропавшая заставка раунда:
    слайды соседнего раунда попали в этот. Такие надписи правильные, чинить их нельзя."""
    return len(numbers) * 3 > len(rnd.slides)


def wrong_labels(xml_of, rounds: list) -> list:
    """(раунд, надпись, слайды, целый блок?) — слайды раунда с надписью не своего раунда. xml_of(слайд) → XML."""
    out = []
    for rnd in rounds:
        wrong: dict = {}
        for n in rnd.slides:
            got = label(shapes(xml_of(n)))
            if got != rnd.number:
                wrong.setdefault(got, []).append(n)
        out += [(rnd, got, sorted(numbers), whole_block(numbers, rnd)) for got, numbers in wrong.items()]
    return out


def run(pkg, rules) -> list:
    sev = rules.sev(CHECK)
    out = []
    for rnd, got, numbers, whole in wrong_labels(pkg.xml, pkg.rounds):
        text = f"{rnd.number}-й раунд: на слайдах {spans(numbers)} надпись «{got}-КЕЗЕҢ»"
        if whole:
            text += f" — похоже, пропала заставка {got}-го раунда («… КЕЗЕҢ …»): надписи верные, нужна заставка"
        out.append(Finding(CHECK, sev, text, tuple(numbers), f"{rnd.number}:{got}-кезең", fix=None if whole else "labels"))
    out += [Finding(CHECK, sev, text, (n,), "заставка") for n, text in pkg.notes]
    return out
