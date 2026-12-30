import json
from collections import Counter

from .files import decode
from .imports import uid
from .matching import groups
from .prompts import REVISION, auto_size, valid_size, prompt_info
from .storage import Store, dump

ACTIVE = ("queued", "submitting", "remote_pending", "downloading")
LABELS = dict(queued="等待中", submitting="生成中", remote_pending="生成中", downloading="生成中",
              succeeded="已完成", failed="失败", download_failed="失败", unknown="结果待核对", canceled="已取消")


def freeze(task, group, credential):
    ref = task["ref"]
    if not ref:
        raise ValueError("请上传参考图")
    size = task["size"] or auto_size(ref["w"],ref["h"])
    if not size or not valid_size(size):
        raise ValueError("参考图比例不可用，请选择画幅")
    if group["errors"]:
        raise ValueError("请先修正这组素材")
    if not credential:
        raise ValueError("请先在设置中保存密钥")
    row = group["rows"][0]
    return dict(task=task["id"], item=group["id"], name=group["name"],
                reference=ref["file"], product=group["images"][0]["file"],
                copy=row["copy"], note=row["note"], mode=task["mode"], common=task["common"],
                size=size, frame=task["size"], model=task["model"], region="北京", credential=credential,
                revision=REVISION)


def original(snap):
    # Compare task inputs independently of template upgrades and single-image overrides.
    base = {k:v for k,v in snap.items() if k not in ("parent","redo","custom","source","base_model")}
    base.update(revision=REVISION, model=snap.get("base_model",snap["model"]))
    return base


