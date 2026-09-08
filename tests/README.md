# 既有模块检查

本目录是当前正式源码资产。功能变更以仓库文件为准，历史工作记录位于本地 runs。

| 资产 | 用途 |
|---|---|
| [academic-search/](academic-search/) | OA 下载状态与来源处理的 Node 测试 |
| [codex/](codex/) | 插件元数据、安装器和 Worker 配置的 Node 测试 |

运行：`node --test tests/academic-search/*.test.mjs tests/codex/*.test.mjs`。工作台的 HTTP、浏览器和发布检查位于 [workbench](../workbench/README.md#验证)。
