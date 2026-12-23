"""Вопросы, повтор и ответы друг против друга и против файла ответов (.docx).

«Вопрос = повтор = ответ». Ответ слайда: вариант A–D — цель анимации-выделения; сопоставление — буквы против цифр
на слайде ответа; иначе — текст, которого нет на том же слайде вопроса.

Ложные срабатывания бывают (текстовые ответы, песни, анаграммы) — строку проверить глазами по слайду.
"""

from __future__ import annotations

import html
import re
import zipfile
from collections import Counter
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path

from .reading import LABEL, Round, Shape, highlighted, round_intros, shapes, slide_height

TO_LATIN = str.maketrans("АВСДавсд", "ABCDABCD")   # в docx бывает кириллическая «С (…)»
LETTER = "A-DАВСД"
# «C (…)», «Д) 1909», «D - …», «B, 2020» (буква и текст варианта, TT_261); «A, B (оба)» — две буквы, не вариант с текстом
CHOICE = re.compile(rf"^\s*([{LETTER}])\s*(?:[).:\-–]\s*|,(?!\s*[{LETTER}](?:\W|$))\s*|\(|$)")


@dataclass(frozen=True)
class Problem:
    text: str
    slides: tuple = ()
    detail: str = ""
    look: bool = False        # True — не ошибка, а «сверить глазами»


@dataclass
class SlideAnswer:
    choice: str = ""                       # буква A–D
    pairs: list[tuple[str, str]] = field(default_factory=list)
    words: set[str] = field(default_factory=set)

    def show(self) -> str:
        if self.choice:
            return self.choice
        if self.pairs:
            return ", ".join(f"{d}-{c}" for d, c in self.pairs)
        return " ".join(sorted(self.words))[:60]



SAME = 0.6          # повтор узнаётся как вопрос
REWORDED = 0.8      # ниже — повтор переписан (если отличаются хотя бы REWORDED_WORDS слов)
REWORDED_WORDS = 4  # «орындаушысын» → «орындаушыны» (TT_253 III-1) — не переписан
ANSWER_SAME = 0.9   # слайд ответа содержит текст вопроса почти целиком


def bag(xml: str) -> Counter:
    """Слова слайда без надписи раунда и кружков прогресса — чтобы сравнивать вопрос, повтор и ответ."""
    out: Counter = Counter()
    for s in shapes(xml):
        if not s.text or LABEL.fullmatch(s.text.replace(" ", "")) or re.fullmatch(r"[\d\s.]+", s.text):
            continue
        out.update(re.findall(r"\w+", s.text.lower().replace("ё", "е")))
    return out


def snippet(xml: str, size: int = 60) -> str:
    text = " ".join(s.text for s in shapes(xml)
                    if s.text and not LABEL.fullmatch(s.text.replace(" ", "")) and not re.fullmatch(r"[\d\s.]+", s.text))
    return text[:size].rstrip()


def _dice(a: Counter, b: Counter) -> float:
    return 2 * sum((a & b).values()) / ((sum(a.values()) + sum(b.values())) or 1)


def _cover(question: Counter, answer: Counter) -> float:
    """Какая доля слов вопроса есть на слайде ответа: там вопрос плюс ответ и пояснение."""
    return sum((question & answer).values()) / (sum(question.values()) or 1)


def _ids(questions: list[Counter], slides: list[Counter], score, need: float,
         blank_is_own: bool = False) -> list[tuple[int | None, float]]:
    """Какому вопросу соответствует каждый слайд: свой по порядку, если подходит не хуже лучшего
    (в музыкальном раунде все вопросы «Орындаушыны атаңыз»), иначе лучший; None — ни одному.
    blank_is_own: слайд-картинка без текста (или такой же вопрос) стоит на своём месте (TT_254 IV)."""
    out: list[tuple[int | None, float]] = []
    for j, s in enumerate(slides):
        if blank_is_own and j < len(questions) and not (s and questions[j]):
            out.append((j, 1.0))
            continue
        scores = [score(q, s) if q and s else 0.0 for q in questions]
        if not scores or not s:
            out.append((None, 0.0))
            continue
        best = max(range(len(scores)), key=scores.__getitem__)
        own = scores[j] if j < len(scores) else -1.0
        if own >= need and own >= scores[best] - 0.02:
            out.append((j, own))
        elif scores[best] >= need:
            out.append((best, scores[best]))
        else:
            out.append((None, scores[best]))
    return out


