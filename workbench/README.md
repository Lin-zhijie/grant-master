# 研究工作台

前端、文件和五阶段状态统一由本目录实现。研究由 Codex 当前对话执行；网页不会自行调用模型。

## 启动与位置

`python3 workbench/launch.py` 启动或复用后台服务并打开浏览器。Codex 使用 `--no-browser` 获取 URL，再打开内置浏览器。Windows/WSL 安装 Node.js 后双击仓库根目录的 start-workbench.cmd；加 --check 参数只检查地址，不打开窗口。

书架固定保存在 `~/.grant-master/workbench/`。普通新项目默认位于 `~/.grant-master/<随机编号>/`；指定或迁移的位置成为实际 root。每个项目的 `.grant-master-project.json` 保存后端维护的进度、索引和待办。中央 state.json 只注册位置与工作台级事件。首次使用固定书架时从启动工作目录接收已有注册记录。

## 内容与事件接口

`python3 workbench/gm.py --help` 查看命令。默认使用固定用户目录的连接文件；`--connection` 可指定隔离测试服务。不要输出连接 token。

- `changes --project ID`：读取并确认一页用户修改；more=true 时继续读取。网页 GET /api/changes 支持 after 游标，不消费 AI 未读标记。
- `method --project ID`：读取固定入口与核心协议并确认内容指纹。AI 发布文献前必须有当前方法回执。
- `list`、`context --project ID`：读取项目和当前真实任务，包含固定调研入口、资料版本与待处理回答。
- `publish`：发布内容或复制文件。后端生成默认阶段路径、索引和版本。修改已有文档需匹配版本，冲突时保留人工修改。
- `reference`：显式导入外部本机参考文件，复制到 preparation/references。
- `ask --wait`、`wait`：投递并等待用户意见，等待不调用模型。
- `ack`：处理意见后确认消费。CLI 自动发送接收回执，不等同于处理完毕。
- `finish`：后端校验当前阶段成果并更新进度。缺少证据或未处理事件时不会推进。
- `assemble`、`review`、`export`：完整正文组装、审阅确认及真实 DOCX 导出，都属于正文写作。

阶段编号 0–4 对应 preparation、literature、scheme、outline、writing。核心资产依次为 preparation；research-plan 与 perspective（含逐篇报告）；scheme；outline；manuscript、review、assembly 与 output。无需创建 YAML 状态或 agent 批次模板。

浏览器动作使用同源 POST；AI 使用 bearer 凭据。全盘选择走受保护的 files 动作，普通 GET 下载仍限已注册资产或工作目录。项目内路径拒绝穿越与越界符号链接。

## 调研模块与 Demo

providers.py 提供固定的 references/academic-search 入口及核心协议，gm method 返回两者并绑定阅读指纹。存量项目迁移保留原方法引用到 researchMethodHistory，清除旧阅读回执；用户课题、历史和完成状态保持。网页和 HTTP 不提供方法选择或导入。

Demo 使用真实文件和发布哈希恢复完成证明，仍经过 finish 校验。升级前核对原发布或当前发布文件哈希；用户编辑或尚有未处理待办时不自动覆盖。Demo 的科研内容是教学材料，未附论文全文明确标注。

各阶段标题右侧的“本阶段研究经验”和 AI context 都读取安装目录 references/stages 的同一份通用经验。默认模板直接读取 assets/default_reference.docx；用户上传的课题模板留在项目中。

## 文件索引

| 文件或目录 | 作用 |
|---|---|
| server.py | 本机 HTTP、同源授权、SSE 与服务锁 |
| units.py | 单元计划、标题契约、字数统计、稿件与组装版本校验 |
| store.py | 文件、进度、版本、迁移和持久事件 |
| providers.py | 固定检索来源、入口及核心协议读取 |
| change_log.py | 持久保存事件、分页读取与未读索引 |
| outline_rules.py | 目录、比例预算和协调后的报告一致性 |
| test_titles.py | 标题编号、发布前拒绝、续写与外部修改确认验收 |
| test_changes.py | 保存恢复、阅读回执、预算与单元失效验收 |
| launch.cjs | Windows 参数传递与本机 URL 校验 |
| launch.py | 无 AI 后台启动与复用 |
| gm.py | AI 内容交付和阻塞等待 CLI |
| export.py | 项目模板与 Pandoc 导出 |
| site/ | 五阶段网页、PDF 阅读与 Markdown 编辑 |
| test_workbench.py | HTTP/CLI、导出、迁移、恢复集成测试 |
| test_browser.cjs | 浏览器行为验收入口 |
| test_release.cjs | 安装包、单一 skill 和隐私边界验证 |
| test_install.cjs | 隔离安装、更新、回退、预检及跨平台入口验证；参数为 runs 任务 tmp 目录 |

测试：`python3 -m unittest discover -s workbench -v`；发布检查：`node workbench/test_release.cjs`。运行单用户回环服务，不将其暴露到公网。

大纲阶段使用 plan-units，正文阶段使用 unit-progress、revise-units、assemble 与 confirm-assembly。计划及状态保存在项目元数据；稿件位于 writing/units，网页提供单元规划和单元进度，默认仍展示完整正文。接口参数见 skills/auto/references/workbench-api.md。

用户保存事件：history/user-changes/<序号>.json，记录请求正文、前后配置与资产版本。元数据先保存 pendingUserChange，再原子落盘事件；重启恢复中途未完成的记录。changesReadRevision 只按实际返回的 receipt 推进。快速索引 ~/.grant-master/workbench/change-feed.json 只含未读项目摘要，不扫描正文。浏览器修改记录只读取，不消费 AI 回执。

create 可传 target/allocations；allocate 允许部分分配、拒绝超限。每个大纲主要部分同级标题下声明“目标字数：N 字”，publish outline 传 outline_revision。单元计划与全文覆盖检查绑定协调后的预算版本。用户修改任一大纲视图后，AI 根据最新修改同步三处，网页不展示不一致提示。

标题检查以单元 title/headingLevel 为准，忽略行尾空白并跳过代码块和引用；续段可以省略标题。发布前、外部编辑确认及组装共用检查。编号父章不能复制为自己的子标题；整稿确认核对编号标题的顺序和层级。用户修改完整稿仍可保存，但需同步计划后重新确认。
