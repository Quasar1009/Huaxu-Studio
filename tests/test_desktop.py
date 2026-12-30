import os
import pytest
from huaxu.bridge import Bridge
from huaxu.credentials import Vault
from huaxu.service import Service


@pytest.mark.skipif(os.name!="nt", reason="Windows DPAPI")
def test_key_round_trip_without_echo_and_failure(tmp_path, monkeypatch):
    v = Vault(tmp_path)
    ref = v.save("private-test")
    assert v.read(ref) == "private-test"
    assert b"private-test" not in v.path.read_bytes()
    def broken(*args):
        raise OSError("disk")
    monkeypatch.setattr("huaxu.credentials.atomic",broken)
    with pytest.raises(OSError):
        v.save("replacement")
    assert v.read(ref) == "private-test"
    v.clear()
    with pytest.raises(ValueError):
        v.read(ref)


def test_bridge_empty_and_restricted(tmp_path):
    a = Bridge(Service(tmp_path))
    assert [s for s in dir(a) if not s.startswith("_")] == ["command"]
    state = a.command("state",{})["data"]
    assert not state["groups"] and not state["jobs"] and not state["configured"]
    assert not a.command("file", {"path":str(tmp_path)})["ok"]
    assert not a.command("preview", {"file":"../../state.db"})["ok"]
    assert not a.command("open", {"id":"../../state.db"})["ok"]
    assert not a.command("update", {"fields":{"rows":[{}]}})["ok"]
    assert not a.command("sample",{"id":"test"})["ok"]


def test_probe_does_not_blame_export_for_unreadable_credential(tmp_path,monkeypatch):
    bridge=Bridge(Service(tmp_path))
    def unreadable(ref):
        raise PermissionError("private filename")
    monkeypatch.setattr(bridge._vault,"reference",lambda: "saved")
    monkeypatch.setattr(bridge._vault,"read",unreadable)
    result=bridge.command("settings.test",{})
    assert not result["ok"] and "密钥" in result["message"]
    assert "目录" not in result["message"] and "private" not in result["message"]


def test_probe_missing_key_is_actionable(tmp_path):
    result=Bridge(Service(tmp_path)).command("settings.test",{})
    assert not result["ok"] and "输入" in result["message"]


@pytest.mark.skipif(os.name!="nt", reason="Windows DPAPI")
def test_bridge_permissions_and_persistence(new_task):
    s,t = new_task(1)
    bridge = Bridge(s)
    call = bridge.command
    state = call("state",{})["data"]
    assert state["ready"] == 1 and state["sizeText"] == "960*1280"
    assert call("settings.save", {"key":"secret-test"})["ok"]
    assert "secret-test" not in str(call("state",{}))
    assert not call("sample",{"id":state["groups"][0]["id"]})["ok"]
    p = dict(task=t,revision=state["revision"],id=state["groups"][0]["id"], consent=True, op="sample")
    assert call("sample",p)["ok"]
    assert not call("sample",dict(p, revision=0))["ok"]
    s.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    assert b"secret-test" not in (s.root/"state.db").read_bytes()
    assert call("settings.clear",{})["ok"]
    assert not call("state",{})["data"]["configured"]


def test_state_sample_gallery(setup_batch):
    s,t,w,p,j = setup_batch(2)
    b = Bridge(s)
    state = b.command("state",{})["data"]
    assert state["jobs"][0]["available"] and not state["selected"]
    assert b.command("preview",{"file":j})["data"].startswith("data:image/png")
    s.approve(t,j,state["revision"])
    w.step()
    state = b.command("state",{})["data"]
    assert len(state["selected"]) == state["progress"]["已完成"] == 2
    assert "private-url" not in str(state)



@pytest.mark.skipif(os.name!="nt", reason="Windows DPAPI")
def test_restored_key_resumes_known_task_only(tmp_path, setup_batch):
    from huaxu.jobs import Worker
    from huaxu.matching import ready
    s,t,_,p,j=setup_batch(1)
    v=Vault(tmp_path)
    first=v.save("test-A")
    key=s.sample(t,next(iter(ready(s.task(t)))),first,"second")
    s.db.execute("UPDATE jobs SET state='remote_pending',remote='remote' WHERE id=?",(key,))
    v.save("test-B")
    with pytest.raises(ValueError):
        v.read(first)
    assert Vault(tmp_path).save("test-A")==first
    w=Worker(s,lambda ref: p if v.read(ref)=="test-A" else None)
    w.recover()
    w.step()
    assert s.job(t,key)["state"]=="succeeded" and len(p.bodies)==1


def test_retry_discloses_parent_and_current_instruction(setup_batch):
    s,t,w,p,j=setup_batch(1)
    s.approve(t,j,s.task(t)["revision"])
    jid=s.revise(t,s.job(t,j)["item"],j,"文字上移","local","one-image",source="local")
    s.db.execute("UPDATE jobs SET state='failed' WHERE id=?",(jid,))
    details=Bridge(s).command("retry.details",dict(task=t,revision=s.task(t)["revision"],id=jid))
    assert details["ok"]
    assert "文字上移" in details["data"] and "当前成品 V1" in details["data"]
