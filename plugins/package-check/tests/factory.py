"""Выдуманные презентации для тестов: zip с минимальным набором частей pptx.

Настоящих пакетов, видео и вопросов франшизы здесь нет. Тексты вопросов — бессмысленные уникальные слова,
медиафайлы — несколько байт.
"""

from __future__ import annotations

import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Union
from xml.sax.saxutils import escape

NS = ('xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
      'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
      'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"')
P14 = 'xmlns:p14="http://schemas.microsoft.com/office/powerpoint/2010/main"'
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
HEIGHT = 6858000

Text = Union[str, tuple]          # "текст" или ("текст", 'атрибуты a:rPr') — например ("3", 'b="1"')


@dataclass
class Slide:
    """Один слайд. Фигуры получают id по порядку с 2: тексты, видео, звук, названные, остальные.

    extra_shapes — сколько на слайде фигур без текста всего; видео и звук входят в это число
    (если их больше — фигур будет столько, сколько медиа)."""
    texts: list = field(default_factory=list)
    videos: Union[int, list] = 0          # число или имена фигур
    audios: Union[int, list] = 0
    clicks: int = 0
    extra_shapes: int = 0
    shape_names: list = field(default_factory=list)
    timing_xml: str = ""
    video_data: Union[bytes, None] = None  # содержимое первого видео (по нему считается CRC)
    pictures: list = field(default_factory=list)   # картинки: (имя файла без .png, x, y, cx, cy) в EMU
    raw: list = field(default_factory=list)        # готовые фигуры <p:sp>…</p:sp> — в конец слайда

    def video_names(self) -> list:
        return list(self.videos) if isinstance(self.videos, list) else [f"video {i + 1}" for i in range(self.videos)]

    def audio_names(self) -> list:
        return list(self.audios) if isinstance(self.audios, list) else [f"audio {i + 1}" for i in range(self.audios)]

    def sid(self, name: str) -> str:
        """id фигуры по тексту или имени."""
        plain = [t if isinstance(t, str) else t[0] for t in self.texts]
        names = plain + self.video_names() + self.audio_names() + list(self.shape_names)
        return str(2 + names.index(name))


def _sp(sid: int, name: str, text: Text | None, y: int) -> str:
    body = ""
    if text is not None:
        value, rpr = (text, "") if isinstance(text, str) else text
        body = (f'<p:txBody><a:bodyPr/><a:p><a:r><a:rPr lang="kk-KZ" {rpr}/><a:t>{escape(value)}</a:t></a:r></a:p>'
                f'</p:txBody>')
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="{sid}" name="{escape(name)}"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr><p:spPr>'
            f'<a:xfrm><a:off x="500000" y="{y}"/><a:ext cx="1000000" cy="200000"/></a:xfrm></p:spPr>{body}</p:sp>')


def _pic(sid: int, name: str, kind: str, rid: str) -> str:
    return (f'<p:pic><p:nvPicPr><p:cNvPr id="{sid}" name="{escape(name)}"/><p:cNvPicPr/><p:nvPr>'
            f'<a:{kind}File r:link="{rid}"/><p:extLst><p:ext uri="{{DAA4B4D4-6D71-4841-9C94-3DE7FCFB9230}}">'
            f'<p14:media {P14} r:embed="{rid}"/></p:ext></p:extLst></p:nvPr></p:nvPicPr><p:spPr><a:xfrm>'
            f'<a:off x="0" y="0"/><a:ext cx="100" cy="100"/></a:xfrm></p:spPr></p:pic>')


def _image(sid: int, name: str, rid: str, box: tuple) -> str:
    x, y, cx, cy = box
    return (f'<p:pic><p:nvPicPr><p:cNvPr id="{sid}" name="{escape(name)}"/><p:cNvPicPr/><p:nvPr/></p:nvPicPr>'
            f'<p:blipFill><a:blip r:embed="{rid}"/></p:blipFill><p:spPr><a:xfrm><a:off x="{x}" y="{y}"/>'
            f'<a:ext cx="{cx}" cy="{cy}"/></a:xfrm></p:spPr></p:pic>')


