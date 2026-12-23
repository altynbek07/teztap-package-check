"""Пропуск в вопросе («продолжите песню», «допишите строку») против ответа: под каждое слово ответа — своя группа
подчёркиваний, в группе столько «_», сколько букв в слове; знаки между словами — как в ответе.
TT_259 III-7: в вопросе «________________» (16), ответ «Шыдаймын» — 8 букв. TT_209 III-1, TT_217 III-5,
TT_246 IV-8: ответ из нескольких слов, а в вопросе одна сплошная черта."""

from __future__ import annotations

import re
import unicodedata

from lxml import etree

from ..answers import CHOICE, read_docx
from ..finding import Finding
from ..reading import A, LABEL, P

CHECK = "blanks"
RUN = re.compile(r"_+")
WORD = re.compile(r"[^\W_]+")          # буквы и цифры подряд: слово ответа или его часть до дефиса, апострофа
SHORT = 8                              # надпись ответа длиннее — пояснение или текст песни, а не сам ответ


def _nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def line(par) -> str:
    """Текст абзаца; перенос строки внутри абзаца (a:br) — пробел: слова на соседних строках не склеиваются."""
    return "".join(el.text or "" if el.tag == f"{A}t" else " " for el in par.iter(f"{A}t", f"{A}br"))


def texts(xml: str) -> list:
    """Надписи слайда, по одной строке на фигуру."""
    root = etree.fromstring(xml.encode())
    out = [" ".join(" ".join(line(par) for par in sp.iter(f"{A}p")).split()) for sp in root.iter(f"{P}sp")]
    return [_nfc(text) for text in out if text]


def groups(text: str) -> list:
    """Длины групп подчёркиваний по порядку."""
    return [len(run) for run in RUN.findall(text)]


def has_blank(text: str) -> bool:
    """Пропуск — хотя бы одна группа из двух и более «_»: одиночное подчёркивание бывает и в адресах."""
    return max(groups(text), default=0) >= 2


DASH = re.compile(r"\s[–—-]\s")       # тире между ответом и припиской: «Шыдаймын – Қайрат Нұртас»


def variants(answer: str) -> list:
    """Как может быть записан ответ: без пояснения в скобках, каждая часть через «/», без номера строки («7.»)
    в начале, без приписки после тире. «Президент (Қасым-Жомарт Тоқаев)» → «Президент»; «Бас қару / басқару» →
    оба и строка целиком; «Шыдаймын – Қайрат Нұртас» → строка целиком и «Шыдаймын»."""
    main = re.sub(r"\([^()]*\)", " ", _nfc(answer))
    parts = main.split("/")
    out = []
    for part in parts + ([main] if len(parts) > 1 else []):
        part = re.sub(r"^\d+[.)]\s+", "", " ".join(part.split()))
        for text in (part, DASH.split(part)[0]):
            if WORD.search(text) and text not in out:
                out.append(text)
    return out


def single(answer: str) -> bool:
    """Ответ записан одним способом: без вариантов через «/» и без приписки через тире."""
    return len(variants(answer)) == 1


