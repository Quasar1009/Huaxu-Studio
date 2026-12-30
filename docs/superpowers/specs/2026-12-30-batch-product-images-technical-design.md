# 画序 V1.0｜技术设计文档

2026-12-30 · 开发交接稿 · 架构为建议基线，尚未实现或完成账户实测

[产品设计与验收 P01–P12](2026-12-29-batch-product-images-design.md) · [单页原型](../../画序-单页工作台.html) · [可读源码](../../prototype/index.html)

## 1. 接手时先确认工程边界

工作目录为 `D:\code\personal\新媒体AI工具`。本文路径均相对该目录。先读产品文档，再双击单页原型了解界面。**正式软件尚未建成。** 从第 2 节起的模块、方法、命令和表是目标设计，不能当作现成接口。

| 当前文件 | 已有能力 | 开发时如何使用 |
| --- | --- | --- |
| [app.py](../../../app.py) | Python 本机 HTTP 服务，固定 `127.0.0.1:8765`。`generate(data)` 发送单条文字，调用千问同步接口，返回一条图片地址与估价。仅有 `GET /`、`GET /config` 和 `POST /generate` | 可参考请求鉴权、输入检查、错误中文提示。现有 POST 对请求体有 20,000 字节限制，不能直接塞两张图片。新应用不继承固定端口、计价、仅返回临时地址或原有请求结构 |
| [index.html](../../../index.html) | 单张文生图试算、选择模型尺寸、页面内输入密钥、手动另存 | 留作旧实验。不要把价格栏、累计费用或旧模型选择器移入新界面 |
| [启动千问.cmd](../../../启动千问.cmd) | 先查找本机 Codex 的 Python，再尝试系统 Python | 仅供开发参考，不能当作交付安装包 |
| [docs/prototype/index.html](../../prototype/index.html) | 单页原型源码及同目录图集。`pairs`、`sample`、`gallery`、`redoForm`、`compareVersion` 展示主要交互 | 复用布局、文案与操作顺序。`fresh`、`captureResults(true)`、`tick`、`propose`、模拟文件选择、Canvas 拼图和内存版本都不能作为真实业务实现 |
| [docs/画序-单页工作台.html](../../画序-单页工作台.html) | 嵌入图片的离线演示，方便给运营同事试用 | 视觉验收参考。不要直接编辑其大段内嵌数据。双版原型已归档，不再开发 B |

交接时工作区未见 `.git`、正式依赖清单和自动化测试。保留试算台与原型，另起正式应用入口。无需运行旧试算台或恢复临时预览服务器，也不需要用户先交出 API Key 才能开始开发。

## 2. 推荐架构与约束

**推荐先做 Windows 桌面应用。** 用 Python 处理文件、Excel、数据库和模型请求，以 pywebview + WebView2 展示打包在本机的 HTML、CSS、JavaScript。现有页面可沿用视觉结构，用户只启动一个程序。安装包优先面向 Windows x64，实际交付前确认目标电脑。有跨平台需求时保留领域层，更换凭据与打包适配。

| 选项 | 取舍 |
| --- | --- |
| 桌面窗口 + 本地 Python（推荐） | 能直接管理文件、凭据、历史和中断恢复。需要验证 WebView2 运行环境和打包 |
| 延用本机浏览器 + HTTP 服务 | 早期联调快，需要处理端口冲突、页面重载、进程退出和浏览器与文件系统的权限边界 |
| 托管网站 | 跨设备方便，但增加运维、用户密钥及客户素材的服务端处理。目前单人场景不采用 |

```text
单页工作台 / 结果图库 / 设置 / 历史
               │ 受限的桌面桥接接口
               ▼
   应用服务 ── 导入与匹配 ── 任务草稿
       │                        │
       ├── 生成快照 ── 本地队列 ── 百炼适配器
       │                  │           │
       └── 版本与导出 ◀── 文件落盘 ◀── 查询 / 下载
                  │
           SQLite + 本机素材目录
```

