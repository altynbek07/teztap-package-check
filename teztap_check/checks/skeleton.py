"""Каркас типа игры: число раундов и вопросов в каждом. Считаем по номерам вопросов, а не по слайдам:
вопрос или ответ может занимать два слайда."""

from __future__ import annotations

from ..finding import Finding
from ..reading import norm, question_count, round_intros

CHECK = "skeleton"


def run(pkg, rules) -> list:
    if not rules.rounds or not pkg.readable:
        return []
    sev, want, out = rules.rounds_severity, rules.rounds, []
    usual = f" (у типа «{rules.kind_name}» обычно {' / '.join(str(n) for n in want)})"
    if len(pkg.rounds) != len(want):
        out.append(Finding(CHECK, sev, f"Раундов {len(pkg.rounds)}, должно быть {len(want)}{usual}", (), "раунды"))
    names = {number: norm(name) for _, number, name in round_intros(pkg.deck)}
    for rnd, need in zip(pkg.rounds, want):
        variant = next((v for v in rules.round_variants if v["marker"] in names.get(rnd.number, "")), {})
        need = variant.get("questions", need)
        got = question_count(pkg.xml, rnd.questions)
        if not got:                                # вопросы раунда не читаются («мем») — считать нечего
            continue
        if got != need:
            out.append(Finding(CHECK, sev, f"{rnd.number}-й раунд: вопросов {got}, должно быть {need}{usual}",
                               (rnd.intro,), f"{rnd.number}:вопросы"))
        answers = len(rnd.answers)                 # по слайдам: ответ на двух слайдах — не ошибка, меньше — ошибка
        if answers < got and not variant.get("answers_inside"):
            out.append(Finding(CHECK, sev, f"{rnd.number}-й раунд: вопросов {got}, а слайдов ответов {answers} — "
                               f"ответ пропущен или на его слайде нет надписи «{rnd.number}-КЕЗЕҢ»",
                               tuple(rnd.answers[:1]), f"{rnd.number}:ответы"))
    return out
