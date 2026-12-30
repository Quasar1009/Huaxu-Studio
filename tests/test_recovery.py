import pytest

from tests.conftest import png
from huaxu.files import atomic
from huaxu.providers.bailian import RemoteError
from huaxu.jobs import Worker


def fail(*args):
    raise RemoteError("超时")


def test_unknown_no_automatic_resubmit(setup_batch, monkeypatch):
    s,t,w,p,j = setup_batch()
    s.approve(t,j,s.task(t)["revision"])
    monkeypatch.setattr(p,"submit",fail)
    w.step()
    w.recover()
    row = s.one("SELECT id FROM jobs WHERE state='unknown'")
    assert row and not w.step()
    with pytest.raises(ValueError):
        s.retry(t,row["id"])
    monkeypatch.undo()
    s.retry(t,row["id"],confirmed=True)
    s.control(t,"resume")
    while w.step():
        pass
    assert len(p.bodies) == 3 and s.progress(t)["已完成"] == 3


def test_known_remote_only_poll_and_pending_pause(setup_batch, monkeypatch):
    s,t,w,p,j = setup_batch()
    s.approve(t,j,s.task(t)["revision"])
    monkeypatch.setattr(p,"poll",lambda _: ("RUNNING",""))
    w.step()
    monkeypatch.undo()
    w = Worker(s, lambda _:p)
    w.recover()
    assert w.step() and not w.step()
    assert p.queries[-1] == "task-2" and len(p.bodies) == 2
    assert s.task(t)["paused"] and s.progress(t)["等待中"] == 1


def test_atomic_rename_crash_and_submitting(setup_batch):
    s,t,w,p,j = setup_batch()
    s.approve(t,j,s.task(t)["revision"])
    a,b = s.all("SELECT id FROM jobs WHERE state='queued'")
    s.db.execute("UPDATE jobs SET state='submitting' WHERE id=?",tuple(a))
    s.db.execute("UPDATE jobs SET state='downloading',remote='saved' WHERE id=?",tuple(b))
    atomic(s.output(s.job(t,b[0])),png())
    w.recover()
    w.recover()
    assert not w.step() and len(p.bodies)==len(p.queries)==1
    assert s.job(t,a[0])["state"] == "unknown"
    assert len(s.selected(t)) == 2


@pytest.mark.parametrize("error", [OSError("disk"), RemoteError("expired","download_failed")])
def test_redownload(setup_batch, monkeypatch, error):
    s,t,w,p,j = setup_batch(2)
    s.approve(t,j,s.task(t)["revision"])
    def broken(*a):
        raise error
    monkeypatch.setattr(p,"download",broken)
    w.step()
    row = s.one("SELECT id FROM jobs WHERE state='download_failed'")
    assert row and len(s.selected(t)) == 1
    monkeypatch.undo()
    s.reconcile(t,row[0])
    assert w.step() and len(p.bodies) == 2 and len(s.selected(t)) == 2


def test_missing_output_can_be_recovered(setup_batch):
    s,t,w,p,j = setup_batch(1)
    s.approve(t,j,s.task(t)["revision"])
    s.output(s.job(t,j)).unlink()
    w.recover()
    assert s.job(t,j)["state"] == "download_failed"
    s.reconcile(t,j)
    assert w.step() and len(p.bodies) == 1
    assert s.one("SELECT count(*) FROM versions")[0] == 1



@pytest.mark.parametrize("kind", ["sample","batch"])
def test_missing_selected_regeneration_keeps_current_until_choice(setup_batch, kind):
    from huaxu.bridge import Bridge
    s,t,w,p,j = setup_batch(2)
    s.approve(t,j,s.task(t)["revision"])
    w.step()
    old = s.one("SELECT id,item FROM jobs WHERE kind=?",kind)
    s.output(s.job(t,old["id"])).unlink()
    w.recover()
    new = s.retry(t,old["id"],confirmed=True)
    assert w.step()
    state = Bridge(s).command("state",{})["data"]
    assert set(state["selected"].values()).issubset({a["id"] for a in state["jobs"]})
    assert s.job(t,new)["kind"] != "sample"
    assert len(p.bodies) == 3
    assert s.selected(t)[old["item"]]==old["id"]
    s.choose(t,old["item"],old["id"],new)
    assert s.selected(t)[old["item"]]==new


@pytest.mark.parametrize("broken", ["empty","corrupt","missing"])
def test_changed_file_while_running_redownload_only(setup_batch,broken):
    from huaxu.bridge import Bridge
    s,t,w,p,j = setup_batch(1)
    s.approve(t,j,s.task(t)["revision"])
    path=s.output(s.job(t,j))
    if broken == "missing":
        path.unlink()
    else:
        path.write_bytes(b"not png" if broken=="corrupt" else b"")
    b=Bridge(s)
    state=b.command("state",{})["data"]
    assert not state["jobs"][0]["available"] and state["progress"]["失败"]==1
    s.reconcile(t,j)
    w.step()
    assert len(p.bodies)==1 and path.read_bytes()==png()


def test_corrupt_at_restart(setup_batch):
    s,t,w,p,j = setup_batch(1)
    s.output(s.job(t,j)).write_bytes(b"not an image")
    w.recover()
    assert s.job(t,j)["state"]=="download_failed"
