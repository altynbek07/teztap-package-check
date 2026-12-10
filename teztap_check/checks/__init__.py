"""Проверки пакета. У каждой — run(pkg, rules) -> list[Finding]; ALL — порядок запуска."""

from __future__ import annotations

from . import (answer_key, ending, highlights, labels, media, promo, repeat, repeat_promise, required, round_titles,
               scripts, skeleton, template_diff, timers, title)

ALL = [skeleton, required, ending, repeat_promise, repeat, answer_key, highlights, timers, media, labels,
       round_titles, scripts, title, promo]


def run_all(pkg, rules, previous_folder=None) -> list:
    """Все проверки; previous_folder — папка с прошлыми пакетами для сравнения шаблона (необязательно)."""
    out = []
    for check in ALL:
        out += check.run(pkg, rules)
    return out + template_diff.run(pkg, rules, template_diff.previous_package(pkg, previous_folder))
