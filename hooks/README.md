# 每轮用户修改检查

hooks.json 注册 SessionStart/UserPromptSubmit；user-changes.cjs 只读取小型未读索引，无变化时静默退出。有变化时注入项目与操作摘要，AI 使用 gm changes 获取完整页并响应。不会联网、扫描报告、唤醒 WSL 或启动服务。

安装器在用户 ~/.grant-master/hook.json 写入 feed 路径；Windows 安装 WSL 仓库时映射 UNC。GRANT_MASTER_FEED 可指定隔离索引进行验收。test_hook.cjs 验证静默/提示与运行时间，可传测试可写目录。

Codex 官方要求用户审核并信任插件 hooks；安装文件不等于宿主已启用。详情：https://learn.chatgpt.com/docs/hooks 。
