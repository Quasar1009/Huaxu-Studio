"""Check the frozen distribution against a Windows Installer administrative image."""
from pathlib import Path
import hashlib
import msilib
import subprocess
import tempfile
import tomllib

from tests.check_tls import check

folder = Path("dist/Huaxu").resolve()
version = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf8"))["project"]["version"]
installer = Path(f"dist/Huaxu-{version}-x64.msi").resolve()
assert installer.is_file()
db = msilib.OpenDatabase(str(installer),msilib.MSIDBOPEN_READONLY)
view = db.OpenView("SELECT `Name` FROM `Shortcut`")
view.Execute(None)
assert "画序" in view.Fetch().GetString(1)
view.Close()
db.Close()
with tempfile.TemporaryDirectory(prefix="画序-解包-") as d:
    log = Path("build/check-install.log").resolve()
    result = subprocess.run(["msiexec.exe","/a",str(installer),"/qn","/norestart","TARGETDIR="+d,
                             "/L*v",str(log)],timeout=100)
    assert result.returncode==0, (result.returncode,log)
    dest=next(Path(d).rglob("Huaxu.exe")).parent
    files = [f for f in folder.rglob("*") if f.is_file()]
    for file in files:
        assert file.read_bytes()==(dest/file.relative_to(folder)).read_bytes(), file
    check(dest)
    print("Verified",len(files),"files and shortcut", hashlib.sha256(installer.read_bytes()).hexdigest())
