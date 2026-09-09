# 安装与启动

Grant Master 仅面向 Codex。安装器需要 Node.js 18+、当前宿主 Python 3.10+ 和支持 plugin add/list 的 Codex CLI；Pandoc 可稍后安装，只影响 Word 导出。网页无需 npm 构建。

## 安装或更新

在仓库根目录运行同一入口，即可首次安装或更新。Windows Codex Desktop 用户即使源码在 WSL，也应从 Windows PowerShell 运行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\install-codex.ps1
```

Linux、macOS 或 WSL Codex：

```bash
bash scripts/install-codex.sh
```

安装器会显示实际宿主、用户目录、Codex 目录和市场名称。Windows 与 WSL 的安装和 Python 环境独立；在 WSL 运行脚本不会为 Windows Desktop 安装插件。

两个入口均接受：

| 参数 | 行为 |
|---|---|
| --check | 只读检查参数、插件身份、市场、Python、CLI 和 hook 路径，不复制或写入配置 |
| --help | 显示用法 |
| --allow-partial | 缺少 CLI 时允许准备插件文件和市场登记，明确显示尚未激活；已有 CLI 激活或验证失败仍回退 |

例如 Windows 预检在命令末尾加 --check；Linux 使用 bash scripts/install-codex.sh --check。未知参数返回失败，外层脚本原样传递参数和失败退出码。可用 CODEX_CLI_PATH 指定 CLI 可执行文件。

## 安装器完成的工作

1. 先验证环境和市场名称，Pandoc 缺失仅提示。
2. 将可发布资产复制到用户 plugins 目录下的临时区域；运行凭据、用户课题、缓存和 runs 不复制。
3. 给安装副本版本追加一个 +codex.<时间与进程标识>，仓库发布版本不变。
4. 保留当前安装作为备份，再切换 ~/plugins/grant-master；更新个人市场和 hook 索引路径。
5. 调用 codex plugin add，检查回执插件名、版本、路径；再核对启用状态及安装缓存全部文件 SHA-256。
6. 验证通过后清理本插件原有三个 worker 注册并删除本次备份。失败则恢复旧安装、市场、hook 和配置，并清理本次新增缓存；恢复失败时报告保留备份位置。

安装期间不要同时运行另一个安装器或修改 Codex 设置。回退覆盖正常捕获到的失败，不承诺断电或强制终止后的自动恢复。安装目录是可替换的软件副本，不要在其中存放用户项目。既有旧版本 Codex 缓存保留，不作为项目缓存批量删除。

看到“安装完成，当前缓存已逐文件验证”才代表本轮激活和内容核对完成。随后在 Codex 设置审核并信任 hooks，并打开新会话。安装器不代替用户信任 hooks；插件注册成功也不证明宿主已经执行 hook。

## 打开工作台

Windows 双击 start-workbench.cmd；Linux/WSL/macOS 运行 python3 workbench/launch.py。Codex 中询问 Grant Master 如何使用会按 skill 指引打开内置网页。主流程在 AI 对话框，网页展示和辅助交互。

后台服务不会随插件更新自动重启；需要使用新后端时重启工作台服务，静态页面更新后刷新。用户项目和 ~/.grant-master/workbench 运行资料不随插件替换删除。

## 插件清单

保留 .codex-plugin/plugin.json，声明身份、skill、hooks 与界面信息。官方继续支持这种格式，目前无需迁移或增加第二份清单。

官方依据：https://developers.openai.com/plugins/build/plugins
