import json
import pytest
from huaxu.bridge import Bridge
from huaxu.jobs import Worker
from huaxu.matching import ready
from huaxu.prompts import payload
from tests.conftest import LocalProvider, png

PRO = "qwen-image-2.1-pro"
CUSTOM = '  只在顶部写“今晚，不加冰也够烈。”\n\n不要英文。  '


def parts(body):
    return body["input"]["messages"][0]["content"]


@pytest.mark.parametrize("mode,area", [(0,"在原文字位置"), (1,""), (2,"")])
def test_copy_inside_instruction_in_preview_and_submission(new_task,mode,area):
    s,t=new_task(2)
    s.update(t,mode=mode)
    first,second=ready(s.task(t))
    p=LocalProvider()
    w=Worker(s,lambda _:p)
    b=Bridge(s)
    args=dict(task=t,revision=s.task(t)["revision"])
    preview=b.command("prompt.preview",dict(args,id=first))["data"]["text"]
    j=s.sample(t,first,"local","sample")
    assert w.step()
    assert parts(p.bodies[0])[-1]["text"]==preview
    assert s.approve(t,j,args["revision"])==1 and w.step()
    for item,body in zip((first,second),p.bodies,strict=True):
        copy=ready(s.task(t))[item]["rows"][0]["copy"]
        text=parts(body)[-1]["text"]
        assert text.count(copy)==1
        assert f"除包装文字外，{area}只排入以下原文：“{copy}”，保留换行和标点。不要添加副标题或底部小字。" in text


def test_v2_retry_preserves_trailing_copy_while_redo_uses_new_template(setup_batch):
    s,t,w,p,j=setup_batch(1)
    snap=dict(s.job(t,j)["snapshot"],revision=2)
    s.db.execute("UPDATE jobs SET snapshot=? WHERE id=?",(json.dumps(snap),j))
    s.approve(t,j,s.task(t)["revision"])
    old=s.enqueue(snap,"redo","old")
    s.db.execute("UPDATE jobs SET state='failed' WHERE id=?",(old,))
    s.retry(t,old)
    assert w.step()
    assert parts(p.bodies[-1])[-1]["text"].endswith("不要添加副标题或底部小字。\n"+snap["copy"])
    s.revise(t,snap["item"],j,"","local","new")
    assert w.step()
    assert f"只排入以下原文：“{snap['copy']}”，保留换行和标点。" in parts(p.bodies[-1])[-1]["text"]


def test_fresh_default_drops_json_and_old_instructions(setup_batch):
    s,t,w,p,j=setup_batch(1)
    snap=s.job(t,j)["snapshot"]
    text=parts(p.bodies[0])[-1]["text"]
    assert "{" not in text and text.count(snap["copy"])==1
    assert "英文" in text and "底部" in text
    s.approve(t,j,s.task(t)["revision"])
    jid=s.revise(t,snap["item"],j,"","local","fresh",source="fresh",model=PRO,custom=CUSTOM)
    assert w.step()
    assert len(parts(p.bodies[-1]))==3 and parts(p.bodies[-1])[-1]=={"text":CUSTOM}
    assert p.bodies[-1]["model"]==PRO
    s.choose(t,snap["item"],j,jid)
    assert not s.stale(t,jid)
    s.revise(t,snap["item"],jid,"","local","again",source="fresh")
    assert w.step()
    assert parts(p.bodies[-1])[-1]["text"]==text


def test_local_reads_only_selected_version_and_preview_is_exact(setup_batch):
    s,t,w,p,j=setup_batch(1)
    s.approve(t,j,s.task(t)["revision"])
    item=s.job(t,j)["item"]
    api=Bridge(s)
    preview=api.command("prompt.preview",dict(task=t,revision=s.task(t)["revision"],
                        id=item,current=j,source="local",model=PRO))
    assert preview["ok"]
    data=preview["data"]
    assert [v["id"] for v in data["images"]]==[j]
    jid=s.revise(t,item,j,"","local","local-1",source="local",model=PRO)
    read=[]
    body=payload(s.job(t,jid)["snapshot"],lambda key:read.append(key) or png())
    assert read==[j] and len(parts(body))==2
    assert s.job(t,j)["snapshot"]["copy"] not in data["text"]
    assert data["text"]==parts(body)[-1]["text"] and data["model"]==body["model"]==PRO
    assert len(p.bodies)==1 and "credential" not in data
    assert w.step() and s.selected(t)[item]==j


