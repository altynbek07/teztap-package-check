import json

from teztap_check.acks import acks_path, add_ack, load_acks, split
from teztap_check.finding import Finding

from factory import classic, make_pptx

F1 = Finding("promo", "minor", "Нет промо-ролика", (), "мало")
F2 = Finding("labels", "important", "надпись", (46, 54), "2:6-кезең", "labels")


def test_acked_finding_moves_to_confirmed(tmp_path):
    pptx = make_pptx(tmp_path, classic())
    add_ack(pptx, F1.key, "в этой игре перерыв один", "2026-12-11")
    opened, confirmed = split([F1, F2], load_acks(pptx))
    assert opened == [F2] and confirmed == [F1]
    saved = json.loads(acks_path(pptx).read_text(encoding="utf-8"))
    assert saved["подтверждено"][0]["причина"] == "в этой игре перерыв один"


def test_ack_twice_keeps_one_record_with_the_last_reason(tmp_path):
    pptx = make_pptx(tmp_path, classic())
    add_ack(pptx, F1.key, "раз", "2026-12-11")
    add_ack(pptx, F1.key, "два", "2026-12-12")
    assert [a["причина"] for a in load_acks(pptx).values()] == ["два"]


def test_fixed_copy_shares_acks_with_the_original(tmp_path):
    pptx = make_pptx(tmp_path, classic())
    copy = make_pptx(tmp_path, classic(), pptx.stem + " түзетілді 2.pptx")
    assert acks_path(copy) == acks_path(pptx) and acks_path(pptx).name == pptx.stem + ".проверка.json"


def test_ack_file_with_broken_json_is_reported_not_fatal(tmp_path):
    pptx = make_pptx(tmp_path, classic())
    acks_path(pptx).write_text("{не json", encoding="utf-8")
    warnings = []
    assert load_acks(pptx, warnings) == {} and "проверка.json" in warnings[0]


def test_no_ack_file(tmp_path):
    assert load_acks(make_pptx(tmp_path, classic())) == {}


def test_broken_acks_file_is_not_overwritten(tmp_path):
    import pytest
    pptx = make_pptx(tmp_path, classic())
    acks_path(pptx).write_text("{не json", encoding="utf-8")
    with pytest.raises(ValueError, match="не читается"):
        add_ack(pptx, F1.key, "так задумано", "24.12.2026")
    assert acks_path(pptx).read_text(encoding="utf-8") == "{не json"
