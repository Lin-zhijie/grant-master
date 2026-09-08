# Grant Master 研究工作台

GPT 在原对话窗口完成研究；工作台管理五阶段进度和真实文件，接收 GPT 投递的选项与回答框。GPT 等待用户回答后继续。网页不启动模型，也不保存另一份正式正文。

## 启动

Python 3.10+；网页无需 npm 安装或构建。Word 导出需要服务所在环境安装 Pandoc。

```bash
python workbench/server.py --workspace /absolute/path/to/your/workspace --port 8767
```

打开输出的本地 URL。首次启动读取插件 `.grant-master/demo.json` 和 `projects/demo/` 的真实文件：在源码仓库运行时原地登记，在其他工作区复制。已有 state.json 时恢复已有编辑，不覆盖。可新建空白项目。课题和参考资料在网页输入；在 GPT 窗口发送：

```text
使用 grant-master:workbench 推进书架中的“项目名称”。研究问题和需要我决策的事项投递到网页，并阻塞等待我回答。
```

插件尚未安装时，让 GPT 读取仓库 `skills/workbench/SKILL.md` 即可使用当前源码。安装后该 Skill 随插件发布。Codex 中调用 `grant-master:auto` 默认进入此模式：先在对话说明主流程与网页的分工，验证或启动服务后自动打开内置浏览器；显式纯文件请求除外。网页每个标签页会话首次进入会显示依赖 Codex 的提示。

Windows / WSL 项目建议将服务和 GPT 的命令都运行在同一个 WSL 中：

```powershell
wsl -d Ubuntu-22.04 --cd /home/lin/grant-master -- python3 workbench/server.py --workspace /home/lin/grant-master --port 8767
```

Windows 浏览器访问同一个回环 URL。服务重启使用相同 workspace 和 data 参数；运行状态、问题及资料保留。不要同时启动两个使用同一数据目录的服务。

## 项目与文件

默认运行资料位于工作区 `.grant-master/`。其中 Demo 索引和五阶段文件随 Git 与插件安装发布，运行状态、token、缓存和其他项目排除；`--data` 可指定本机数据目录。其他工作区的本机状态和用户项目不会被示例初始化覆盖；源码仓库中的 Demo 文件本身受 Git 管理。

```text
<workspace>/.grant-master/
  connection.json       GPT 本地连接凭据，不分享、不提交
  demo.json             发布示例索引，正文来自 projects/demo
  state.json            本机项目元数据、进度、问题与回答（服务独占写入，不发布）
  server.lock           服务进程锁
  projects/<id>/
    preparation/        课题、参考资料、首轮报告（只有 demo 的五阶段文件发布）
    literature/         论文、精读、调研计划、最新视角
    scheme/             完整方案及决策
    outline/            大纲与字数计划
    writing/            写作单元、全文、审阅、Word 交付
    candidates/         GPT 候选内容和组装冲突稿
    history/            发布前版本，按内容哈希保存
```

每个项目独立管理。书架卡片显示实际路径，“打开文件夹”调用服务宿主的文件管理器；WSL 服务会打开 Windows 资源管理器。新建表单可浏览或输入本地父目录，在其下创建以项目 ID 命名的独立目录；留空使用默认位置。WSL 服务接受 Linux 路径和 Windows 盘符、UNC 路径。目录浏览可以离开工作区，资料文件选择仍限定当前 GPT 工作区。

项目卡片的 `··· → 迁移位置` 可选择新的父目录，弹窗显示完整目标路径。普通项目复制全部文件并校验内容后切换位置，旧目录保留为备份、不再同步。项目 ID、进度、文件相对路径不变；备份位置记入 `retainedRoots`，不能被其他项目重复绑定。迁移目标必须不存在，运行时须先暂停，有未回答待办时须先处理或明确撤销；迁移期间避免通过外部工具写文件。符号链接、特殊文件及包含工作台运行数据的目录不能普通复制迁移。

