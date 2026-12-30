import json
from pathlib import Path
import threading
import webbrowser

from .credentials import Vault
from .files import preview
from .imports import template, uid
from .matching import groups
from .prompts import auto_size, prompt_info
from .providers.bailian import Bailian

CONSOLE_LINKS = {
    "settings.guide": "https://bailian.console.aliyun.com/cn-beijing/model/settings/api-key",
    "settings.balance": "https://bailian.console.aliyun.com/cn-beijing/costing-balance/overview",
    "settings.recharge": "https://billing-cost.console.aliyun.com/fortune/fund-management/recharge",
}
IMAGES = ("图片 (*.jpg;*.jpeg;*.webp;*.png)",)
SHEETS = ("Excel (*.xlsx)",)


class Bridge:
    """Only command is public. pywebview recursively publishes public fields."""

    def __init__(self, service):
        self._s = service
        self._vault = Vault(service.root)
        self._lock = threading.RLock()
        self._tid = service.setting("current") or service.create()
        self._window = None
        self._pending = None
        self._test = None

    def _folder(self):
        return Path(self._s.setting("folder", str(Path.home()/"Pictures"/"画序成品")))

    def _state(self):
        s,t = self._s,self._tid
        with s.lock:
            task = s.task(t)
            gs = groups(task)
            good = {g["id"]:g for g in gs if not g["errors"]}
            ref = task["ref"]
            size = task["size"] or (auto_size(ref["w"],ref["h"]) if ref else None)
            selected = s.selected(t)
            s.verify_saved(t)
            jobs = []
            for r in s.all("""SELECT j.*,v.seq,r.id AS approved,n.id AS successor FROM jobs j
                            LEFT JOIN versions v ON v.id=j.id LEFT JOIN runs r ON r.sample=j.id
                            LEFT JOIN jobs n ON n.previous=j.id
                            WHERE j.task=? AND (n.id IS NULL OR v.id IS NOT NULL)
                            ORDER BY j.rowid DESC""",t):
                job = dict(r)
                snap = json.loads(job["snapshot"])
                snap.pop("credential",None)
                job.update(snapshot=snap, available=bool(r["seq"] and r["state"]=="succeeded"),
                           stale=s.stale(t,r["id"],task,good))
                jobs.append(job)
            run = s.one("SELECT skipped FROM runs WHERE task=? ORDER BY rowid DESC LIMIT 1",t)
            result = dict(task, groups=gs, ready=len(good), sizeText=size, jobs=jobs, selected=selected,
                          progress=s.progress(t), skipped=json.loads(run[0]) if run else [],
                          imageCount=len(task["images"]), rowCount=len(task["rows"]),
                          undo=bool(s.one("SELECT 1 FROM edits WHERE task=?",t)),
                          configured=bool(self._vault.reference()), status=s.setting("status","未配置"),
                          first=not s.setting("welcome"),folder=str(self._folder()))
            result.pop("images")
            result.pop("rows")
            return result

    def _pick(self, mode, types=(), many=False, filename=""):
        from webview import FileDialog
        kind = {"open":FileDialog.OPEN,"save":FileDialog.SAVE,"folder":FileDialog.FOLDER}[mode]
        return self._window.create_file_dialog(kind, file_types=types,allow_multiple=many,
                                                save_filename=filename) or []

    def _preview(self, p):
        s,t,fid = self._s,self._tid,p["file"]
        task = s.task(t)
        if any(a and a["file"]==fid for a in [task["ref"],*task["images"]]) or s.one(
                """SELECT 1 FROM jobs WHERE task=? AND ? IN
                   (json_extract(snapshot,'$.reference'),json_extract(snapshot,'$.product')) LIMIT 1""", t,fid):
            path = s.file(t,fid)
        else:
            path = s.output(s.job(t,fid))
        return preview(path, 2400 if p.get("full") else 600 if p.get("large") else 112)

    def _drop(self, paths):
        try:
            with self._lock:
                self._s.images(self._tid,paths)
            return "产品图已导入"
        except ValueError as exc:
            return str(exc)
        except Exception:
            return "导入失败，请检查图片和本地存储空间"

    def _settings(self, name, p):
        s,v = self._s,self._vault
        key = p.get("key","").strip()
        if name in CONSOLE_LINKS:
            if not webbrowser.open(CONSOLE_LINKS[name]):
                raise ValueError("无法打开链接，请检查系统默认浏览器设置。")
        elif name == "settings.test":
            if key:
                candidate = key
            else:
                ref = v.reference()
                if not ref:
                    raise ValueError("请先输入北京地域的 API Key")
                try:
                    candidate = v.read(ref)
                except (OSError, ValueError):
                    raise ValueError("无法读取已保存的密钥，请重新输入 API Key 后测试。") from None
            status = Bailian(candidate).probe(s.task(self._tid)["model"])
            if key:
                self._test = (key,status)
            else:
                s.set_setting("status",status)
            return status
        elif name == "settings.save":
            if key:
                status = self._test[1] if self._test and self._test[0]==key else "已保存，尚未验证"
                if status == "请检查密钥或权限":
                    raise ValueError("密钥或权限异常，已保留原配置")
                v.save(key)
                self._test = None
                s.set_setting("status",status)
            s.set_setting("welcome","1")
        elif name == "settings.clear":
            v.clear()
            self._test = None
            s.set_setting("status","未配置")
        elif name == "settings.folder":
            paths = self._pick("folder")
            if paths:
                path = Path(paths[0]).resolve()
                if path.is_relative_to(s.root.resolve()):
                    raise ValueError("请选择画序内部资料库以外的文件夹")
                s.set_setting("folder",str(path))
            return str(self._folder())
        elif name == "settings.skip":
            self._test = None
            s.set_setting("welcome","1")
        else:
            raise ValueError("未知设置")

    def _dispatch(self, name, p):
        s,t = self._s,self._tid
        if name == "state":
            return self._state()
        if name == "preview":
            return self._preview(p)
        if name.startswith("settings."):
            return self._settings(name,p)
        if name == "history":
            return [dict(r) for r in s.all("""SELECT id,json_extract(draft,'$.title') AS title,
                    datetime(updated,'localtime') AS updated,
                    (SELECT count(*) FROM selected WHERE task=tasks.id) AS count,
                    (SELECT count(*) FROM jobs WHERE task=tasks.id AND state='queued') AS waiting
                    FROM tasks ORDER BY updated DESC,rowid DESC""")]
        if name in ("new","clone","open"):
            if name=="open":
                self._tid = s.task(p["id"])["id"]
                s.set_setting("current",self._tid)
            else:
                self._tid = s.create(p["id"] if name=="clone" else None)
            self._pending = None
            return self._tid
        if p.get("task") != t or p.get("revision") != s.task(t)["revision"]:
            raise ValueError("素材已变化，请刷新后核对")
        if name in ("reference","images","folder","replace","sheet","template"):
            if name=="template":
                paths = self._pick("save",SHEETS,filename="画序-产品文案模板.xlsx")
                if paths:
                    path = Path(paths[0]).with_suffix(".xlsx")
                    if path.exists():
                        raise ValueError("有同名文件，请换一个名称")
                    template(path)
                    return path.name
                return None
            paths = self._pick("folder") if name=="folder" else self._pick(
                "open", SHEETS if name=="sheet" else IMAGES, name=="images")
            if not paths:
                return None
            if name=="sheet":
                self._pending = s.prepare(t,paths[0])
                self._pending["token"] = uid()
                return {k:v for k,v in self._pending.items() if k!="rows"} | {"count":len(self._pending["rows"])}
            if name=="reference":
                s.reference(t,paths[0])
            else:
                s.images(t,paths,p["id"] if name=="replace" else None)
            return True
        if name=="apply" and self._pending and p["token"]==self._pending["token"]:
            s.apply(t,self._pending)
            self._pending = None
        elif name=="update":
            s.update(t,**p["fields"])
        elif name=="edit":
            s.edit(t,p.get("image"),p.get("row"),p["name"],p["copy"],p["note"])
        elif name=="exclude":
            s.exclude(t,p["id"])
        elif name=="undo":
            s.undo(t)
        elif name=="prompt.preview":
            if p.get("current"):
                snap = s.prepare_revision(t,p["id"],p["current"],p.get("instruction",""),"preview",
                            p.get("update",False),source=p.get("source","fresh"),
                            model=p.get("model"),custom=p.get("custom"))
            else:
                snap = s.prepare_sample(t,p["id"],"preview",p.get("custom"))
            return prompt_info(snap)
        elif name in ("retry.details","prompt.history"):
            snap=s.job(t,p["id"])["snapshot"]
            info=prompt_info(snap)
            for img in info["images"]:
                if img["id"]==snap.get("parent"):
                    parent=s.one("SELECT seq FROM versions WHERE task=? AND id=?",t,img["id"])
                    if parent:
                        img["label"]+=f" V{parent[0]}"
            if name=="prompt.history":
                return info
            labels="　".join(img["label"] for img in info["images"])
            return f"{info['model']} · {info['size']}\n{labels}\n\n{info['text']}"
        elif name in ("sample","approve","redo","regenerate","retry"):
            ref = self._vault.reference()
            if not p.get("consent") or not ref:
                raise ValueError("请先保存密钥并确认本次提交范围")
            self._vault.read(ref)
            if name=="sample":
                return s.sample(t,p["id"],ref,p["op"],p.get("custom"))
            if name=="approve":
                if s.job(t,p["id"])["snapshot"]["credential"] != ref:
                    raise ValueError("密钥已更换，请重新试生成")
                if not p.get("items"):
                    raise ValueError("请至少勾选一组已匹配素材")
                return s.approve(t,p["id"],p["revision"],overrides=p.get("overrides"),items=p["items"])
            if name=="retry":
                return s.retry(t,p["id"],p.get("confirmed",False),ref)
            return s.revise(t,p["id"],p["current"],p.get("instruction",""),ref,p["op"],name=="regenerate",
                            source=p.get("source","fresh"),model=p.get("model"),custom=p.get("custom"))
        elif name in ("pause","resume","cancel"):
            s.control(t,name)
        elif name=="reconcile":
            s.reconcile(t,p["id"])
        elif name=="choose":
            s.choose(t,p["id"],p["current"],p["version"])
        elif name=="export":
            return s.export(t,self._folder(),p.get("id"),p.get("allowStale",False))
        else:
            raise ValueError("不支持的操作，请刷新后重试")

    def command(self, name, payload):
        try:
            with self._lock:
                data = self._dispatch(name,payload)
                return {"ok":True,"data":data}
        except ValueError as exc:
            return {"ok":False,"message":str(exc)}
        except OSError:
            return {"ok":False,"message":"文件读写失败，请检查文件、目录权限与磁盘空间。"}
        except Exception:
            return {"ok":False,"message":"操作未完成，请重新核对任务和本地存储。"}
