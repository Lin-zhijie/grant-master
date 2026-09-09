# 工作台内容交付

命令入口为插件根目录的 `workbench/gm.py`，默认读取固定用户目录的连接文件。`--help` 查看可用参数；不需要创建进度 YAML 或写作状态文件。

- `list`：查找已注册项目。
- `context --project ID`：取得项目位置、资产、待处理回答、wordTarget、allocations 与 outlineStatus。
- `changes --project ID`：完整输出一页用户保存记录，自动确认实际收到的游标；more=true 时继续运行，直到读完。新修改到达不会被旧回执消费。
- `method --project ID`：输出固定检索入口和核心搜索协议的完整正文并确认内容版本；按入口要求继续读相对资源。文献成果发布前会检查此回执。
- `publish --project ID --id preparation --stage 0 --file 项目内候选稿.md`：发布首轮分析。更新已存在资产时添加 `--base 当前版本`；冲突时读取并合并人工修改。
- `finish --project ID --stage 0`：请求后端校验阶段产物；缺少内容时按返回信息完成实际研究。
- `ask --project ID --json 项目内问题.json --wait`：投递解释、背景、选项并等待。
- `wait --id 问题ID`：恢复等待原事件。
- `ack --project ID --json 项目内确认.json`：处理回答后确认接收，使用返回的 answerRevision，不自行猜测。
- `review`、`assemble`、`export`：正文阶段的内容检查和交付；以命令帮助及后端报错说明为准。

五阶段的报告资产：课题准备 `preparation`；文献调研 `research-plan`、逐篇阅读报告、`perspective`；方案制定 `scheme`；大纲规划 `outline`；正文写作 `manuscript`、`review`、`assembly`、导出文件 `output`。阶段编号为 0–4。文件默认由后端放在对应阶段目录。

问题示例（存入项目 candidates 目录）：

```json
{"id":"research-scope","title":"请明确研究边界","explanation":"两种范围需要不同实验条件。","context":"请结合现有设备和可用时间选择，也可以说明其它范围。","selection":"single","options":[{"id":"prototype","label":"先做小规模验证"},{"id":"deployment","label":"按部署场景验证"}]}
```

用户始终可填写其它意见或明确拒绝。停止期间回答不会丢失；恢复后读取 context，处理回答，再确认：

```json
{"id":"research-scope","answer_revision":"返回的 answerRevision","summary":"已据用户选择调整研究范围，并更新方案。"}
```

不要只因读到回答就确认完成处理。若只是已经收到而尚未处理，保留响应，后续继续。


## 单元规划与写作

状态由后端保存，不创建 YAML 状态。通过 `gm.py COMMAND --project ID --json 参数文件` 调用以下动作。参数文件是一次请求输入，可放项目 candidates/，不是状态权威。

1. 用户创建时设定总字数与目录。按最新用户修改协调三处内容时使用 `allocate`：`{"target":10000,"allocations":[{"title":"立项依据","ratio":30},{"title":"研究内容","ratio":70}]}`。也可按 words 整数字数传入（同一行有 ratio 时以 ratio 为准）；允许未分配，拒绝超限。`create` 同样接受 target 与 allocations。

字数规划、完整大纲和单元规划都是可编辑入口。以 changes 中最新用户修改决定调整方向，AI 可由完整大纲或单元修改反向协调 allocations。发布完成时，大纲报告的主要部分标题须与协调后的 allocations 名称、顺序一致，每个部分标题下有 `目标字数：N 字`。发布 outline 的 JSON 带 `outline_revision`（取 context.outlineStatus.revision），后端校验报告实际目录与预算。预算变化后旧单元计划、组装与交付依据失效。

`plan-units` 发布与目录顺序一致的有序计划：

```json
{"base_revision":null,"units":[{"id":"unit-background","section":"立项依据 / 研究意义","title":"研究问题与意义","targetWords":1000,"purpose":"解释研究问题及其科学价值","paragraphSlots":["问题及适用边界","已有证据与不足","本项目切入点"],"evidence":["scheme","perspective"],"constraints":"不提前展开技术路线","headingLevel":2}]}
```

`section` 第一段对应协调后的章节名称，AI 发布计划时各章单元预算相加须等于章节预算。网页用户可先保存章节间配额不同的单元调整（总量不能超限），AI 读取后再协调三处；其间已有组装不视为已同步。第一次 base_revision 为 null，修改时使用 context.unitPlanRevision。目标字数为 0 表示标题单元，组装自动生成相应 headingLevel 的标题，不需写稿。普通单元通常 600–1500 字，章节引言可更短；这些是经验范围，不是强制阈值。

2. context.writingUnits 返回每单元 definitionRevision、status、实际字数、证据与路径。仅继续 pending、needs_revision、writing、blocked 的工作。开始/受阻用 `unit-progress`，参数为 id、status（writing/blocked）、unit_revision 和 note。

3. `publish --id UNIT_ID --stage 4 --file 稿件.md --unit-revision DEFINITION_REVISION`，已有稿件再带 `--base REVISION`。同时通过 `--json 参数文件` 传入 `evidence_revisions`，值为该单元 context.evidenceRevisions（资产 ID 到所读版本的映射）；证据变化时旧依据稿件会被拒绝。后端将新稿放入 writing/units/。段落需写出计划要求的标题；同一章节的后续单元不重复标题。按计划拆批执行即可，不要求特定 agent 数量。真实状态从文件和确认版本派生，不手写 written。

直接编辑文件后，扫描不会自动认定符合计划；读回核对后调用 `unit-progress`，传 status=written、revision=当前稿件版本、unit_revision=当前单元定义版本、evidence_revisions=所读证据版本映射。

4. `assemble` 可不传参数，按当前计划完整有序组装。缺稿、待修订或乱序会拒绝。零字单元生成标题。实际字数允许偏差，AI 应结合预算检查扩写或压缩，不机械截断。

5. 审阅定位到具体单元时使用 `revise-units`：`{"units":["unit-background"],"reason":"补充可验证的机制解释"}`。修订后重新组装。若全文已有人工修改，候选位于 candidates/manuscript.md；将候选与人工稿合并发布后，调用 `confirm-assembly`，传 revision（合并后的全文版本）、plan_revision、unit_revisions（所有单元 ID 到 context.contentRevision 的映射）。这是确认已实际核对的合并内容，不可未读即确认。

只有当前计划和所有单元版本已覆盖到全文，才能 review、export 和 finish。全文人工编辑仍需要重新审阅；单元与证据变化会使既有完成判断失效。网页阅读始终以完整 Markdown 为主。