def _images(pictures: list, start_sid: int, prefix: str) -> tuple[str, str, dict]:
    """Картинки (имя, x, y, cx, cy): XML фигур, связи, файлы. Одно имя — один и тот же файл (те же байты)."""
    tree, rels, media = "", "", {}
    for k, (name, *box) in enumerate(pictures):
        rid = f"{prefix}{k + 1}"
        media[f"ppt/media/{name}.png"] = f"png {name}".encode()
        rels += f'<Relationship Id="{rid}" Type="{REL}/image" Target="../media/{name}.png"/>'
        tree += _image(start_sid + k, f"Picture {name}", rid, tuple(box))
    return tree, rels, media


def timing(groups: str, nodes: str = "") -> str:
    return ('<p:timing><p:tnLst><p:par><p:cTn id="1" dur="indefinite" restart="never" nodeType="tmRoot">'
            '<p:childTnLst><p:seq concurrent="1" nextAc="seek"><p:cTn id="2" dur="indefinite" nodeType="mainSeq">'
            f'<p:childTnLst>{groups}</p:childTnLst></p:cTn></p:seq>{nodes}</p:childTnLst></p:cTn></p:par></p:tnLst>'
            '</p:timing>')


def effect_group(seed: int, sid: str, preset_class: str = "entr", node: str = "clickEffect") -> str:
    """Клик-группа с одним эффектом над фигурой sid: появление ("entr") или выделение ("emph")."""
    i = 100 + seed * 10
    return (f'<p:par><p:cTn id="{i}" fill="hold"><p:stCondLst><p:cond delay="indefinite"/></p:stCondLst><p:childTnLst>'
            f'<p:par><p:cTn id="{i + 1}" fill="hold"><p:stCondLst><p:cond delay="0"/></p:stCondLst><p:childTnLst>'
            f'<p:par><p:cTn id="{i + 2}" presetID="1" presetClass="{preset_class}" presetSubtype="0" fill="hold" '
            f'nodeType="{node}"><p:stCondLst><p:cond delay="0"/></p:stCondLst><p:childTnLst><p:set><p:cBhvr>'
            f'<p:cTn id="{i + 3}" dur="1" fill="hold"/><p:tgtEl><p:spTgt spid="{sid}"/></p:tgtEl><p:attrNameLst>'
            f'<p:attrName>style.visibility</p:attrName></p:attrNameLst></p:cBhvr><p:to><p:strVal val="visible"/></p:to>'
            f'</p:set></p:childTnLst></p:cTn></p:par></p:childTnLst></p:cTn></p:par></p:childTnLst></p:cTn></p:par>')


def media_timing(pics: list, groups: list, muted: dict | None = None) -> str:
    """Анимация запуска медиа. pics: (id, video|audio); groups: клик-группы из эффектов
    (clickEffect|withEffect|afterEffect, id, старт мс в группе, длительность мс); muted: {id: 'mute' | 'vol0'}."""
    muted = muted or {}
    ids = iter(range(10, 1000))
    seq = ""
    for g, effects in enumerate(groups):
        auto = effects[0][0] != "clickEffect"
        cond = '<p:cond delay="indefinite"/>' + ('<p:cond evt="onBegin" delay="0"><p:tn val="2"/></p:cond>'
                                                 if auto and g == 0 else "")
        subs, cur = [], None
        for kind, sid, start, dur in effects:
            if cur is None or kind != "withEffect":
                cur = [start, []]
                subs.append(cur)
            cur[1].append(
                f'<p:par><p:cTn id="{next(ids)}" presetID="1" presetClass="mediacall" presetSubtype="0" fill="hold" '
                f'nodeType="{kind}"><p:stCondLst><p:cond delay="{start - cur[0]}"/></p:stCondLst><p:childTnLst>'
                f'<p:cmd type="call" cmd="playFrom(0.0)"><p:cBhvr><p:cTn id="{next(ids)}" dur="{dur}" fill="hold"/>'
                f'<p:tgtEl><p:spTgt spid="{sid}"/></p:tgtEl></p:cBhvr></p:cmd></p:childTnLst></p:cTn></p:par>')
        body = "".join(f'<p:par><p:cTn id="{next(ids)}" fill="hold"><p:stCondLst><p:cond delay="{off}"/></p:stCondLst>'
                       f'<p:childTnLst>{"".join(e)}</p:childTnLst></p:cTn></p:par>' for off, e in subs)
        seq += (f'<p:par><p:cTn id="{next(ids)}" fill="hold"><p:stCondLst>{cond}</p:stCondLst>'
                f'<p:childTnLst>{body}</p:childTnLst></p:cTn></p:par>')
    nodes = ""
    for i, kind in pics:
        flag = ' mute="1"' if muted.get(i) == "mute" else ""
        vol = "0" if muted.get(i) == "vol0" else "80000"
        nodes += (f'<p:{kind}><p:cMediaNode vol="{vol}"{flag}><p:cTn id="{next(ids)}" fill="hold" display="0">'
                  f'<p:stCondLst><p:cond delay="indefinite"/></p:stCondLst></p:cTn><p:tgtEl><p:spTgt spid="{i}"/>'
                  f'</p:tgtEl></p:cMediaNode></p:{kind}>')
    return timing(seq, nodes)


