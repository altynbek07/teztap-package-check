"""Работа с файлом .pptx на уровне OOXML.

Презентации весят до 500 МБ, из них 99% — медиа, уложенные в архив без сжатия.
Поэтому Deck не распаковывает файл целиком: он держит индекс частей, читает
только то, что нужно, и при сохранении копирует нетронутые части байт в байт.
"""

from __future__ import annotations

import html
import re
import shutil
import zipfile
from pathlib import Path

CONTENT_TYPES = "[Content_Types].xml"
PRESENTATION = "ppt/presentation.xml"
PRESENTATION_RELS = "ppt/_rels/presentation.xml.rels"

RELS_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
SLIDE_TYPE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide"
SLIDE_CONTENT_TYPE = (
    "application/vnd.openxmlformats-officedocument.presentationml.slide+xml"
)


class Deck:
    """Презентация, открытая для чтения и правки.

    Изменения копятся в памяти и применяются к новому файлу при save().
    Исходный файл никогда не меняется.
    """

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self._zip = zipfile.ZipFile(self.path)
        self._names = set(self._zip.namelist())
        self._changed: dict[str, bytes] = {}
        self._removed: set[str] = set()

    # ---------- части архива ----------

    def exists(self, part: str) -> bool:
        return part in self._changed or (
            part in self._names and part not in self._removed
        )

    def read(self, part: str) -> bytes:
        if part in self._changed:
            return self._changed[part]
        if part in self._removed or part not in self._names:
            raise KeyError(f"нет части {part}")
        return self._zip.read(part)

    def text(self, part: str) -> str:
        return self.read(part).decode("utf-8")

    def size(self, part: str) -> int:
        """Размер части. Для нетронутых берётся из индекса архива, без чтения."""
        if part in self._changed:
            return len(self._changed[part])
        if part in self._removed or part not in self._names:
            raise KeyError(f"нет части {part}")
        return self._zip.getinfo(part).file_size

    def checksum(self, part: str) -> tuple[int, int]:
        """(размер, CRC-32) нетронутой части — из индекса архива, без чтения."""
        info = self._zip.getinfo(part)
        return info.file_size, info.CRC

    def broken_parts(self) -> list[str]:
        """Части, у которых данные не сходятся с контрольной суммой архива.

        Такой файл PowerPoint открывает с предложением «восстановить» и теряет
        картинку. Проверка читает весь архив: на 500 МБ — пара секунд.
        """
        bad = []
        for info in self._zip.infolist():
            try:
                with self._zip.open(info) as f:
                    while f.read(1 << 22):
                        pass
            except zipfile.BadZipFile:
                bad.append(info.filename)
        return bad

    def write(self, part: str, data: bytes | str) -> None:
        if isinstance(data, str):
            data = data.encode("utf-8")
        self._changed[part] = data
        self._removed.discard(part)

    def remove(self, part: str) -> None:
        self._changed.pop(part, None)
        self._removed.add(part)

    def parts(self) -> list[str]:
        live = [n for n in self._names if n not in self._removed]
        live += [n for n in self._changed if n not in self._names]
        return sorted(set(live))

    # ---------- слайды ----------

    def slide_order(self) -> list[str]:
        """Части слайдов в порядке показа."""
        rid_to_part = self._presentation_rid_map()
        xml = self.text(PRESENTATION)
        order = []
        for m in re.finditer(r"<p:sldId\b[^>]*r:id=\"([^\"]+)\"", xml):
            part = rid_to_part.get(m.group(1))
            if part:
                order.append(part)
        return order

    def slide_rels(self, slide_part: str) -> str:
        return _rels_part(slide_part)

    def rel_targets(self, part: str) -> dict[str, str]:
        """rId -> путь части, на которую он указывает (нормализованный)."""
        rels = _rels_part(part)
        if not self.exists(rels):
            return {}
        base = part.rsplit("/", 1)[0]
        out = {}
        for m in re.finditer(r"<Relationship\b([^>]*)/>", self.text(rels)):
            attrs = m.group(1)
            rid = _attr(attrs, "Id")
            target = _attr(attrs, "Target")
            if not rid or not target:
                continue
            if 'TargetMode="External"' in attrs:
                out[rid] = target
            else:
                out[rid] = _normalize(base, target)
        return out

    def used_rids(self, part: str) -> set[str]:
        """rId, на которые ссылается сам XML части."""
        return set(re.findall(r'r:(?:id|embed|link|pict|dm|lo|qs|cs)="(rId\d+)"',
                              self.text(part)))

    # ---------- сохранение ----------

    def save(self, target: str | Path) -> Path:
        target = Path(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(target.suffix + ".tmp")

        source_infos = {i.filename: i for i in self._zip.infolist()}
        with zipfile.ZipFile(tmp, "w") as out:
            for name in self.parts():
                if name in self._changed:
                    info = source_infos.get(name)
                    compress = info.compress_type if info else zipfile.ZIP_DEFLATED
                    out.writestr(name, self._changed[name], compress_type=compress)
                else:
                    info = source_infos[name]
                    out.writestr(info, self._zip.read(name),
                                 compress_type=info.compress_type)
        shutil.move(str(tmp), str(target))
        return target

    def close(self) -> None:
        self._zip.close()

    def __enter__(self) -> "Deck":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    # ---------- внутреннее ----------

    def _presentation_rid_map(self) -> dict[str, str]:
        return self.rel_targets(PRESENTATION)

    def next_rid(self, part: str) -> str:
        rels = _rels_part(part)
        existing = re.findall(r'Id="rId(\d+)"', self.text(rels)) if self.exists(rels) else []
        nums = [int(n) for n in existing] or [0]
        return f"rId{max(nums) + 1}"

    def add_rel(self, part: str, rel_type: str, target: str) -> str:
        """Добавляет связь в .rels части и возвращает новый rId."""
        rels = _rels_part(part)
        if not self.exists(rels):
            self.write(rels,
                       '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\r\n'
                       f'<Relationships xmlns="{RELS_NS}"></Relationships>')
        rid = self.next_rid(part)
        xml = self.text(rels)
        entry = f'<Relationship Id="{rid}" Type="{rel_type}" Target="{html.escape(target)}"/>'
        self.write(rels, xml.replace("</Relationships>", entry + "</Relationships>"))
        return rid

    def set_rel_target(self, part: str, rid: str, target: str) -> None:
        """Перенаправляет существующую связь на другую часть."""
        rels = _rels_part(part)
        xml = self.text(rels)
        m = re.search(rf'<Relationship\b[^>]*Id="{re.escape(rid)}"[^>]*/>', xml)
        if not m:
            raise LookupError(f"{part}: нет связи {rid}")
        entry = re.sub(r'Target="[^"]*"', lambda _: f'Target="{html.escape(target)}"', m.group(0))
        entry = re.sub(r'\s+TargetMode="External"', "", entry)   # цель — часть пакета, не внешний файл
        self.write(rels, xml[: m.start()] + entry + xml[m.end() :])

    def drop_rel(self, part: str, rid: str) -> None:
        rels = _rels_part(part)
        if not self.exists(rels):
            return
        xml = self.text(rels)
        xml = re.sub(rf'<Relationship\b[^>]*Id="{re.escape(rid)}"[^>]*/>', "", xml)
        self.write(rels, xml)

    def set_content_type(self, part: str, content_type: str) -> None:
        xml = self.text(CONTENT_TYPES)
        name = "/" + part
        if f'PartName="{name}"' in xml:
            return
        entry = f'<Override PartName="{name}" ContentType="{content_type}"/>'
        self.write(CONTENT_TYPES, xml.replace("</Types>", entry + "</Types>"))

    def drop_content_type(self, part: str) -> None:
        xml = self.text(CONTENT_TYPES)
        xml = re.sub(rf'<Override\b[^>]*PartName="/{re.escape(part)}"[^>]*/>', "", xml)
        self.write(CONTENT_TYPES, xml)

    def ensure_default_type(self, extension: str, content_type: str) -> None:
        xml = self.text(CONTENT_TYPES)
        if re.search(rf'<Default\b[^>]*Extension="{re.escape(extension)}"', xml, re.I):
            return
        entry = f'<Default Extension="{extension}" ContentType="{content_type}"/>'
        self.write(CONTENT_TYPES, xml.replace("<Override", entry + "<Override", 1))


# ---------- вспомогательное ----------


def _rels_part(part: str) -> str:
    head, _, tail = part.rpartition("/")
    return f"{head}/_rels/{tail}.rels"


def _attr(attrs: str, name: str) -> str | None:
    # значение атрибута в XML экранировано: «&amp;» в пути — это «&» в имени части
    # (TT_249: картинка «image79.org&utm_campaign=…» считалась ничьей и удалялась)
    m = re.search(rf'{name}="([^"]*)"', attrs)
    return html.unescape(m.group(1)) if m else None


def _normalize(base: str, target: str) -> str:
    """Схлопывает ../ в пути связи относительно каталога части."""
    parts = base.split("/") if base else []
    for chunk in target.split("/"):
        if chunk in ("", "."):
            continue
        if chunk == "..":
            if parts:
                parts.pop()
        else:
            parts.append(chunk)
    return "/".join(parts)