**建议技术栈**　Python 3.12，pywebview，原生 ES Modules，openpyxl，Pillow，httpx，标准库 sqlite3，Windows DPAPI，pytest，PyInstaller。精确依赖版本在 Windows 建立可运行环境后锁定，不把本机 Codex 的缓存路径写进源码。先只实现一家真实供应商和一个测试替身。

### 2.1 建议目录及责任

```text
pyproject.toml                    运行、打包、测试依赖
huaxu/
  __main__.py                     桌面入口、单实例、重启恢复
  bridge.py                       受限命令、系统文件选择、预览请求
  service.py                      校验、编辑、试生成、批准、重做与导出用例
  domain.py                       稳定 ID、快照、状态枚举与计数
  imports.py / matching.py        文件验证、表头解析、匹配与异常
  storage.py / migrations/        SQLite 事务、迁移、任务和版本仓储
  files.py / credentials.py       文件副本、缩略图、原子落盘、导出、密钥
  jobs.py / prompts.py            队列、恢复、提示词构建与修订号
  providers/base.py               模型输入、结果、错误约定
  providers/bailian.py            百炼异步请求、查询与下载
  ui/                             本地 HTML、CSS、JS、图标
tests/                            领域测试、临时数据库、匿名样例、模拟服务
packaging/                        PyInstaller 配置和 Windows 安装脚本
```

### 2.2 桌面桥接与任务并发