def _slide_parts(n: int, slide: Slide) -> tuple[str, str, dict]:
    """XML слайда, XML связей, медиафайлы."""
    sid, tree, rels, media = 2, "", "", {}
    for i, text in enumerate(slide.texts):
        tree += _sp(sid, f"TextBox {sid}", text, min(300000 * i, int(HEIGHT * 0.7)))
        sid += 1
    kinds = [("video", v, "mp4") for v in slide.video_names()] + [("audio", a, "mp3") for a in slide.audio_names()]
    for k, (kind, name, ext) in enumerate(kinds):
        file = f"s{n}m{k + 1}.{ext}"
        data = f"{kind}{k + 1}".encode()
        if kind == "video" and k == 0 and slide.video_data is not None:
            data = slide.video_data
        media[f"ppt/media/{file}"] = data
        rels += f'<Relationship Id="rId{k + 1}" Type="{REL}/{kind}" Target="../media/{file}"/>'
        tree += _pic(sid, name, kind, f"rId{k + 1}")
        sid += 1
    for name in slide.shape_names:
        tree += _sp(sid, name, None, 0)
        sid += 1
    for _ in range(max(0, slide.extra_shapes - len(kinds) - len(slide.shape_names))):
        tree += _sp(sid, f"Shape {sid}", None, 0)
        sid += 1
    pic_tree, pic_rels, pic_media = _images(slide.pictures, sid, "rIdP")
    tree, rels, media = tree + pic_tree + "".join(slide.raw), rels + pic_rels, {**media, **pic_media}
    rels += f'<Relationship Id="rIdL" Type="{REL}/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>'
    anim = slide.timing_xml or (timing("".join(effect_group(c, "2") for c in range(slide.clicks)))
                                if slide.clicks else "")
    xml = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><p:sld {NS}><p:cSld><p:spTree><p:nvGrpSpPr>'
           f'<p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/>{tree}</p:spTree></p:cSld>'
           f'{anim}</p:sld>')
    rels_xml = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{rels}'
                f'</Relationships>')
    return xml, rels_xml, media


def make_pptx(folder: Path, slides: list, name: str = "TT_900_классика_ХХ_010127.pptx",
              layout: Union[list, None] = None) -> Path:
    """layout — картинки макета всех слайдов (имя, x, y, cx, cy), например логотип у верхнего края."""
    path = Path(folder) / name
    ids = "".join(f'<p:sldId id="{255 + n}" r:id="rId{n}"/>' for n in range(1, len(slides) + 1))
    pres_rels = "".join(f'<Relationship Id="rId{n}" Type="{REL}/slide" Target="slides/slide{n}.xml"/>'
                        for n in range(1, len(slides) + 1))
    types = "".join(f'<Override PartName="/ppt/slides/slide{n}.xml" ContentType="application/vnd.openxmlformats-'
                    f'officedocument.presentationml.slide+xml"/>' for n in range(1, len(slides) + 1))
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.'
                   'org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.'
                   'openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
                   '<Default Extension="mp4" ContentType="video/mp4"/><Default Extension="mp3" ContentType="audio/mpeg"/><Default Extension="png" ContentType="image/png"/>'
                   '<Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-'
                   f'officedocument.presentationml.presentation.main+xml"/>{types}</Types>')
        z.writestr("ppt/presentation.xml",
                   f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><p:presentation {NS}><p:sldIdLst>{ids}'
                   f'</p:sldIdLst><p:sldSz cx="12192000" cy="{HEIGHT}"/></p:presentation>')
        z.writestr("ppt/_rels/presentation.xml.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.'
                   f'openxmlformats.org/package/2006/relationships">{pres_rels}</Relationships>')
        lay_tree, lay_rels, lay_media = _images(layout or [], 2, "rId")
        z.writestr("ppt/slideLayouts/slideLayout1.xml",
                   f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><p:sldLayout {NS}><p:cSld><p:spTree>'
                   f'<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/>{lay_tree}'
                   f'</p:spTree></p:cSld></p:sldLayout>')
        z.writestr("ppt/slideLayouts/_rels/slideLayout1.xml.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.'
                   f'openxmlformats.org/package/2006/relationships">{lay_rels}</Relationships>')
        written = set()
        for part, data in lay_media.items():
            z.writestr(part, data)
            written.add(part)
        for n, slide in enumerate(slides, 1):
            xml, rels, media = _slide_parts(n, slide)
            z.writestr(f"ppt/slides/slide{n}.xml", xml)
            z.writestr(f"ppt/slides/_rels/slide{n}.xml.rels", rels)
            for part, data in media.items():
                if part not in written:             # одна и та же картинка на нескольких слайдах — один файл
                    z.writestr(part, data)
                    written.add(part)
    return path


