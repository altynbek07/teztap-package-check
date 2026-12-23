"""Ответ на слайде против файла ответов (.docx): не сходится, нет строки, лишняя строка."""

from __future__ import annotations

from ..answers import docx_problems, read_docx
from ..finding import MINOR, Finding
from ..reading import slide_height

CHECK = "answer_key"


def compare(pkg) -> tuple:
    """(расхождения, сколько пар сверено). Файла ответов нет или вопросы не читаются — ([], 0)."""
    written = read_docx(pkg.answers_docx) if pkg.readable else {}
    if not written:
        return [], 0
    height, problems, pairs = slide_height(pkg.deck), [], 0
    for rnd in pkg.rounds:
        found, count = docx_problems(pkg.xml, rnd, written.get(rnd.number, []), height)
        problems += found
        pairs += count
    return problems, pairs


def run(pkg, rules) -> list:
    # «сверить глазами» — не ошибка пакета, а место, где проверка не уверена: мелочь, чтобы не шуметь
    return [Finding(CHECK, MINOR if p.look else rules.sev(CHECK), p.text, p.slides, p.detail)
            for p in compare(pkg)[0]]
