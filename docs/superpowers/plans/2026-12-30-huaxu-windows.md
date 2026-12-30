# 画序 Windows 桌面版 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal** 运营人员在同一工作台导入一张参考图、多张产品图和 Excel，先验一张，再完成批量、单张修订与本地导出。

**Architecture** 本地页面通过受限命令调用 Python。SQLite 事务保存草稿、操作及版本，工作线程串行领取生成请求，百炼适配器隔离协议，图片单独保存在用户目录。

**Tech Stack** Windows x64、Python 3.12、pywebview + WebView2、原生 JS/CSS、Pillow、openpyxl、httpx、SQLite、DPAPI、pytest、PyInstaller、Windows Installer。

**Spec** [产品 P01–P12](../specs/2026-12-29-batch-product-images-design.md) · [技术基线](../specs/2026-12-30-batch-product-images-technical-design.md) · [视觉基线](../../画序-单页工作台.html)

## Global Constraints

- 正式入口 `python -m huaxu`。保留试算台、两份原型和规格文件。首启空任务，可跳过密钥。无估价、模拟成品和自动生成。
- 仅取首表「产品名称」「排版文案」「补充要求」，后者可缺。只裁名称首尾空白。文案保留换行、数字与标点。只对唯一有效组提交。
- 每次仅发送当前产品。测试连接只 GET。未经明确触发不调用真实生图。凭据不回显、不记日志，下载不带鉴权。没有账号和已授权图片时，记录云端待验并继续本地阶段。
- 每阶段先跑指定失败测试，再实现并运行同一测试，最后运行 `python -m pytest -q`。预期从缺失接口或断言失败变为全部通过。当前目录没有 Git 仓库，按文件和测试结果记录里程碑。

## Review Focus

1. 创建超时后重启，禁止自动再提交。
2. 同名图片和重复行不能被字典覆盖，空名逐行定位。
3. 二次导入解析失败，旧表、图片和手工修正保持原样。
4. 样图确认时公共要求已变化，应阻止采用。
5. 版本文件丢失、保留设备名、大小写冲突和重复导出不能覆盖已有文件。

---

### Task 1: 双图样图和三图重做 · P01/P09/P12

创建 `huaxu/prompts.py`、`huaxu/providers/bailian.py`、`huaxu/files.py` 和依赖清单。接口为 `payload(snapshot: dict, read: Callable) -> dict`，`Bailian.probe/submit/poll/download`。

- [x] 在 `tests/test_provider.py` 断言普通与空重做图片数等于 2、带词为 3，末尾仅一个 text，n=1，prompt_extend=false，中文逐字保持。用 HTTP 替身验证 GET 探测、异步头、任务号、对象存储隔离、超时只发一次。
- [x] 运行 `python -m pytest tests/test_provider.py -q`。实现北京区 qwen-image-2.1-turbo、实际 MIME、画幅与图片校验后复测。
- [ ] 经授权后对同一参考和复杂包装比较三档风格、两图重生和三图调整，记录编号、耗时、错字、旧品牌、遮挡、包装和构图，使用者判断能否发布。

### Task 2: 文件与素材工作台 · P02–P04

创建 `huaxu/imports.py`、`huaxu/matching.py`、`huaxu/storage.py`、`huaxu/service.py`。接口为 `read_sheet(path) -> dict`、`groups(task) -> list`、`Service` 的导入、修正、撤销和历史操作。前移持久化以验证草稿可恢复。

- [x] 在 `tests/test_materials.py` 断言两种乱序导入均为 10 组，6 组异名用例依次为 (5,2)、(6,0)、(5,2)。覆盖多点、前导零、公式、空名、重名、损坏图片和错误表头重导不丢数据。
- [x] 运行 `python -m pytest tests/test_materials.py -q`，实现副本、模板、暂存预览、精确分组、候选选择与撤销并复测。

### Task 3: 样图审批和队列 · P05–P07

扩展 `huaxu/service.py`，创建 `huaxu/jobs.py`。接口为 `approve(...)` 和 `Worker.step() -> bool`，事务内写入不可变请求，工作线程领取后才可提交。

- [x] 在 `tests/test_jobs.py` 断言重复审批共新增 9 或 0 次，跳过需确认，公共或样品变化拦截，其他修改刷新范围，暂停和取消只影响待发项。
- [x] 运行 `python -m pytest tests/test_jobs.py -q`，实现并复测，确保后续请求仍取原始参考。

### Task 4: 落盘及恢复 · P07–P08

扩展 `huaxu/jobs.py`、`huaxu/files.py`。接口为 `Worker.recover()`，按本地作业 ID 恢复已写入文件。

- [x] 在 `tests/test_recovery.py` 断言创建超时后不重发，有号只查，下载失败、重启补登记新增 POST 为 0，已排队任务需明确继续。
- [x] 运行 `python -m pytest tests/test_recovery.py -q`，实现独立重试、失败分类和原子文件保存并复测。

### Task 5: 选版、历史、导出 · P09–P11

扩展 `huaxu/service.py` 和 `huaxu/files.py`，按产品 ID 读取历史快照。接口为版本选择、单项更新和 `export` 明细。

- [x] 在 `tests/test_versions.py` 断言重做使用原输入，更新使用新输入，未采用不改当前版本，跨产品选版被拒，恢复不发请求，同名和保留名导出不覆盖，缺失文件单列。
- [x] 运行 `python -m pytest tests/test_versions.py -q`，实现并复测。

### Task 6: 桌面集成、交付和试用 · P01–P12

创建 `huaxu/credentials.py`、`huaxu/bridge.py`、`huaxu/__main__.py`、`huaxu/ui/`、`packaging/`。原生文件选择与拖入只传入授权路径，前端通过 `command(name, payload)` 及快照驱动工作台和结果视图。

- [x] 在 `tests/test_desktop.py` 验证密钥往返、配置失败保留旧值、首启空白、路径与命令隔离，运行 `python -m pytest tests/test_desktop.py -q`。
- [x] 落实单页视觉和窄窗口、确认上传范围、状态和恢复入口。复测并在本机实际启动，检查导入、筛选、修正、预览和历史。
- [x] 运行全部测试，构建 x64 目录包和安装器，核对安装内容及 WebView2 检测，验证中文路径和离线启动。
- [ ] 干净 Windows 普通用户验证安装、升级、本地数据保留。10 款授权产品记录耗时、首次和重做可用数，错品、变形、错漏字、残留、裁切均计失败。云端未验前仅发试用版。

[试用版验收记录与待测清单](../../画序-试用版验收.md)
