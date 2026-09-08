# 五阶段前端

项目书架位于主页，进入课题后显示五阶段导航。各阶段资产可直接阅读，Markdown 支持编辑。AI 事件统一自动弹出，右上角唯一待办入口显示红色计数、挂起事项与处理历史。保存和阶段边界提供回 GPT 的 Prompt，不启动研究任务。每个标签页会话首次进入会弹出“依赖 Codex，请配合 Codex 一起使用”，说明主流程在 AI 对话框；同一会话刷新不重复提示。

| 文件 | 作用 |
|---|---|
| index.html | 应用入口 |
| core.js | 五阶段定义、文档定位、草稿确认与上下文 Prompt |
| views.js | 书架、阶段、Markdown、论文、PDF 与下一步指引 |
| app.js | 后端动作、SSE、文件选择、冲突合并、统一事件弹窗与持久输入草稿 |
| pdf.html / pdf.js / pdf.css | PDF.js 翻页、缩放、页码记忆与文本辅助阅读 |
| styles.css | 引导旅程布局与独立滚动目录 |
| vendor/ | Marked、DOMPurify、PDF.js 的固定版本及原始许可 |

示例文件的唯一来源为根 .grant-master/projects/demo，索引为 .grant-master/demo.json。通过上一级 server.py 提供页面，不直接双击 HTML。接口与运行说明见上一级 README。
Demo 的 Harmonic PDF 链接指向 USENIX 官方；真实项目 PDF 从工作区选择并保存在项目内。
