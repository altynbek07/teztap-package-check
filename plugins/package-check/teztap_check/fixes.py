"""Починки, которые плагин делает сам: надписи раундов, выделение ответа на слайде вопроса, таймеры, номер и дата
на титульнике, надпись поверх слова — на своё слово; по слову редактора — вопрос со своего слайда на слайд повтора.

Исходный файл не меняется никогда: исправления пишутся в копию «<имя> түзетілді.pptx» рядом, после записи копия
проверяется на целостность архива."""

from __future__ import annotations

import copy
import re
from pathlib import Path

from lxml import etree

from .acks import base_stem
from .checks import blanks
from .checks.highlights import lit
from .checks.labels import wrong_labels
from .checks.overlays import misplaced
from .checks.title import file_date, title_slide
from .deck import Deck
from .finding import FIXES
from .package import detect_kind, load
from .reading import A, LABEL, P, R, highlighted, question_id, rounds, spans
from .timers import _Slide, timer_changes


def fix_round_labels(deck: Deck, skip: frozenset = frozenset()) -> list[str]:
    """Надпись «N-КЕЗЕҢ» не своего раунда → номер раунда. Меняется только цифра в первом куске текста надписи.
    Целый блок с чужой надписью (пропала заставка раунда) не трогается: там надписи верные."""
    order, fixed = deck.slide_order(), []
    for rnd, got, numbers, whole in wrong_labels(lambda n: deck.text(order[n - 1]), rounds(deck)):
        numbers = [n for n in numbers if n not in skip]
        if whole or got is None or not numbers:
            continue

        def fix(sp: re.Match) -> str:
            body = sp.group(0)
            text = "".join(re.findall(r"<a:t>([^<]*)</a:t>", body)).replace(" ", "")
            if not LABEL.fullmatch(text):
                return body
            return re.sub(rf"(<a:t>\s*){got}", rf"\g<1>{rnd.number}", body, count=1)

        for n in numbers:
            part = order[n - 1]
            deck.write(part, re.sub(r"<p:sp\b.*?</p:sp>", fix, deck.text(part), flags=re.S))
        fixed.append(f"{rnd.number}-й раунд, слайды {spans(numbers)}: «{got}-КЕЗЕҢ» → «{rnd.number}-КЕЗЕҢ»")
    return fixed


def drop_answer_highlights(deck: Deck, skip: frozenset = frozenset()) -> list[str]:
    """Выделение анимацией (presetClass="emph") на слайде вопроса или повтора выдаёт ответ до показа — убрать.
    Удаляется сам эффект, опустевшие группы кликов — за ним; остальная анимация слайда (звук, появления) остаётся."""
    order, gone = deck.slide_order(), []
    for rnd in rounds(deck):
        for n in rnd.questions + rnd.repeats:
            part = order[n - 1]
            xml = deck.text(part)
            if n in skip or not highlighted(xml):
                continue
            shown = lit(xml)
            root = etree.fromstring(xml.encode())
            for ctn in [c for c in root.iter(f"{P}cTn") if c.get("presetClass") == "emph"]:
                _drop_effect(ctn.getparent())                # p:par эффекта
            animated = {t.get("spid") for t in root.iter(f"{P}spTgt")}
            for bld in list(root.iter(f"{P}bldP")):
                if bld.get("spid") not in animated:
                    bld.getparent().remove(bld)
            deck.write(part, _dump(root))
            gone.append(f"слайд {n} ({rnd.number}-й раунд): «{' / '.join(shown)}»")
    return gone


def _drop_effect(par) -> None:
    """Убрать эффект анимации (p:par) и опустевшие группы кликов над ним; остальная анимация слайда остаётся."""
    node = par
    while node is not None and node.tag == f"{P}par":
        holder = node.getparent()                    # p:childTnLst
        holder.remove(node)
        if len(holder) or holder.getparent().get("nodeType") == "mainSeq":
            break
        node = holder.getparent().getparent()        # cTn → p:par группы


