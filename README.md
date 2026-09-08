# Grant-Master

把中文项目申请书从一次性写作，拆成可审计、可恢复、可迭代的研究与写作流水线。

[English](README.en.md) | 中文

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Codex Plugin](https://img.shields.io/badge/Codex-Plugin-111827.svg)](.codex-plugin/plugin.json)
[![Claude Code Plugin](https://img.shields.io/badge/Claude%20Code-Plugin-5B5FC7.svg)](.claude-plugin/plugin.json)

## Why

申请书不是一个 prompt 能稳定解决的问题。

它需要先理解课题，再做文献调研、论文精读、证据综合、方案收敛、大纲规划、逐段写作、全局审阅，最后再输出 Word 文档。直接让模型“写一份申请书”，很容易得到看起来完整但证据链薄、结构漂移、引用不可追踪的草稿。

Grant-Master 做的是约束这条链路：每一步都有明确输入、输出、质量门禁和磁盘状态。上下文断了可以继续，方向偏了可以回滚，写作前能先看到 evidence ledger、scheme blueprint、writing units，而不是等最终草稿才发现问题。

适合：

- 中文项目申请书初稿：NSFC、校内基金、科研计划书等长文档；
- 新方向调研：从 `topic.md` 生成搜索计划、论文精读报告和领域综合理解；
- 申请书架构设计：把方案拆成章节预算、writing units、图表计划和引用计划。

不适合：

- 无人工审校直接提交；
- 自动生成真实个人基础、团队条件、预算或政策承诺；
- 绕过付费墙下载论文全文。

## See It

示例与网页直接共用 [.grant-master/projects/demo/](.grant-master/projects/demo/README.md) 的真实文件；[demo.json](.grant-master/demo.json) 只保存相对路径和展示信息。

- [课题理解](.grant-master/projects/demo/preparation/preparation.md)
- [文献视角](.grant-master/projects/demo/literature/perspective.md)
- [完整方案](.grant-master/projects/demo/scheme/scheme.md)
- [大纲](.grant-master/projects/demo/outline/outline.md)
- [正文](.grant-master/projects/demo/writing/manuscript.md)
- [审阅报告](.grant-master/projects/demo/writing/review.md)

首次启动会登记或复制这些文件并生成本机运行状态。已有工作区继续使用自己的状态和编辑。示例用于流程展示，不代表通过当前全部科研门禁。

## Usage

### GPT 驱动的网页工作台

正式前后端位于 [workbench/](workbench/README.md)，不依赖 `runs/`。保留 GPT 窗口中的对话，在网页查看、编辑资料，并回答 GPT 投递的选项与问题：

```bash
python workbench/server.py --workspace /absolute/path/to/your/workspace --port 8767
```

在 Codex 对话中调用 `/grant-master:auto` 即可：AI 先说明主流程在对话框、网页只作为展示和辅助，然后验证或启动服务并自动打开内置浏览器。询问“Grant Master／auto 怎么用”也会自动打开书架并讲解，无需再次输入启动命令；仅询问用法不会自动开始研究。也可直接调用 `/grant-master:workbench`。新项目在网页填写课题，不需要提前准备 `topic.md`；第一次进入网页会提示“依赖 Codex，请配合 Codex 一起使用”。

工作台统一管理课题准备、文献调研、方案制定、大纲规划、正文写作五阶段。GPT 发布真实文件并阻塞等待网页回答；后端负责版本冲突、阶段验证、正文组装和 DOCX 导出。Python 3.10+，导出需 Pandoc，前端无需构建。完整操作与接口见 [工作台说明](workbench/README.md)。

`.grant-master/` 中的 Demo 索引和五阶段文件随仓库及插件发布；连接凭据、运行状态、缓存和新建用户项目排除。已有 worktree 可注册为项目目录。下述单阶段命令及 `workflow/` 说明适用于既有文件模式。

### Install

#### Codex

推荐让 Codex 自己安装。新开一个 Codex 对话，把下面这句话发给 Codex：

```text
请从 https://github.com/Lin-zhijie/grant-master 安装 Grant-Master Codex plugin。请 clone 仓库后运行 scripts/install-codex.sh（Windows 则运行 scripts/install-codex.ps1），完成后告诉我是否安装成功。
```

如果你已经手动 clone 了仓库，也可以在仓库根目录直接运行：

```bash
bash scripts/install-codex.sh
```

Windows PowerShell：

```powershell
powershell -ExecutionPolicy Bypass -File scripts/install-codex.ps1
```

详细安装逻辑和排障见 [Codex Desktop 安装说明](docs/install-codex.md)。

安装后在任意申请书项目目录测试：

```text
/grant-master:auto 状态
```

#### Claude Code CLI

下载或克隆项目：

```bash
git clone <repo-url> grant-master
```

确保项目路径为 ~/.claude/skills/grant-master 或 C:/Users/<用户>/.claude/skills/grant-master。

然后：

```bash
claude plugin init grant-master
```

#### 依赖

基础依赖：

```bash
sudo apt install pandoc curl
```

可选依赖：

```bash
pip install weasyprint python-docx
```

浏览器型学术搜索，如 Google Scholar / CNKI，需要 Node.js 22+、Chrome remote debugging 和本地 CDP Proxy：

```bash
bash scripts/academic-search/check-deps.sh
```

### 文件模式启动

以下用于明确选择纯文件流程或继续已有 `workflow/` 项目。Codex 默认五阶段网页流程见上文。

在你的申请书项目目录中创建 `topic.md`：

```markdown
# 面向高性能分布式训练的网络资源智能调度方法研究

请围绕以下方向生成中文项目申请书：

- 项目类型：青年项目 / 面上项目 / 校内基金
- 研究对象：高性能网络、RDMA、分布式训练
- 希望解决的问题：多租户训练场景下的网络性能隔离与资源调度
- 预期成果：算法、系统原型、实验验证
```

可选补充：

```text
requirements.md          # 申报要求、模板栏目、页数/字数限制、评审偏好
applicant_profile.md     # 申请人基础、论文、项目、平台、团队条件
references/Template.docx # 官方模板或希望沿用的 docx 样式
```

启动协作模式：

```text
/grant-master:auto 使用纯文件流程
```

启动自动模式：

```text
/grant-master:auto --auto 使用纯文件流程
```

第一次使用建议协作模式。关键节点会停下来让你确认：是否继续调研、是否进入方案收敛、是否开始写作、是否输出 docx。

## 文件模式的阶段链

```text
01_topic
  ↓
02_literature_plan → 03_academic_search → 04_paper_digest → 05_synthesis
  ↑                                                              │
  └──────── 调研循环 ────────────────────────────────────────────┘
                                                                  ↓
06_helm
  ↓
07_outline
  ↓
08_section_write  ←──── 10_review 发现 P0 问题后回写
  ↓
09_assemble
  ↓
10_review
  ↓
11_output
```

常用命令：

```text
/grant-master:auto              # 从当前状态推进
/grant-master:auto --auto       # 自动推进直到完成或阻塞
/grant-master:auto 状态         # 查看进度
/grant-master:auto 继续         # 从中断处续跑
/grant-master:auto 继续调研     # 强制进入下一轮调研
/grant-master:auto 进入方案     # 从 synthesis 进入 helm
/grant-master:auto 审阅         # 触发 assemble + review
/grant-master:auto 输出         # 审阅通过后生成 docx
```

也可以手动调用单阶段：

```text
/grant-master:01-topic
/grant-master:02-literature-plan
/grant-master:03-academic-search
/grant-master:04-paper-digest
/grant-master:05-synthesis
/grant-master:06-helm
/grant-master:07-outline
/grant-master:08-section-write
/grant-master:09-assemble
/grant-master:10-review
/grant-master:11-output
```

## Output

文件模式在你执行命令的项目目录中写入 `workflow/`；网页工作台模式使用 [五阶段项目目录](workbench/README.md#项目与文件) 与后端统一状态：

```text
workflow/
├── proposal_state.yaml
├── 03_academic_search/     # 搜索报告、候选论文、下载状态
├── 04_paper_digest/        # 精读报告、paper index
├── 05_synthesis/           # current view、evidence ledger
├── 06_helm/                # scheme blueprint、decision log
├── 07_outline/             # outline、volume budget、writing units
├── 08_section_write/       # unit 正文
├── 09_assemble/            # proposal_draft.md / pdf
├── 10_review/              # P0/P1/P2 审阅结果
└── 11_output/              # proposal.docx
```

`auto` 只在验证阶段产物存在且非空后更新状态。完整契约见 [docs/workflow-contract.md](docs/workflow-contract.md)。

## Safety

Grant-Master 只允许自动下载合法开放全文，包括 arXiv、PubMed Central、Semantic Scholar `openAccessPdf`、OpenAlex、Unpaywall、出版商明确开放的 PDF，以及用户手动放入 `papers/inbox/` 的本地文件。

对需要机构权限或无公开开放全文的论文，系统只记录 DOI、论文链接、开放获取状态和合法获取建议，不自动下载，也不搜索、访问、推荐或使用 Sci-Hub、LibGen 等绕过付费墙的来源。

浏览器型搜索会通过 CDP Proxy 控制本机 Chrome，可能继承浏览器登录态。不要暴露 `127.0.0.1` 本地代理端口，不要在不可信环境运行浏览器自动化，也不要提交 cookie、session、截图、日志、未授权 PDF 或其他敏感文件。

更完整的合规规则见 [docs/compliance.md](docs/compliance.md) 和 [references/academic-search/search-protocol.md](references/academic-search/search-protocol.md)。

## Development

当前源码的两端插件版本均为 `0.1.1`。前后端、统一待办、项目位置管理与启动提示已进入正式目录；所有后续修改以这些目录为准。

| 资产 | 内容与状态 |
|---|---|
| [workbench/](workbench/README.md) | 当前五阶段网页、Python 服务、AI CLI、实时文件、导出和集成检查 |
| [skills/](skills/README.md) | auto、workbench 与 11 个阶段技能；明确网页/文件两种模式 |
| [agents/](agents/README.md) | 搜索、精读、写作的三个 worker 契约 |
| [scripts/](scripts/README.md) | 安装、角色注册、学术搜索和合法全文下载工具 |
| [docs/](docs/README.md) | 安装、文件模式契约、合规、第三方声明 |
| [references/](references/README.md) | 写作准则与学术搜索参考材料 |
| [tests/](tests/README.md) | 下载与插件配置的 Node 检查；工作台检查随 workbench 保存 |
| [assets/](assets/README.md) | 插件图标和标识 |
| [.codex/](.codex/README.md) | 可移植 Codex worker 参考配置 |
| [.codex-plugin/plugin.json](.codex-plugin/plugin.json) | Codex 插件元数据 |
| [.claude-plugin/plugin.json](.claude-plugin/plugin.json) | Claude Code 插件元数据 |
| [SECURITY.md](SECURITY.md)、[LICENSE](LICENSE) | 实际数据流与 MIT 许可证 |
| `.gitignore` | 运行项目、凭据、开发任务和缓存排除规则 |
| `runs/`、`AGENTS.md` | 本地开发任务、历史原型及工作约定；不提交、不安装 |
| [.grant-master/](.grant-master/README.md) | 发布 Demo 索引与真实文件；本机状态、凭据和其他项目不提交、不安装 |

历史网页设计保存在本地 runs，正式页面只有 workbench/site。依赖固定版本见 [第三方声明](docs/third-party-notices.md)，不把固定版本等同于上游最新发布。

轻量检查：

```bash
git diff --check
bash -n scripts/academic-search/check-deps.sh
bash -n scripts/academic-search/self-test.sh
node --check scripts/academic-search/cdp-proxy.mjs
node --check scripts/academic-search/oa-pdf-download.mjs
node --test tests/academic-search/*.test.mjs tests/codex/*.test.mjs
python3 -m unittest discover -s workbench -v
node workbench/test_release.cjs
```

学术搜索模块参考并改造自 [ustc-ai4science/academic-search](https://github.com/ustc-ai4science/academic-search)。第三方声明见 [docs/third-party-notices.md](docs/third-party-notices.md)。

## License

MIT License. See [LICENSE](LICENSE).
