import json
from pathlib import Path
from collections import Counter

from . import matching
from .imports import import_asset, iter_images, read_sheet
from .prompts import MODEL, MODELS, valid_size
from .generation import Generation, freeze, original
from .files import decode, export_copy


class Service(Generation):
    def update(self, tid, **fields):
        if (set(fields) - {"common","title","size","mode","model"} or
                fields.get("mode",1) not in range(3) or fields.get("model",MODEL) not in MODELS):
            raise ValueError("无效的任务选项")
        if fields.get("size") and not valid_size(fields["size"]):
            raise ValueError("请选择可用的画幅")
        if not fields.get("title","ok").strip():
            raise ValueError("请输入任务名称")
        with self.change(tid) as t:
            t.update(fields)

    def reference(self, tid, path):
        self.task(tid)
        path = Path(path)
        ref = import_asset(path, path.name, self.file(tid,""))
        if ref["errors"]:
            raise ValueError(ref["errors"][0])
        with self.change(tid) as t:
            t["ref"] = ref

    def images(self, tid, paths, replace=None):
        self.task(tid)
        assets = [import_asset(p, relative, self.file(tid,"")) for p,relative in iter_images(paths)]
        if not assets:
            raise ValueError("没有找到 JPG、PNG 或 WebP 图片")
        with self.change(tid,undo=True) as t:
            if replace:
                old = matching.find(t["images"],replace)
                if len(assets) != 1 or assets[0]["errors"]:
                    raise ValueError("请选择一张有效的替换图片")
                old.update(assets[0], id=old["id"], name=old["name"])
            else:
                t["images"].extend(assets)

    def prepare(self, tid, path):
        t = self.task(tid)
        data = read_sheet(Path(path))
        def keys(rows):
            return Counter((r["name"], r["copy"], r["note"]) for r in rows)
        old, new = keys(t["rows"]), keys(data["rows"])
        names = {r["name"] for r in t["rows"]}
        new_names = {r["name"] for r in data["rows"]}
        added = sum(r["name"] not in names for r in data["rows"])
        return dict(data, task=tid, revision=t["revision"], added=added,
                    changed=sum((new-old).values())-added,
                    removed=sum(r["name"] not in new_names for r in t["rows"]),
                    edited=sum(bool(r.get("edited")) for r in t["rows"]))

    def apply(self, tid, preview):
        with self.change(tid,undo=True) as t:
            if tid != preview["task"] or t["revision"] != preview["revision"]:
                raise ValueError("素材已变化，请重新导入并核对")
            t.update({k:preview[k] for k in ("filename","sheet","rows")})

    def edit(self, tid, image, row, name, copy, note):
        with self.change(tid,undo=True) as t:
            matching.edit(t, image, row, name, copy, note)

    def exclude(self, tid, key):
        with self.change(tid,undo=True) as t:
            record = matching.find(t["images"]+t["rows"], key)
            t["images" if "file" in record else "rows"].remove(record)

    def undo(self, tid):
        with self.change(tid) as t:
            last = self.one("SELECT * FROM edits WHERE task=? ORDER BY id DESC LIMIT 1", tid)
            if not last:
                raise ValueError("没有可撤销的素材修改")
            t.update(json.loads(last["previous"]))
            self.db.execute("DELETE FROM edits WHERE id=?", (last["id"],))


    def prepare_revision(self, tid, item, current, instruction, credential, update=False,
                         *, source="fresh", model=None, custom=None):
        if not current or self.selected(tid).get(item) != current:
            raise ValueError("当前版本已变化，请刷新后再试")
        old = original(self.job(tid,current)["snapshot"])
        if update:
            if source != "fresh":
                raise ValueError("更新素材须使用参考图和产品原图")
            task = self.task(tid)
            group = matching.ready(task).get(item)
            if not group:
                raise ValueError("请先修正素材")
            snap = freeze(task,group,credential)
            if any(snap[k] != old[k] for k in ("reference","common","mode","frame","model")):
                raise ValueError("公共设置已变化，请先确认新样图")
        else:
            snap = old
            snap["credential"] = credential
        snap.update(parent=current, source=source)
        if custom is not None:
            snap["custom"] = custom
        elif instruction.strip():
            snap["redo"] = instruction.strip()
        if model is not None and model != snap["model"]:
            snap.update(base_model=snap["model"], model=model)
        return snap

    def revise(self, tid, item, current, instruction, credential, op, update=False, **options):
        with self.transaction():
            snap = self.prepare_revision(tid,item,current,instruction,credential,update,**options)
            return self.enqueue(snap,"update" if update else "redo",op)

    def versions(self, tid, item):
        return [dict(r) for r in self.all("""SELECT v.id,v.seq,j.kind,j.created,
                    json_extract(j.snapshot,'$.redo') AS instruction
                    FROM versions v JOIN jobs j ON v.id=j.id WHERE v.task=? AND v.item=?
                    AND (j.kind!='sample' OR EXISTS(SELECT 1 FROM runs WHERE sample=j.id))
                    ORDER BY seq DESC""",tid,item)]

    def choose(self, tid, item, current, version):
        with self.transaction():
            if (self.selected(tid).get(item) != current or not current or
                    version not in {v["id"] for v in self.versions(tid,item)}):
                raise ValueError("版本与当前产品不一致，请重新核对")
            job = self.job(tid,version)
            if not self.output(job).is_file():
                raise ValueError("图片文件缺失，请重新下载")
            decode(self.output(job).read_bytes(),output=True)
            self.db.execute("UPDATE selected SET version=? WHERE item=? AND task=?", (version,item,tid))

    def stale(self, tid, jid, task=None, ready=None):
        task = task or self.task(tid)
        job = self.job(tid,jid)
        group = (ready if ready is not None else matching.ready(task)).get(job["item"])
        if not group:
            return True
        snap = job["snapshot"]
        try:
            return original(snap) != freeze(task,group,snap["credential"])
        except ValueError:
            return True

    def export(self, tid, folder, item=None, allow_stale=False):
        folder = Path(folder).resolve()
        if folder.is_relative_to(self.root.resolve()):
            raise ValueError("请选择画序内部资料库以外的文件夹")
        folder.mkdir(exist_ok=True,parents=True)
        with self.lock:
            chosen = self.selected(tid)
            task = self.task(tid)
            ready = matching.ready(task)
        report = dict(saved=[], failed=[], folder=str(folder))
        for iid in dict.fromkeys([*chosen,*ready]):
            if item and iid!=item:
                continue
            if iid not in chosen:
                report["failed"].append(ready[iid]["name"]+" · 还没有采用的成品")
                continue
            jid = chosen[iid]
            job = self.job(tid,jid)
            name = job["snapshot"]["name"]
            try:
                if not allow_stale and self.stale(tid,jid,task,ready):
                    raise ValueError("素材已变更，待更新")
                raw = self.output(job).read_bytes()
                decode(raw,output=True)
                report["saved"].append(export_copy(folder,name,raw))
            except (OSError, ValueError) as exc:
                reason = "文件缺失或保存失败" if isinstance(exc,OSError) else str(exc)
                report["failed"].append(f"{name} · {reason}")
        return report
