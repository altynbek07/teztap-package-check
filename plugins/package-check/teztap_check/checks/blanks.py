"""Пропуск в вопросе («продолжите песню», «допишите строку») против ответа: под каждое слово ответа — своя группа
подчёркиваний, в группе столько «_», сколько букв в слове; знаки между словами — как в ответе.
TT_259 III-7: в вопросе «________________» (16), ответ «Шыдаймын» — 8 букв. TT_209 III-1, TT_217 III-5,
TT_246 IV-8: ответ из нескольких слов, а в вопросе одна сплошная черта."""

from __future__ import annotations

import re
import unicodedata

from ..answers import read_docx
from ..finding import Finding
from ..reading import LABEL, shapes

CHECK = "blanks"
RUN = re.compile(r"_+")
WORD = re.compile(r"[^\W_]+")          # буквы и цифры подряд: слово ответа или его часть до дефиса, апострофа
SHORT = 8                              # надпись ответа длиннее — пояснение или текст песни, а не сам ответ


def _nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def groups(text: str) -> list:
    """Длины групп подчёркиваний по порядку."""
    return [len(run) for run in RUN.findall(text)]


def has_blank(text: str) -> bool:
    """Пропуск — хотя бы одна группа из двух и более «_»: одиночное подчёркивание бывает и в адресах."""
    return max(groups(text), default=0) >= 2


def variants(answer: str) -> list:
    """Как может быть записан ответ: без пояснения в скобках, каждая часть через «/», без номера строки в начале.
    «Президент (Қасым-Жомарт Тоқаев)» → «Президент»; «Бас қару / басқару» → оба."""
    main = re.sub(r"\([^)]*\)", " ", _nfc(answer))
    out = []
    for part in [main] + main.split("/"):
        part = part.strip()
        for text in (part, re.sub(r"^\d+[.)]?\s+", "", part)):
            if WORD.search(text) and text not in out:
                out.append(text)
    return out


def fits(blank: list, answer: str) -> bool:
    """Группы совпадают со словами ответа; ответ может стоять в пропуске несколько раз подряд (TT_241 IV-6:
    одно слово «Сүйем» в двух местах текста; TT_257 III-3: «____ мен _____» дважды)."""
    want = [len(word) for word in WORD.findall(answer)]
    return bool(want) and len(blank) % len(want) == 0 and blank == want * (len(blank) // len(want))


def pattern(answer: str) -> str:
    """Каким должен быть пропуск: буквы — подчёркивания, пробелы и знаки — как в ответе."""
    return re.sub(r"[^\W_]", "_", " ".join(answer.split()))


def _template(text: str) -> "re.Pattern":
    """Текст вопроса как образец полного текста: вместо каждой группы — слово, между ними — те же слова вопроса
    (знаки и регистр не важны). Между двумя группами знак или пробел обязателен, между группой и словом вопроса —
    нет: «______ның» → «Аламанның», а строки куплета на слайде ответа бывают склеены («aloneHeart»)."""
    parts, at = [], 0
    for run in RUN.finditer(text):
        parts += [(re.escape(word), False) for word in WORD.findall(text[at:run.start()])] + [(r"([^\W_]+)", True)]
        at = run.end()
    parts += [(re.escape(word), False) for word in WORD.findall(text[at:])]
    out = parts[0][0]
    for (_, was_group), (piece, is_group) in zip(parts, parts[1:]):
        out += (r"[\W_]+" if was_group and is_group else r"[\W_]*") + piece
    return re.compile(out, re.IGNORECASE)


def filled(question: str, full_texts: list) -> "list | None":
    """Слова, которые стоят на месте групп в полном тексте со слайда ответа (TT_242 V-4: в вопросе куплет
    с пропусками, ответ — название песни, а куплет целиком — на слайде ответа). Нет такого текста — None."""
    template = _template(question)
    for text in full_texts:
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


def wrong(pkg) -> list:
    """Несовпавшие пропуски: (раунд, номер вопроса, Blank). Вопросы без пропуска и те, где ответ взять неоткуда,
    не трогаются."""
    out = []
    written = read_docx(pkg.answers_docx) if pkg.answers_docx else {}
    for rnd in pkg.rounds:
        mine = written.get(rnd.number, [])
        for i, q in enumerate(rnd.questions):
            asked = [_nfc(s.text) for s in shapes(pkg.xml(q))]
            blanks = [text for text in dict.fromkeys(asked) if has_blank(text)]
            if not blanks or i >= len(rnd.answers):
                continue
            a = rnd.answers[i]
            shown = [_nfc(s.text) for s in shapes(pkg.xml(a)) if s.text.strip()]
            new = [t for t in dict.fromkeys(shown) if t not in asked and "_" not in t and not LABEL.match(t.strip())]
            short = [t for t in new if len(t.split()) <= SHORT and not t.strip().isdigit()]
            answers = [mine[i]] if len(mine) == len(rnd.answers) else []
            answers += short + ([" ".join(short)] if len(short) > 1 else [])
            candidates = [v for text in answers for v in variants(text)]
            for text in blanks:
                blank = groups(text)
                words = filled(text, new)
                if words is not None:                      # полный текст на слайде ответа — сверяем по нему
                    if blank == [len(w) for w in words]:
                        continue
                    answer, want = " ".join(words), None
                    misses = tuple((w, n) for w, n in zip(words, blank) if len(w) != n)
                elif not candidates or not _segment(text) or any(fits(blank, c) for c in candidates):
                    continue        # пропуски разбросаны по тексту, а полного текста нет: ответ — не они (название)
                else:
                    answer, want, misses = candidates[0], pattern(candidates[0]), ()
                slides = [q] + [r for r in rnd.repeats if any(_same(text, s.text) for s in shapes(pkg.xml(r)))]
                slides += [a] if any(_same(text, t) for t in shown) else []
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
    if len(blank) == 1 and len(letters) > 1:
        return (f"пропуск — одна сплошная черта ({blank[0]} знаков), а в ответе «{b.answer}» слов {len(letters)}: "
                f"под каждое слово нужна своя группа черточек — должно быть «{b.want}»")
    return (f"черточки пропуска не сходятся с ответом «{b.answer}»: черточек {' '.join(map(str, blank))}, "
            f"букв в ответе {' '.join(map(str, letters))} — должно быть «{b.want}»")


def run(pkg, rules) -> list:
    if not pkg.readable:
        return []
    return [Finding(CHECK, rules.sev(CHECK), f"{_slides(b.slides)} (вопрос {q} {r}-го раунда): {said(b)}",
                    b.slides, f"{r}-{q}", fix="blanks" if b.want else None)
            for r, q, b in wrong(pkg)]
