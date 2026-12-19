# DEMO_EVIDENCE

日期：2026-12-19。范围：合并 Session A（时序隔离与 Memory Off）、Session B（AStudio 适配）、Session C（Dream 第二层 Skills/Tools 迭代）后的最终集成验收。

> 事实口径：合并开始时项目根目录没有 `.git`，三组 Session 的改动都落在同一个工作区，没有可合并的独立分支或提交记录。因此本次按接口核对、冲突修复、真实运行和回归验证完成集成；随后才为公开交付初始化根仓库并提交。
> 公开仓库只包含本项目代码、配置示例与筛选后的轻量证据，不包含本地行情 CSV、模型凭据、完整原始 Session/Dream 日志、第三方仓库和摘录的资源池文件；因此文中的部分原始 Session、Dream 运行目录和第三方资源路径是交付工作区的本地实据，不在远端提交中。

## 当前已经实现的能力

- 第一层 Memory 与 Dream：拆分 Memory 文件，Analyzer → Organizer 整理、快照、校验和 promotion；下一次交易 Session 先读 `memory/current/_index.md`，再按需读取记忆。
- 时序隔离：Memory、能力快照和 MCP 的 `memory_index` / `memory_read` 都按模拟日期 `as_of_date` 过滤；早期回放不会加载未来结算结果或未来能力版本。
- Memory Off：`--dream-mode off` 不挂载 `memory/`，不启动 Dream，`dream_log.jsonl` 为空；能力副本的可见性仍完全按模拟日期控制，并在 `memory_context` 中如实记录版本与索引哈希。
- 模拟交易：`LocalMarket` 复用 Gym-Trading-Env 0.3.5 的离散仓位、手续费和账户结算；只读取 `data/raw/` 本地 CSV。
- 第二层能力迭代：Dream 的 Capability Curator 支持候选 Skill/Tool 的创建、修改、引入、删除；程序在隔离候选树校验、执行 Tool 冒烟测试、检查路径/凭据/逃逸原语，再原子发布；失败不改变当前 `workspace/`。
- 能力版本与时点：不可变版本存放在 `versions/capabilities/`，变更记录在 `dream/capability-changes/`；新交易 Session 获得按来源 Session 结算日期筛选的能力副本。
- AStudio MCP 适配：`mcp_server.py` 通过 stdio 暴露 9 个工具，复用现有 `LocalMarket`、Memory 和 `LocalDreamRunner`；配置片段在 `astudio/mcp-config.toml`。
- 启动入口：仓库根目录 `run.py` 是交易与本地 Dream 启动入口；`dream/run.py` 可单独运行 Dream；`mcp_server.py` 是 MCP stdio 入口。

## 本次合并在交界处修复的问题