JS 等待 `pywebviewready` 后发命令。仅暴露专用门面。桥接方法可能在多个线程中调用，不能共享不受保护的可变任务或连接，见 [pywebview 桥接说明](https://pywebview.flowrl.com/guide/interdomain.html)。建议单写入线程串行处理数据库命令，网络及图像处理在工作线程中执行，UI 通过带修订号的快照增量刷新。不能用前端定时器决定业务状态。

- 只加载安装包内受信页面，禁止导航到外部页面继续使用桥接。密钥指引交给系统浏览器。所有产品名、提示词、文案和错误均按纯文本渲染。
- 文件选择和目录授权由原生层负责。仅接受用户选中或实际拖入的文件，返回资产 ID。用 ID 获取限尺寸预览，不能从 JS 指定任意读取路径、执行命令或更换请求域名。
- 建议采用 `command(name, payload, op_id)` 和 `snapshot(task_id, since_revision)`。成功返回 `{ok, revision, data}`，失败返回 `{ok:false, code, message, fields, retry_action}`。操作冲突先刷新再处理，禁止显示原始堆栈。

| 命令组 | 主要参数与效果 |
| --- | --- |
| `settings.test / save / clear` | 密钥仅在写入或测试时传入。返回配置状态、保存目录和可读提示，不返回密钥 |
| `task.create / open / clone / update` | `task_id`、期望修订号与变更字段。复用只复制参考图、公共设置和模式 |
| `import.images / sheet.preview / sheet.apply` | 原生选择或拖放。返回文件及错误、表头、行号、导入预览 ID。确认时校验修订号并一次性切换 |
| `match.edit / link / exclude / undo` | 传源记录 ID、确认后的名称与字段，禁止用表格行索引定位。返回受影响的组和统计 |
| `sample.create / batch.approve` | 传产品 ID 或样图版本 ID、范围修订号、是否跳过待处理项。返回请求 ID 或批次 ID 及实际新增数 |
| `batch.pause / resume / cancel_pending` | 指定批次，返回各状态数量。只控制未派发的任务 |
| `job.retry / reconcile / download_again` | 分别处理确认失败、状态待核对、下载失败。只有明确请求重新生图才允许新建生成尝试 |
| `redo.create / item.regenerate` | 传产品 ID、当前版本 ID。前者加可选补充提示词，读取父版本生成时的原始输入。后者传当前草稿修订号，读取最新就绪素材。两者都先生成候选 |
| `version.select / version.list` | 校验任务归属、候选版本及预期的当前版本。恢复沿用选择逻辑 |
| `export.selected / history.list` | 选择导出位置，返回导出明细。历史查询按最近更新时间分页 |

## 3. 数据与本地存储

建议数据库放在 `%LOCALAPPDATA%\Huaxu\state.db`，任务工作目录在其同级 `tasks/<task_id>/` 下。导出目录由用户选择，与内部版本库分开。用随机稳定 ID 作为内部标识。改名、搜索排序、换版本都不改变产品身份。

| 建议表 | 核心字段和约束 |
| --- | --- |
| `tasks` | `id, title, revision, reference_asset_id, mode, common_note, size, created_at, updated_at` |
| `assets` | `id, task_id, kind, original_name, relative_path, mime, width, height, validation_error`。原参考、产品、生成图各有独立 ID |
| `source_rows` | `id, task_id, import_id, sheet, row_no, raw_name, raw_copy, raw_note, error`。保留来源和原值 |
| `items` | `id, task_id, asset_id?, row_id?, display_name, copy, note, match_state, revision, selected_version_id?`。同一任务内有效绑定的图片和行各自唯一 |
| `edits` | `id, task_id, revision, before_json, after_json`。记录关联、排除和纠正，供撤销。保留未匹配项和重复候选 |
| `runs` | `id, task_id, approved_sample_id, status, item_ids, skipped_issues, settings_snapshot`。同一样图批准操作不可重复建批 |
| `jobs` | `id, run_id?, item_id, kind, op_id, attempt, previous_job_id?, state, snapshot, remote_task_id?, request_id?, error_code, updated_at`。类型为 `sample / batch / redo / update` |
| `versions` | `id, item_id, job_id, parent_id?, asset_id, seq, redo_prompt, created_at`。`job_id` 唯一，`(item_id, seq)` 唯一。选中状态由产品的单一指针表示 |
| `operations` | `op_id, command, result_id` 唯一记录写操作结果。只存必要标识，排除密钥和请求体 |

本地导入复制到工作目录，保存原文件名及来源行号。对副本校正方向、生成缩略图，发往模型的副本移除无关元数据。草稿、批准范围、请求快照和结果版本分别存储。快照引用不可变素材 ID，不保存请求图片的 Base64、临时签名链接或凭据明文。

每次生成前冻结 `task_id, item_id, item_revision, reference_id, product_id, copy, common_note, item_note, mode, size, model, region, credential_ref, prompt_revision, parent_version_id?, redo_prompt?`。`credential_ref` 仅为本地配置标识。改变草稿不得改动已提交快照。迁移前备份数据库，打开时检查缺失文件，给出修复或重新选择入口。

## 4. 导入和匹配算法

1. 图片多选、拖放及文件夹导入走同一流程。校验扩展名与实际解码内容，限制解码像素和文件体积，跳过目录链接循环。产品名取最后一段文件名去掉最后一个扩展名后 `strip()`。保留原始名字用于定位。
2. 用 openpyxl 读取 `.xlsx` 首个工作表，保留源行号。读原始公式类型，不执行公式，不取可能过时的缓存结果。按首行表头去首尾空白定位三列。产品名称和排版文案缺列或表头冲突时整表退回，缺补充要求视为空。模板将名称列格式设为文本，文案列开启换行。
3. 对三个业务字段全空的行跳过，其他缺失按行报错。名称只 `strip()`，文案只统一换行符并检查非空，不做全半角、大小写、空格合并或自动改写。无法无损识别的值提示改成文本。不要把任意 Excel 单元格内容解释为命令。
4. 用 `name → [asset_ids]` 和 `name → [row_ids]` 两张表遍历键的并集，不使用会覆盖同名数据的单值映射。空名称用各自源 ID 单列。一个名称只计一个组，可同时有多条错误。按 `有效图片数 = 1 且有效文案行数 = 1 且无未解决冲突` 判定就绪。
5. 异常返回 `issue_code, source_ids, display_name, locations, explanation, actions`。手动关联只允许空闲候选。事务内统一任务展示名，保留两侧来源，重新检查重名，重算旧名和新名并更新统计。撤销恢复前值。重新导入先暂存并展示影响，再事务切换。
6. 统计按完整任务计算。示例中 6 图加 6 行、有一处异名，结果为 7 个组、5 组就绪、2 项待处理。修正后为 6、6、0。对只有一张坏图且同名行存在的组，优先提示替换损坏的文件，避免误导用户重复补图。

## 5. 图像模型接入

### 5.1 推荐起点与已核对事实

优先试用当前项目已有的百炼北京地域和 `qwen-image-2.1-turbo`，作为一个可替换的内部配置。先验证真实样图，再冻结发布模型。根据[千问图像生成与编辑 API](https://help.aliyun.com/zh/model-studio/qwen-image-generation-and-editing-api-reference)，2.1 系列允许按顺序输入多图，支持 Base64 和异步查询。**接口支持这些字段不代表项目已跑通，更不保证包装、文字和风格达标。**

- 沿用旧项目的北京公共域名 `https://dashscope.aliyuncs.com` 做首轮兼容性验证。官方同时推荐同空间专属域名 `https://{WorkspaceId}.cn-beijing.maas.aliyuncs.com`。交付配置应验证实际用户空间，尽量让运营人员只输入密钥。不要把开发者的空间 ID 固定到别人电脑，也不能在失败后向多地域轮流发送密钥。
- 「测试连接」优先验证同空间的 [模型列表查询](https://help.aliyun.com/zh/model-studio/list-models)，路径 `GET /api/v1/models?model=qwen-image-2.1-turbo`。公共域名对该查询的支持需实测。测试成功仅表示凭据和查询链路可用，不保证余额、配额或生图权限。若查询受限，区分“无法验证”和“密钥无效”，不暗中改用生图测试。
- 模型适配器只提供 `probe()`、`submit(snapshot) → RemoteRef`、`poll(remote_ref) → RemoteStatus`、`download(result) → bytes`。用模拟实现覆盖断网和失败。真实调用需要用户配置密钥并明确触发生图，离线测试不得读取个人密钥。
- 按官方文档的 DashScope 异步协议，创建任务用 `POST /api/v1/services/aigc/image-generation/generation`，请求头包含 `Authorization: Bearer <API_KEY>`、`Content-Type: application/json` 和 `X-DashScope-Async: enable`。按同一地域、空间及凭据调用 `GET /api/v1/tasks/{task_id}`。旧试算台的同步路径不能直接加异步头替代。

### 5.2 样图与批量请求

每个产品单独提交，`n=1`。以下为结构示例，图片数据和提示词用占位符表示。采用 DashScope 语法，尺寸分隔符为星号。建议首轮关闭提示词扩写，对照真实文案检查效果。

```json
{
  "model": "qwen-image-2.1-turbo",
  "input": {
    "messages": [{
      "role": "user",
      "content": [
        {"image": "data:image/png;base64,<REFERENCE>"},
        {"image": "data:image/jpeg;base64,<PRODUCT>"},
        {"text": "<COMPILED_PROMPT>"}
      ]
    }]
  },
  "parameters": {"n": 1, "size": "960*1280", "prompt_extend": false}
}
```

- 图 1 只提供构图、背景和版式。图 2 是目标产品的唯一身份依据。每次只打包当前产品对应的文案和要求，不发整份表格、文件路径、其他产品或已采用的样图。MIME 按实际内容生成。
- 文件限制和输出尺寸集中由适配器维护。按[当前 DashScope 图生图参数](https://help.aliyun.com/zh/model-studio/qwen-image-generation-and-editing-api-reference)校验单张输入不超过 10 MB、边长 1 至 8000 像素、长短边比不超过 10。输出总像素在 512² 至 2048² 之间，宽高比在 1:8 至 8:1 之间。上线前再次核对。建议以参考比例选择合法尺寸，常用候选为 `960*1280`、`1024*1024`、`1280*720`，没有合适画幅时交由用户选择，不默默拉伸。
- 提交成功立即写入 `output.task_id` 和 `request_id`。查询取 `output.task_status`。成功时遍历 `output.choices[].message.content[]` 提取图片地址。官方文档标注任务查询和图片地址的有效期各为 24 小时，应立即下载。不要等用户打开图库才取图。

### 5.3 提示词装配与重做

`prompts.py` 接受不可变快照，输出有序图片列表和一个文本对象。模板带修订号。使用清晰分段与转义，避免把文案当作模型操作要求。建议在单元测试中固定一份拼装结果。

```text
图 1 只作设计参考，移除旧商品、旧品牌和旧宣传文字。
图 2 是唯一目标商品。保留真实包装、形状、比例与标识。
输出一张完整的商品海报。按下方模式安排构图和文字层级。
模式说明    {mode_instruction}
公共要求    {common_note}
本品要求    {item_note}
本次调整    {redo_prompt，仅重做时提供}
仅将下面的排版文案逐字用于新增文字，保留换行、标点与数字。
排版文案    {copy}
```

- 三种模式分别强调保持构图和位置、随产品调整、允许重构。设计要求按本次调整、本品要求、公共要求、模式从高到低处理。产品身份和原文准确性始终优先，冲突时不擅改文案。
- 带补充提示词的重做以选定版本为父版本。建议附图 3 作为当前成品，提示其只提供待调整画面，保留图 2 的产品身份。向使用者说明增加上传当前图。该三图方案要和两图重新生成对比实测，未验证前不要保证能局部精准改图。
- 留空重做只使用生成当前产品时的原始两图和原要求，不累加历次补充提示词。手动复用时只加入输入框最终文字。修改工作台文案走该项更新流程，不能用重做偷偷替换原文。
- 如果真实模型反复出错，先记录分类。包装失真优先验证原产品抠图合成，文字错漏优先验证生成背景后本地排字。启用合成方案前验证字体、中文换行、留白和遮挡，不擅自增加 Excel 列。

## 6. 队列、持久化与恢复

### 6.1 批次批准

建议单实例、单个提交工作线程起步，默认同时只处理一个产品。任务状态持久化，工作线程不依赖窗口是否可见。活动队列运行时允许看图库和重做已完成产品，重做作为独立作业串行处理，不计入原批次产品总数。

1. `sample.create` 记录一份请求快照并入队。样图本地保存后才可批准。样图记录关联产品、参考资产、模式、画幅、公共要求及本品输入。
2. `batch.approve` 在一次事务内检查样图存在、仍有效、提交范围版本一致。公共设置或样品变化时要求重试。其他项变化只刷新待批准范围。存在待处理项且未明确选择跳过则退出。
3. 固定范围、跳过问题和选定样图。选择样图作为首个成品，剩余就绪产品每个创建一条 `batch` 作业。新增数等于确认范围内产品数减一。单组任务直接完成。
4. 在数据库中限制同一批准样图和同一批内每产品的首次作业只执行一次。重复点击返回原批次。明确失败后重试沿用失败快照和原作业类型，新增关联尝试，统计只算该产品的最新有效尝试。单项更新只处理确认的变更产品，不重新提交同批其他成品。公共设置已变更时先重走样图确认。
5. 生成任务的唯一提交边界在工作线程领取时。事务内检查批次未暂停、作业仍为 `queued`，标记 `submitting` 后才发送。相同 `op_id` 返回既有结果。客户端去重无法确保第三方恰好处理一次，不应宣称能保证绝对不重复计费。

### 6.2 单项状态和操作

| 本地状态 | 含义与下一步 | 崩溃或重启后 |
| --- | --- | --- |
| `queued` | 等待派发。暂停保留，取消剩余转 `canceled` | 用户选择继续后才提交 |
| `submitting` | 即将或正在发送创建请求 | 没有远端编号且不能确定是否受理，转 `unknown`，禁止自动重新 POST |
| `remote_pending` | 已有编号，远端为 `PENDING / RUNNING` | 查询同一任务，失败时只重试查询 |
| `downloading` | 远端 `SUCCEEDED`，正在校验和保存 | 先检查完整的本地成品，再查询原任务补下载 |
| `download_failed` | 已生成但未保存，可能磁盘满、断网或地址失效 | “重新下载”只取原图。过期无法取回则说明原因，另行确认是否重做 |
| `succeeded` | 本地文件已校验，记录及版本已提交 | 从本地读取。文件丢失时显示缺失并提供恢复入口 |
| `failed` | 明确拒绝、远端 `FAILED` 或本地校验失败 | 按原因修正并显式重试该项 |
| `unknown` | 创建超时、远端 `UNKNOWN`、结果不可确定 | 展示请求标识、提交时间与核对方法。优先查原任务，核实后才可手动重新提交 |
| `canceled` | 本地未发出的取消项或远端确认 `CANCELED` | 不自动恢复，不删除任何成品 |

- 推荐每 3 秒查询一次，查询遇到临时错误时退避至最多 30 秒，遵守服务端限流提示。创建请求禁用透明重试。鉴权或权限异常暂停新提交，校验设置后用户继续。HTTP 429 等待后重查或提示重试，不能把不明受理状态当作明确失败。
- 暂停和取消剩余只拦截未领取作业。已提交项继续查询下载。进度的“生成中”合并 `submitting / remote_pending / downloading`，“失败”细分生成失败与保存失败。独立列出待核对项。等待、生成中、完成、失败、待核对、取消六类之和等于本批确认的产品数，包含已采用样图。
- 对同一产品只允许一个进行中的重做或更新请求，普通双击返回在途作业。关闭对比窗口后已提交请求仍可完成，结果仅列为候选。再次主动重做使用新操作 ID。对于不确定的创建请求，记录用户的核对结论，若明确选择再次生成则建立关联尝试。迟到的旧结果不得覆盖新版本。
- 历史恢复可自动完成本地校验及已知编号的只读查询和下载，不自动续发未提交的生成任务。更换凭据后若无法查询原任务，提示恢复原配置或人工核对，禁止尝试用其他账号重发。

### 6.3 落盘、重做、选版与导出

- 文件按 `tasks/<task_id>/outputs/<item_id>/<job_id>.png` 存储。下载先写同目录临时文件，限体积并解码校验，再原子改名。事务建立版本和成功状态。若改名后进程退出，按 `job_id` 识别完整文件补写记录，不重新生图。记录缺失或无效文件时不报告成功。
- 首次批量成品绑定到该项。试生成、单项更新与重做的新结果先作为候选，不覆盖当前指针。比较时保存父版本、候选及本次要求。选版事务校验产品归属、文件存在、当前指针未被其他操作改变。若不一致，刷新后再选择。取消或失败保留当前图。恢复旧版只改 `selected_version_id`。
- 导出前冻结 `(item_id, selected_version_id)` 清单。只导出本次选定且存在的版本，未确认更新的旧图明确标注。清除文件名中的路径分隔符、非法字符和末尾空白，处理 Windows 保留名称、空名、过长名称和大小写冲突。保留产品名主体，冲突追加序号，绝不覆盖源文件、内部版本或已有导出。部分失败返回逐项清单，仅重试复制。

## 7. 密钥、隐私与交付

- 建议用 [Windows DPAPI 的当前用户范围](https://learn.microsoft.com/zh-cn/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata)保存本机凭据，禁用整机共享范围。UI 仅接收是否配置和最近测试结果。更换时新凭据成功保存后再替换旧配置。无法解密则重新配置，不回退到明文存储。
- API Key 不写入源码、命令行、浏览器存储、SQLite、任务快照或日志。日志仅留本地 ID、服务商请求编号、阶段、耗时和过滤后的错误码。禁止记录原始请求、原文案、完整返回体和带签名的下载地址。用户素材本地存放，不承诺素材库另有加密。
- 只向固定的模型域名发送鉴权头。下载结果使用独立无鉴权客户端，仅处理适配器返回的有效 HTTPS 图片地址，校验重定向与目标。无需上传 Excel 或其他产品。引导用户确认有权提交的素材，明确本地文件与远端生成的区别。
- 建议将 Python、页面与必要资源打进 PyInstaller 目录包，再制作 Windows 安装包并提供桌面入口。安装器检查 WebView2 运行环境，缺失时引导完成安装。参考 [pywebview 打包](https://pywebview.flowrl.com/guide/freezing.html) 和 [微软 WebView2 分发指南](https://learn.microsoft.com/zh-cn/microsoft-edge/webview2/concepts/distribution)。在无 Python、无 Codex 的普通用户环境检查安装、启动、中文路径、升级与本地数据保留。

## 8. 推荐开发顺序与验收

以下是建议的开发切分，均尚未执行。测试文件名是拟新增路径。在实现相应模块前先写小范围失败测试，完成后运行单模块测试及 `python -m pytest -q`。真实云端调用与离线套件隔离。

| 顺序 | 可独立交付的结果 | 建议验证 | 对应产品用例 |
| --- | --- | --- | --- |
| 1 | 用真实的两图输入验证提供方适配器，再对一张成品验证三图重做。同时以脱敏样例建立模拟适配器 | `tests/test_provider.py`、`tests/test_prompts.py`。核对图序、一个文本对象、单张输出、任务查询、文案准确及密钥不落日志。无实测条件时明确记录待验证，继续离线开发 | P01、P09、P12 |
| 2 | 本地空白工作台、Excel 模板、真实文件导入、匹配和可撤销修正 | `tests/test_imports.py`、`tests/test_matching.py`。乱序、前导零、多个点、首尾空白、重复名、损坏图片、表头错误、6 图 6 行修正前后统计 | P02–P04 |
| 3 | 数据库、快照、样图确认、模拟批量生成与进度控制 | `tests/test_approval.py`、`tests/test_jobs.py`。双击确认、1 组新增 0 次、10 组新增 9 次、修改样品、暂停与取消竞态 | P05–P07 |
| 4 | 接入异步查询、保存和重启恢复 | `tests/test_recovery.py`。创建超时、拿到编号断网、文件改名后崩溃、磁盘满、链接过期。断言补下载造成的生成 POST 数为 0 | P07、P08 |
| 5 | 真实结果图库、补充提示词、版本比较、恢复、导出与历史 | `tests/test_versions.py`、`tests/test_export.py`。留空、快捷词和自由输入、同名导出、跨产品隔离、失败与取消后选中图不变 | P09–P11 |
| 6 | 设置与密钥、打包、真机试用和回归 | `tests/test_credentials.py`、`tests/test_desktop_flow.py`。更换密钥失败仍可读取旧配置，干净机器双击启动，按产品文档跑完整批次 | P01–P12 |

### 第一轮真实验证如何判读

选择已获准提交的样例，先用同一参考图和一张包装复杂的产品图检验接口。确认服务受理、任务编号、成功取图和保存，再看文字逐字一致、包装未被替换、布局跟随、旧元素清除。随后只给该成品补充“标题放大，文字上移”，确认被改的是这一张，比较两图和三图路线的可控程度。记录请求编号、模型、尺寸、输入顺序、偏差及耗时，不记录密钥。扩大到 10 款试用之前先解决明显的错品或错字问题。

**开发交接状态**　已确认的是产品流程与单页布局。待实测的是目标电脑、目标账号、仅用密钥时的域名兼容性、成片质量和三图重做表现。没有真实调用结果时，交付说明中分别列出“本机已验证”和“云端待验证”。不要将原型中的预置效果算作真实模型测试。
