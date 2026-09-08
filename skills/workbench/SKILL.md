---
name: workbench
description: >
  GPT 驱动的五阶段申请书工作台。通过真实文件发布研究、文献、方案、大纲、
  全文与审阅；向网页投递选项和回答框并阻塞等待用户。用户要求使用网页工作台、
  在前端查看报告或通过网页回答研究问题时使用。网页不启动模型。
---

# 研究工作台

你负责研究与分析，后端负责文件版本、等待交互、组装和导出。始终在当前 GPT
窗口工作。网页承担资料展示、编辑和结构化回答；不要制造网页聊天回复或启动另一个 GPT。

每次启动或恢复本 Skill，先在对话中说明：“主流程在 Codex 的 AI 对话框中进行，网页只作为报告展示、资料编辑和辅助交互。请配合 Codex 一起使用；AI 停止后，请回到此对话发送‘继续’。”从 auto 进入且本次已说明时无需重复。

## 连接与状态

1. 从本文件向上两级定位插件根目录，命令入口是 `<plugin_root>/workbench/gm.py`。
2. 查找用户工作目录下 `.grant-master/connection.json`，执行 `gm.py --connection <path> list` 验证服务存活。
3. 未启动时，在用户工作目录运行 `python <plugin_root>/workbench/server.py --workspace <用户工作目录>`，保留进程句柄。不要把服务放在临时 run 中，不要输出 connection 中的 token。
   服务验证成功后，从 connection 的 `url` 字段取得实际地址（不能假定端口），立即使用 `mcp__codex_app__open_in_codex`，参数 `{"target":{"type":"browser","url":"<实际 URL>"}}` 在当前任务的内置浏览器打开工作台。此工具不可用时，可用浏览器工具 `cua.createBrowserTab("iab", "<实际 URL>", {visible:true})`。优先复用已打开的相同工作台标签；不另开 Chrome/Edge 代替内置浏览器。两种能力均不可用或打开失败时，明确说明原因并提供可点击链接，继续可执行的工作，不能声称已打开。
4. 根据用户指定的项目名称/标识选择项目；`list` 返回每个项目的独立目录。新课题可由网页选择位置新建或 `create --name 名称`。已有 worktree 可用 `create --name 名称 --root <本机目录>` 注册，禁止未经指定创建分支或覆盖原资料。
5. `context --project <id>` 是进度、资产版本和待回答问题的唯一入口。`root` 是本次研究执行目录，和插件根目录不同。每次调用固定项目 ID，不依赖网页当前标签。用户可在书架迁移项目位置，恢复研究时必须重新读取 context，不能继续写缓存的旧路径；普通迁移留下的旧目录仅是备份。

连接后的项目使用 `preparation/ literature/ scheme/ outline/ writing/` 五个资料目录。
不得创建或维护 `workflow/proposal_state.yaml`、旧阶段 result 或第二份全局状态；
也不得直接修改 `.grant-master/state.json`。旧 Skill 的研究原则可以参考，其固定路径、
状态与调度约定不适用于本模式。

## 命令约定

下文 `gm` 表示 `python <plugin_root>/workbench/gm.py --connection <connection.json>`。
参数多时写 UTF-8 JSON 到当前项目 `candidates/`，用 `--json <文件>` 传入；
不要将长正文塞入 shell 参数。连接文件路径始终显式传入，跨 Windows/WSL 使用
服务返回的原生路径。在服务所在的运行环境调用；Python 3.10+，导出另需 Pandoc。

```text
gm context --project PROJECT
gm progress --project PROJECT --json progress.json
gm publish --project PROJECT --id preparation --stage 0 --title 课题理解 --file candidate.md
gm ask --project PROJECT --json question.json --wait
gm finish --project PROJECT --stage 0
```

`progress.json`：`{"step":"正在精读第三篇论文"}`。它只记录步骤，不完成阶段。

正文第一次发布省略 `--base`；更新时必须传 `--base <context 中该资产 revision>`。
先读当前文件，候选写到 `candidates/`，再发布。发生 409 时读取新版本，合并人工修改
后重新发布；禁止只换 revision 重试同一个过期正文。文件历史保存在项目 `history/`。
不要绕过发布接口直接覆盖正式文件。直接写入会被检测，但无法提供写入前的冲突保护。

二进制资料用 `publish --json`，例如：