# ---------- исправные пакеты по каркасам типов ----------

CLASSIC_NAMES = ["ЖАТТЫҒУ", "ТАЗА ЛОГИКА", "МЕДИА", "ТАҚЫРЫП", "КАПИТАНДЫҚ", "ПЛЮС"]
THEMED_NAMES = ["ЖАТТЫҒУ", "ТАЗА ЛОГИКА", "МЕДИА", "ТАҚЫРЫП", "НАЙЗАҒАЙ", "ПЛЮС"]
MUSIC_NAMES = ["ЖАТТЫҒУ", "МАТРИЦА", "САУНДТРЕК", "ДУЭТ", "ХИТ", "КЛИП", "ПЛЮС"]
ROMAN = ["I", "II", "III", "IV", "V", "VI", "VII"]
# файл видео-названия для каждой пары (номер раунда, название); conftest подменяет ими таблицу CRC
TITLE_VIDEOS = {(n, name): f"title {n} {name}".encode()
                for names in (CLASSIC_NAMES, THEMED_NAMES, MUSIC_NAMES) for n, name in enumerate(names, 1)}


def question_text(r: int, q: int) -> str:
    return f"Вопрос{r}х{q} альфа{r}х{q} бета{r}х{q} гамма{r}х{q} дельта{r}х{q}"


def number_row(count: int, current: int) -> list:
    """Ряд номеров вопросов внизу слайда: пройденные и текущий — жирные."""
    return [(str(i), 'b="1"') if i <= current else str(i) for i in range(1, count + 1)]


def question(r: int, q: int, count: int) -> Slide:
    return Slide([f"{r}-КЕЗЕҢ", question_text(r, q)] + number_row(count, q))


def chance(r: int, song: int, n: int) -> Slide:
    """Попытка раунда Shazam музыкального шаблона: «1.2-СҰРАҚ»."""
    return Slide([f"{r}-КЕЗЕҢ", f"{song}.{n}-СҰРАҚ", f"{n}-мүмкіндік. Орындаушыны атаңыз."])


def answer(r: int, q: int, count: int) -> Slide:
    return Slide([f"{r}-КЕЗЕҢ", question_text(r, q), f"Ответ{r}х{q}"] + number_row(count, q))


def round_slides(r: int, name: str, count: int, repeat: bool, says: str | None = None, seconds: int = 30) -> list:
    """Раунд: видео-название, заставка, слайд правил, вопросы, повтор, таймер сдачи бланков, ответы.
    says — что слайд правил говорит про повтор; None — по факту."""
    says = says if says is not None else ("Бұл кезең сұрақтары қайталанады" if repeat
                                          else "Бұл кезең сұрақтары қайталанбайды")
    out = [Slide(videos=1, video_data=TITLE_VIDEOS.get((r, name), b"unknown title"), clicks=0),
           Slide([f"{ROMAN[r - 1]} КЕЗЕҢ {name}", "сұрақ", str(count), "секунд", str(seconds), "ұпай", "1"]),
           Slide([f"{ROMAN[r - 1]} КЕЗЕҢ {name}", says])]
    out += [question(r, q, count) for q in range(1, count + 1)]
    if repeat:
        out += [Slide(["СҰРАҚТАРДЫ ҚАЙТАЛАУ"])] + [question(r, q, count) for q in range(1, count + 1)]
    out += [timer(), Slide(["ДҰРЫС ЖАУАПТАР"])] + [answer(r, q, count) for q in range(1, count + 1)]
    return out


