import pytest
from huaxu.matching import ready
from huaxu.jobs import Worker


@pytest.mark.parametrize("count", [10, 1])
def test_approve_double_click_and_count(setup_batch, count):
    s,t,w,p,j = setup_batch(count)
    rev = s.task(t)["revision"]
    assert not s.selected(t)
    assert s.approve(t,j,rev) == count-1
    assert s.approve(t,j,rev) == count-1
    assert len(s.selected(t)) == 1
    while w.step():
        pass
    assert len(s.selected(t)) == len(p.bodies) == count
    assert all(len(b["input"]["messages"][0]["content"]) == 3 for b in p.bodies)
    assert s.progress(t)["已完成"] == count


def test_batch_only_enqueues_checked_matches(setup_batch):
    s,t,w,p,j = setup_batch(4, mismatch=True)
    first,second,third = ready(s.task(t))
    rev = s.task(t)["revision"]
    for invalid in ([], [second], [first,first], [first,"unknown"]):
        with pytest.raises(ValueError):
            s.approve(t,j,rev,items=invalid)
    with pytest.raises(ValueError):
        s.approve(t,j,rev,items=[first,third],overrides={second:"未选中"})
    assert not s.selected(t)
    assert s.approve(t,j,rev,items=[first,third]) == 1
    assert w.step() and not w.step()
    assert set(s.selected(t)) == {first,third}
    assert len(p.bodies) == 2


def test_sample_only_does_not_enqueue_remaining_matches(setup_batch):
    s,t,w,p,j = setup_batch(3)
    first = s.job(t,j)["item"]
    assert s.approve(t,j,s.task(t)["revision"],items=[first]) == 0
    assert not w.step() and len(p.bodies) == 1
    assert s.selected(t) == {first:j}


def test_skip(setup_batch):
    s,t,w,p,j = setup_batch(6, mismatch=True)
    rev = s.task(t)["revision"]
    with pytest.raises(ValueError,match="跳过"):
        s.approve(t,j,rev)
    assert s.approve(t,j,rev,True) == 4


@pytest.mark.parametrize("changed", ["public","sample","other"])
def test_approval_stale_scope(setup_batch, changed):
    s,t,w,p,j = setup_batch()
    rev = s.task(t)["revision"]
    if changed == "public":
        s.update(t,common="新要求")
    else:
        group = list(ready(s.task(t)).values())[int(changed=="other")]
        s.edit(t,group["id"],group["rows"][0]["id"],group["name"],"改变文案","")
    with pytest.raises(ValueError):
        s.approve(t,j,rev)
    if changed != "other":
        with pytest.raises(ValueError, match="重新试"):
            s.approve(t,j,rev+1)
    else:
        assert s.approve(t,j,rev+1) == 2


def test_pause_resume_and_cancel_freeze(setup_batch):
    s,t,w,p,j = setup_batch(4)
    s.approve(t,j,s.task(t)["revision"])
    s.update(t,common="后来修改")
    s.control(t,"pause")
    assert not w.step()
    s.control(t,"resume")
    assert w.step()
    assert "后来修改" not in str(p.bodies)
    s.control(t,"cancel")
    assert not w.step()
    assert len(p.bodies) == 2
    assert s.progress(t)["已取消"] == s.progress(t)["已完成"] == 2


def test_sample_dedup(new_task):
    s,t = new_task(1)
    i = next(iter(ready(s.task(t))))
    j = s.sample(t,i,"local","once")
    assert j == s.sample(t,i,"local","once") == s.sample(t,i,"local","twice")

