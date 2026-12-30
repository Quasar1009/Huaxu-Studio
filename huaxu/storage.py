import json
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path

from .imports import uid
from .prompts import MODEL


def dump(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


class Store:
    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(exist_ok=True, parents=True)
        self.lock = threading.RLock()
        self.db = sqlite3.connect(self.root/"state.db", check_same_thread=False, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            PRAGMA journal_mode=WAL;
            PRAGMA foreign_keys=ON;
            CREATE TABLE IF NOT EXISTS tasks(
              id TEXT PRIMARY KEY, draft TEXT NOT NULL, revision INTEGER DEFAULT 0,
              updated TEXT DEFAULT CURRENT_TIMESTAMP, paused INTEGER DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS edits(
              id INTEGER PRIMARY KEY, task TEXT REFERENCES tasks, previous TEXT
            );
            CREATE TABLE IF NOT EXISTS settings(name TEXT PRIMARY KEY,value TEXT);
        """)

    @contextmanager
    def transaction(self):
        with self.lock:
            self.db.execute("BEGIN IMMEDIATE")
            try:
                yield
                self.db.commit()
            except BaseException:
                self.db.rollback()
                raise

    def one(self, sql, *args):
        with self.lock:
            return self.db.execute(sql, args).fetchone()

    def all(self, sql, *args):
        with self.lock:
            return self.db.execute(sql, args).fetchall()

    def setting(self, name, default=""):
        row = self.one("SELECT value FROM settings WHERE name=?", name)
        return row[0] if row else default

    def set_setting(self, name, value):
        with self.lock:
            self.db.execute("INSERT OR REPLACE INTO settings VALUES(?,?)", (name,value))

    def task(self, tid):
        record = self.one("SELECT * FROM tasks WHERE id=?", tid)
        if not record:
            raise ValueError("未找到这个任务")
        draft = json.loads(record["draft"])
        draft.setdefault("model", MODEL)
        return dict(draft, id=tid, revision=record["revision"], paused=record["paused"])

    def create(self, clone=None):
        tid = uid()
        draft = dict(title="未命名任务", images=[], rows=[], sheet="", filename="",
                     common="", mode=1, model=MODEL, size="", ref=None)
        with self.transaction():
            if clone:
                from .files import atomic
                src = self.task(clone)
                draft.update({key:src[key] for key in ("common","mode","size","ref","model")})
                draft["title"] = src["title"] + " · 副本"
                if draft["ref"]:
                    fid = draft["ref"]["file"]
                    atomic(self.file(tid, fid), self.file(clone, fid).read_bytes())
            self.db.execute("INSERT INTO tasks(id,draft) VALUES(?,?)", (tid,dump(draft)))
            self.set_setting("current",tid)
        return tid

    def file(self, tid, fid):
        return self.root/"tasks"/tid/"inputs"/fid

    @contextmanager
    def change(self, tid, *, undo=False):
        with self.transaction():
            draft = self.task(tid)
            if undo:
                previous = {k:draft[k] for k in ("images","rows","sheet","filename")}
                self.db.execute("INSERT INTO edits(task,previous) VALUES(?,?)", (tid,dump(previous)))
            yield draft
            for k in ("id","paused","revision"):
                draft.pop(k)
            self.db.execute("""UPDATE tasks SET draft=?, revision=revision+1,
                            updated=CURRENT_TIMESTAMP WHERE id=?""", (dump(draft),tid))