- **Memory Off 与能力可见性冲突**：原先 Memory Off 会把能力元数据写成未挂载/空哈希，但 `new_trading_session` 仍按日期复制已发布能力。现在 Memory Off 只关闭 Memory/Dream；能力始终按 `as_of_date` 门控，并真实记录挂载版本与索引哈希。
- **Dream Analyzer 观察缺 session_id**：Analyzer 的合法 `capability-observation` 未带 `session_id` 时，Curator 汇总会触发 `KeyError`，使第一层和第二层一起失败。现在汇总时从 Analyzer 结果绑定来源 Session，并对缺失字段容错。
- **首次 Dream 的误报保护**：`CapabilityStore.ensure()` 初始化 `WORKSPACE.md` 时被保护守卫误判为篡改。现在 `WORKSPACE.md` 不再作为防篡改对象，代码、数据、日志、提示词和版本目录的保护仍在。
- **Curator 工具面与路径审计**：真实 Pi Curator 会随机列父目录或 `C:\`。任务文本已明确禁止 `..`/父路径，并将 Curator 工具面收窄为 `read,grep`；路径审计仍保持开启。

## 已经跑通的真实实验

### 1. 历史市场交易与第一层 Memory/Dream（历史真实证据）

- 旧多文件 Dream 后的真实 Pi 交易 Session：`sessions/trading/trade-20261218-213024-834142-75223323/`。`results/post-dream-pi-final/summary.json` 显示 1 次真实决策、期末 `10017.655`，Session 为 `pi`，`dreams=0`（该次只做交易验证）。
- 已完成的真实 Dream：`dream/runs/dream-20261218-213129-149081/`。`run.json` 为 `status=complete`、`valid=true`；Memory 从 before 到 after 新增 `trade-episode-003.md` 并重写 `_index.md`，after 快照保存在 `memory/snapshots/dream-20261218-213129-149081-after/`。
- 原始 10 轮真实 Pi 实验：`results/pi-run/`，10 次决策、期末 `9874.942`，是旧单文件 Memory fallback，不与新多文件 Dream 混作同一实验。

### 2. 当前代码的真实 Memory Off Pi Session（本次重跑）

- 运行命令：`.\\.venv\\Scripts\\python.exe run.py --run-dir results/integration-memory-off-pi --symbol AAPL --start-date 2026-07-31 --decisions 1 --dream-every 0 --backend pi --dream-mode off --provider magpie --model ksxc/deepseek-v4.1-flash-1214`
- 原始结果：`results/integration-memory-off-pi/summary.json`、`results/integration-memory-off-pi/episodes.jsonl`、`results/integration-memory-off-pi.log`。
- Session：`sessions/trading/trade-20261219-041350-446624-b9048d13/`，`meta.json` 为 `backend=pi`、`status=finished`、`actual_decision_backend=pi`。
- 验证结果：`summary.json` 为 `dream_mode=off`、`dreams=0`、`successful_dreams=0`；Session 的 `workspace/memory` 不存在，`results/integration-memory-off-pi/dream_log.jsonl` 为 0 字节；`episode.input.memory_context.mode=disabled`。
- 真实模型限制：该次首答不是合法交易 JSON，触发一次禁用工具的 JSON 纠错后才得到 `target_position=0.0`；原始事件和 `format_correction` 都保留，未把纠错结果伪装成模型直接遵循。

### 3. 当前代码的真实 Pi 能力复用 Session（本次重跑）

- 运行产物：`results/capability-iteration-validation/session-project-integrated/`；证据摘要：`results/capability-iteration-validation/pi-session-integrated-evidence.json`；日志：`results/integration-pi-capability.log`。
- 真实 Session：`results/capability-iteration-validation/session-project-integrated/sessions/trading/trade-20261219-042322-545122-26ce4e1e/`，含原生 Pi JSONL、`pi-events.jsonl`、`meta.json`。
- 验证结果：`exit_code=0`、`read_skill_index=true`、`read_tools_index=true`、`invoked_tool=true`；模型通过现有 shell 运行 `price-return 100 105`，实际返回 `{"return": 0.05}`。
- 该 Session 是隔离 fixture 中的能力复用验证，不是交易收益实验；能力记录为 `results/capability-iteration-validation/session-project-integrated/dream/capability-changes/integrated-validation-v0001.json`。

### 4. 当前代码的离线联合回归

- 命令：`.\\.venv\\Scripts\\python.exe -m unittest discover -s tests -v`
- 最终输出：`results/integration-final-unittest.txt`；结果 `Ran 57 tests`、`OK`、退出码 `0`。
- 新增覆盖：Memory Off 下按时点保留能力并如实记账；同一次 Dream 同时发布 Memory 与 Skill，下一交易日 Session 同时看到二者，较早日期都不可见，重复 Dream 为 `no_pending`；首次 Dream 允许能力存储初始化；Curator 工具面固定为 `read,grep`。

### 5. 当前代码的真实 stdio MCP 验证

- 运行产物：`results/astudio-validation/mcp-stdio-integration/stdio-proof.json` 与 `mcp_events.jsonl`；日志：`results/integration-mcp-stdio.log`。
- 结果：服务 `hackflows-finance` 完成 `initialize`、`tools/list`；可见 9 个工具；依次调用 8 个代表性工具全部 `is_error=false`。
- 时序：起始 `2026-08-03`；`trade_decide(0.5)` 后 `2026-08-04`；`advance_time` 后 `2026-08-05`；`history_query` 只返回截至当前模拟日期的数据。
- 配置解析：`results/astudio-validation/integration-mcp-list.txt` 显示隔离 `acode-home` 中 `hackflows-finance` 为 `enabled`。

### 6. 真实 Pi 全流程 Dream 的当前结果与失败证据

- 生产中 Analyzer → Organizer → Curator 的真实 Pi 运行已执行；本轮最远跑到 Analyzer、Organizer 成功，但 Curator 因模型主动调用 `ls ..` / `ls C:\\` 被路径审计中止并回滚。证据：`results/integration-e2e-dream-pi-final2/dream/runs/integration-real-dream/run.json`、`results/integration-e2e-dream-pi-final2/dream/runs/integration-real-dream/native/capability-curator/`、`results/integration-e2e-dream-pi-final2/outcome.json`；更早的失败记录：`results/integration-e2e-dream-pi/`、`results/integration-e2e-dream-pi-verified/`、`results/integration-e2e-dream-pi-final/`、`results/integration-e2e-dream-pi-final3/`。
- 当前结论：程序链路、隔离发布和 Memory/能力联合回归已由 57 项测试及历史真实成功 Dream 验证；“当前模型一次完整三层真实 Dream 稳定成功”尚未通过。失败目录中的 canonical `memory/`、`workspace/` 未发布新内容；这是安全回滚的正面证据，不是可宣称成功的结果。

## 最值得展示的原始 Session 及日志路径

| 用途 | 原始 Session / 日志 | 关键事实 |
|---|---|---|
| 第一层 Memory 被下一次交易使用 | `sessions/trading/trade-20261218-213024-834142-75223323/` | 真实 Pi，Session 先读 `memory/current/_index.md`，`raw.jsonl` 与 `pi-events.jsonl` 保留工具轨迹 |
| 第一层 Dream 成功发布 | `dream/runs/dream-20261218-213129-149081/` | 历史真实 Dream，`valid=true`，Analyzer/Organizer 原生 JSONL 与 before/after 快照齐全 |
| Memory Off 真实 Pi | `sessions/trading/trade-20261219-041350-446624-b9048d13/` + `results/integration-memory-off-pi/` | 无 Memory 目录、无 Dream、`memory_context.mode=disabled`；保留格式纠错记录 |
| 第二层能力被下一 Session 实际使用 | `results/capability-iteration-validation/session-project-integrated/sessions/trading/trade-20261219-042322-545122-26ce4e1e/` | 模型读取 Skill/Tool 索引并调用 Tool，返回 `0.05` |
| AStudio 原生执行尝试 | `results/astudio-validation/integration-native-retest/` + `results/astudio-validation/integration-native-retest/astudio-native-session.jsonl` | 见下一节，区分“已执行原生线程”与“模型网关 401 未成功” |
| 最终回归 | `results/integration-final-unittest.txt` | 57 项通过；本次合并后最新代码结果 |

## Memory、Skill、Tool 的真实变化案例

- **Memory 真实变化**：`dream/runs/dream-20261218-210632-060223/memory-working/` 到 `dream/runs/dream-20261218-213129-149081/` 的真实历史 Dream 中，canonical `memory/current/` 新增 `trade-episode-003.md`，`_index.md` 从 4 条左右历史条目扩展到 4 个非 stub 记忆文件的索引；`memory/snapshots/dream-20261218-213129-149081-before/` 与 `...-after/` 可直接 diff。真实内容把新交易 Session 的 settlement 结果、验证过的数值和未验证假设分开记录。
- **Skill 真实变化案例**：`results/capability-iteration-validation/session-project-integrated/workspace/skills/return-check/SKILL.md`（validator fixture，不是自然实验中自动出现的生产 Skill）。变更记录 `integrated-validation-v0001` 记录来源 `validation-session`、前后 SHA-256 和 `independent-generation`。
- **Tool 真实变化案例**：同一变更记录下的 `price-return/tool.json` 与 `price-return/main.py`，程序在临时目录执行冒烟测试（`100 110 -> 0.1`），真实 Pi Session 另一次执行 `100 105 -> 0.05`。
- **自然实验中的能力边界**：`dream/runs/capability-probe-real/validation-outcome.json` 是真实 Curator 调用，在证据不足时合法返回 `no_change_reason`；canonical `workspace/state.json` 仍是 `v0000`，没有凭空发布自然产生的 Skill/Tool。

## 尚未验证的能力及已知限制

- **AStudio 真实模型端到端未成功**：`results/astudio-validation/integration-native-retest/stdout.jsonl` 有 `thread.started`、`turn.started`，但模型网关返回 `401 HMAC signature cannot be verified: apikey not found`，`turn.failed`；原生 `astudio-native-session.jsonl` 中只有 system/developer/user/world_state/turn_context，无 assistant 输出、无工具调用。结论是“AStudio 原生线程执行已发生，但 MCP 工具在 AStudio 模型响应内调用未验证”，不把它写成 AStudio 端到端成功。
- **AStudio 当前桌面运行配置状态**：`%LOCALAPPDATA%\\Programs\\AStudio Data\\runtime\\acode-home\\config.toml` 未包含 `hackflows-finance`；已验证的是仓库配置片段、隔离 `acode-home` 的 `mcp list` 和 stdio MCP 真实服务。若要在桌面端使用，需按 `astudio/README.md` 把 `astudio/mcp-config.toml` 的片段合入实际运行配置，且认证必须有效。
- **当前模型的真实 Dream 稳定流程**：Analyzer/Organizer 可真实完成，但模型会随机探索父路径；严格路径审计会中止并回滚，尚不能宣称当前代码一次完整三层真实 Dream 稳定成功。
- **非操作系统沙箱**：Pi 的 `bash` 仍可能尝试或读取隔离 Session 的父路径；路径审计是程序级守卫，不是 OS 级隔离；AStudio 的 MCP 提示词和 `AGENTS.md` 也是弱约束。
- **模型输出格式**：真实 Pi 可能返回非目标 JSON，程序会保留原始输出并做一次格式纠错；纠错后的决策不冒充模型原生直接输出。
- **样本规模**：真实交易证据仍是 AAPL 单标的、小样本、单一历史事件；不能据此得出策略优越性结论。未做额外策略研究、未开发 HTML、未修改路演文档。

## AStudio 原生执行实据

- 原生调用目录：`results/astudio-validation/integration-native-retest/`。
- `invocation.json`：记录 `acode-windows-x64.exe exec -C C:\\Users\\KC\\Desktop\\hackflows --skip-git-repo-check -m spark-x2.6 --sandbox read-only --json <prompt>`、运行时 home 和调用前配置哈希。
- `stdout.jsonl`：真实包含 `thread.started`、`turn.started`、6 条 `error`（重试与最终错误）和 `turn.failed`。
- `stderr.log`：记录真实模型请求重试与失败日志。
- `astudio-native-session.jsonl`：从 AStudio 运行时原样复制，SHA-256 与源文件一致；第一行是 AStudio `session_meta`，包含 `originator=Codex Desktop`、`cli_version=1.0.9-rc.1`、`model_provider=astron-spark`；`world_state.agents_md` 包含本仓库根 `AGENTS.md`，`turn_context.model=spark-x2.6`，`cwd=C:\\Users\\KC\\Desktop\\hackflows`，`sandbox_policy=read-only`。
- 原生轨迹确认：存在 developer/user/world_state/turn_context；没有任何 assistant role 或 tool call；最终失败为网关 401 `HMAC signature cannot be verified: apikey not found`。
- 工作区配置解析证据：`results/astudio-validation/integration-mcp-list.txt` 显示隔离 home 中 `hackflows-finance` enabled；这只能证明 AStudio 可解析 MCP 配置，不替代桌面端模型调用成功证据。

## 可复现启动命令

在仓库根目录 `C:\\Users\\KC\\Desktop\\hackflows`、PowerShell 中：

```powershell
# 安装依赖并运行默认 10 次 Pi 决策 + 每 5 次本地 Dream
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py

# 显式启动 1 次 Memory Off 真实 Pi 决策
.\.venv\Scripts\python.exe run.py --run-dir results\my-off --start-date 2026-07-31 --decisions 1 --dream-every 0 --backend pi --dream-mode off

# 单独查看/运行第一层 Dream
.\.venv\Scripts\python.exe dream\run.py --status
.\.venv\Scripts\python.exe dream\run.py

# 独立验证 stdio MCP（脚本会写入 results/astudio-validation/mcp-stdio-proof/）
.\.venv\Scripts\python.exe scripts\verify_astudio_mcp.py

# 全量离线回归
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

**明确启动命令：在仓库根目录执行 `.venv\Scripts\python.exe run.py`（等价于已激活虚拟环境后执行 `python run.py`）。**

