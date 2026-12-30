# 画序 Windows 试用版

[安装画序 0.2.3](dist/Huaxu-0.2.3-x64.msi) · [快速上手](dist/画序-快速上手.txt) · [产品文案模板](dist/画序-产品文案模板.xlsx) · [开发计划](docs/superpowers/plans/2026-12-30-huaxu-windows.md) · [验收记录](docs/画序-试用版验收.md)

升级前先退出画序，再双击新版安装包。0.2.3 支持在素材区勾选本批产品。表头「全选」只影响当前列表中已匹配的产品，筛选前的勾选会保留。底部可核对总数或清空选择。采用样图后自动清空勾选。

- 工作台可选千问图像 2.1 Turbo 或 Pro。试生成前可以查看图片顺序和完整提示词。确认样图时可逐个修改其余产品的提示词。
- 自定义模式只发送输入框内的文字。请写全上图文案。自定义内容只用于当前产品的这次提交，提交后的版本可查看实际输入。
- 重做时「重新生成」发送参考图和产品原图，「局部调整」只发送当前采用的成品。可单独选择模型。旧任务点「重试」仍会沿用原请求。
- 请在发布前逐字检查中文、包装和品牌标识。离线测试无法验证模型的实际出图质量。

使用桌面快捷方式打开「画序」。原型、旧千问试算台和设计文档单独保留，软件不会加载它们。用户数据位于当前 Windows 账户的 `%LOCALAPPDATA%\Huaxu`。内部素材和结果是普通本地文件，请自行备份。导出仅复制已选定的版本。

## 开发环境

在 Windows x64、CPython 3.12、WebView2 Runtime 下从项目根目录运行。开发测试使用临时任务，不读取个人密钥。DPAPI 集成测试需要正常 Windows 用户会话。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m huaxu
```

以下依次运行隐藏窗口自测、制作本地安装包、核对 MSI 管理解包、检查 EXE 首次启动。窗口自测使用虚构凭据和离线供应商。EXE 检查使用临时用户数据目录。制作安装包使用 Python 3.12 自带的 msilib，仅构建机器需要。

```powershell
.\.venv\Scripts\python.exe -m tests.window_flow
.\packaging\build.ps1
.\.venv\Scripts\python.exe -m tests.check_package
.\.venv\Scripts\python.exe -m tests.check_exe
```

打包脚本会在制作 MSI 前运行 `python -m tests.check_tls`。安装包解压测试也会在临时目录调用同一项检查。两次检查都只初始化 HTTPS 客户端，不读取密钥、不联网、不启动桌面窗口。可另用 `node --test tests/probe_ui.cjs` 验证测试连接失败和重试时的界面状态。

## 工程结构

- `huaxu/ui` 使用单页原型的颜色、CSS 和 Lucide 图标授权声明。构建时打入应用。WebView2 只加载内置页面，无需本地端口。
- `bridge.py` 负责受限命令和文件选择，`credentials.py` 保护当前凭据。应用不会自动使用环境变量里的密钥。
- `imports.py`、`matching.py` 和 `service.py` 处理真实导入、异常定位、撤销、版本和导出。
- `storage.py` 和 `generation.py` 将草稿、历史编辑、批次、作业、版本和唯一选版指针分开保存。旧素材以不可变 ID 保留以供版本重做。
- `jobs.py` 串行领取已确认的请求。恢复中只对已有任务查询、下载。明确失败要由用户重试。超时未知需核对后再决定。
- `prompts.py` 与 `providers/bailian.py` 使用[百炼图生图接口](https://help.aliyun.com/zh/model-studio/qwen-image-generation-and-editing-api-reference)和[模型列表查询](https://help.aliyun.com/zh/model-studio/list-models)。默认使用北京公共域名及 qwen-image-2.1-turbo。模型列表查询权限与图像生成功能需分开实测。
