"""Повтор и ответы против вопросов: пропущен, лишний, дважды, переписан; порядок ответов."""

from __future__ import annotations

from ..answers import Problem, answer_order_problems, bag, repeat_problems, snippet
from ..finding import Finding

CHECK = "repeat"


def run(pkg, rules) -> list:
    if not pkg.readable:
        return []
    problems = []
    for rnd in pkg.rounds:
        q_bags = [bag(pkg.xml(n)) for n in rnd.questions]
        if rnd.repeat_mark and not rnd.repeats:
            problems.append(Problem(f"{rnd.number}-й раунд: после слайда «СҰРАҚТАРДЫ ҚАЙТАЛАУ» (слайд {rnd.repeat_mark}) "
                                    f"нет слайдов повтора", (rnd.repeat_mark,), f"{rnd.number}:повтор пуст"))
        if rnd.repeats:
            r_xml = {n: pkg.xml(n) for n in rnd.repeats}
            problems += repeat_problems(rnd, q_bags, [bag(x) for x in r_xml.values()],
                                        {n: snippet(x) for n, x in r_xml.items()})
        problems += answer_order_problems(rnd, q_bags, [bag(pkg.xml(n)) for n in rnd.answers])
    return [Finding(CHECK, rules.sev(CHECK), p.text, p.slides, p.detail) for p in problems]
