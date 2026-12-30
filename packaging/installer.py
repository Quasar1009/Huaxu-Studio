"""Build with 64-bit CPython 3.12 on Windows. No installed SDK required."""
import msilib as m
from msilib import schema, sequence
from pathlib import Path
from uuid import UUID, uuid5
import tomllib

VERSION = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf8"))["project"]["version"]
UPGRADE = "{F0C5B429-1FF3-4A76-BA6F-FFE4C317EC1B}"
RUNTIME = r"SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"


def guid(key):
    return "{"+str(uuid5(UUID(UPGRADE),key)).upper()+"}"


def build():
    assert m.AMD64
    source = Path("dist/Huaxu")
    output = Path(f"dist/Huaxu-{VERSION}-x64.msi")
    assert (source/"Huaxu.exe").exists()
    db = m.init_database(str(output),schema,"画序",guid("version/"+VERSION),VERSION,"Huaxu")
    def add(table,*rows):
        m.add_data(db,table,list(rows))
    si = db.GetSummaryInformation(20)
    si.SetProperty(m.PID_TEMPLATE,"x64;2052")
    si.SetProperty(m.PID_WORDCOUNT,10)
    si.Persist()
    db.OpenView("UPDATE `Property` SET `Value`='2052' WHERE `Property`='ProductLanguage'").Execute(None)
    add("Property",("UpgradeCode",UPGRADE),("ARPNOMODIFY","1"),
        ("SecureCustomProperties","HX_OLD;HX_NEW;HX_WV;HX_WV_USER"))
    for table in sequence.tables:
        actions = []
        for action,condition,order in getattr(sequence,table):
            if order<0:
                continue
            if action=="LaunchConditions":
                order=600-1
            if action=="RemoveExistingProducts":
                order=1450
            actions.append((action,condition,order))
        add(table,*actions)
    add("Upgrade",(UPGRADE,None,VERSION,None,1,None,"HX_OLD"),
        (UPGRADE,VERSION,None,None,2,None,"HX_NEW"))
    add("RegLocator",("MachineWV",2,RUNTIME,"pv",2),("UserWV",1,RUNTIME,"pv",2))
    add("AppSearch",("HX_WV","MachineWV"),("HX_WV_USER","UserWV"))
    add("LaunchCondition",("Installed OR NOT HX_NEW","已安装更新版本的画序。"),
        ('Installed OR (HX_WV AND HX_WV <> "0.0.0.0") OR (HX_WV_USER AND HX_WV_USER <> "0.0.0.0")',
         "请先安装 Microsoft Edge WebView2 运行时，再安装画序。下载地址 https://go.microsoft.com/fwlink/p/?LinkId=2124703"))
    cab = m.CAB("huaxu.cab")
    root = m.Directory(db,cab,None,str(source),"TARGETDIR","SourceDir")
    local = m.Directory(db,cab,root,"","LocalAppDataFolder",".")
    programs = m.Directory(db,cab,local,"","PROGRAMS","Programs")
    folder = m.Directory(db,cab,programs,"","INSTALLDIR","Huaxu")
    add("Directory",("DesktopFolder","TARGETDIR","."),("ProgramMenuFolder","TARGETDIR","."))
    feature = m.Feature(db,"Main","画序","画序桌面工作台",1)
    add("Icon",("huaxu.exe",m.Binary("huaxu/ui/huaxu.ico")))
    add("Property",("ARPPRODUCTICON","huaxu.exe"))
    dirs = {Path("."):folder}
    for n,entry in enumerate(sorted(source.rglob("*"))):
        rel = entry.relative_to(source)
        parent = dirs[rel.parent]
        if entry.is_dir():
            dirs[rel] = m.Directory(db,cab,parent,entry.name,"dir"+str(n),parent.make_short(entry.name)+"|"+entry.name)
            continue
        component = "c"+str(n)
        parent.start_component(component,feature,0,keyfile=entry.name,uuid=guid(str(rel)))
        fid = parent.add_file(entry.name)
        if entry.name=="Huaxu.exe":
            for location in ["DesktopFolder","ProgramMenuFolder"]:
                add("Shortcut",("link"+location,location,"HUAXU|画序",component,"[#"+fid+"]",None,
                                "画序 · AI 批量排版",None,"huaxu.exe",0,1,"INSTALLDIR"))
    cab.commit(db)
    db.Close()
    print(output,output.stat().st_size)


if __name__=="__main__":
    build()