def drop_answer_timers(deck: Deck, skip: frozenset = frozenset()) -> list[str]:
    """Таймер на слайде ответа остался от слайда вопроса — убрать фигуру таймера и её анимацию.
    Файл видео в архиве остаётся: им пользуются слайды вопросов."""
    order, gone = deck.slide_order(), []
    answers = sorted({n for rnd in rounds(deck) for n in rnd.answers + rnd.inline_answers} - set(skip))
    for n in answers:
        part = order[n - 1]
        xml = deck.text(part)
        if "<a:videoFile" not in xml:
            continue
        slide = _Slide(xml, lambda name: True)
        if not slide.timers:
            continue
        root = etree.fromstring(xml.encode())
        for sid in slide.timers:
            for pic in [x for x in root.iter(f"{P}pic") if x.find(f"{P}nvPicPr/{P}cNvPr").get("id") == sid]:
                pic.getparent().remove(pic)
            for target in [x for x in root.iter(f"{P}spTgt") if x.get("spid") == sid]:
                owner = next((x for x in target.iterancestors() if x.tag in (f"{P}video", f"{P}audio", f"{P}par")), None)
                if owner is None or owner.getparent() is None:
                    continue
                if owner.tag == f"{P}par":
                    _drop_effect(owner)
                else:
                    owner.getparent().remove(owner)
            for bld in [x for x in root.iter() if x.tag.startswith(P + "bld") and x.get("spid") == sid]:
                bld.getparent().remove(bld)
            gone.append(f"слайд {n}: убран таймер «{slide.names.get(sid, 'таймер')}»")
        deck.write(part, _dump(root))
    return gone


def move_overlays(deck: Deck, skip: frozenset = frozenset()) -> list[str]:
    """Надпись поверх текста не на своём слове → копия текста под ней, на том же месте, где видно только это слово
    в цвете надписи. Такая копия ложится на текст точно при любом шрифте и кернинге; анимация надписи остаётся."""
    order, done = deck.slide_order(), []
    for n, part in enumerate(order, 1):
        xml = deck.text(part)
        misses = [] if n in skip or xml.count("<a:t>") < 2 else misplaced(xml)
        if not misses:
            continue
        root = etree.fromstring(xml.encode())
        by_id = {sp.find(f"{P}nvSpPr/{P}cNvPr").get("id"): sp for sp in root.iter(f"{P}sp")}
        for miss in misses:
            top, base = by_id[miss.sid], by_id[miss.base]
            fill = _text_fill(top)
            if fill is None:
                done.append(f"слайд {n}: «{miss.word}» — цвет надписи не найден, поставить вручную")
                continue
            body = copy.deepcopy(base.find(f"{P}txBody"))
            _show_only(body, miss.para, miss.offset, len(miss.word), fill)
            top.replace(top.find(f"{P}txBody"), body)
            xfrm = top.find(f"{P}spPr/{A}xfrm")
            xfrm.getparent().replace(xfrm, copy.deepcopy(base.find(f"{P}spPr/{A}xfrm")))
            done.append(f"слайд {n}: «{miss.word}» — точно на своём слове")
        deck.write(part, _dump(root))
    return done


TEXT_FILLS = ("noFill", "solidFill", "gradFill", "blipFill", "pattFill", "grpFill")


def _text_fill(sp):
    """Заливка букв надписи (её цвет) — из первого куска текста или стиля надписи; None — не задана."""
    holders = [r.find(f"{A}rPr") for r in sp.iter(f"{A}r")] + list(sp.iter(f"{A}defRPr"))
    for rpr in holders:
        for el in [] if rpr is None else rpr:
            if etree.QName(el).localname in TEXT_FILLS[1:]:
                return el
    return None