def timer() -> Slide:
    """Таймер сдачи бланков перед ответами раунда (у франшизы надпись чаще на макете, видео — на нём же)."""
    return Slide(["ПАРАҚТАРДЫ ТАПСЫРАМЫЗ"], videos=1)


def opening(number: int = 900, date: str = "01.01.2027") -> list:
    return [Slide(["Мұқият болыңыз! Осы құжаттағы материал — зияткерлік меншік."]),
            Slide([f"№{number}", date]),
            Slide(["ОЙЫН БАРЫСЫ", "1. Сұрақты тыңдаңыз", "2. Тобыңызда талқылаңыз"]),
            Slide(["Серіктестеріміз"]),
            Slide(["ТАПСЫРЫС БЕРУДІ ҰМЫТПАҢЫЗДАР:)"])]


def promo() -> Slide:
    return Slide(videos=["teztap-online-promo-16x9"])


def stories() -> Slide:
    return Slide(["INSTA STORIES БАЙҚАУЫ", "@teztap.kz белгілеңіз"])


def full(text: str) -> Slide:
    """Слайд лиги или места из актуального шаблона: интрига, музыка выхода."""
    return Slide(["ШОҚ ҚЫЗДАР", text], videos=4, audios=2, clicks=3, extra_shapes=7)


def old(text: str) -> Slide:
    """То же из старого шаблона."""
    return Slide(["ШОҚ ҚЫЗДАР", text], videos=1, audios=0, clicks=2, extra_shapes=5)


def closing(ending: list) -> list:
    return [promo(), stories(), Slide(["INSTA STORIES БАЙҚАУ ЖЕҢІМПАЗЫ"])] + [full(e) for e in ending] + \
        [Slide(["ЖАЛПЫ ҰПАЙЛАР"], audios=1, clicks=1, extra_shapes=2)]


def _package(names: list, counts: list, repeat_in: set, half: int, ending: list) -> list:
    out = opening()
    for r, (name, count) in enumerate(zip(names, counts), 1):
        out += round_slides(r, name, count, r in repeat_in)
        if r == half:
            out += [promo(), stories(), Slide(["АРАЛЫҚ ҰПАЙЛАР"], audios=1, clicks=1, extra_shapes=2)]
    return out + closing(ending)


LEAGUES = ["Үздік капитан", "ashyq liga", "jogary liga", "super liga"]
PLACES = ["3-oryn", "2-oryn", "1-oryn"]


def classic() -> list:
    return _package(CLASSIC_NAMES, [7, 7, 7, 9, 4, 7], {1, 2, 3, 4, 5}, 3, LEAGUES)


def themed() -> list:
    return _package(THEMED_NAMES, [7, 7, 7, 7, 14, 7], {1, 2, 3, 4}, 3, PLACES)


def music() -> list:
    return _package(MUSIC_NAMES, [10] * 7, set(), 4, PLACES)


def find(slides: list, needle: str) -> int:
    """Индекс первого слайда, в тексте которого есть needle."""
    for i, s in enumerate(slides):
        if any(needle in (t if isinstance(t, str) else t[0]) for t in s.texts):
            return i
    raise LookupError(needle)


def where(slides: list, r: int, q: int, which: int = 0) -> int:
    """Индекс слайда вопроса q раунда r: which 0 — вопрос, 1 — повтор (или ответ, если повтора нет), 2 — ответ."""
    hits = [i for i, s in enumerate(slides) if question_text(r, q) in s.texts]
    return hits[which]


def answer_key(counts: list) -> dict:
    """Файл ответов исправного пакета: раунд → строки."""
    return {r: [f"Ответ{r}х{q}" for q in range(1, count + 1)] for r, count in enumerate(counts, 1)}


def make_docx(folder: Path, answers: dict, name: str = "TT_900_Жауаптар.docx") -> Path:
    """Файл ответов: по абзацу «N-кезең» и строки ответов под ним."""
    paras = "".join(f"<w:p><w:r><w:t>{escape(line)}</w:t></w:r></w:p>"
                    for r, lines in answers.items() for line in [f"{r}-кезең"] + [f"{i}. {a}" for i, a in enumerate(lines, 1)])
    path = Path(folder) / name
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/document.xml", '<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://schemas.'
                   f'openxmlformats.org/wordprocessingml/2006/main"><w:body>{paras}</w:body></w:document>')
    return path