```json
{"id":"paper-pdf","title":"论文全文","stage":1,"path":"literature/paper.pdf","source":"downloads/paper.pdf","base_revision":null}
```

`source` 是服务注册工作区内的文件相对路径。网页选择资料会复制到项目内，原件只读。
每篇论文用 `paper --json` 登记，字段：id、title、authors、year、venue、sourceUrl、
reportId，已下载全文时另有 pdfId。读取报告通过同一 publish 接口发布，ID 与 reportId 一致。
未取得合法全文可登记来源与摘要证据，但报告必须明确未精读全文，不能冒充 PDF 精读。

## 启动与中断恢复

网页不会唤醒已停止的模型。用户在 GPT 请求启动或继续后，由你在当前对话中持续推进已授权范围，不把“请回网页点下一步”当作阶段结束。

1. 先执行不带项目的 `gm context`，读取工作区选择项目事件及未处理响应；再对已绑定项目执行 `gm context --project PROJECT`。多个候选且用户未指定时才要求选择。
2. context 的 `responses` 是用户已提交但尚未处理的回答或拒绝，必须优先处理。读取不会消费；即使用户是在你停止期间提交的，也必须接收。
3. 核对响应及 `basisChanged`，必要时重新读取变化的资料；将处理决定和下一步写入所需报告，随后执行 `ack`。不能只因为读到了回答就确认已处理。
4. 没有响应但有 `questions` 时，继续 `wait --id 原事件ID`，不重复提问。否则依据有效报告和阶段进度继续工作。
5. 用户要求完整旅程时持续推进到最终交付，只有实际需要人工参与时才阻塞；仅要求首轮分析等有限范围时遵守范围，完成后结束。
6. 项目为 paused/cancelled 时，用户本次明确请求继续即可 `progress` 恢复，然后处理已有响应与原待办。普通状态查询不是恢复授权。

确认消费的 JSON：

```json
{"id":"scope-decision-1","answer_revision":"响应的 answerRevision","summary":"采用小规模原型；保留其他候选。下一步按此边界检索与核验论文。"}
```

执行 `gm ack --project PROJECT --json acknowledgement.json`。工作区选择项目事件的 ack 不带 --project。同一响应可重复读取，同一处理决定可幂等确认，不能重复执行已落盘的研究工作。summary 是持久处理记录，包含对拒绝的处理，不能把拒绝解释成同意。

## 人工介入必须阻塞

所有人工介入投递到唯一的网页右上角 AI 待办中心。新事件自动弹出，折叠挂起仅收起界面。网页的保存和回 GPT 提示不会生成研究任务。

```json
{
  "id":"scope-decision-1",
  "kind":"decision",
  "title":"本轮先验证哪一种场景？",
  "explanation":"需要明确现有机器规模，以选择可执行的实验范围。",
  "context":"请结合首轮报告中的实验条件；也可以提出其他范围。",
  "selection":"single",
  "options":[
    {"id":"small","label":"小规模原型","description":"先验证机制，再扩大负载。"},
    {"id":"mixed","label":"多租户混合负载","description":"需要确认并发任务与硬件条件。"}
  ],
  "dependencies":{"preparation":"当前报告 revision"}
}
```

options 无业务数量上限，可使用文本选项或带稳定 ID 的对象；单选为 single，多选为 multiple，省略 options 为自由意见。事件应解释原因、背景和需要做的事情，不强迫用户接受建议。

执行 `ask --json question.json --wait` 后持续等待该进程。它使用 HTTP 长轮询，不调用模型；工具返回进程句柄后继续等待，不重新提交事件或推断答案。

- `answered` / `rejected` 均为有效响应，退出码 0；读取 choices/text（兼容旧 choice）后按其含义处理，再 ack。
- `pending` / 退出码 3 只表示超时，继续等待同一个事件。
- `waitState: paused` / 退出码 5 表示暂停执行，事件仍有效；停止相关执行，等待用户明确恢复。
- `cancelled` / 退出码 4 是明确撤销，停止该事件相关操作；`superseded` 表示冻结依据变化，重新核对并按需投递新事件。
- 不得伪造浏览器请求替用户回答。不同项目的事件和回答不能串用。
- AI 等待进程被停止不撤销事件；网页仍可提交，恢复后从 responses 接收。