def repeat_problems(rnd: Round, questions: list[Counter], repeats: list[Counter],
                    texts: dict[int, str] | None = None) -> list[Problem]:
    """Повтор — те же вопросы в том же порядке: пропуск, повтор дважды, чужой вопрос, другая редакция."""
    r = rnd.number
    got = _ids(questions, repeats, _dice, SAME, blank_is_own=True)
    seq = [k if k is not None else -1 - j for j, (k, _) in enumerate(got)]
    out = [Problem(f"{r}-й раунд: в повторе нет вопроса {i + 1} (слайд {rnd.questions[i]})",
                   (rnd.questions[i],), f"{r}-{i + 1}:нет в повторе")
           for i in range(len(questions)) if i not in seq]
    moved = set()
    for tag, _, _, j1, j2 in SequenceMatcher(None, list(range(len(questions))), seq, autojunk=False).get_opcodes():
        if tag in ("insert", "replace"):
            moved.update(range(j1, j2))
    for j, (k, score) in enumerate(got):
        slide = rnd.repeats[j]
        reworded = k is not None and score < REWORDED and \
            sum((questions[k] - repeats[j]).values()) + sum((repeats[j] - questions[k]).values()) >= REWORDED_WORDS
        if j in moved and k is None:
            shown = f" — «{texts[slide]}»" if texts and texts.get(slide) else ""
            out.append(Problem(f"{r}-й раунд: в повторе лишний вопрос (слайд {slide}){shown}, в раунде его нет",
                               (slide,), f"{r}:лишний в повторе"))
        elif j in moved:
            where = "ещё раз" if seq.count(k) > 1 else "не на своём месте"
            out.append(Problem(f"{r}-й раунд: вопрос {k + 1} в повторе {where} (слайд {slide})"
                               f"{', в другой редакции' if reworded else ''}", (slide,), f"{r}-{k + 1}:{where}"))
        elif reworded:
            out.append(Problem(f"{r}-й раунд: повтор вопроса {k + 1} (слайд {slide}) переписан — "
                               f"сверить с вопросом (слайд {rnd.questions[k]})", (slide,), f"{r}-{k + 1}:переписан"))
    return out


def answer_order_problems(rnd: Round, questions: list[Counter], answers: list[Counter]) -> list[Problem]:
    """Ответы идут по порядку вопросов. Ответ на двух слайдах (сначала вопрос, затем раскрытие) и
    два вопроса в одном ответе — норма франшизы, поэтому проверяется только порядок."""
    out, last = [], -1
    for j, (k, _) in enumerate(_ids(questions, answers, _cover, ANSWER_SAME)):
        if k is None:
            continue
        if k < last:
            out.append(Problem(f"{rnd.number}-й раунд: ответ на слайде {rnd.answers[j]} — к вопросу {k + 1}, "
                               f"а стоит после ответа на вопрос {last + 1}",
                               (rnd.answers[j],), f"{rnd.number}-{k + 1}:порядок ответов"))
        last = max(last, k)
    return out


def matching_pairs(shape_list: list[Shape], height: int) -> list[tuple[str, str]]:
    """Сопоставление на слайде ответа: i-я цифра — i-я буква по той же оси (столбцы или строки).

    Кружки прогресса внизу слайда (1…7) не в счёт.
    """
    body = [s for s in shape_list if s.y < height * 0.8]
    digits = [s for s in body if re.fullmatch(r"[1-9]", s.text)]
    letters = [s for s in body if re.fullmatch(f"[{LETTER}]", s.text)]
    if len(digits) < 2 or len(digits) != len(letters):
        return []
    vertical = (max(s.y for s in digits) - min(s.y for s in digits)
                > max(s.x for s in digits) - min(s.x for s in digits))
    key = (lambda s: s.y) if vertical else (lambda s: s.x)
    return [(d.text, c.text.translate(TO_LATIN))
            for d, c in zip(sorted(digits, key=key), sorted(letters, key=key))]


def words(text: str) -> set[str]:
    return set(re.findall(r"\w+", text.lower().replace("ё", "е")))