CLI `create --root` 可注册本机现成目录或 worktree，研究资产仍留在该目录中。Linked worktree 用 Git 原生 `worktree move` 移动，不保留旧目录副本；主 Git 仓库、Git 不支持移动的含子模块或锁定 worktree 会提示原因。项目目录与保留备份不允许相互重叠（隐藏的托管数据目录除外）。跨文件系统复制保留内容与基本时间属性，不承诺迁移平台专属 ACL 等元数据。

归档保留文件，恢复后继续编辑。“删除”从书架移除记录，文件仍留在磁盘，不递归删除项目或源资料。归档或删除前，运行或等待状态须先暂停或明确撤销。暂停保留待办；取消是明确撤销。两者都不能直接中断 Codex 正在生成的内容，后续执行调用会检查状态，用户明确恢复后才能继续。

## GPT 调用

入口使用标准库 HTTP，无需安装额外模型 SDK。`gm.py --help` 列出命令，完整阶段要求见 [工作台 Skill](../skills/workbench/SKILL.md)。复杂参数写 JSON 文件通过 `--json` 传入。

```bash
python workbench/gm.py --connection /workspace/.grant-master/connection.json list
python workbench/gm.py --connection /workspace/.grant-master/connection.json context --project PROJECT
python workbench/gm.py --connection /workspace/.grant-master/connection.json publish --project PROJECT --id preparation --stage 0 --file candidate.md
python workbench/gm.py --connection /workspace/.grant-master/connection.json ask --project PROJECT --json question.json --wait
```

- `context` 返回文件路径/哈希、未完成事件 `questions` 与已提交但尚未确认处理的 `responses`，不倾倒所有研究正文。不带项目时返回工作区选择项目事件。
- `publish` 首次使用空基准，更新必须带已有哈希；冲突后读取并合并。所有历史版本可从项目目录找回。
- `ask --wait` 真正阻塞进程；也支持 `wait --id` 恢复。有效回答和明确拒绝都返回 0，须检查 answered/rejected；退出码 3 是超时仍等待，4 是撤销/失效，5 是暂停执行。退出等待进程不会撤销事件。
- `ack --json` 接收 `{id, answer_revision, summary}`，记录 AI 对当前响应的处理决定和下一步，再确认消费。普通读取不消费，服务重启及停止期间的回答仍可恢复；重复确认同一决定幂等。
- `pause` 保留全部待办与回答，网页仍能提交；明确恢复后 `progress` 继续。`cancel` 表示明确撤销当前运行，会作废未回答事项。
- `progress` 记录步骤；`finish` 检查核心报告、阅读记录、字数分配和依赖版本。后端检查不代替 GPT 的研究质量判断。
- `assemble` 按单元顺序生成全文，人工修改存在时保留候选并拒绝覆盖。
- `review` 登记当前正文的审阅结论，`export` 使用 Pandoc 和明确模板生成 DOCX，再 `finish --stage 4` 完成。

本地 HTTP：`GET /api/context`、`GET /api/question`、`GET /api/state`、`GET /api/asset`、`GET /api/events`；变更统一 `POST /api/action`，结构为 `{project, action, value}`。CLI 自动使用本地凭据。网页只可编辑/管理/回答，不能调用研究完成或伪造生成。新增宿主工具可调用相同 API，无需维护另一份状态。

位置动作也使用同一接口：`folders` 的 value 为 `{path}`，仅返回目录；`openFolder` 使用项目 ID 打开其实际目录；`create` 可传 `{name, parent}` 新建，或 `{name, root}` 注册已有目录；`relocate` 传 `{parent, base_root}`，成功返回 `{root, retainedRoot}`。迁移之后 GPT 应重新获取 context 的 root，不能继续写入缓存的旧绝对路径。

## 统一待办与返回 GPT

书架及五阶段右上角只有一个 AI 待办入口，红色数字表示未处理事件。新事件自动打开独立弹窗，支持解释、背景、不限业务数量的单选/多选、自定义意见及明确拒绝。折叠、切页和刷新保留待办草稿。事件列表标明项目，历史保留回答、拒绝、提交时间及 AI 的处理记录；已提交但 AI 未确认的事项不继续计入用户待办数。

