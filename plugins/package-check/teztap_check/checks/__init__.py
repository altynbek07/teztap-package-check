"""Проверки пакета. У каждой — run(pkg, rules) -> list[Finding]; ALL — порядок запуска."""

from __future__ import annotations

import dataclasses

from ..finding import IMPORTANT, Finding
from . import (answer_key, blanks, ending, highlights, labels, logos, media, overlays, promo, repeat, repeat_promise,
               required, round_titles, scripts, skeleton, submit_timer, template_diff, timers, title)

ALL = [skeleton, required, ending, repeat_promise, repeat, submit_timer, answer_key, blanks, highlights, timers, media,
       labels, round_titles, scripts, title, overlays, promo, logos]


def run_all(pkg, rules, previous_folder=None) -> list:
    """Все проверки; previous_folder — папка с прошлыми пакетами для сравнения шаблона (необязательно).
    Сбой одной проверки на непривычном пакете не должен стоить редактору всего отчёта."""
    runs = [(check.CHECK, lambda check=check: check.run(pkg, rules)) for check in ALL]
    runs.append((template_diff.CHECK, lambda: template_diff.run(
        pkg, rules, template_diff.previous_package(pkg, previous_folder))))
    out = []
    for name, run in runs:
        try:
            out += run()
        except Exception as error:                      # noqa: BLE001 — любая ошибка проверки уходит в отчёт
            out.append(Finding(name, IMPORTANT, f"Проверка «{name}» не выполнилась (ошибка плагина: "
                               f"{type(error).__name__}: {error}) — остальное проверено; сообщите автору плагина",
                               (), "сбой"))
    if previous_folder:                                # нет обязательного слайда — подсказать, откуда его взять
        for i, f in enumerate(out):
            if f.check == "required" and f.text.startswith("Нет слайда"):
                source = template_diff.donor(pkg, previous_folder, f.detail)
                if source:
                    out[i] = dataclasses.replace(f, text=f"{f.text} — взять из {source}")
    return out
