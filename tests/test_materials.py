from openpyxl import load_workbook
import pytest

from tests.conftest import excel, png
from huaxu.imports import read_sheet, template
from huaxu.matching import groups
from huaxu.service import Service


def counts(s, t):
    matches = groups(s.task(t))
    ok = sum(not g["errors"] for g in matches)
    return ok, len(matches)-ok


@pytest.mark.parametrize("order", ["images", "sheet"])
def test_ten_out_of_order(new_task, order):
    s, t = new_task(10, order)
    assert counts(s,t) == (10,0)
    for g in groups(s.task(t)):
        assert g["rows"][0]["copy"] == "中文\n  " + g["name"] + "，0.5%！"
    assert counts(Service(s.root), t) == (10,0)


def test_mismatch_link_undo_and_reload_guard(new_task, tmp_path):
    s, t = new_task(6, mismatch=True)
    assert counts(s,t) == (5,2)
    a,b = [g for g in groups(s.task(t)) if g["errors"]]
    row = b["rows"][0]
    s.edit(t, a["images"][0]["id"], row["id"], a["name"], row["copy"], "")
    assert counts(s,t) == (6,0)
    assert s.prepare(t, tmp_path / "中文.xlsx")["edited"] == 1
    with pytest.raises(ValueError):
        s.prepare(t, excel(tmp_path/"bad.xlsx", [], ["产品名称","产品名称"]))
    assert counts(s,t) == (6,0)
    s.undo(t)
    assert counts(s,t) == (5,2)


def test_conflicts_formulas_and_bad_files(new_task, tmp_path):
    s,t = new_task(1)
    bad = tmp_path/"精华.v00.png"
    bad.write_bytes(b"bad")
    s.images(t,[bad])
    data = s.prepare(t, excel(tmp_path/"dup.xlsx", [
        (" 精华.v00 ","x"), ("精华.v00","=C3"), ("","a"), ("","b"),
        ("A 01", " "), ("A01","ok"), ("a01","ok"), ("Ａ01","ok"), ("", "")]))
    s.apply(t, data)
    assert counts(s,t) == (0,7)
    g = groups(s.task(t))[0]
    assert len(g["images"]) == len(g["rows"]) == 2
    assert len(g["errors"]) >= 4 and "公式" in str(g["errors"])
    s.exclude(t,g["images"][1]["id"])
    s.exclude(t,g["rows"][1]["id"])
    assert counts(s,t) == (1,6)


def test_excel_text_and_template(tmp_path):
    file = tmp_path/"测试.xlsx"
    template(file)
    sheet = load_workbook(file).active
    assert [v.value for v in sheet[1]] == ["产品名称","排版文案","补充要求"]
    assert sheet["A2"].number_format == "@" and sheet["B2"].alignment.wrap_text
    rows = read_sheet(excel(file, [(" 文  \n  案 ", " 001 "), ("=1+1", 5)],
                            ["排版文案"," 产品名称 "]))["rows"]
    assert rows[0]["name"] == "001" and rows[0]["copy"] == " 文  \n  案 "
    assert rows[1]["line"] == 3 and len(rows[1]["errors"]) == 2


def test_preview_revision_and_clone(new_task, tmp_path):
    s,t = new_task(1)
    p = s.prepare(t, tmp_path/"中文.xlsx")
    s.update(t, common="新要求")
    with pytest.raises(ValueError):
        s.apply(t, p)
    other = s.create(t)
    assert s.task(other)["common"] == "新要求" and not groups(s.task(other))
    assert s.file(other,s.task(other)["ref"]["file"]).exists()