`ask` 可带 kind（decision/form/review）、explanation、context、selection（single/multiple），options 为文本或 `{id,label,description}`。form 支持 project、brief、references、allocation、document；document 需资产 ID。表单修改目标不作为冻结依赖，其他依据仍须有效；提交绑定最终保存版本。回答后目标再次变化会在恢复结果中标记 basisChanged。

网页保存资料不会新建研究任务。课题、资料、字数和 Markdown 保存成功后会给出回 GPT 提示；阶段顶部、报告空白处和页面末尾提供当前项目与阶段对应的可复制 Prompt。已有填写事件时，先保存，再从右上角明确提交；未保存的课题、Markdown 或字数草稿会阻止表单事件提交。

网页能把响应交给正在等待的 AI；已停止的 AI 需要用户回 GPT 发送继续指令，不能把保存成功当作已唤醒。执行状态显示最后报告，避免把本地服务可达当作 AI 在线。完整启动/恢复步骤及事件示例见工作台 Skill。

## 实时与编辑

后台每秒扫描五个阶段目录与注册资产，以文件统计信息筛选变化后校验哈希；SSE 通知网页读取最新快照。直接新增、修改、移走文件都会同步。断线重连重读快照，不依赖内存事件历史。每个标签有一个 EventSource。PDF 使用固定版本 Mozilla PDF.js 在页面内渲染，支持翻页、缩放与页码记忆，不依赖浏览器内嵌插件。Demo 全文从 USENIX 固定官方地址读取后缓存在运行数据目录，不随源码分发。

网页编辑时保留草稿，外部更新显示差异入口；保存校验原始版本，包括空白课题的 null 基准。读取最新版本后由用户明确合并，再更新基准。GPT 应通过 publish 修改正式文件；直接写入只能被事后检测，无法提前阻止覆盖。

正文是完整 Markdown，审阅和导出都绑定其哈希，DOCX 自身也校验导出哈希。上游变更使下游进度过期但保留资料。参考模板优先使用选中的 `Template.docx`，缺少必要样式时使用插件内置模板；规范化 Word 样式标识时保留字体和段落设置，不使用 Pandoc 默认样式冒充模板。

## 资产索引

| 资产 | 作用 |
|---|---|
| server.py | 本地服务、权限边界、文件目录、SSE、单实例启动 |
| store.py | 统一状态、发布/历史、项目、问题、阶段验证与组装 |
| gm.py | GPT 命令行调用和阻塞等待 |
| export.py | Pandoc 与 reference-doc 转换、DOCX 核验 |
| [site/](site/README.md) | 项目书架和五阶段前端、默认 Demo、离线浏览器依赖 |
| test_workbench.py | 真实 HTTP/CLI、重启与五阶段导出集成检查 |
| test_release.cjs | 安装过滤器的运行资料排除与发布资产检查 |
| test_browser.cjs | Chrome 实际操作、冲突合并、阻塞回答、PDF 展示检查 |

## 验证

```bash
python -m unittest discover -s workbench -v
```

使用真实 Pandoc 验证导出、Git 验证 worktree 绑定；缺少依赖时测试明确失败。`node workbench/test_release.cjs` 检查发布边界。浏览器检查需要可用 Chrome 与 Playwright；它不是运行依赖，可使用已有安装路径：

```text
node workbench/test_browser.cjs <playwright模块目录> <connection.json> <截图输出目录> [工作区内真实PDF相对路径]
```

测试使用标注为夹具的内容验证工程流程，不宣称它们是实际完成的科研成果。浏览器验收必须连接独立临时工作区的服务，创建自己的项目，结束后从书架移除，磁盘证据保留在测试工作区。不要对正式书架执行写入式测试。

实现边界：本机单进程、单用户服务，状态写入共用锁；大量项目或多人远程协作时才需要拆分存储与权限。对外发布的是源码和安装资产，不应把本机服务端口暴露到公网。