def test_pro_and_custom_sample_batch_isolation(new_task):
    s,t=new_task(3)
    s.update(t,model=PRO)
    p=LocalProvider()
    w=Worker(s,lambda _:p)
    first,second,third=ready(s.task(t))
    j=s.sample(t,first,"local","test",custom=CUSTOM)
    assert w.step() and not s.stale(t,j)
    assert parts(p.bodies[0])[-1]=={"text":CUSTOM}
    assert s.approve(t,j,s.task(t)["revision"],overrides={second:"只修改第二张"})==2
    while w.step():
        pass
    assert all(b["model"]==PRO for b in p.bodies)
    assert parts(p.bodies[1])[-1]=={"text":"只修改第二张"}
    assert ready(s.task(t))[third]["rows"][0]["copy"] in parts(p.bodies[2])[-1]["text"]
    assert CUSTOM not in str(parts(p.bodies[2]))
    assert s.task(s.create(t))["model"]==PRO


def test_model_change_invalidates_approval_and_blank_custom_blocked(setup_batch):
    s,t,w,p,j=setup_batch(2)
    item=s.job(t,j)["item"]
    with pytest.raises(ValueError):
        s.update(t,model="other")
    with pytest.raises(ValueError):
        s.sample(t,item,"local","empty",custom=" \n ")
    s.update(t,model=PRO)
    assert s.stale(t,j)
    with pytest.raises(ValueError):
        s.approve(t,j,s.task(t)["revision"])
    assert not w.step()


def test_v1_stays_exportable_and_retry_preserves_old_prompt(setup_batch,tmp_path):
    s,t,w,p,j=setup_batch(1)
    s.approve(t,j,s.task(t)["revision"])
    snap=s.job(t,j)["snapshot"]
    snap["revision"]=1
    s.db.execute("UPDATE jobs SET snapshot=? WHERE id=?",(json.dumps(snap),j))
    assert not s.stale(t,j) and len(s.export(t,tmp_path/"out")["saved"])==1
    snap.update(parent=j,redo="原调整")
    legacy=s.enqueue(snap,"redo","legacy")
    s.db.execute("UPDATE jobs SET state='failed' WHERE id=?",(legacy,))
    s.retry(t,legacy)
    assert w.step()
    assert len(parts(p.bodies[-1]))==4 and '"本次调整": "原调整"' in parts(p.bodies[-1])[-1]["text"]


def test_preview_without_key_and_custom_retry(new_task):
    s,t=new_task(1)
    g=next(iter(ready(s.task(t)).values()))
    b=Bridge(s)
    args=dict(task=t,revision=s.task(t)["revision"],id=g["id"])
    preview=b.command("prompt.preview",args)
    assert preview["ok"] and not s.all("SELECT id FROM jobs")
    assert [a["id"] for a in preview["data"]["images"]]==[s.task(t)["ref"]["file"],g["images"][0]["file"]]
    j=s.sample(t,g["id"],"local","custom",custom=CUSTOM)
    s.db.execute("UPDATE jobs SET state='failed' WHERE id=?",(j,))
    detail=b.command("retry.details",dict(args,id=j))
    assert CUSTOM in detail["data"]
    p=LocalProvider()
    s.retry(t,j)
    assert Worker(s,lambda _:p).step()
    assert parts(p.bodies[0])[-1]=={"text":CUSTOM}


def test_busy_product_never_substitutes_other_inputs(new_task):
    s,t=new_task(1)
    item=next(iter(ready(s.task(t))))
    s.sample(t,item,"local","first",custom=CUSTOM)
    with pytest.raises(ValueError,match="待完成"):
        s.sample(t,item,"local","changed",custom="不同内容")


def test_invalid_override_rolls_back_entire_batch(setup_batch):
    s,t,w,p,j=setup_batch(3)
    first,second,third=ready(s.task(t))
    for invalid in ({first:CUSTOM},{second:CUSTOM,third:"   "}):
        with pytest.raises(ValueError):
            s.approve(t,j,s.task(t)["revision"],overrides=invalid)
        assert s.selected(t)=={} and not w.step()


def test_old_input_previews_remain_scoped_to_their_task(setup_batch,tmp_path):
    s,t,w,p,j=setup_batch(1)
    s.approve(t,j,s.task(t)["revision"])
    b=Bridge(s)
    old=s.job(t,j)["snapshot"]
    img=tmp_path/"new.png"
    img.write_bytes(png())
    s.reference(t,img)
    s.images(t,[img],replace=old["item"])
    for fid in [old["reference"],old["product"]]:
        assert b.command("preview",dict(file=fid))["ok"]
    b.command("new",{})
    for fid in [old["reference"],old["product"],j]:
        assert not b.command("preview",dict(file=fid))["ok"]
