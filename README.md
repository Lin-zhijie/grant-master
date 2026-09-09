# Grant Master

中文申请书研究与写作工作台。对外只有一个 `auto` skill，研究流程与网页保持五阶段一致：**课题准备 → 文献调研 → 方案制定 → 大纲规划 → 正文写作**。

主流程在 Codex 的 AI 对话框中进行，网页用于资料展示、编辑和辅助决策。网页不会自行启动模型。

## 打开工作台

Windows 双击 [start-workbench.cmd](start-workbench.cmd)。支持从 WSL 仓库路径启动。Linux / WSL / macOS：

```bash
python3 workbench/launch.py
```

需要 Python 3.10+；Windows 双击启动器另需 Node.js，Word 导出另需 Pandoc。网页无需 npm 构建。启动器在后台运行服务，复用已有连接。关闭网页不会删除项目。Codex 使用 `--no-browser` 获取地址后，在内置浏览器打开。

仅支持 Codex。安装器支持 --check 只读预检；更新使用独立缓存标识、逐文件验证与失败回退。安装和更新边界见 [安装说明](docs/install-codex.md)。安装插件：Windows 运行 `scripts/install-codex.ps1`；Linux/WSL 运行 `bash scripts/install-codex.sh`。安装后对 Codex 说“使用 Grant Master”或“Grant Master 如何使用”。只询问用法也会打开工作台，不会擅自创建研究任务。

## 项目与文件

新建项目表单默认显示 `~/.grant-master/<随机项目编号>/`，不随 Codex 当前工作目录改变。可以选其它位置，或在书架迁移、打开本地文件夹、归档和移除项目。

```text
项目目录/
├── preparation/          课题说明、首轮分析、references/ 原始资料副本和模板
├── literature/           检索计划、阅读报告、综合视角、papers/ 论文
├── scheme/               完整研究方案与研究决策
├── outline/              完整大纲
├── writing/              units/ 单元稿件、完整 Markdown、审阅、组装说明与 Word 交付
├── candidates/           研究过程中的候选内容（按需创建）
├── history/              被替换的正式内容版本（后端创建）
└── .grant-master-project.json   后端维护的项目进度、资产索引与事件
```

选择文件从本机根目录开始；上传会复制文件到项目。之后阅读与迁移使用副本，不依赖来源路径继续存在。所有课题输入资料和研究成果保存在项目路径内。通用研究经验直接读取安装目录 references/stages；默认模板位于 assets/default_reference.docx；固定检索方法位于 references/academic-search，工具位于 scripts/academic-search，直接读取安装目录。项目保留方法来源与版本，不复制通用工具资产。应用书架注册表、连接密钥及服务日志单独位于 `~/.grant-master/workbench/`；注册表只记录项目位置和工作台级选择事件。

书架“删除”只移除记录，保留磁盘资料。普通目录迁移保留原目录备份；Git worktree 使用 Git 迁移。首次升级会接收原工作目录中的书架记录；已编辑的 Demo 不会被自动覆盖。

## 保存与 AI 协作

- 五阶段只作资料导航，书架与阶段均不显示完成进度条。重新打开项目恢复上次浏览位置。
- 右上角“回到 GPT”提供统一指令：查看用户最新修改并响应。“修改记录”可分页查看每次保存内容和前后版本。
- 网页保存后自动复制对应 Prompt，所有网页消息共用右下浮层，停留 3 秒再淡出；课题、文件、方法选择、大纲预算、单元调整等操作保存在项目 history/user-changes。
- SessionStart 与 UserPromptSubmit hook 只读小型未读索引；无变化静默退出，有变化提示先读 gm changes。未读时 AI 研究写接口拒绝发布，Stop 后可补读。安装或更新后，需要在 Codex 插件设置中审核并信任 hooks，宿主未信任时不会执行。
- AI 待办只从右上角进入，投递时自动弹窗，可折叠，支持选项、自由意见与明确拒绝。
- 回答先持久保存；CLI 实际收到后显示“Codex 会话已经收到”。停止期间的回答不会丢失，下次继续时接收；处理确认与接收回执分开。
- Markdown 操作栏随文档滚动保持可用，保存成功或放弃后返回预览；版本冲突时保留编辑内容。

## 文献调研模块

固定使用 Grant Master 学术检索：查询计划、多源两遍筛选、引用链、开放 PDF、元数据去重、逐篇阅读和最新视角。方法从本项目历史恢复，并接入五阶段工作台；网页无需选择或导入方法。

来源为 [ustc-ai4science/academic-search](https://github.com/ustc-ai4science/academic-search)，MIT，Copyright (c) 2026 Chengmingyue。源码恢复提交及改编范围见 references/academic-search/NOTICE.md；完整上游许可保留在同目录 LICENSE。研究前 gm method 返回入口和核心协议并记录内容指纹，文献发布检查阅读回执。当前 AI 执行检索，不要求按 query 创建专用 worker。


## Demo

`.grant-master/demo.json` 与 `.grant-master/projects/demo/` 是随仓库发布的教学成果。Demo 包含本地 Harmonic PDF、完整 Markdown 和真实 Word 输出；五阶段通过后端相同的文件校验。其它未附全文的论文标为示例阅读记录，不宣称已经重新核实。编辑成果后会使相关完成记录失效。

那篇 PDF 的项目内位置是 `literature/papers/2024_Harmonic_RDMA_Isolation.pdf`。启动无需再从共享缓存下载它。

## 资产索引

| 目录或文件 | 用途 |
|---|---|
| `skills/` | 唯一公开 skill 与按需调用说明 |
| `workbench/` | 本地后端、CLI、启动器、网页及集成测试 |
| `references/` | 五阶段经验与固定学术检索方法 |
| `assets/` | 图标与 Word 默认模板 |
| `scripts/` | 插件安装工具 |
| `hooks/` | Codex 每轮未读修改检查，含可运行性能验收 |
| `docs/` | 安装、运行约定及第三方说明 |
| `.grant-master/` | 可发布的 Demo；凭据、运行注册表和私有项目不发布 |
| `.codex-plugin/` | Codex 插件清单：身份、skill、hooks 与界面元数据 |
| `.gitattributes`、`.gitignore` | Git 换行规范与发布排除规则 |
| `start-workbench.cmd` | Windows / WSL 双击启动入口 |
| `SECURITY.md`、`LICENSE` | 本地数据边界与项目许可 |
| `README.en.md` | 英文说明 |
| `runs/` | 本地工作和验收记录，不进入插件安装 |

验证：`python3 -m unittest discover -s workbench -v`；`node workbench/test_release.cjs`。具体接口见 [workbench/README.md](workbench/README.md)。



新建项目先确定总字数与默认大纲部分（30% / 45% / 15% / 10%）。大纲页可增删、改名、重排部分及调整比例，显示未分配余额并拒绝超总量。大纲页依次为字数规划、完整大纲、单元规划。AI 以用户最新保存的修改为依据，协调另外两处，保持最终目录、预算和单元一致；网页不显示不一致警告。PDF 支持连续滚动与页码续读。

大纲的“单元规划”定义各 unit 的字数、论证任务、证据和写作边界；正文的“单元进度”展示逐单元写作与返修。后端维护状态、计划版本和组装覆盖版本，网页始终支持完整正文阅读。
