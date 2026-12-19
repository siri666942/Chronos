# AStudio 接入说明

本目录是 AStudio 接入所需的项目级配置与显式约束；核心实现仍在仓库根目录的
`mcp_server.py` 和既有 `src/`，没有重写模拟盘、Memory 或 Dream。

## 先决条件

- Windows PowerShell，Python 3.12。
- 仓库根目录已有 `.venv`。安装依赖：

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

`requirements.txt` 包含 MCP 的 Pin 版本和现有模拟盘依赖。MCP 服务只读取本仓库
`data/raw/<symbol>.csv`，不调用网络行情接口。

## 本地行为验证（不依赖 AStudio）

```powershell
.\.venv\Scripts\python.exe -m unittest tests.test_mcp_server -v
.\.venv\Scripts\python.exe mcp_server.py --project-root . --symbol AAPL --start-date 2026-08-03
```

第二条命令是 stdio MCP 子进程，会等待客户端 JSON-RPC 输入，不要在交互终端里
当作 HTTP 服务启动。真实调用会在 `results/astudio-runs/` 写本次进程的
`mcp_events.jsonl`，包含每个工具的入参、调用前后账户和结果，便于核对执行记录。

## AStudio 接入

AStudio 使用 `[mcp_servers.<name>]` 配置本地 stdio MCP。当前产品配置模型要求
`command`、`args`；下面是等价的可复现片段，应放入 AStudio 实际使用的
`config.toml`（安装版的运行时配置位于其 `Acode` home；不要提交该文件中的
账户 token，也不要把片段误贴进 Markdown）。可直接使用仓库里的
`astudio/mcp-config.toml`。若 AStudio 提供项目级 MCP 管理界面，使用同一组
字段添加一个名为 `hackflows-finance` 的服务器即可：

```toml
[features]
rmcp_client = true

[mcp_servers.hackflows-finance]
command = "C:\\Users\\KC\\Desktop\\hackflows\\.venv\\Scripts\\python.exe"
args = ["C:\\Users\\KC\\Desktop\\hackflows\\mcp_server.py", "--project-root", "C:\\Users\\KC\\Desktop\\hackflows", "--symbol", "AAPL", "--start-date", "2026-08-03"]
startup_timeout_sec = 30
tool_timeout_sec = 600
default_tools_approval_mode = "auto"
```

若不在本机固定路径，将三个路径改为仓库与 `.venv` 的绝对路径。每次打开项目
时启动一个 stdio 子进程；一个进程内是一个模拟账户和按时间推进的会话，重启
AStudio 或 MCP 子进程会从 `--start-date` 重新开始。需要新会话时给新的
`--run-dir` 或新的 `--start-date`。

配置后，在 AStudio 项目中选择本仓库作为工作目录（项目和其 `AGENTS.md` 会
被加载），发起一次短任务。可用任务文本：

```text
只使用 hackflows-finance MCP 工具检查当前市场状态、当前模拟账户和记忆索引。
然后读取 research-protocol 记忆，调用一次模拟决策（0.5 或 0，给简短理由）。
不要使用搜索、浏览器、同花顺、企查查或真实交易工具。最后总结实际工具返回。
```

在 AStudio 的权限/工具确认中只允许 `hackflows-finance` 的实验工具；产品若
没有项目级工具白名单，至少不要手动启用外部搜索。该提示只是弱约束：AStudio
是闭源 Harness，无法保证它禁用了原生金融工具或网络搜索，不构成严格沙箱隔离。
不得为绕过其系统提示词或安全控制而改造 AStudio。

也可以用安装包自带的 AStudio CLI 做非交互最小验证。配置解析可以先在隔离的
`CODEX_HOME`/`ACODE_HOME` 中验证（不含认证信息，也不会改动桌面端运行配置）；
真实模型调用使用 AStudio 自己的运行时目录，并只发送受约束的实验 prompt：

```powershell
$env:CODEX_HOME = "C:\Users\KC\Desktop\hackflows\results\astudio-validation\acode-home"
$env:ACODE_HOME = $env:CODEX_HOME
$exe = "$env:LOCALAPPDATA\Programs\AStudio\resources\bin\acode-windows-x64.exe"
& $exe mcp list

# 真实模型会话：切回 AStudio 自己的 acode home，避免使用无登录的隔离副本。
$env:CODEX_HOME = "$env:LOCALAPPDATA\Programs\AStudio Data\runtime\acode-home"
$env:ACODE_HOME = $env:CODEX_HOME
& $exe exec -C "C:\Users\KC\Desktop\hackflows" --skip-git-repo-check -m spark-x2.6 --sandbox read-only --json "/init`n只调用 hackflows-finance 的 market_status、account_status、memory_index，以及 memory_read(research-protocol.md)；不要使用外部搜索、浏览器、同花顺、企查查或真实交易，不修改文件；返回日期、模拟账户资产和索引标题。"
```

注意：`acode` CLI 只在 `CODEX_HOME`/`ACODE_HOME` 环境变量下使用该隔离目录。
其 `mcp add` 在当前版本会写到 `%USERPROFILE%\.acode\config.toml`，不要用它
编辑本项目的或桌面端的运行配置。登录/额度受限时可能报 `401 Unauthorized`、
`modelCatalogSyncFailed` 或 `apikey not found`，这是认证/额度限制，不是 MCP
解析失败；保留失败日志并改用已登录的桌面端完成真实模型验证。`--json` 输出
和 AStudio 原生 session JSONL 都是执行记录；环境侧 `mcp_events.jsonl` 仅作审计。

## Memory 与第一层 Dream

`memory_index` 读取 `memory/current/_index.md` 及文件目录；`memory_read` 只允许
读取 `memory/current/` 内的相对 `.md/.txt` 文件。先读索引，再按链接读取相关
文件，与 Pi Agent 的读取路径一致。

`dream_status` 只是检查待处理 session 和运行状态。AStudio 如果想触发第一层
Dream，可调用 `run_dream`：它复用 `src/dream_runtime.py` 的现有 Analyzer →
Organizer、快照、校验和 promotion 流程，只处理 `sessions/trading/` 中已经完成
且尚未处理的 session；没有待处理 session 时返回 `no_pending`，不会伪造一次
Dream。也可以从本地终端运行：

```powershell
.\.venv\Scripts\python.exe dream\run.py --status
.\.venv\Scripts\python.exe dream\run.py
```

Dream 使用 Pi 的本地 provider/model 配置完成维护；AStudio 不需要重做完整历史
交易和 Dream 迭代。第二层迭代、Pi Agent 重构和前端不在范围内。

## 尚未替代的验证与边界

- 本项目的 MCP stdio 握手与工具调用可以独立于 AStudio 验证；AStudio 的
  实际界面挂载、模型是否调用某个工具、以及模型最终回答必须在 AStudio 会话
  的原始执行轨迹中核对，不能由 MCP 单测代替。
- AStudio 的真实配置文件名、项目级 MCP UI 入口及权限额度可能随版本变化；
  以当前安装版本的 MCP 管理界面和 `config.toml` 为准。不要把真实 token
  复制到仓库或报告中。
- 结果目录中的 `mcp_events.jsonl` 是环境侧审计证据；它不是 AStudio 的原生
  对话轨迹。保留 AStudio 自己生成的会话/`/init`、模型信息和工具调用记录。
- 只提供第一层能力；提示词约束不是隔离。若额度或产品限制阻止真实调用，
  保留配置与可运行代码，并明确记录未验证项，不声称成功。
