"""Каркас типа игры: число раундов и вопросов в каждом. Считаем по номерам вопросов, а не по слайдам:
вопрос или ответ может занимать два слайда.

Число вопросов раунда сверяется и с его заставкой («сұрақ / 10»). У музыкальной игры раунды бывают разной длины
(правило rounds_from_slide): там число вопросов берётся с заставки раунда, а схема типа — только когда заставка молчит."""

from __future__ import annotations

import re

from ..finding import CRITICAL, Finding
from ..reading import norm, question_count, round_intros, visible_text

CHECK = "skeleton"


DECLARED = re.compile(r"сұрақ\s*/\s*(\d{1,2})\b")


def declared(pkg, rnd) -> "tuple[int | None, int]":
    """Сколько вопросов обещает заставка раунда («сұрақ / 10 / секунд / 30»): (число | None, слайд)."""
    end = min(rnd.slides) if rnd.slides else rnd.intro + 3
    for n in range(rnd.intro, min(end, len(pkg.order) + 1)):
        m = DECLARED.search(norm(visible_text(pkg.deck, pkg.order[n - 1])))
        if m:
            return int(m.group(1)), n
    return None, rnd.intro


def run(pkg, rules) -> list:
    if not rules.rounds:
        return []
    if not pkg.rounds:
        return [Finding(CHECK, CRITICAL, "В презентации не нашёл ни одного раунда: нет заставок «I КЕЗЕҢ …», "
                        "«II КЕЗЕҢ …» — вопросы и ответы не проверены", (), "нет раундов")]
    if not pkg.readable:                               # раунды есть, вопросы не читаются («мем») — считать нечего
        return []
    sev, want, out = rules.rounds_severity, rules.rounds, []
    usual = f" (у типа «{rules.kind_name}» обычно {' / '.join(str(n) for n in want)})"
    if len(pkg.rounds) != len(want):
        out.append(Finding(CHECK, sev, f"Раундов {len(pkg.rounds)}, должно быть {len(want)}{usual}", (), "раунды"))
    names = {number: norm(name) for _, number, name in round_intros(pkg.deck)}
    empty = sum(1 for rnd in pkg.rounds if not rnd.questions)
    for rnd, need in zip(pkg.rounds, want):
        variant = next((v for v in rules.round_variants if v["marker"] in names.get(rnd.number, "")), {})
        got = question_count(pkg.xml, rnd.questions)
        if not got and empty * 2 > len(pkg.rounds):   # вопросы не читаются в большинстве раундов («мем») — не ошибка
            continue
        if not got:                                # в других раундах вопросы есть, а в этом ни одного
            out.append(Finding(CHECK, CRITICAL, f"{rnd.number}-й раунд: после заставки (слайд {rnd.intro}) нет "
                               f"вопросов — пропали слайды или на них нет надписи «{rnd.number}-КЕЗЕҢ»",
                               (rnd.intro,), f"{rnd.number}:пусто"))
            continue
        said, where = declared(pkg, rnd)
        if said and (rules.rounds_from_slide or got == need) and got != said:
            out.append(Finding(CHECK, sev, f"{rnd.number}-й раунд: вопросов {got}, а заставка раунда обещает {said} "
                               f"(слайд {where})", (where,), f"{rnd.number}:заставка"))
        elif got != need and not (rules.rounds_from_slide and said):
            out.append(Finding(CHECK, sev, f"{rnd.number}-й раунд: вопросов {got}, должно быть {need}{usual}",
                               (rnd.intro,), f"{rnd.number}:вопросы"))
        answers = len(rnd.answers)                 # по слайдам: ответ на двух слайдах — не ошибка, меньше — ошибка
        if answers < got and not variant.get("answers_inside"):
            out.append(Finding(CHECK, sev, f"{rnd.number}-й раунд: вопросов {got}, а слайдов ответов {answers} — "
                               f"ответ пропущен или на его слайде нет надписи «{rnd.number}-КЕЗЕҢ»",
                               tuple(rnd.answers[:1]), f"{rnd.number}:ответы"))
    return out