def slide_answer(question_xml: str, answer_xml: str, height: int) -> SlideAnswer:
    q, a = shapes(question_xml), shapes(answer_xml)
    by_id = {s.sid: s for s in a}
    lit = [by_id[i] for i in highlighted(answer_xml) if i in by_id]
    letter = "".join(sorted({s.text.translate(TO_LATIN) for s in lit if re.fullmatch(f"[{LETTER}]", s.text)}))
    seen = {s.text for s in q}
    new = [s for s in a if s.text and s.text not in seen]
    if "сәйкестендір" in " ".join(s.text for s in q).lower():
        shown = matching_pairs(a, height)
        # буквы стоят как на слайде вопроса — ответ показан иначе (стрелками или одной надписью)
        if shown and shown != matching_pairs(q, height):
            return SlideAnswer(pairs=shown)
        # TT_256 I-2: «A3 B1 C4 D2» одной надписью; TT_247 I-5: «1-B», «2-D», … отдельными надписями
        texts = [s.text for s in new] + [" ".join(s.text for s in new if len(s.text) <= 4)]
        return SlideAnswer(pairs=next((p for p in map(written_pairs, texts) if p), []))
    if letter:
        return SlideAnswer(choice=letter.translate(TO_LATIN))
    # TT_256 III-6: буква ответа появляется на слайде ответа без выделения
    lone = {s.text.translate(TO_LATIN) for s in new if re.fullmatch(f"[{LETTER}]", s.text)}
    if len(lone) == 1:
        return SlideAnswer(choice=lone.pop())
    # TT_241 I-1: буква ответа стоит на слайде ответа ещё раз — второй копией поверх вариантов
    def letters(items) -> Counter:
        return Counter(s.text.translate(TO_LATIN) for s in items if re.fullmatch(f"[{LETTER}]", s.text))

    extra = letters(a) - letters(q)
    if len(extra) == 1:
        return SlideAnswer(choice=next(iter(extra)))
    # текстовый ответ — короткая надпись, которой не было на слайде вопроса (длинное — пояснение или текст песни)
    short = [s for s in new if len(s.text.split()) <= 8] + lit
    return SlideAnswer(words=set().union(*(words(s.text) | words(s.pieces) for s in short)) if short else set())


# ---------- файл ответов ----------


def _paragraphs(xml: str) -> list[str]:
    texts = ("".join(re.findall(r"<w:t[^>]*>([^<]*)</w:t>", p)) for p in re.findall(r"<w:p[ >].*?</w:p>", xml, re.S))
    return [t for t in (html.unescape(t).strip() for t in texts) if t]


def docx_answers(xml: str) -> dict[int, list[str]]:
    """Ответы по раундам. Таблица: строка заголовков «1-кезең | 2-кезең», под ней ответы по столбцам."""
    head = re.compile(r"(\d)\s*-\s*кезең", re.I)
    out: dict[int, list[str]] = {}
    rows = re.findall(r"<w:tr[ >].*?</w:tr>", xml, re.S)
    if rows:
        columns: list[int | None] = []
        for row in rows:
            cells = [_paragraphs(c) for c in re.findall(r"<w:tc>.*?</w:tc>", row, re.S)]
            heads = [head.match(c[0]) if c else None for c in cells]
            if any(heads):
                columns = [int(h.group(1)) if h else None for h in heads]
                continue
            for j, cell in enumerate(cells):
                if j < len(columns) and columns[j]:
                    out.setdefault(columns[j], []).extend(cell)
    else:
        current = None
        for p in _paragraphs(xml):
            m = head.match(p)
            if m:
                current = int(m.group(1))
            elif current:
                out.setdefault(current, []).append(p)
    # «1. Алматы», «1 Бірінші сөз»; ответ-число «1912» и сопоставление «1 – В, 2 – D» — не номер
    return {r: [re.sub(r"^\s*\d+\s*(?:[.)]\s*|\s+(?=[^\d\-–—]))", "", a) for a in lst] for r, lst in out.items()}


def written_pairs(text: str) -> list[tuple[str, str]]:
    """«1-D, 2-A», «1B 2D», «A4 B3 C2 D1», «А2 В3 С4 Д1» → [(цифра, буква)]."""
    digit_first = re.findall(rf"(?<![\w.])(\d)\s*[-–—]?\s*([{LETTER}])(?!\w)", text)
    letter_first = [(d, c) for c, d in re.findall(rf"(?<!\w)([{LETTER}])\s*[-–—]?\s*(\d)(?![\d:])", text)]
    best = max(digit_first, letter_first, key=len)
    return sorted((d, c.translate(TO_LATIN)) for d, c in best) if len(best) >= 2 else []