def _show_only(body, para: int, offset: int, length: int, fill) -> None:
    """В тексте фигуры видны только буквы [offset, offset + length) абзаца para — с заливкой fill, остальные
    прозрачные. Куски текста на границах слова делятся."""
    for pi, p in enumerate(body.findall(f"{A}p")):
        lo, hi = (offset, offset + length) if pi == para else (-1, -1)
        pos = 0
        for el in list(p):
            tag = etree.QName(el).localname
            if tag == "br":
                pos += 1
            elif tag == "fld":                       # поле не делится: задето словом — видно целиком
                size = len("".join(x.text or "" for x in el.iter(f"{A}t")))
                _paint(el, fill if pos < hi and lo < pos + size else None)
                pos += size
            elif tag == "r":
                text = el.find(f"{A}t").text or ""
                a, b = max(lo - pos, 0), min(hi - pos, len(text))
                pieces = [(text[:a], False), (text[a:b], True), (text[b:], False)] if a < b else [(text, False)]
                at = p.index(el)
                p.remove(el)
                for k, (piece, shown) in enumerate(x for x in pieces if x[0]):
                    run = copy.deepcopy(el)
                    run.find(f"{A}t").text = piece
                    _paint(run, fill if shown else None)
                    p.insert(at + k, run)
                pos += len(text)


def _paint(run, fill) -> None:
    """Заливка букв куска текста: копия fill или прозрачные (тогда и без обводки, тени, свечения, подсветки)."""
    rpr = run.find(f"{A}rPr")
    if rpr is None:
        rpr = etree.Element(f"{A}rPr")
        run.insert(0, rpr)
    drop = TEXT_FILLS + (() if fill is not None else ("ln", "effectLst", "effectDag", "highlight"))
    for el in [x for x in rpr if etree.QName(x).localname in drop]:
        rpr.remove(el)
    ln = rpr.find(f"{A}ln")
    rpr.insert(0 if ln is None else rpr.index(ln) + 1,
               copy.deepcopy(fill) if fill is not None else etree.Element(f"{A}noFill"))


def fix_timers(deck: Deck, skip: frozenset = frozenset()) -> list[str]:
    return [f"слайд {n}: {change.done}" for n, change in timer_changes(deck, write=True, skip=skip)]


def _dump(root) -> str:
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True).decode()


def replace_span(texts: list, start: int, end: int, new: str) -> None:
    """Заменить символы [start, end) текста, разбитого на куски a:t: новое — в первый задетый кусок."""
    at, placed = 0, False
    for node in texts:
        text = node.text or ""
        lo, hi = max(start - at, 0), min(end - at, len(text))
        at += len(text)
        if lo < hi or (not placed and lo == hi == len(text) and at == start == end):
            node.text = text[:lo] + ("" if placed else new) + text[hi:]
            placed = True


def fix_title(deck: Deck, pptx: Path, skip: frozenset = frozenset()) -> list[str]:
    """Номер «№211» и дата на титульнике → номер и дата из имени файла (TT_259_…_101226). Только титульный слайд."""
    number, date = detect_kind(Path(pptx).name)[1], file_date(Path(pptx).name)
    n, fixed = title_slide(deck), []
    if number is None or n is None or n in skip:
        return fixed
    part = deck.slide_order()[n - 1]
    root = etree.fromstring(deck.text(part).encode())
    # Меняется первый номер и первая дата слайда — те же, что называет проверка; другой «№…» ниже (номер
    # договора, сезона) остаётся как есть.
    for pattern, want in ((r"№\s*(\d+)", str(number)), (r"()(\d{2}\.\d{2}\.\d{4})", date)):
        for par in root.iter(f"{A}p"):
            texts = list(par.iter(f"{A}t"))
            m = re.search(pattern, "".join(x.text or "" for x in texts))
            if not m:
                continue
            got = m.group(m.lastindex)
            if want and got != want:
                replace_span(texts, m.start(m.lastindex), m.end(m.lastindex), want)
                mark = "№" if m.lastindex == 1 else ""
                fixed.append(f"слайд {n}: {mark}{got} → {mark}{want}")
            break
    if fixed:
        deck.write(part, _dump(root))
    return fixed


def _text(sp) -> str:
    return "".join(x.text or "" for x in sp.iter(f"{A}t"))


def _blocks(root) -> "tuple[list, dict]":
    """Фигуры слайда вопроса: блоки текста вопроса и кружки номеров {цифра: фигура}."""
    content, circles = [], {}
    for sp in root.iter(f"{P}sp"):
        text = _text(sp).strip()
        if text.isdigit():
            circles[text] = sp
        elif text and not LABEL.fullmatch(text.replace(" ", "")):
            content.append(sp)
    return content, circles


