"""Служебные слайды пакета против прошлого пакета того же типа — подсказка «что изменилось в шаблоне».

Вопросы, повтор и ответы у каждой игры свои — их не сравниваем; остальное сравнивается по тексту без цифр,
слайды без текста — по медиафайлам (CRC-32 из индекса архива). Ошибку, которая переезжает из пакета в пакет,
сравнение не ловит — для этого правила по типу игры."""

from __future__ import annotations

import re
from pathlib import Path

from ..finding import Finding
from ..package import detect_kind, load
from ..reading import shapes
from .required import slide_texts

CHECK = "template_diff"
CHANGED = 0.5          # похожих слов не меньше половины — тот же слайд, но переписан
ROUND_THEME = re.compile(r"^\d*\s*-?\s*кезең\s*тақырыбы", re.I)   # тема раунда раскрывается после ответов — своя в каждой игре


def previous_package(pkg, folder: "Path | None") -> "Path | None":
    """Пакет того же типа с наибольшим номером меньше нашего — в папке или её подпапках."""
    if not folder or not Path(folder).is_dir() or pkg.number is None:
        return None
    older = []
    for p in Path(folder).rglob("*.pptx"):
        if p.name.startswith(("~$", ".")):
            continue
        kind, number = detect_kind(p.name)
        if kind is None:
            kind, number = detect_kind(p.parent.name + "_")
        if kind == pkg.kind and number is not None and number < pkg.number:
            older.append((number, p.stat().st_mtime, p))
    return max(older)[2] if older else None


PARTNERS = "серіктестеріміз"
SERVICE = ("тапсырыс беруді", "ойын барысы", "сұрақты тыңдаңыз", "мұқият болыңыз")
LOOK_BACK = 15                                         # сколько пакетов смотреть в поисках слайда-донора


def donor(pkg, folder: "Path | None", marker: str) -> str:
    """«TT_259, слайд 98» — самый свежий другой пакет того же типа, где есть слайд с marker; нет — пусто."""
    if not folder or not Path(folder).is_dir():
        return ""
    packs = []
    for p in Path(folder).rglob("*.pptx"):
        if p.name.startswith(("~$", ".")) or p.resolve() == Path(pkg.path).resolve():
            continue
        kind, number = detect_kind(p.name)
        if kind is None:
            kind, number = detect_kind(p.parent.name + "_")
        if kind == pkg.kind and number is not None and number != pkg.number:
            packs.append((number, p.stat().st_mtime, p))
    for number, _, path in sorted(packs, reverse=True)[:LOOK_BACK]:
        try:
            with load(path) as other:
                hit = next((n for n, text in enumerate(slide_texts(other), 1) if marker in text), None)
        except Exception:                                # noqa: BLE001 — битый чужой пакет не мешает проверке
            continue
        if hit:
            return f"TT_{number}, слайд {hit}"
    return ""


def service_slides(pkg) -> list:
    """(номер слайда, ключ, как показать) для слайдов вне вопросов, повтора и ответов."""
    out, skip = [], {n for r in pkg.rounds for n in r.slides}
    texts = slide_texts(pkg)                           # слайды партнёров после «Серіктестеріміз» свои у каждой игры
    start = next((n for n, text in enumerate(texts, 1) if PARTNERS in text), None)
    if start and pkg.rounds:                           # блок партнёров — до следующего служебного слайда
        end = next((n for n in range(start + 1, pkg.rounds[0].intro) if any(m in texts[n - 1] for m in SERVICE)),
                   pkg.rounds[0].intro)
        skip |= set(range(start + 1, end))
    for n, part in enumerate(pkg.order, 1):
        if n in skip:
            continue
        text = " / ".join(" ".join(s.text.split()) for s in shapes(pkg.deck.text(part)) if s.text.strip())
        if ROUND_THEME.match(text):
            continue
        if re.sub(r"[\W\d_]+", "", text):
            out.append((n, re.sub(r"[\W\d_]+", " ", text.lower()).strip(), text[:60]))
            continue
        rels = pkg.deck.rel_targets(part)
        crcs = set()
        for target in rels.values():
            if "/media/" in target:
                try:
                    crcs.add(f"{pkg.deck.checksum(target)[1]:08x}")
                except KeyError:
                    pass
        if crcs:
            names = sorted(t.rsplit("/", 1)[-1] for t in rels.values() if "/media/" in t)
            out.append((n, "медиа " + " ".join(sorted(crcs)), "без текста: " + ", ".join(names)[:50]))
    return out


def _close(a: str, b: str) -> float:
    wa, wb = set(a.split()), set(b.split())
    return 2 * len(wa & wb) / ((len(wa) + len(wb)) or 1)


def run(pkg, rules, previous: "Path | None" = None) -> list:
    if not previous:
        return []
    with load(previous) as old:
        theirs, old_texts, old_number = service_slides(old), slide_texts(old), old.number
    mine, sev = service_slides(pkg), rules.sev(CHECK)
    old_keys, new_keys = {k for _, k, _ in theirs}, {k for _, k, _ in mine}
    out, matched = [], set()
    for n, key, show in mine:
        if key in old_keys:
            continue
        best = max(((_close(key, k), k) for _, k, _ in theirs if k not in new_keys and not k.startswith("медиа")),
                   default=(0, ""))
        if not key.startswith("медиа") and best[0] >= CHANGED:
            matched.add(best[1])
            plus, minus = set(key.split()) - set(best[1].split()), set(best[1].split()) - set(key.split())
            what = ", ".join([f"+{w}" for w in sorted(plus)[:4]] + [f"−{w}" for w in sorted(minus)[:4]])
            out.append(Finding(CHECK, sev, f"против TT_{old_number}: слайд {n} «{show}» переписан: "
                               f"{what or 'другие цифры'}", (n,), f"переписан:{key[:40]}"))
        elif not key.startswith("медиа"):              # новый слайд из одного видео — ролик города или партнёра, не шаблон
            out.append(Finding(CHECK, sev, f"против TT_{old_number}: новый слайд {n} «{show}»", (n,),
                               f"новый:{key[:40]}"))
    needed = [r.marker for r in rules.required + rules.ending]
    for n, key, show in theirs:
        if key in new_keys or key in matched:
            continue
        donor = f" — взять из TT_{old_number}, слайд {n}" if any(m in old_texts[n - 1] for m in needed) else ""
        out.append(Finding(CHECK, sev, f"против TT_{old_number}: пропал слайд «{show}» (был {n}-м){donor}", (),
                           f"пропал:{key[:40]}"))
    return list({f.key: f for f in out}.values())      # одинаковые слайды (два промо-ролика) — одной строкой