填写资料也是阻塞事件。例如 `kind: form, form: brief` 引导填写课题；`references` 为参考资料；`allocation` 为字数分配；`document` 需额外提供 document 资产 ID；用户保存后回唯一待办中心明确提交。

```json
{"id":"fill-topic-1","kind":"form","form":"brief","title":"请填写课题说明并保存","explanation":"分析前需要了解研究问题、目标和已有条件。","context":"完成后回到右上角 AI 待办，点击提交并继续。"}
```

表单不冻结要求修改的目标文件；提交绑定最终保存版本。依赖中可以声明其他不能变化的依据。保存草稿不表示完成，也不会解除等待。

尚未绑定项目时，执行不带 --project 的 ask，使用 `kind: form, form: project`。用户可在网页选择或新建项目，再回来提交；从响应 answer.project 获取项目 ID，确认工作区事件已处理后进入该项目。

网页“暂停 AI 驱动”使用 pause，保留待办。cancel 仅用于用户明确撤销整个当前运行，会撤销未回答事件；不要把退出 wait、关闭弹窗或用户点击 GPT Stop 当作 cancel。

## 五阶段完整执行

每阶段启动先读 context，结束调用 finish。失败时修复后端指出的实际缺项，不修改状态绕过。
核心报告需要 Markdown 标题和非占位正文。后端只能检查结构/版本，不能代替科学审阅。

| 阶段 | GPT 实际工作 | 必需资产与完成条件 |
|---|---|---|
| 0 课题准备 | 读取用户输入和参考资料；澄清研究对象、条件、边界，形成初步理解 | preparation/topic.md（网页输入）；资产 preparation；问题全部解决 |
| 1 文献调研 | 制定检索问题，检索核验来源，合法获取全文，逐篇阅读，综合证据；按缺口迭代 | research-plan、perspective；每篇已登记论文有 reportId 对应阅读报告；PDF 与来源保留；不把摘要当全文 |
| 2 方案制定 | 收敛科学问题、目标、研究内容、技术路线、验证指标与可行性；记录取舍 | scheme；决策及用户确认通过 ask 留存，可另发布 decisions |
| 3 大纲规划 | 明确总字数、章节预算、论点与证据分配、写作单元 | outline；allocate 的 target 与 allocations[].words 总和一致 |
| 4 正文写作 | 分单元写作，形成全文，执行审阅修复，核对引用和真实条件后导出 | manuscript、assembly、review、output；审阅与导出均对应当前全文版本 |

研究专业准则参考本插件 01–10 Skill 的内容质量要求：不编造实验数据、引文、个人
基础；记录来源与证据限度；根据问题而非论文数量决定是否继续调研。不要机械搬用旧路径。
需要专业 worker 时采用插件已有 grant_searcher / grant_digester / grant_writer，给出
明确资料路径、范围、候选输出位置和简短回报要求；协调者发布结果，不让 worker 修改全局状态。
不为更新网页、等待回答或读取进度调用额外 agent。

### 全文、审阅和交付

1. 每个写作单元发布为 stage 4 资产。`assemble --json` 参数是 `{"units":["unit-a","unit-b"]}`，按给定顺序生成 manuscript。标题与引文内容由 GPT 保证一致。
2. 如果全文已有人工编辑，assemble 保留 `candidates/manuscript.md` 并报冲突。读取当前全文与候选，保留人工意图后发布合并稿；不能覆盖整篇稿件。
3. 发布 assembly 报告，记录章节完整性、引用检查和实际字数。阅读完整 manuscript，输出分级审阅报告 review，修复所有阻塞问题。
4. 审阅确实通过后调用 `review --json`：`{"revision":"当前 manuscript revision","passed":true}`。这表示 GPT 审阅结论，不能由文件非空推断。
5. `export --project PROJECT` 使用项目 Template.docx 或插件内置 reference-doc，经 Pandoc 转换并核查 DOCX。缺 Pandoc 时先安装在服务环境，禁止伪造 docx 文件或跳过导出。
6. `finish --project PROJECT --stage 4` 验证当前审阅和导出版本后完成研究旅程。用户在正文阶段资产中下载 output。

任何上游文件变动会将相关阶段及下游标记为需要重新验证；资料不会被删除。先重新
判断内容影响，再更新报告与验证。context 中 paused/cancelled 时停止相关执行；用户明确恢复后用 progress 继续，并优先处理未消费响应。
