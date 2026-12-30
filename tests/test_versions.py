import pytest
from huaxu.matching import ready
from huaxu.files import export_copy


def test_redo_and_update_are_candidates(setup_batch):
    s,t,w,p,j = setup_batch(2)
    s.approve(t,j,s.task(t)["revision"])
    w.step()
    i,b = list(ready(s.task(t)))
    old = s.selected(t)
    row = s.task(t)["rows"][-1]
    s.edit(t,i,row["id"],row["name"],"新文案","新要求")
    assert s.stale(t,j)
    job = s.revise(t,i,j,"放大标题","local","redo-1",source="local")
    assert w.step()
    assert len(p.bodies[-1]["input"]["messages"][0]["content"]) == 2
    assert "新文案" not in str(p.bodies[-1])
    assert old == s.selected(t)
    with pytest.raises(ValueError):
        s.choose(t,b,old[b],job)
    s.choose(t,i,j,job)
    with pytest.raises(ValueError):
        s.choose(t,i,j,job)
    blank = s.revise(t,i,job,"","local","redo-2")
    w.step()
    assert "放大标题" not in str(p.bodies[-1])
    assert len(p.bodies[-1]["input"]["messages"][0]["content"]) == 3
    assert s.selected(t)[i] == job
    s.choose(t,i,job,j)
    assert len(p.bodies)==4 and s.selected(t)==old
    update = s.revise(t,i,j,"","local","update",update=True)
    w.step()
    assert "新文案" in str(p.bodies[-1]) and s.selected(t)==old
    s.choose(t,i,j,update)
    assert not s.stale(t,update)
    assert s.selected(t)[b] == old[b]
    assert len(s.versions(t,i)) == 4
    s.update(t,common="需要新样图")
    with pytest.raises(ValueError,match="样图"):
        s.revise(t,i,update,"","local","update2",update=True)


def test_export_only_selected_repeated_and_missing(setup_batch, tmp_path):
    s,t,w,p,j = setup_batch(2)
    s.approve(t,j,s.task(t)["revision"])
    w.step()
    item = s.job(t,j)["item"]
    s.revise(t,item,j,"","local","redo")
    w.step()
    folder = tmp_path/"导出"
    assert len(s.export(t,folder)["saved"])==2
    assert len(s.export(t,folder)["saved"])==2
    assert len(list(folder.glob("*.png"))) == 4
    s.output(s.job(t,j)).unlink()
    report = s.export(t,folder)
    assert len(report["failed"]) == len(report["saved"]) == 1
    with pytest.raises(ValueError):
        s.export(t,s.root/"tasks")


def test_safe_windows_names(tmp_path):
    from tests.conftest import png
    dest = tmp_path/"导出"
    dest.mkdir()
    (dest/"a.png").write_bytes(b"keep")
    for n in ("A","CON","A","x?", "x*", "..\\file", " " , "长"*400, "LPT1.txt"):
        name = export_copy(dest,n,png())
        assert (dest/name).parent == dest and name.lower() != "con.png"
    assert len(list(dest.iterdir())) == 10 and (dest/"a.png").read_bytes()==b"keep"