def _pictures(deck: Deck, part: str, root) -> set:
    """Файлы картинок слайда (не видео и не звук)."""
    targets = deck.rel_targets(part)
    return {targets.get(blip.get(f"{R}embed"), blip.get(f"{R}embed")) for pic in root.iter(f"{P}pic")
            if not pic.findall(f".//{A}videoFile") and not pic.findall(f".//{A}audioFile")
            for blip in pic.iter(f"{A}blip")}


def fix_repeat(deck: Deck, r: int, q: int, slide: int) -> str:
    """Поставить вопрос q раунда r на слайд повтора slide: текст вопроса и ряд номеров — со слайда вопроса.
    Переносится только текст; сам вопрос не меняется. Неоднозначный случай — ValueError «вручную»."""
    rnd = next((x for x in rounds(deck) if x.number == r), None)
    if not rnd:
        raise ValueError(f"раунда {r} в пакете нет")
    if slide not in rnd.repeats:
        raise ValueError(f"слайд {slide} не из повтора {r}-го раунда (повтор — слайды {spans(rnd.repeats)})")
    order = deck.slide_order()
    ids = [question_id(deck.text(order[n - 1])) for n in rnd.questions]
    numbered = len(set(ids)) > 1                       # номера на слайдах разные — значит, им можно верить
    if not 1 <= q <= len(rnd.questions) or (numbered and ids != [(i,) for i in range(1, len(ids) + 1)]):
        raise ValueError(f"вопросы {r}-го раунда идут не подряд с первого (пропущен или стоит дважды) — "
                         f"какой слайд считать вопросом {q}, неясно; перенести вручную")
    source = rnd.questions[q - 1]
    src, dst = (etree.fromstring(deck.text(order[n - 1]).encode()) for n in (source, slide))
    (src_text, src_circles), (dst_text, dst_circles) = _blocks(src), _blocks(dst)
    if len(src_text) != 1 or len(dst_text) != 1:
        raise ValueError(f"на слайде {source if len(src_text) != 1 else slide} текст вопроса не одним блоком "
                         f"(варианты, пары, подписи) — перенести вручную")
    body = src_text[0].find(f"{P}txBody")
    if any(name.startswith(R) for el in body.iter() for name in el.attrib):
        raise ValueError(f"в тексте вопроса на слайде {source} есть ссылка — перенести вручную")
    if _pictures(deck, order[source - 1], src) != _pictures(deck, order[slide - 1], dst):
        raise ValueError(f"на слайде вопроса {source} и на слайде повтора {slide} разные картинки — "
                         f"текст без картинки переносить нельзя; скопировать слайд вручную")
    dst_text[0].replace(dst_text[0].find(f"{P}txBody"), copy.deepcopy(body))
    for digit, sp in dst_circles.items():              # жирность цифр в ряду номеров — как на слайде вопроса
        mine, theirs = sp.find(f"{P}txBody"), src_circles.get(digit)
        if mine is not None and theirs is not None and theirs.find(f"{P}txBody") is not None:
            sp.replace(mine, copy.deepcopy(theirs.find(f"{P}txBody")))
    deck.write(order[slide - 1], _dump(dst))
    return f"повтор {r}-го раунда — слайд {slide}: поставлен вопрос {q} (текст со слайда {source})."


BY_HAND = "поправьте вручную"


def _put_blank(root, b) -> bool:
    """Поставить пропуск b.want в надпись слайда с текстом b.text. Меняется одна фигура — та, чей текст целиком
    совпадает с надписью вопроса, и в ней один абзац с пропуском без переноса строки (a:br сдвигает места кусков).
    Что-то не так — False: слайд не трогаем."""
    changed = False
    for shape in root.iter(f"{P}sp"):
        pars = list(shape.iter(f"{A}p"))
        whole = " ".join(" ".join(blanks.line(par) for par in pars).split())
        if not blanks.has_blank(whole) or not blanks._same(whole, b.text):
            continue
        holed = [par for par in pars if "_" in blanks.line(par)]
        nodes = list(holed[0].iter(f"{A}t")) if len(holed) == 1 else []
        text = "".join(node.text or "" for node in nodes)
        if not nodes or text != blanks.line(holed[0]) or blanks.groups(text) != blanks.groups(b.text):
            return False
        runs = list(blanks.RUN.finditer(text))
        replace_span(nodes, runs[0].start(), runs[-1].end(), b.want)
        changed = True
    return changed