def _repeats(blank: list, want: list) -> bool:
    return bool(want) and len(blank) % len(want) == 0 and blank == want * (len(blank) // len(want))


def _cut(want: list, flat: str, near: list, glued: bool, end: bool) -> list:
    """Убрать из длин слов ответа буквы, которые уже написаны рядом с пропуском: near — слова вопроса с этой
    стороны (ближнее к пропуску — у края), glued — ближнее слово стоит вплотную, тогда оно может быть частью слова."""
    for count in range(min(len(near), 4), 0, -1):
        piece = "".join(near[:count] if end else near[-count:]).lower()
        if len(piece) >= len(flat) or not (flat.endswith(piece) if end else flat.startswith(piece)):
            continue
        rest, left = list(want[::-1] if end else want), len(piece)
        while left >= rest[0]:
            left -= rest.pop(0)
        if left and not glued:
            continue                                   # отрезало бы часть слова, а слово рядом — отдельное
        rest[0] -= left
        return rest[::-1] if end else rest
    return want


def fits(blank: list, answer: str, before: str = "", after: str = "") -> bool:
    """Группы совпадают со словами ответа; ответ может стоять в пропуске несколько раз подряд (TT_241 IV-6:
    одно слово «Сүйем» в двух местах текста; TT_257 III-3: «____ мен _____» дважды).
    before и after — текст вопроса вокруг пропуска: буквы вплотную к пропуску («Ш_______», «_______дың») и слова
    ответа, уже написанные рядом («________ деп» при ответе «Шыдаймын деп»), в черточки не входят."""
    words = WORD.findall(answer)
    want = [len(word) for word in words]
    if _repeats(blank, want):
        return True
    flat = "".join(words).lower()
    want = _cut(want, flat, WORD.findall(before), bool(re.search(r"[^\W_]$", before)), end=False)
    flat = flat[len(flat) - sum(want):]
    want = _cut(want, flat, WORD.findall(after), bool(re.match(r"[^\W_]", after)), end=True)
    return _repeats(blank, want)


def pattern(answer: str) -> str:
    """Каким должен быть пропуск: буквы — подчёркивания, пробелы и знаки между словами — как в ответе.
    Знаки по краям не входят: в тексте вопроса они уже стоят вокруг пропуска."""
    drawn = re.sub(r"[^\W_]", "_", " ".join(answer.split()))
    return drawn[drawn.index("_"):drawn.rindex("_") + 1]


PIECE = re.compile(r"(_+)|([^\W_]+)|(\W+)")
GLUED = 3          # больше групп вплотную к буквам — образец не строим: перебор вариантов слишком долгий
FULL_WORDS = 2     # столько слов вопроса должно стоять в образце: голый пропуск совпал бы с любым текстом


def _template(text: str) -> "re.Pattern | None":
    """Текст вопроса как образец полного текста: вместо каждой группы — слово, слова вопроса — как есть (регистр
    не важен), где в вопросе пробел или знак — там пробелы или знаки. Разделители обязательны, поэтому перебора
    нет: образец либо ложится на текст сразу, либо нет. Слов вопроса меньше FULL_WORDS — образца нет."""
    out, words = "", 0
    if len(re.findall(r"_[^\W_]|[^\W_]_", text)) > GLUED:
        return None
    for run, word, _ in PIECE.findall(text.strip(" \t\n.,;:!?…«»\"'()–—-")):
        if word:
            words += 1
        out += r"([^\W_]+)" if run else re.escape(word) if word else r"[\W_]+"
    return re.compile(r"(?<![^\W_])" + out + r"(?![^\W_])", re.IGNORECASE) if words >= FULL_WORDS else None


def filled(question: str, full_texts: list) -> "list | None":
    """Слова, которые стоят на месте групп в полном тексте со слайда ответа (TT_242 V-4: в вопросе куплет
    с пропусками, ответ — название песни, а куплет целиком — на слайде ответа). Нет такого текста — None."""
    template = _template(question)
    for text in full_texts if template else []:
        found = template.search(text)
        if found:
            return list(found.groups())
    return None


def _segment(text: str) -> "tuple[int, int] | None":
    """Место пропуска в тексте, если он один: от первого до последнего «_», внутри — только знаки и пробелы.
    Одно слово ответа в двух местах текста (TT_241 IV-6) — не один пропуск."""
    runs = list(RUN.finditer(text))
    start, end = runs[0].start(), runs[-1].end()
    return None if WORD.search(RUN.sub("", text[start:end])) else (start, end)


def _same(a: str, b: str) -> bool:
    """Та же надпись с пропуском на другом слайде: знаки и пробелы могут отличаться."""
    def flat(text):
        return re.sub(r"[^\w]", "", text.lower())
    return flat(a) == flat(b)


class Blank:
    """Пропуск одного вопроса, который не сходится с ответом."""

    def __init__(self, text: str, slides: tuple, answer: str, want: "str | None", misses: tuple = ()):
        self.text, self.slides, self.answer, self.want = text, slides, answer, want
        self.misses = misses          # сверка по полному тексту: (слово, сколько черточек стоит) — только несовпавшие


def _answers(mine: list, i: int, count: int, short: list) -> "tuple[list, list]":
    """Откуда брать ответ: (строка файла ответов, короткие надписи слайда ответа). Строка файла — буква варианта
    («B», «B) отбасынан») или без букв («—») — не ответ на пропуск."""
    key = [mine[i]] if len(mine) == count and variants(mine[i]) and not CHOICE.match(mine[i]) else []
    return key, [text for text in short if variants(text)]


def _sure(sources: list, blank: list, text: str, segment: tuple) -> bool:
    """Починку можно предложить: ответ один (все источники — одно и то же, без «/» и приписки через тире),
    к пропуску не примыкают буквы, и ясно, что на что менять — сплошная черта или групп столько же, сколько слов."""
    first = variants(sources[0])[0]
    glued = re.search(r"[^\W_]$", text[:segment[0]]) or re.match(r"[^\W_]", text[segment[1]:])
    return (all(single(source) and _same(variants(source)[0], first) for source in sources) and not glued
            and len(blank) in (1, len(WORD.findall(first))))


def wrong(pkg) -> list:
    """Несовпавшие пропуски: (раунд, номер вопроса, Blank). Вопросы без пропуска и те, где ответ взять неоткуда,
    не трогаются; раунд, где слайдов ответа не столько, сколько вопросов, — тоже: пары не сопоставить."""
    out = []
    written = read_docx(pkg.answers_docx) if pkg.answers_docx else {}
    for rnd in pkg.rounds:
        if len(rnd.answers) != len(rnd.questions):
            continue
        mine = written.get(rnd.number, [])
        paired = len(rnd.repeats) == len(rnd.questions)        # повтор вопроса i — слайд повтора i
        for i, (q, a) in enumerate(zip(rnd.questions, rnd.answers)):
            asked = texts(pkg.xml(q))
            blanks = [text for text in dict.fromkeys(asked) if has_blank(text)]
            if not blanks:
                continue
            shown = texts(pkg.xml(a))
            new = [t for t in dict.fromkeys(shown) if t not in asked and "_" not in t and not LABEL.match(t)]
            key, short = _answers(mine, i, len(rnd.answers),
                                  [t for t in new if len(t.split()) <= SHORT and not t.isdigit()])
            answers = key + short + ([" ".join(short)] if len(short) > 1 else [])
            candidates = [v for text in answers for v in variants(text)]
            for text in blanks:
                blank, segment = groups(text), _segment(text)
                words = filled(text, new)
                if words is not None:                      # полный текст на слайде ответа — сверяем по нему
                    if blank == [len(w) for w in words]:
                        continue
                    answer, want = " ".join(words), None
                    misses = tuple((w, n) for w, n in zip(words, blank) if len(w) != n)
                elif not candidates or not segment:
                    continue        # пропуски разбросаны по тексту, а полного текста нет: ответ — не они (название)
                elif any(fits(blank, c, text[:segment[0]], text[segment[1]:]) for c in candidates):
                    continue
                else:
                    # чинить — только когда ответ один и однозначный; иначе правит редактор
                    answer, misses = variants((key + short)[0])[0], ()
                    want = pattern(answer) if _sure(key + short, blank, text, segment) else None
                again = [rnd.repeats[i]] if paired else rnd.repeats
                slides = [q] + [r for r in again if any(_same(text, t) for t in texts(pkg.xml(r)))]
                slides += [a] if any(_same(text, t) for t in shown) else []
                if not paired and len(slides) > 1 + (a in slides):
                    want = None                            # чей повтор — не понять: починка могла бы задеть чужой вопрос
                out.append((rnd.number, i + 1, Blank(text, tuple(slides), answer, want, misses)))
    return out


def _slides(numbers: tuple) -> str:
    return ("слайд " if len(numbers) == 1 else "слайды ") + ", ".join(map(str, numbers))


def said(b: Blank) -> str:
    blank = groups(b.text)
    letters = [len(w) for w in WORD.findall(b.answer)]
    if b.misses:
        return ("черточки пропуска не сходятся с текстом на слайде ответа: "
                + "; ".join(f"«{word}» — букв {len(word)}, черточек {n}" for word, n in b.misses))
    must = f" — должно быть «{b.want}»" if b.want else ""
    if len(blank) == 1 and len(letters) > 1:
        return (f"пропуск — одна сплошная черта ({blank[0]} знаков), а в ответе «{b.answer}» слов {len(letters)}: "
                f"под каждое слово нужна своя группа черточек{must}")
    return (f"черточки пропуска не сходятся с ответом «{b.answer}»: черточек {' '.join(map(str, blank))}, "
            f"букв в ответе {' '.join(map(str, letters))}{must}")


def run(pkg, rules) -> list:
    if not pkg.readable:
        return []
    return [Finding(CHECK, rules.sev(CHECK), f"{_slides(b.slides)} (вопрос {q} {r}-го раунда): {said(b)}",
                    b.slides, f"{r}-{q}", fix="blanks" if b.want else None)
            for r, q, b in wrong(pkg)]
