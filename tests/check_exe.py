"""Launch only the frozen application and inspect its own Windows accessibility tree."""
import os
from pathlib import Path
import subprocess
import tempfile
import time

import clr
wpf = Path(os.environ["WINDIR"])/"Microsoft.NET/Framework64/v4.0.30319/WPF"
clr.AddReference(str(wpf/"UIAutomationTypes.dll"))
clr.AddReference(str(wpf/"UIAutomationClient.dll"))
from System import IntPtr
from System.Diagnostics import Process
from System.Windows.Automation import AutomationElement, Condition, TreeScope

target=Path("dist/Huaxu/Huaxu.exe").resolve()
with tempfile.TemporaryDirectory(prefix="画序-首启-",ignore_cleanup_errors=True) as d:
    env = {**os.environ, "LOCALAPPDATA":d, "PYTHONPATH":"", "PYTHONHOME":""}
    child = subprocess.Popen([str(target)],cwd=d,env=env)
    process = Process.GetProcessById(child.pid)
    texts=[]
    try:
        for _ in range(60):
            time.sleep(.5)
            process.Refresh()
            if child.poll() is not None:
                raise RuntimeError("exited",child.returncode,texts[:30],list(Path(d).glob("Huaxu/*")))
            hwnd = process.MainWindowHandle
            if hwnd == IntPtr.Zero:
                continue
            app = AutomationElement.FromHandle(hwnd)
            controls = app.FindAll(TreeScope.Descendants,Condition.TrueCondition)
            texts = [c.Current.Name for c in controls if c.Current.Name]
            if process.MainWindowTitle != "画序 · AI 批量排版" and len(texts)>1:
                report=Path(d)/"Huaxu"/"startup.txt"
                if report.exists():
                    print(report.read_text(encoding="utf8"))
                raise RuntimeError(process.MainWindowTitle,texts[:12])
            if any("API Key" in s for s in texts) and "先整理素材" in texts:
                break
        assert any("先整理素材" in s for s in texts),texts[:60]
        assert (Path(d)/"Huaxu"/"state.db").exists()
        print("Frozen EXE first launch passed",process.MainWindowTitle)
    finally:
        if child.poll() is None:
            process.CloseMainWindow()
            try:
                child.wait(8)
            except subprocess.TimeoutExpired:
                child.terminate()
                child.wait(5)