def fix_blanks(deck: Deck, pptx: Path, docx: "Path | None", skip: frozenset = frozenset()) -> list[str]:
    """Черточки пропуска — по ответу: под каждое слово своя группа, в ней столько «_», сколько букв (знаки между
    словами — как в ответе). Меняется надпись вопроса, та же надпись в повторе и на слайде ответа. Пропуски
    берутся из исходного файла, поэтому в apply эта починка идёт первой."""
    with load(pptx, docx) as pkg:
        found = [b for _, _, b in blanks.wrong(pkg) if b.want and not skip & set(b.slides)]
    fixed, order = [], deck.slide_order()
    for b in found:
        for n in b.slides:
            root = etree.fromstring(deck.text(order[n - 1]).encode())
            if _put_blank(root, b):
                deck.write(order[n - 1], _dump(root))
                fixed.append(f"слайд {n}: «{b.want}» по ответу «{b.answer}»")
            else:
                fixed.append(f"слайд {n}: пропуск разбит на строки или абзацы — {BY_HAND}: «{b.want}»")
    return fixed


APPLY = {"labels": fix_round_labels, "highlights": drop_answer_highlights, "timers": fix_timers,
         "answer_timers": drop_answer_timers, "overlays": move_overlays}
TITLES = {"labels": "надписи раундов", "highlights": "убрано выделение ответа", "timers": "таймеры",
          "title": "титульник", "answer_timers": "таймер на слайде ответа", "overlays": "надпись поверх слова",
          "blanks": "черточки пропуска"}


def fixed_path(pptx: Path) -> Path:
    """«<имя> түзетілді.pptx» рядом с исходным; занято — «түзетілді 2», «3»…"""
    pptx = Path(pptx)
    n = 1
    while True:
        target = pptx.with_name(f"{base_stem(pptx)} түзетілді{'' if n == 1 else f' {n}'}.pptx")
        if not target.exists():
            return target
        n += 1


def apply(pptx: Path, only: set, repeats: "list[tuple[int, int, int]]" = (),
          skip: "dict[str, frozenset] | None" = None, docx: "Path | None" = None) -> "tuple[Path | None, list[str]]":
    """Сделать починки из only и переносы вопросов в повтор (раунд, вопрос, слайд повтора) в одной копии.
    skip — {починка: слайды, которые редактор подтвердил «так задумано»}: их не трогать. docx — файл ответов:
    по нему починка blanks берёт ответ.
    Возвращает путь копии и что сделано; чинить нечего — (None, []), а если всё осталось на ручную правку —
    (None, что поправить вручную)."""
    unknown = set(only) - set(FIXES)
    if unknown:
        raise ValueError(f"нет такой починки: {', '.join(sorted(unknown))}; есть: {', '.join(FIXES)}")
    fixers = {**APPLY, "title": lambda deck, skip: fix_title(deck, pptx, skip),
              "blanks": lambda deck, skip: fix_blanks(deck, pptx, docx, skip)}
    skip = skip or {}
    with Deck(pptx) as deck:
        names = sorted((name for name in FIXES if name in only), key=lambda name: name != "blanks")
        first, rest = names[:1] if "blanks" in only else [], names[1:] if "blanks" in only else names
        done = [f"{TITLES[name]} — {line}" for name in first
                for line in fixers[name](deck, frozenset(skip.get(name, ())))]
        done += [fix_repeat(deck, *item) for item in repeats]
        done += [f"{TITLES[name]} — {line}" for name in rest
                 for line in fixers[name](deck, frozenset(skip.get(name, ())))]
        if all(BY_HAND in line for line in done):          # в файле ничего не поменялось — копия не нужна
            return None, done
        target = deck.save(fixed_path(pptx))
    with Deck(target) as saved:
        broken = saved.broken_parts()
    if broken:
        target.unlink()
        raise RuntimeError(f"копия получилась повреждённой ({', '.join(broken[:3])}) и удалена; исходный файл цел")
    return target, done
