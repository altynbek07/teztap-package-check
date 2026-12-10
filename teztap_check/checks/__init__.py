"""Проверки пакета. У каждой — run(pkg, rules) -> list[Finding]; ALL — порядок запуска."""

from __future__ import annotations

from . import answer_key, highlights, labels, media, repeat, round_titles, timers

ALL = [repeat, answer_key, highlights, timers, media, labels, round_titles]


def run_all(pkg, rules) -> list:
    out = []
    for check in ALL:
        out += check.run(pkg, rules)
    return out
