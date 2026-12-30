import threading
import time

from .files import atomic, decode
from .prompts import payload
from .providers.bailian import RemoteError


class Worker:
    def __init__(self, service, provider):
        self.s = service
        self.provider = provider
        self.stop = threading.Event()
        self.due = {}
        self.backoff = {}

    def claim(self):
        s = self.s
        with s.transaction():
            remote = s.all("""SELECT task,id FROM jobs WHERE state IN
                            ('remote_pending','downloading') ORDER BY rowid""")
            for r in remote:
                if self.due.get(r["id"],0) <= time.monotonic():
                    return s.job(r["task"],r["id"])
            if remote:
                return None
            new = s.one("""SELECT j.task,j.id FROM jobs j JOIN tasks t ON t.id=j.task
                         WHERE j.state='queued' AND NOT t.paused ORDER BY j.rowid LIMIT 1""")
            if not new:
                return None
            s.db.execute("UPDATE jobs SET state='submitting' WHERE id=?", (new["id"],))
            return s.job(new["task"],new["id"])

    def state(self, job, state, message="", pause=False):
        with self.s.transaction():
            self.s.db.execute("UPDATE jobs SET state=?,error=? WHERE id=?", (state,message,job["id"]))
            if pause:
                self.s.db.execute("UPDATE tasks SET paused=1 WHERE id=?", (job["task"],))
        job["state"] = state

    def step(self):
        job = self.claim()
        if job is None:
            return False
        s, jid, snap = self.s, job["id"], job["snapshot"]
        path = s.output(job)
        try:
            api = self.provider(snap["credential"])
            if job["state"] == "submitting":
                def read(fid):
                    if fid == snap.get("parent"):
                        return s.output(s.job(job["task"],fid)).read_bytes()
                    return s.file(job["task"],fid).read_bytes()
                body = payload(snap,read)
                remote, req = api.submit(body)
                with s.transaction():
                    s.db.execute("""UPDATE jobs SET state='remote_pending',remote=?,request=?
                                 WHERE id=?""", (remote,req,jid))
                job.update(state="remote_pending",remote=remote)
            status, url = api.poll(job["remote"])
            if status == "SUCCEEDED":
                self.state(job, "downloading")
                data = api.download(url)
                decode(data,output=True)
                atomic(path, data)
                s.complete(job)
            elif status == "CANCELED":
                self.state(job,"canceled")
            else:
                self.due[jid] = time.monotonic()+3
        except RemoteError as exc:
            if exc.state == "poll" and job["remote"]:
                delay = min(30, self.backoff.get(jid,1.5)*2)
                self.backoff[jid] = delay
                self.due[jid] = time.monotonic()+max(delay,exc.delay)
                self.state(job, "remote_pending", "网络异常，正在重查原任务")
            else:
                self.state(job,exc.state,str(exc),exc.pause)
        except (OSError,ValueError) as exc:
            if job["state"] == "downloading":
                self.state(job,"download_failed","保存失败，请检查磁盘后补下载。",True)
            elif job["remote"]:
                self.state(job,"unknown","请核对原任务和密钥。",True)
            else:
                message = str(exc) if isinstance(exc,ValueError) else "素材文件缺失，请重新导入。"
                self.state(job,"failed",message,True)
        return True

    def run(self):
        while not self.stop.is_set():
            if not self.step():
                self.stop.wait(0.45)


    def recover(self):
        s = self.s
        with s.transaction():
            s.db.execute("""UPDATE tasks SET paused=1 WHERE id IN
                         (SELECT task FROM jobs WHERE state IN ('queued','submitting'))""")
            s.db.execute("""UPDATE jobs SET state='unknown',error='提交时中断，请先核对百炼记录。'
                         WHERE state='submitting'""")
        for row in s.all("SELECT DISTINCT task FROM jobs WHERE state='succeeded'"):
            s.verify_saved(row["task"])
        for row in s.all("SELECT task,id FROM jobs WHERE state='downloading'"):
            job = s.job(row["task"],row["id"])
            try:
                path = s.output(job)
                decode(path.read_bytes(), output=True)
                s.complete(job)
            except (OSError, ValueError):
                if job["state"] == "downloading" and job["remote"]:
                    self.state(job,"remote_pending")
                else:
                    self.state(job,"download_failed","本地图片缺失，请重新下载。")