LATIN = str.maketrans({**dict(zip("абвгғдеёзийкқлмнңоөпрстуұүфхһцыіэә",
                                   "abvggdeeziikklmnnooprstuuufhhciiea")),
                        "ж": "zh", "ч": "ch", "ш": "sh", "щ": "sh", "ю": "iu", "я": "ia", "ъ": "", "ь": "",
                        "q": "k", "y": "i", "w": "u", "x": "ks", "j": "zh"})   # грубо: только для сравнения


def _close(a: str, b: str) -> bool:
    """Одно слово с поправкой на окончания, опечатки и письменность: «кітап» ~ «кітаптар»,
    «алиева» ~ «әлиева», «Айқын» ~ «aikyn»."""
    if a == b:
        return True
    if a.isdigit() or b.isdigit():                 # числа — только точно: 1991 ≠ 1992, 10 ≠ 100
        return False
    if min(len(a), len(b)) >= 4 and (a.startswith(b) or b.startswith(a)):
        return True
    if min(len(a), len(b)) >= 5 and SequenceMatcher(None, a, b).ratio() >= 0.8:
        return True
    la, lb = a.translate(LATIN), b.translate(LATIN)
    return min(len(la), len(lb)) >= 4 and (la == lb or SequenceMatcher(None, la, lb).ratio() >= 0.75)


def agrees(written: str, slide: SlideAnswer) -> bool | None:
    """True/False; None — у слайда не прочитать ответ такого вида, сверить глазами; "" — текст не с чем сравнить."""
    pairs = written_pairs(written)
    if pairs or slide.pairs:
        return pairs == sorted(slide.pairs) if pairs and slide.pairs else None
    choice = CHOICE.match(written)
    if slide.choice:
        several = re.fullmatch(rf"\s*[{LETTER}](?:\s*[,/ ]\s*[{LETTER}])+\s*", written)   # «D E» — две верных
        mine = "".join(sorted(set(re.findall(f"[{LETTER}]", written.translate(TO_LATIN))))) if several else \
            (choice.group(1).translate(TO_LATIN) if choice else "")
        return mine == slide.choice
    if choice:
        written = written[choice.end():]           # вариант на слайде показан текстом
    if not slide.words or all(len(w) == 1 for w in slide.words):
        return None if choice else ""        # отдельные буквы и цифры — анаграмма или порядок, не ответ
    main = re.sub(r"\([^)]*\)", " ", written)
    need = {w for w in (words(main) or words(written)) if len(w) >= 3 or w.isdigit()}
    if not need:
        return ""
    flat_w = re.sub(r"\W", "", main.lower())
    flat_s = "".join(sorted(slide.words))
    big = {s for s in slide.words if len(s) >= 3 or s.isdigit()}
    mine, theirs = {w for w in need if w.isdigit()}, {s for s in big if s.isdigit()}
    if mine and theirs and not (mine & theirs):
        return False        # и там и там числа, и ни одно не совпало: «1991 год» и «1992 год» — разные ответы
    # Достаточно одного общего слова: в файле ответов ответ часто на трёх языках и с пояснением, на слайде — коротко.
    return (any(_close(w, s) for w in need for s in slide.words)
            or (len(flat_w) >= 4 and flat_w in "".join(slide.words)) or bool(flat_w) and flat_w in flat_s)


def align_answers(lines: list[str], slides: list[SlideAnswer]) -> tuple[list[tuple[int, int]], list[int], list[int]]:
    """Строк в файле ответов не столько, сколько слайдов ответов: какой ответ пропал и какая строка лишняя
    (TT_232 III: нет ответа на 7-й вопрос). Пары (строка, слайд), пропавшие слайды, лишние строки."""
    pairs, missing, extra = [], [], []
    i = j = 0
    while i < len(slides) and j < len(lines):
        if agrees(lines[j], slides[i]) is not False:
            pairs.append((j, i))
            i, j = i + 1, j + 1
        elif i + 1 < len(slides) and agrees(lines[j], slides[i + 1]) is True:
            missing.append(i)
            i += 1
        elif j + 1 < len(lines) and agrees(lines[j + 1], slides[i]) is True:
            extra.append(j)
            j += 1
        else:
            pairs.append((j, i))
            i, j = i + 1, j + 1
    return pairs, missing + list(range(i, len(slides))), extra + list(range(j, len(lines)))



# ---------- сверка с файлом ответов ----------


