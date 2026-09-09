# Codex 安装实现

- install-codex.mjs：环境预检、发布副本准备、缓存版本标识、市场登记、安装验证与失败回退。当前只面向 Codex。

入口位于上一级 install-codex.ps1 和 install-codex.sh，统一支持 --check、--help、--allow-partial。具体宿主边界与恢复说明见 docs/install-codex.md。隔离验证使用 workbench/test_install.cjs，输出目录必须指向 runs 下本次任务的 tmp。
