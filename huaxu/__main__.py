import base64
import ctypes
import json
import logging
import os
from pathlib import Path
import secrets
import sys
import threading
import traceback

import webview

import huaxu
from huaxu.bridge import Bridge
from huaxu.jobs import Worker
from huaxu.providers.bailian import Bailian, CertificateSetupError, https_client
from huaxu.service import Service

UI = Path(huaxu.__file__).with_name("ui")


def page():
    def read(name):
        return (UI/name).read_text(encoding="utf8")
    scripts = "\n".join(read(n+".js") for n in ("icons","workbench","composer","results","app"))
    nonce = secrets.token_hex(16)
    return (read("index.html").replace("@nonce",nonce).replace("@logo",read("logo.svg"))
            .replace("@style",read("base.css")+read("desktop.css")).replace("@scripts",scripts))


def run(api, provider, on_ready=None):
    webview.settings["ALLOW_FILE_URLS"] = False
    worker = Worker(api._s,provider)
    worker.recover()
    window = webview.create_window("画序 · AI 批量排版",html=page(),js_api=api,
                                   width=1340,height=860,min_size=(660,560),
                                   text_select=True,background_color="#F6F7FB")
    api._window = window

    # WebView2 announces NavigateToString as a data URI before exposing about:blank.
    trusted = "data:text/html;charset=utf-8;base64," + base64.b64encode(window.html.encode("utf-8")).decode("ascii")

    def protect(sender, event):
        event.Cancel = str(event.Uri) != trusted

    def dropped(sender, event):
        if event.get_WebMessageAsJson() != '"FilesDropped"':
            return
        objects = event.get_AdditionalObjects()
        paths = [str(obj.Path) for obj in objects or [] if "CoreWebView2File" in str(type(obj))]
        if paths:
            def receive():
                message = api._drop(paths)
                window.run_js("window.filesImported("+json.dumps(message)+")")
            threading.Thread(target=receive,daemon=True).start()

    def secure():
        control = window.native.webview
        control.NavigationStarting += protect
        control.WebMessageReceived += dropped

    def start():
        threading.Thread(target=worker.run,daemon=True).start()
        if on_ready:
            on_ready(window)

    window.events.before_show += secure
    window.events.closed += worker.stop.set
    webview.start(start, gui="edgechromium",private_mode=True,icon=str(UI/"huaxu.ico"))


def main():
    logging.disable(logging.CRITICAL)
    kernel = ctypes.WinDLL("kernel32",use_last_error=True)
    kernel.CreateMutexW.restype = ctypes.c_void_p
    handle = kernel.CreateMutexW(None,False,"Local\\Huaxu.Desktop.1")
    if not handle or ctypes.get_last_error()==183:
        ctypes.windll.user32.MessageBoxW(0,"画序已在运行，请从任务栏打开。","画序",64)
        return
    try:
        service = Service(Path(os.environ["LOCALAPPDATA"])/"Huaxu")
        bridge = Bridge(service)
        run(bridge,lambda ref:Bailian(bridge._vault.read(ref)))
    except Exception as exc:
        try:
            frames = traceback.extract_tb(exc.__traceback__)
            report = [type(exc).__name__, *(f"{Path(f.filename).name} {f.name} {f.lineno}" for f in frames)]
            if isinstance(exc,ImportError) and exc.name:
                report.append(exc.name)
            (Path(os.environ["LOCALAPPDATA"])/"Huaxu"/"startup.txt").write_text("\n".join(report),encoding="utf8")
        except OSError:
            pass
        ctypes.windll.user32.MessageBoxW(0,
            "画序启动失败。请检查磁盘空间或重新安装画序。\n如仍无法打开，请提供本地画序目录中的 startup.txt 供排查。",
            "画序",16)
    finally:
        kernel.CloseHandle(ctypes.c_void_p(handle))


if __name__=="__main__":
    if sys.argv[1:] == ["--check-https"]:
        # Offline packaging check. Never open the UI, user data or an HTTP connection.
        try:
            with https_client(18, "unknown"):
                pass
        except CertificateSetupError:
            sys.exit(1)
        sys.exit(0)
    main()