def read_docx(path: Path | None) -> dict[int, list[str]]:
    """Ответы из файла; файла нет или он не читается — пусто."""
    if not path or not Path(path).exists():
        return {}
    try:
        with zipfile.ZipFile(path) as z:
            return docx_answers(z.read("word/document.xml").decode())
    except (zipfile.BadZipFile, KeyError, UnicodeDecodeError):
        return {}


def docx_problems(xml_of, rnd: Round, mine: list[str], height: int) -> tuple[list[Problem], int]:
    """Расхождения раунда с файлом ответов и число сверенных пар. xml_of(номер слайда) → XML."""
    r = rnd.number
    slides = [slide_answer(xml_of(q), xml_of(a), height) for a, q in zip(rnd.answers, rnd.questions)]
    if len(mine) == len(rnd.answers):
        pairs, missing, extra = [(i, i) for i in range(len(slides))], [], []
    else:
        # ответ на двух слайдах или два вопроса в одном ответе, ответ в несколько строк docx — строки со слайдами
        # не сопоставить; выравнивание — только если расходятся одна-две строки, а остальные совпали
        unclear = [Problem(f"{r}-й раунд: в файле ответов {len(mine)} строк, слайдов ответов {len(rnd.answers)} — "
                           f"сверить глазами", (), f"{r}:число строк", look=True)]
        gap = abs(len(mine) - len(slides))
        if len(rnd.answers) != len(rnd.questions) or gap > 2:
            return unclear, 0
        pairs, missing, extra = align_answers(mine, slides)
        if len(missing) + len(extra) != gap or any(agrees(mine[j], slides[i]) is False for j, i in pairs):
            return unclear, 0
    out = [Problem(f"{r}-й раунд: в файле ответов нет ответа на вопрос {i + 1} (слайд {rnd.answers[i]}"
                   f"{', на слайде — ' + slides[i].show() if slides[i].show() else ''})",
                   (rnd.answers[i],), f"{r}-{i + 1}:нет в файле") for i in missing]
    out += [Problem(f"{r}-й раунд: в файле ответов лишняя строка «{mine[j]}»", (), f"{r}:лишняя строка {j + 1}")
            for j in extra]
    for j, i in pairs:
        verdict = agrees(mine[j], slides[i])
        if verdict is None:
            out.append(Problem(f"{r}-й раунд, вопрос {i + 1} (слайд {rnd.answers[i]}): ответ на слайде не прочитан — "
                               f"сверить с «{mine[j]}» глазами", (rnd.answers[i],), f"{r}-{i + 1}:не прочитан",
                               look=True))
        elif verdict is False:
            out.append(Problem(f"{r}-й раунд, вопрос {i + 1}: в файле «{mine[j]}», на слайде {rnd.answers[i]} — "
                               f"{slides[i].show()}", (rnd.answers[i],), f"{r}-{i + 1}:не сходится"))
    return out, len(pairs)


def question_answer_pairs(pkg) -> list[str]:
    """Все пары по раундам: вопрос, ответ на слайде (новый текст против слайда вопроса), строка файла ответов.
    Их читают Claude и редактор: проверки ловят известные ошибки, а этот список — те, которых ещё никто не видел."""
    height = slide_height(pkg.deck)
    written = read_docx(pkg.answers_docx)
    names = {number: name for _, number, name in round_intros(pkg.deck)}
    out = []
    for rnd in pkg.rounds:
        out.append(f"{rnd.number}-й раунд «{names.get(rnd.number, '')}»")
        mine = written.get(rnd.number, [])
        same = len(mine) == len(rnd.answers)
        for i, q in enumerate(rnd.questions):
            q_xml = pkg.xml(q)
            line = f"  {i + 1}. {snippet(q_xml, 120)} (слайд {q})"
            if i < len(rnd.answers):
                a_xml = pkg.xml(rnd.answers[i])
                seen = {" ".join(s.text.split()) for s in shapes(q_xml)}
                new = [" ".join(s.text.split()) for s in shapes(a_xml) if s.text.strip()
                       and " ".join(s.text.split()) not in seen and not LABEL.match(s.text.strip())]
                got = slide_answer(q_xml, a_xml, height)
                shown = " — ".join(x for x in (got.choice, " / ".join(new)) if x)
                line += f"\n     слайд: {shown[:120] or got.show() or '—'} (слайд {rnd.answers[i]})"
            if same and i < len(mine):
                line += f"\n     файл: {mine[i]}"
            out.append(line)
        if mine and not same:
            out.append(f"  файл ответов ({len(mine)} строк): " + " | ".join(mine))
    return out
