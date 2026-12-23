"""Текст отчёта проверки — его читает Claude и пересказывает редактору."""

from __future__ import annotations

from .acks import base_stem
from .finding import MINOR, SEVERITIES, SEVERITY_NAMES
from .package import KIND_NAMES


def ru_date(iso: str) -> str:
    """«2026-12-11» → «11.12.2026»."""
    parts = iso.split("-")
    return ".".join(reversed(parts)) if len(parts) == 3 else iso


def plural(n: int, one: str, few: str, many: str) -> str:
    """41 пара, 42 пары, 45 пар."""
    if n % 10 == 1 and n % 100 != 11:
        return one
    return few if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) else many


def key_summary(pkg, findings: list, pairs: int) -> str:
    """Итог сверки с файлом ответов одной строкой; пусто — сверки не было."""
    if not pkg.answers_docx or not pkg.readable:
        return ""
    wrong = sum(f.check == "answer_key" and f.severity != MINOR for f in findings)
    if not pairs:
        return ("Вопросы и ответы: строки файла ответов не сопоставились со слайдами — сверка не сделана, "
                "пары нужно прочитать (команда pairs).")
    checked = (f"{pairs} {plural(pairs, 'пара', 'пары', 'пар')} "
               f"{plural(pairs, 'сверена', 'сверены', 'сверено')} с файлом ответов")
    if not wrong:
        return f"Вопросы и ответы: расхождений нет ({checked})."
    return f"Вопросы и ответы: расхождений с файлом ответов — {wrong} ({checked})."


def render(pkg, open_: list, confirmed: list, warnings: list, version_note: str, rules_date: str,
           pairs: int = 0, version: str = "") -> str:
    kind = KIND_NAMES.get(pkg.kind) or ("не распознан — проверено только общее для всех типов; "
                                        "тип можно указать: --kind classic | themed | music | final")
    lines = [version_note] if version_note else []
    lines.append(f"Пакет {base_stem(pkg.path)} · тип: {kind} · правила от {ru_date(rules_date)}"
                 + (f", версия {version}" if version else ""))
    lines += [f"! {w}" for w in warnings]
    if pkg.rounds and not pkg.readable:
        lines.append("! вопросы этого типа игры не читаются — проверены только служебные слайды")
    number = 0
    for severity in SEVERITIES:
        group = [f for f in open_ if f.severity == severity]
        if not group:
            continue
        lines += ["", f"{SEVERITY_NAMES[severity]} ({len(group)})"]
        for f in group:
            number += 1
            fix = f"  (можно починить: {f.fix})" if f.fix else ""
            lines.append(f"{number:2}. {f.text}  [{f.key}]{fix}")
    lines.append("")
    if not open_:
        lines.append("Находок нет.")
    if confirmed:
        lines.append(f"Подтверждено редактором: {len(confirmed)} — в находки не входит.")
    summary = key_summary(pkg, open_ + confirmed, pairs)
    if summary:
        lines.append(summary)
    return "\n".join(lines).rstrip() + "\n"
