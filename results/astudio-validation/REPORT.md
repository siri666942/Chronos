# AStudio 接入验证报告

日期：2026-12-19（本机 UTC-8 工作日）。本报告区分三层证据：MCP 服务自身的
真实 stdio 握手、AStudio 安装包自带 CLI 的 MCP 配置解析、AStudio 模型会话。
第三层因认证失败未通过，不能把前两层写成完整成功。

| 验收项 | 结果 | 证据 |
|---|---|---|
| 检查并复用已有接口 | 已确认原先无 MCP Server；复用 `LocalMarket`、`memory_store`、`LocalDreamRunner` | `mcp_server.py` 直接调用三者，没有另写成交/组合账本 |
| 工具可调用 | MCP 协议层通过 | `mcp-stdio-proof/stdio-proof.json` 与 `mcp_events.jsonl`：9 个工具可列出，8 个代表性工具调用返回 `is_error=false` |
| AStudio 可解析接入配置 | 通过 | `mcp-list.txt` 显示 AStudio 自带；隔离 `acode-home` 中只有配置，没有认证信息 |
| AStudio 加载项目与 `/init`、模型信息 | 通过 | `real-run-5/astudio-native-session.jsonl` 的 `world_state.agents_md` 含根 `AGENTS.md`，用户消息含 `/init` 与 MCP 任务，`turn_context.model=spark-x2.6` |
| AStudio 模型调用 MCP 工具并正常返回 | **未验证** | `real-run-5` 模型请求被网关 `401 apikey not found` 拒绝，无 assistant 消息、无工具调用 |
| Memory 索引与第一层 Dream 能力已提供 | 静态与协议验证通过，未在 AStudio 模型会话里端到端运行 | `memory_index`/`memory_read` 实际读现有 memory；`dream_status` 调用现有 runner；`run_dream` 只调用现有 `run_dream()`，不新建第二层 |
| 保留真实执行记录 | 已保留 MCP 真实执行、配置解析输出、AStudio 原生会话/失败日志；**没有伪造成功轨迹** | `mcp-stdio-proof/stdio-proof.json`、其 `mcp_events.jsonl`、`real-run-1`~`real-run-5`、`astudio-version.txt` |

## 实际执行摘要

1. 创建并运行 `scripts/verify_astudio_mcp.py`，用官方 MCP 客户端启动
   `mcp_server.py` 的 stdio 子进程。实际完成 `initialize`、`tools/list`，并依次
   调用 `market_status`、`history_query`、`account_status`、`memory_index`、
   `memory_read(research-protocol.md)`、`dream_status`、`trade_decide(0.5, reason)`、
   `advance_time`。
2. 起始日设为 `2026-08-03`。市场状态返回 `2026-08-03`，可见历史以该日期结束；
   `trade_decide` 通过原 `Gym-Trading-Env` 账户成交并推进到 `2026-08-04`；
   `advance_time` 再推进到 `2026-08-05`。
3. 浏览器/桌面控制接口当前未暴露 AStudio 窗口，因此没有绕过 AStudio。改用安装包
   自带 `acode-windows-x64.exe` 验证配置：版本 `astron-code 1.0.9-rc.1`，隔离
   `CODEX_HOME/ACODE_HOME` 下 `mcp list` 显示 `hackflows-finance` 为
   `enabled`。该 CLI 的账号状态是 `Not logged in`。
4. 实际执行 AStudio 会话尝试。最早两次（`real-run-1`/`real-run-3`）使用默认
   用户配置，在 `thread/start` 因远程模型目录 `401 Unauthorized` 失败。
   `real-run-5` 使用 AStudio 自带的真实运行时 `ACODE_HOME`（只读配置，计算并
   确认配置哈希未改变），成功创建线程并记录 `thread.started`、`turn.started`、
   模型 `spark-x2.6`、`/init` 用户消息和根 `AGENTS.md` 注入；随后模型网关返回
   `401 HMAC signature cannot be verified: apikey not found`。这是认证/额度
   问题导致没有 assistant 生成，不是 MCP 协议失败，也不能写成模型返回成功。
   `real-run-5/prompt.md`、`native-events.jsonl`、`stderr.log`、
   `astudio-native-session.jsonl` 和 `invocation.json` 是原始证据。

## AStudio 安装与启动复现

依赖与项目说明见 `astudio/README.md`、`astudio/mcp-config.toml`。关键步骤：

```powershell
cd C:\Users\KC\Desktop\hackflows
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:CODEX_HOME = "C:\Users\KC\Desktop\hackflows\results\astudio-validation\acode-home"
$env:ACODE_HOME = $env:CODEX_HOME
$exe = "$env:LOCALAPPDATA\Programs\AStudio\resources\bin\acode-windows-x64.exe"
& $exe mcp list
& $exe exec -C "C:\Users\KC\Desktop\hackflows" --skip-git-repo-check -m spark-x2.6 --json "/init`n只调用 hackflows-finance 的 market_status 和 memory_index；不要使用外部搜索，不要修改文件；返回日期与索引标题。"
```

上面 `exec` 在本机当前登录状态下会复现 `401`；已在 AStudio 桌面端登录时，可将
`astudio/mcp-config.toml` 的 `[features]` 与 `[mcp_servers.hackflows-finance]`
合并到 AStudio 实际使用的 MCP 配置或通过其 MCP 管理界面添加同名 stdio 服务器，
再在桌面端项目会话中运行同一短任务。不要直接覆盖其它 MCP 项或把 token 写入仓库。

## 边界

- AStudio 是闭源 Harness，项目 `AGENTS.md` 的三条约束只是弱提示，不是严格隔离；
  无法保证产品禁用其原生金融工具、浏览器或网络搜索。
- 本任务没有修改 AStudio 源码、没有绕过系统提示词/认证、没有实现复杂沙箱层、
  没有重启用户的 AStudio 桌面会话、没有实现第二层 Dream、没有重构 Pi Agent、
  没有开发前端。配置尝试期间 `mcp add` 误写的临时用户配置项已移除；未修改或
  复制 AStudio 认证信息。
- 第一层 Dream 复用现有 `LocalDreamRunner`；AStudio 若调用 `run_dream`，只处理
  `sessions/trading/` 中已有且未处理的完成 session。当前已有处理结果保持不变，
  未伪跑完整历史实验。
