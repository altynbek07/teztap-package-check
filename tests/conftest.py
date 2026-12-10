import sys
import zlib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT, ROOT / "tests"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))


@pytest.fixture(autouse=True)
def factory_round_titles(monkeypatch):
    """Видео-названия раундов узнаются по CRC-32 файла. Настоящих видео франшизы в репозитории нет —
    в тестах таблица подменяется на файлы фабрики."""
    import factory
    from teztap_check import reading
    table = {zlib.crc32(data): key for key, data in factory.TITLE_VIDEOS.items()}
    monkeypatch.setattr(reading, "ROUND_TITLES", table, raising=False)