class Generation(Store):
    def __init__(self, root):
        super().__init__(root)
        self._checked = {}
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS jobs(
              id TEXT PRIMARY KEY, task TEXT REFERENCES tasks, item TEXT, kind TEXT, op TEXT,
              snapshot TEXT NOT NULL, state TEXT, remote TEXT, request TEXT, error TEXT DEFAULT '',
              run TEXT, previous TEXT UNIQUE, created TEXT DEFAULT CURRENT_TIMESTAMP, finished TEXT,
              UNIQUE(task,op)
            );
            CREATE INDEX IF NOT EXISTS state_idx ON jobs(state);
            CREATE UNIQUE INDEX IF NOT EXISTS initial_job ON jobs(run,item) WHERE previous IS NULL;
            CREATE TABLE IF NOT EXISTS runs(
              id TEXT PRIMARY KEY, task TEXT REFERENCES tasks, sample TEXT UNIQUE REFERENCES jobs,
              skipped TEXT, added INTEGER
            );
            CREATE TABLE IF NOT EXISTS versions(
              id TEXT PRIMARY KEY REFERENCES jobs, task TEXT REFERENCES tasks,
              item TEXT, seq INTEGER, UNIQUE(task,item,seq)
            );
            CREATE TABLE IF NOT EXISTS selected(
              task TEXT REFERENCES tasks, item TEXT, version TEXT REFERENCES versions,
              PRIMARY KEY(task,item)
            );
        """)

    def job(self, tid, jid):
        row = self.one("SELECT * FROM jobs WHERE task=? AND id=?", tid,jid)
        if not row:
            raise ValueError("未找到这次生成记录")
        return dict(row) | {"snapshot":json.loads(row["snapshot"])}

    def selected(self, tid):
        return dict(self.all("SELECT item,version FROM selected WHERE task=?", tid))

    def output(self, job):
        return self.root/"tasks"/job["task"]/"outputs"/job["item"]/(job["id"]+".png")

    def verify_saved(self, tid):
        with self.lock:
            for row in self.all("SELECT task,item,id FROM jobs WHERE task=? AND state='succeeded'", tid):
                path = self.output(row)
                try:
                    stat = path.stat()
                    marker = (stat.st_size,stat.st_mtime_ns)
                    if self._checked.get(path) != marker:
                        decode(path.read_bytes(),output=True)
                        self._checked[path] = marker
                except (ValueError,OSError):
                    self._checked.pop(path,None)
                    self.db.execute("""UPDATE jobs SET state='download_failed',
                                 error='本地文件缺失或损坏，请重新下载。' WHERE id=?""", (row["id"],))

    def enqueue(self, snap, kind, op, run=None, previous=None):
        prompt_info(snap)
        tid, item = snap["task"], snap["item"]
        existing = self.one("SELECT id FROM jobs WHERE task=? AND op=?", tid,op)
        if existing:
            return existing["id"]
        busy = self.one("""SELECT id,kind,state,snapshot FROM jobs WHERE task=? AND item=?
                         AND state IN ('queued','submitting','remote_pending','downloading','unknown')
                         AND id!=? AND id NOT IN (SELECT previous FROM jobs WHERE previous IS NOT NULL)""",
                        tid,item,previous or "")
        if busy:
            if (busy["kind"] == kind and kind != "batch" and busy["state"] in ACTIVE
                    and json.loads(busy["snapshot"]) == snap):
                return busy["id"]
            raise ValueError("该产品已有待完成或待核对的生成请求")
        jid = uid()
        self.db.execute("""INSERT INTO jobs(id,task,item,kind,op,snapshot,state,run,previous)
                        VALUES(?,?,?,?,?,?,'queued',?,?)""", (jid,tid,item,kind,op,dump(snap),run,previous))
        return jid

    def prepare_sample(self, tid, item, credential, custom=None):
        task = self.task(tid)
        group = next((g for g in groups(task) if g["id"] == item), None)
        if not group:
            raise ValueError("请重新选择试生成产品")
        snap = freeze(task,group,credential)
        if custom is not None:
            snap["custom"] = custom
        return snap

    def sample(self, tid, item, credential, op, custom=None):
        with self.transaction():
            return self.enqueue(self.prepare_sample(tid,item,credential,custom), "sample", op)

    def approve(self, tid, jid, revision, skip=False, overrides=None, *, items=None):
        with self.transaction():
            prior = self.one("SELECT added FROM runs WHERE task=? AND sample=?",tid,jid)
            if prior:
                return prior["added"]
            t = self.task(tid)
            if t["revision"] != revision:
                raise ValueError("素材已变化，请重新确认范围")
            job = self.job(tid,jid)
            if job["kind"] != "sample" or job["state"] != "succeeded":
                raise ValueError("样图尚未保存")
            if not self.output(job).is_file():
                raise ValueError("本地样图缺失，请补下载")
            decode(self.output(job).read_bytes(), output=True)
            candidates = groups(t)
            if items is not None:
                if not isinstance(items,list) or not all(isinstance(i,str) for i in items):
                    raise ValueError("请核对勾选的产品")
                chosen = set(items)
                if job["item"] not in chosen:
                    raise ValueError("请勾选样图对应的产品")
                candidates = [g for g in candidates if g["id"] in chosen and not g["errors"]]
                if len(candidates) != len(items):
                    raise ValueError("勾选的产品已变化，请重新核对")
            skipped = [g["name"] or "未命名" for g in candidates if g["errors"]]
            if skipped and not skip:
                raise ValueError("请确认是否跳过待处理项")
            snaps = {g["id"]:freeze(t,g,job["snapshot"]["credential"]) for g in candidates if not g["errors"]}
            if snaps.pop(job["item"],None) != original(job["snapshot"]):
                raise ValueError("样图素材或公共设置已改变，请重新试生成")
            if overrides is not None:
                if not isinstance(overrides,dict) or not overrides.keys() <= snaps.keys():
                    raise ValueError("请重新核对自定义提示词对应的产品")
                for item,text in overrides.items():
                    snaps[item]["custom"] = text
            rid = uid()
            self.db.execute("INSERT INTO runs VALUES(?,?,?,?,?)", (rid,tid,jid,dump(skipped),len(snaps)))
            self.db.execute("INSERT OR REPLACE INTO selected VALUES(?,?,?)", (tid,job["item"],jid))
            for snap in snaps.values():
                self.enqueue(snap,"batch",uid(),rid)
            return len(snaps)

    def control(self, tid, action):
        with self.transaction():
            if action == "cancel":
                self.db.execute("UPDATE jobs SET state='canceled' WHERE task=? AND state='queued'",(tid,))
            elif action not in ("pause","resume"):
                raise ValueError("不支持的队列操作")
            self.db.execute("UPDATE tasks SET paused=? WHERE id=?", (action=="pause",tid))

    def progress(self, tid):
        run = self.one("SELECT * FROM runs WHERE task=? ORDER BY rowid DESC LIMIT 1",tid)
        counts = Counter({k:0 for k in LABELS.values()})
        if run:
            latest = dict(self.all("SELECT item,state FROM jobs WHERE run=? OR id=? ORDER BY rowid",
                                   run["id"],run["sample"]))
            counts.update(LABELS[state] for state in latest.values())
        return dict(counts)

    def complete(self, job):
        tid, item, jid = job["task"], job["item"], job["id"]
        with self.transaction():
            self.db.execute("""INSERT OR IGNORE INTO versions
                            SELECT ?,?,?,coalesce(max(seq),0)+1 FROM versions WHERE task=? AND item=?""",
                            (jid,tid,item,tid,item))
            if job["kind"] == "batch":
                self.db.execute("INSERT OR IGNORE INTO selected VALUES(?,?,?)",(tid,item,jid))
            self.db.execute("""UPDATE jobs SET state='succeeded',error='',finished=CURRENT_TIMESTAMP
                            WHERE id=?""", (jid,))


    def retry(self, tid, jid, confirmed=False, credential=None):
        with self.transaction():
            job = self.job(tid,jid)
            later = self.one("SELECT id FROM jobs WHERE previous=?",jid)
            if later:
                return later["id"]
            if job["state"] != "failed" and not (
                confirmed and job["state"] in ("unknown","download_failed")
            ):
                raise ValueError("请先核对原任务是否已受理，确认再次生成可能重复提交。")
            snap = job["snapshot"]
            if credential:
                snap["credential"] = credential
            approved = self.one("SELECT id FROM runs WHERE sample=?",jid)
            if approved:
                return self.enqueue(snap,"batch",uid(),approved["id"],jid)
            return self.enqueue(snap, job["kind"], uid(), job["run"], jid)

    def reconcile(self, tid, jid):
        with self.transaction():
            self.verify_saved(tid)
            job = self.job(tid,jid)
            if (not job["remote"] or job["state"] not in ("unknown","download_failed")
                    or (job["state"]=="unknown" and self.one("SELECT id FROM jobs WHERE previous=?",jid))):
                raise ValueError("无法重查该记录，请在百炼核对请求")
            self.db.execute("UPDATE jobs SET state='remote_pending',error='' WHERE id=?", (jid,))
