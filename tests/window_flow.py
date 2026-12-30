"""Run with python -m tests.window_flow in a disposable Windows desktop session."""
import tempfile
import time
import traceback
from functools import partial
from unittest.mock import patch
import webview
from pathlib import Path

from .conftest import excel, png, LocalProvider
from huaxu.__main__ import run
from huaxu.service import Service
from huaxu.bridge import Bridge

errors = []


def flow(window):
    js = window.evaluate_js
    def capture(name):
        from System import Action
        from System.IO import MemoryStream
        from Microsoft.Web.WebView2.Core import CoreWebView2CapturePreviewImageFormat as Format
        stream = MemoryStream()
        work = []
        def save():
            work.append(window.native.webview.CoreWebView2.CapturePreviewAsync(Format.Png,stream))
        window.native.Invoke(Action(save))
        if not work[0].Wait(1800) or not stream.Length:
            # A hidden WebView can defer its first paint until the first resize.
            return
        Path("build").mkdir(exist_ok=True)
        Path("build",name+".png").write_bytes(bytes(stream.ToArray()))
        stream.Dispose()
    def wait(expression):
        for _ in range(60):
            if js(expression):
                return
            time.sleep(.12)
        raise AssertionError((expression,js("[document.URL.slice(0,40),document.body.innerHTML.length,document.body.innerText.slice(0,750),typeof window.pywebview]")))
    def click(action):
        selector = f"""document.querySelector('[data-a="{action}"]')"""
        wait(f"!!{selector} && !{selector}.disabled && !document.body.matches('.busy')")
        js(f"{selector}.click()")
        time.sleep(.22)
    try:
        wait("document.body.innerText.includes('API Key')")
        with patch("huaxu.bridge.webbrowser.open",return_value=True) as opened:
            for label,url in [
                ("获取 API Key","https://bailian.console.aliyun.com/cn-beijing/model/settings/api-key"),
                ("查看余额","https://bailian.console.aliyun.com/cn-beijing/costing-balance/overview"),
                ("充值","https://billing-cost.console.aliyun.com/fortune/fund-management/recharge"),
            ]:
                action = js(f"""Array.from(document.querySelectorAll('#dialog button')).find(b=>b.textContent==='{label}')?.dataset.a""")
                assert action,label
                click(action)
                opened.assert_called_once_with(url)
                opened.reset_mock()
        click("skip")
        wait("document.querySelector('dialog').open===false")
        assert js("""!!document.querySelector('.task .btn.primary[data-a="new"]')""")
        before = api._tid
        click("new")
        assert api._tid != before
        assert "生成结果 0" in js("document.body.innerText")
        capture("empty")
        assert js("document.querySelector('.pick small').offsetTop>document.querySelector('.pick b').offsetTop")
        click("reference")
        click("photos")
        click("images")
        click("sheet")
        click("apply")
        wait("document.querySelectorAll('tbody tr').length===4")
        assert js("document.querySelectorAll('[data-item]:disabled').length===2")
        capture("matched")
        click("filter:2")
        wait("document.querySelectorAll('tbody tr').length===2")
        js("document.querySelector('tbody tr button.link').click()")
        wait("!!document.getElementById('pick')")
        js("let p=document.getElementById('pick');p.selectedIndex=1;p.dispatchEvent(new Event('change',{bubbles:true}))")
        click("saveEdit")
        wait("document.querySelectorAll('tbody tr').length===3")
        assert js("""document.querySelector('[data-a="trial"]').disabled""")
        js("document.getElementById('checkAll').click()")
        assert js("document.querySelectorAll('[data-item]:checked').length===3")
        click("clearChecks")
        wait("document.querySelectorAll('[data-item]:checked').length===0")
        js("""document.querySelector('[aria-label="选择海盐"]').click()""")
        assert js("document.getElementById('checkAll').indeterminate")
        def search(value):
            js(f"""document.getElementById('q').value='{value}';document.getElementById('q').dispatchEvent(new Event('input',{{bubbles:true}}))""")
        search("橙花")
        js("document.getElementById('checkAll').click()")
        search("")
        assert js("document.querySelectorAll('[data-item]:checked').length===2")
        assert "已选 2 / 3 组" in js("document.body.innerText")
        assert js("document.documentElement.scrollWidth <= innerWidth")
        window.resize(820,780)
        time.sleep(.6)
        capture("narrow")
        assert js("document.querySelector('.config').getBoundingClientRect().bottom < document.querySelector('.match').getBoundingClientRect().top")
        click("prefs")
        wait("!!document.querySelector('#dialog .console-links')")
        assert js("""(() => {
            const links = [...document.querySelectorAll('#dialog .console-links button')]
            const box = document.querySelector('#dialog .console-links')
            return links.length === 3 && box.scrollWidth <= box.clientWidth &&
                   links.every(b => b.offsetHeight > 0 && b.offsetTop === links[0].offsetTop)
        })()""")
        capture("settings")
        click("close")
        window.resize(1340,860)
        click("trial")
        wait("!!document.querySelector('.prompt-text')")
        assert js("document.getElementById('which').options.length===2")
        assert '只排入以下原文：“夏天\n轻盈 30%”，保留换行和标点。' in js("document.querySelector('.prompt-text').textContent")
        assert js("document.querySelectorAll('.inputs img').length")==2
        click("close")
        click("prefs")
        js("document.getElementById('key').value='local-test'")
        click("saveSettings")
        click("trial")
        click("customText")
        js("document.getElementById('instruction').value='  自定义样图\\n原文  '")
        js("let which=document.getElementById('which');which.selectedIndex=1;which.dispatchEvent(new Event('change',{bubbles:true}))")
        wait("!!document.querySelector('.prompt-text')")
        js("let which2=document.getElementById('which');which2.selectedIndex=0;which2.dispatchEvent(new Event('change',{bubbles:true}))")
        wait("!!document.getElementById('instruction')")
        assert js("document.getElementById('instruction').value")=="  自定义样图\n原文  "
        click("sample")
        wait("document.body.innerText.includes('采用样图')")
        click("batchEditor")
        assert "自定义样图" not in js("document.querySelector('.prompt-text').innerText")
        assert "只排入以下原文：“标题”，保留换行和标点。" in js("document.querySelector('.prompt-text').textContent")
        click("customText")
        js("document.getElementById('instruction').value='第二款专用'")
        click("saveBatch")
        click("approve")
        wait("document.body.innerText.includes('生成结果 2')")
        click("back")
        assert js("document.querySelectorAll('[data-item]:checked').length===0")
        click("outputs")
        js("document.querySelector('.gallery [data-a^=\"redo:\"]').click()")
        wait("!!document.getElementById('oneModel')")
        assert js("document.querySelectorAll('.inputs img').length")==2
        js("let model=document.getElementById('oneModel');model.selectedIndex=1;model.dispatchEvent(new Event('change',{bubbles:true}))")
        click("customText")
        js("document.getElementById('instruction').value='酒瓶\\n不加英文。'")
        click("source:local")
        assert js("document.querySelectorAll('.inputs img').length")==1
        click("quick:0")
        assert js("document.querySelector('#instruction').value").startswith("放大标题。")
        click("source:fresh")
        assert js("document.querySelector('#instruction').value")=="酒瓶\n不加英文。"
        capture("redo")
        click("propose")
        wait("document.body.innerText.includes('采用新版本')")
        js("document.querySelector('.record summary').click()")
        wait("document.querySelector('.record .pre')?.textContent==='酒瓶\\n不加英文。'")
        click("accept")
        wait("document.body.innerText.includes('V2')")
        js("document.querySelector('.gallery [data-a^=\"redo:\"]').click()")
        click("source:local")
        click("customText")
        js("document.getElementById('instruction').value='只移动标题'")
        click("propose")
        wait("document.body.innerText.includes('采用新版本')")
        click("close")
        click("export")
        click("exportNow")
        wait("document.body.innerText.includes('已导出 2 张')")
        print("WebView2 flow passed")
    except Exception:
        errors.append(traceback.format_exc())
    finally:
        window.destroy()


if __name__=="__main__":
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        root = Path(d)
        files = [root/(name+".png") for name in ["参考","海盐","橙花","薄荷"]]
        for f in files:
            f.write_bytes(png())
        sheet = excel(root/"洗护.xlsx",[("海盐","夏天\n轻盈 30%"),("橘花","标题"),("薄荷","未选中")])
        s = Service(root/"task")
        s.set_setting("folder",str(root/"out"))
        api = Bridge(s)
        choices = iter([[files[0]], files[1:], [sheet]])
        api._pick = lambda *a,**k: next(choices)
        provider = LocalProvider()
        with patch.object(webview,"create_window",partial(webview.create_window,hidden=True,focus=False)):
            run(api,lambda _:provider,flow)
        if errors:
            raise AssertionError(errors[0])
        assert len(provider.bodies)==4 and len(list((root/"out").glob("*.png")))==2
        parts=[body["input"]["messages"][0]["content"] for body in provider.bodies]
        assert [len(v) for v in parts]==[3,3,3,2]
        assert [v[-1]["text"] for v in parts]==["  自定义样图\n原文  ","第二款专用","酒瓶\n不加英文。","只移动标题"]
        assert provider.bodies[2]["model"]=="qwen-image-2.1-pro"
