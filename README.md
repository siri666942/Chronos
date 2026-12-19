# 历史金融市场研究 Agent（最小闭环）

这是一个可本地运行的最小版本：
本地 OHLCV → Gym-Trading-Env 模拟盘 → 每轮一个独立模型 Session → 结构化执行反馈 →
每 5 次决策一次本地多文件 Dream（Analyzer → Organizer → Capability Curator）→ 更新 `memory/current/`，并可选择维护 `workspace/skills/` 与 `workspace/tools/`；下一次 Session 先读记忆索引，再按需发现和使用当前能力。
它没有接入 AStudio 实验、数据库、动态 Tool Schema/MCP 注册、多 Agent 系统或前端；旧单文件 `memory.md` 仅作为显式 fallback 保留。

## AStudio 互操作接口

仓库根目录的 `mcp_server.py` 把现有 `LocalMarket`、`memory_store` 和
`LocalDreamRunner` 封装为本地 stdio MCP，供 AStudio 等其他 Harness 调用；
没有另写模拟盘、Memory 或 Dream。接入片段与复现步骤见 `astudio/README.md`，
项目约束见根目录 `AGENTS.md`。AStudio 验证状态和真实执行记录见
`results/astudio-validation/REPORT.md`；Pi Agent 仍是开发、实验与机制验证的主路径。
项目提示词对闭源 AStudio 的原生工具与网络搜索只是弱约束，不是严格沙箱。

## 快速开始

环境：Windows PowerShell、Python 3.12、已安装 Node.js 和本机 Pi CLI；如果要用
订单里的模型实验，Pi 的默认 provider 必须已经认证并能正常返回（本机已验证
`magpie / ksxc/deepseek-v4.1-flash-1214` 可调用，不需要交互登录）。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py
```

**明确启动命令：`python run.py`**（在已激活的 `.venv` 中，等价于上面的
`.\.venv\Scripts\python.exe run.py`）。

默认用 `data/raw/AAPL.csv` 跑 10 个交易日决策、每 5 次决策触发本地多文件 Dream、手续费 0.001，
结果写到新建的 `results/pi-<UTC时间戳>/`，避免覆盖已有的原始实验日志。
`--dream-mode local` 是默认值；`--dream-mode legacy` 显式切回旧的 `memory.md` 摘要并加载流程；
`--dream-mode off` 关闭持久化 Memory：不加载、不复制、不注入任何 Memory 文件，也不启动 Dream。
下载行情是单独的一次性步骤，不属于每次运行：

```powershell
.\.venv\Scripts\python.exe scripts\download_data.py
```

如果 yfinance 失败、目录里只有兜底的 `data/raw/GOOG.csv`，`run.py` 会在请求的
标的数据文件缺失时自动改用 GOOG 数据；不会把 GOOG 改名伪装成 AAPL。
本次交付的实际运行目录显式指定为 `results/pi-run/`；再次运行时不传
`--run-dir` 会生成新目录，旧日志保持不变。

常用参数：

```powershell
.\.venv\Scripts\python.exe run.py --run-dir results/my-pi --decisions 10 --dream-every 5
.\.venv\Scripts\python.exe run.py --backend mock --run-dir results/my-mock --decisions 10 --dream-every 5
.\.venv\Scripts\python.exe plot_equity.py --run-dir results/my-pi
```

`--backend mock` 是固定规则的**测试替身**，只用于测试程序链路；它的输出会以
`backend: "mock"` 写入日志，不能当作真实模型实验。环境变量
`HACKFLOWS_BACKEND`、`HACKFLOWS_PI_PROVIDER`、`HACKFLOWS_PI_MODEL`、
`HACKFLOWS_NODE`、`HACKFLOWS_PI_LAUNCHER` 可用于覆盖默认值。交易路径中的 Pi
失败或输出不是合法 JSON 时，记录错误并执行一次工具禁用的 JSON 格式纠错；若仍无效，
日志标明真实 backend 与 fallback 原因，不会把失败伪装成模型有效输出。

## 本地数据

`data/raw/AAPL.csv`、`MSFT.csv`、`NVDA.csv` 由 yfinance 在下载当日请求，三只均为
2026-06-18 至 2026-12-17、127 个已结束交易日、一次成功（未触发重试，未触发
Backtesting.py GOOG 兜底）。保留原始 OHLCV、Adj Close 与 Volume，不做匿名化或
复杂清洗；不再在线请求行情。来源、日期和行数见 `data/README.md`，
机器可读完整性见 `resources/VERIFY.json`。第三方数据默认只作本地研究用，不在
本项目里公开分发。

## 模拟盘

`src/market_env.py` 直接封装 `gym_trading_env.environments.TradingEnv`（0.3.5），
没有替换它的成交或组合账本。初始化 `data/raw/<symbol>.csv`，初始模拟资金
10000，单标的，`positions=[0.0, 0.5, 1.0]`（0%、50%、100%），`initial_position=0.0`，
`windows=30`，`trading_fees=0.001`，`borrow_interest_rate=0`，
`initial_position` 固定为 0，因此不能做空加杠杆。每步调用原环境的
`step(action_index)`，原环境推进一个交易日并结算。

**成交/记账实际规则（来自安装的环境源码）：**

- 目标仓位映射为离散 action `0 → 0.0`、`1 → 0.5`、`2 → 1.0`；`step` 先按当前价格
  调整到目标仓位，再把 `_idx` 推进一天，随后用推进后的收盘价估值。因此 决策日
  看到的是当日收盘及之前 30 日行情，成交目标按该决策日的环境价格执行，下一行
  情日按新收盘价反映资产变化。没有下一日成交价模型，也没有另外设计滑点/引擎。
- 目标分布公式：`asset_trade = target_position * portfolio_value / price - asset`。
  买入（`asset_trade > 0`）时，`asset_trade /= (1 - fee + fee * target_position)`，
  资产和现金按环境 `Portfolio.trade_to_position` 更新；卖出时按环境公式反向结算。
  手续费直接由开源环境收取，日志中的资产变动是实际结算结果。
- 估值：`asset * price + fiat`；本设置没有借款、利息或空头，`borrow_interest_rate=0`，
  所以不存在借币/借券利息结算。持仓比例为 `asset * price / portfolio_value`。
- Gym-Trading-Env 不模拟滑点、订单延迟、股数取整、除息/拆股；CSV 的
  `Adj Close` 不用于成交，`Close` 是环境价格。

`LocalMarket` 只在封装层保存 30 行可见行情窗口、账户状态和合法性校验；它不
预测未来行情。Agent 输入中的 `visible_history` 以 `as_of_date` 结束，原始
`episodes.jsonl` 同时记录输入、环境实际结算、原始输出和 Session ID。

```powershell
.\.venv\Scripts\python.exe -c "from src.market_env import LocalMarket; m=LocalMarket('data/raw/AAPL.csv', symbol='AAPL'); print(m.state()); print(m.step(1.0))"
```

## Agent、Session 与 Dream

`src/agent_runtime.py` 用 Python `subprocess` 启动 Pi CLI，不使用本轮对话或
Codex Harness。每个交易决策单独启动一个 Pi Session：

```text
pi-launcher.js --provider magpie --model <model> --print --mode json \
  --tools read,grep,find,ls,bash --session-dir sessions/trading/<session-id> \
  --no-mcp --no-extensions --no-skills --no-context-files --no-prompt-templates \
  --offline --system-prompt <交易研究 system prompt>
```

Pi 的 `--mode json` 事件流由程序保存为 Session 的 `pi-events.jsonl`，并在子进程结束后
解析出真实 `toolCall` / `toolResult`；同时尽量保存 Pi 自己落盘的 native JSONL。
即使 Pi 在快速退出时没有及时写 native 文件，`raw.jsonl` 也不会退化成没有工具轨迹的
合成日志。每个交易 Session 的隔离 `workspace/` 中只有 `memory/current/` 的只读副本，
Agent 先通过 `read` 读 `memory/current/_index.md`，按需读具体记忆；再检查隔离副本中的
`workspace/INDEX.md` 与 `workspace/TOOLS.md`，自行决定是否读取某个 `SKILL.md` 或使用
现有 `bash` 执行某个 Python Tool。能力索引和版本引用会写入运行元数据，但不修改 Tool Schema。
该副本按模拟时点过滤：`memory/visibility.json` 记录每个完成 Dream 的记忆从哪个模拟结算日
起可知（取该次 Dream 所处理 Session 的最新 `after.date`，且日期不回退），交易 Session
只复制生效日期不晚于自身 `as_of_date` 的文件，索引同时剔除指向不可见记忆的条目。
隔离的 `workspace/workspace/` 能力副本也按来源 Session 结算日选择不可变版本，
不会向早期回放挂载更晚的能力快照。

每轮输入包含 `as_of_date`、模拟账户、最近 30 个可见交易日 OHLCV、记忆索引的哈希和
Session ID；**不预装记忆正文**。目标仓位必须为 `0.0 / 0.5 / 1.0`，非法值会被程序
校验为 `0.0` 并写入 `decision.validation_error`。每一轮 Session 完成后，程序追加
`program.execution_result`（包含决策、成交前后账户、环境返回资产变化），并写入
`raw.jsonl` 和可读的 `transcript.txt`。历史起始日可用 `--start-date YYYY-MM-DD` 指定：
封装层在原 Gym-Trading-Env 中空仓推进到该日，不提前暴露更晚行情。

每次决策写入运行目录 `episodes.jsonl`；每达到 `--dream-every` 次（默认 5）时调用
`dream/run.py` 的本地 Analyzer → Organizer → Capability Curator 串行流程。新 Session 不读取旧 Session，
而是读取上一轮 Dream 更新后的 `memory/current/_index.md`。原始日志保留在
`results/<run-dir>/`、`sessions/trading/<session-id>/` 和 `dream/runs/<run-id>/`。

旧单文件 `memory.md` 是显式 fallback：`--dream-mode legacy` 时交易 Session 读取
运行目录的 `memory.md`，每 5 轮由独立 Agent Session 生成新摘要；默认不启用。
`--backend mock` 的固定规则行为始终标记为 `mock`，不会冒充真实模型。

### 第二层迭代：Dream 维护 Skills 与 Tools

- `resources/skills/` 与 `resources/tools/` 是只读的初始开源资源池，沿用已经收集的文件，
  不重复下载。`workspace/skills/`、`workspace/tools/` 是 Agent 当前维护和使用的受控环境；
  `memory/` 继续由原有 Dream Memory Store 管理。
- 完整资源池只保留在本地工作区；公开仓库保留资源索引与来源元数据，不附带第三方源码、第三方仓库、行情 CSV、模型凭据或完整原始运行日志。Skipped/Tool 若需要从资源池引入，先从 `resources/INDEX.md` 确认来源和授权。
- Analyzer 在原有记忆分析和校验之外，可选报告重复研究流程、重复代码、工具/工作流问题
  和资源引入机会。Organizer 保持原有 Memory 整理职责。之后独立的 Capability Curator
  只读取候选副本和 handoff 材料，输出受控计划；由程序在一次性候选树里执行引入、创建、
  修改和删除，不把任意 shell 权限交给 Dream。
- 当前支持从资源池引入 Skill、引入带 `tool.json` 的 Tool、创建或修改 Skill、把重复代码
  写成独立 Python Tool（入口、说明、测试均写入 `tool.json`），以及封装已有 Tool 源码。
  Tool 的入口只允许标准库白名单（如 `json`、`sys`、`math`、`statistics`），拒绝文件、
  进程、网络和反射逃逸原语；每个 Tool 必须在临时目录运行清单中的冒烟测试，浮点 JSON
  期望使用数值容差比较。没有充分证据时，Curator 可以明确返回 `no_change_reason`，不发布
  新版本。
- 每次发布写入 `versions/capabilities/<run-id>-before/`、`<run-id>-vNNNN/` 与
  `dream/capability-changes/<change-id>.json`；记录修改文件、原因、来源 Session、开源引入或
  自主生成、前后 SHA-256、能力级变化及测试结果。无效候选只保留在 run 目录和
  `capability-rejected.json`，Canonical `workspace/` 保持字节不变。
- 每个新交易 Session 得到 `workspace/` 的隔离副本。Skill 通过按需读文件使用，Tool 通过
  既有 shell 调用；不动态注册 MCP 或 Tool Schema，也不重做 Agent Harness。
- Dream 直接写入范围只有候选 Memory 与候选 capability workspace。程序对 `src/`、`tests/`、
  原始日志、行情数据、提示词和模拟盘相关路径做保护；Dream 子进程越权改动的路径会被还原，
  本次 run 标记失败。禁止修改的 Prompt 与迭代机制本身不开放为 Curator 操作；第三层迭代
  未实现。该防护是程序级文件守卫，不把 Pi 原生工具包装成操作系统级强沙箱。

完整说明与验收证据见 `docs/capability-iteration.md` 和
`results/capability-iteration-validation/README.md`。

## 本次实验结果（真实模型，非 mock）

### 原始 10 轮真实模型实验（旧单文件 Dream fallback）

数据：AAPL，`data/raw/AAPL.csv`；初始日 2026-07-31，决策日 2026-07-31 至
2026-08-13，最终结算日 2026-08-14。原始产物保留在 `results/pi-run/`：
backend 每轮为 `pi`，10 次交易决策 / 10 个独立 Session，2 次旧单文件 Dream，
初始资产 10,000.00、期末资产 9,874.94 USD、总收益 -1.2506%。这是当前唯一
完整的 10 轮真实交易记录，不能当作新多文件 Dream 的端到端结果。

### 本地多文件 Dream（真实 Pi CLI）

最终成功运行：`dream/runs/dream-20261218-213129-149081/`。

- 处理了 3 个尚未处理的已完成 Session：2 个从旧日志导入的 legacy Session
  （`legacy-pi-episode-001/002`）和 1 个真实原生交易 Session
  `trade-20261218-213024-834142-75223323`。
- 1 个真实 Pi Analyzer 与 1 个真实 Pi Organizer 均 exit_code=0；Analyzer 实际修改了候选记忆，
  Organizer 保持候选文件不变但完成索引/冲突审计。两者在最终输出上都经过了本地
  结构化格式纠错/适配（原始模型输出保留在 run.json，未伪装成模型直接输出严格 JSON）。
- 最终校验：valid=true，`memory/current/` 有 4 个非 stub 文件，`_index.md` 4 个条目，
  无断链、无凭据模式；before/after 快照为
  `memory/snapshots/dream-20261218-213129-149081-before/` 与 `...-after/`；
  `dream/state.json` 的 processed 数为 3，当前 `pending_sessions` 为空。

### Dream 后的真实交易 Session

`results/post-dream-pi-final/` 是第 3 轮真实 Pi 交易验证（`as_of_date=2026-08-05`，
`target_position=0.5`，期末日期 2026-08-06，资产 10,017.66）。其 Session
`trade-20261218-213024-834142-75223323` 的 `transcript.txt` 有 12 个 `TOOL CALL`，
明确先 `read memory/current/_index.md`，随后读取索引列出的 3 个记忆文件和若干探测调用；
`raw.jsonl` 保留工具事件，`program.execution_result` 仅出现一次，`meta.live_compilation=true`。
该 Session 已进入上面的真实 Dream 并被 Analyzer 写入 `trade-episode-003.md`。
`results/post-dream-pi-live/`、`post-dream-pi-live2/`、`post-dream-pi-verified/` 等是
开发过程中的日志采集/格式调试运行，不是最终验收；无有效工具轨迹的调试 Session
已移至 `sessions/debug-excluded/` 并从 Dream 扫描中排除。交易流程现在使用
`--mode json` 事件流保存程序侧原始轨迹；最终交易 Session 的 `pi-events.jsonl` 和
`raw.jsonl` 都保留在 `sessions/trading/<session-id>/`。交易流程现在使用
`--mode json` 事件流保存程序侧原始轨迹；最终交易 Session 的 `pi-events.jsonl` 和
`raw.jsonl` 都保留在 `sessions/trading/<session-id>/`。

### 离线测试

`results/mock-validation/` 是 10 次决策 + 2 次旧单文件 Dream 的 mock 链路测试，
backend 全为 `mock`，总收益 -2.8818%。另有一个不调用模型的最小离线检查：
验证 `--start-date` 只暴露截至当日的 30 行、Mock 2 轮交易和 legacy Dream 均能完成；
它只证明程序链路，不是模型实验。

资产曲线：`results/pi-run/equity_curve.png`（旧 10 轮真实实验），
`results/post-dream-pi-final/equity_curve.json` 与 `equity_curve.png` 是新交易 Session 的
数值曲线和图表；运行 `python plot_equity.py --run-dir <结果目录>` 可重新生成 PNG。

## 已知问题和明天要做的工作

- **Pi 工具权限不是操作系统沙箱**：靠白名单工具、隔离工作区、路径审计、Dream 受保护路径
  指纹/恢复和 `_index.md` 先读约定；真实 Pi 的 `bash` 仍能读到隔离会话目录的父路径，
  因此不是操作系统级强隔离。Dream 的 Organizer 当前只给
  `read/write/edit/grep`，未提供 `glob`（本机 Pi 1.7.0 没有该工具），Analyzer 才有
  `find/ls`。
- **Pi 输出不是稳定严格 JSON**：偶发会在工具轨迹后返回说明文字；交易侧会做一次
  工具禁用的本地 JSON 纠错，Dream 侧先做同 Session 格式纠错再用严格 JSON 适配器，
  原始输出、工具轨迹和适配记录都保留。不能把这些适配说成模型原生直接输出。
- **样本极小**：新 Dream 只有 3 个 Session、1 个有效原生交易 Session；旧 10 轮真实
  交易只覆盖一个标的和一个 2026-07-31 事件，不能得出策略优越性结论。
- **时间时点**：默认 Gym-Trading-Env 起点较早；若要让新交易 Session 读取已包含历史
  结果的经验，必须传 `--start-date`（例如 2026-08-05）。已通过空仓预热避免暴露未来
  行情；Memory 也已按模拟时点在程序侧自动过滤：早于记忆生效日期的 Session 只看到当时的
  视图，不会加载含未来结算结果的记忆文件。`memory/current/` 仍是 Dream 的 canonical 存储，
  过滤作用于交易 Session 的隔离 Memory/能力副本与 MCP 的 `memory_index`/`memory_read`。
  `--dream-mode off` 下工作区不含任何 Memory，Pi system prompt 也明确禁止读取。
- **数据/执行简化**：未使用复权价成交、无滑点、无股数取整、无股息/拆股处理；模型依赖
  Gym-Trading-Env 价格推进、手续费和估值语义，不能把结果当作真实交易收益。
- **数据使用条款**：`data/raw/` 是本地 yfinance 原始数据（AAPL/MSFT/NVDA，2026-06-18 至
  2026-12-17，127 行/只），默认仅本地研究、不公开分发；再次运行不会请求金融接口。
- **资源池**：四个核心仓库及参考仓库已放在 `resources/repos/`，`resources/INDEX.md`
  记录许可证；未安装第三方全部依赖、未运行第三方 Agent。初始 Skills/Tools 只作为资源池，
  只有经过第二层 Dream 验证发布的能力才进入 `workspace/`。
- **范围外**：没有前端、数据库、多标的组合、严格沙箱、实时行情、AStudio 完整实验、
  动态 MCP/Tool Schema 注册或复杂 Memory。AStudio 只做第一层 MCP 互操作适配。

明天应优先做：
1. 给 Dream 增加 Session 证据日期与交易 `as_of_date` 的自动时点校验；
2. 用有效原生工具 Session 跑至少 10 轮真实交易 + 2 次真实 Dream，并补成本/时延统计；
3. 增加离线 CI smoke 固定覆盖原生事件流解析、起始日、Dream 幂等和 failed-run 回滚。

## 代码结构

```text
run.py                      启动入口（交易 + 默认本地多文件 Dream）
dream/run.py                独立 Dream 入口（--status / --show-index / 运行）
dream/prompts/              Anthropic 官方 Analyzer/Organizer Prompt 的本地金融路径版
src/market_env.py           Gym-Trading-Env 单标的封装（0/50/100%，start-date 空仓预热）
src/agent_runtime.py        Pi subprocess（--mode json 事件流）、可替换 Agent 接口、MockAgent
src/session_logs.py         Session/raw/transcript/事件转换与程序执行结果
src/experiment.py           交易循环、合法性校验、日志、Dream 调度与纠错
src/dream_runtime.py        Analyzer → Organizer 串行本地 Dream、快照/校验/promotion
src/memory_store.py         memory/current 初始化、索引和快照恢复
src/memory_timeline.py      按模拟时点过滤 Memory 视图（visibility.json 台账）
scripts/download_data.py    yfinance 下载（最多重试两次，带 GOOG.csv 兜底）
data/raw/                   3 只本地原始 CSV；data/README.md 记录来源与日期
memory/current/             canonical 多文件记忆；memory/snapshots/ 前后快照；memory/visibility.json 为模拟时点可见性台账
tests/test_memory_visibility.py  Memory 时点过滤 / 重启重放 / Dream Off 回归测试
sessions/trading/            有效交易 Session；sessions/debug-excluded/ 调试排除样本
dream/runs/                  Dream 运行原始日志、native 事件、候选 workspace、run.json
src/capability_store.py     资源池、能力候选验证、发布快照、变更审计与 Tool 冒烟测试
workspace/                  当前 Skills/Tools、发现索引和版本指针
versions/capabilities/      每次能力变更前后的不可变快照
dream/capability-changes/   能力变更机器可读记录
results/pi-run/              旧 10 轮真实 Pi 实验（legacy Dream 格式）
results/post-dream-pi-final/ 新多文件 Dream 后的真实 Pi 交易验证
resources/INDEX.md           开源资源池、许可证和复用边界
plot_equity.py               资产曲线图
```

## 最终验收记录（2026-12-18）

- 行情：本地 `data/raw/AAPL.csv`（yfinance，2026-06-18 至 2026-12-17，127 个已结束交易日），另有 MSFT/NVDA；运行不会在线请求。
- 模拟盘：Gym-Trading-Env 0.3.5 原生结算，初始 10,000、单标的、仓位 0/0.5/1、无做空/杠杆、手续费 0.001。
- 真实交易证据：`results/pi-run/` 保留 10 次真实 Pi 决策（旧单文件 Dream fallback），期末 9,874.94；`results/post-dream-pi-final/` 是新本地多文件 Dream 后的 1 次真实 Pi Session（2026-08-05，0.5，10,017.66）。
- 本地 Dream：`dream/runs/dream-20261218-213129-149081/` 为 canonical 成功 run；2 条 legacy import + 1 条 native trade Session 已处理，`valid=true`，`memory/current/` 4 个非 stub 记忆文件、4 个索引条目，before/after 快照完整。2 个 Analyzer/Organizer 为真实 Pi CLI 调用，格式纠错/适配记录保留，未申请 Anthropic API。
- 原始实验日志与经验文件：`sessions/trading/`、`dream/runs/`、`memory/current/`、`memory/snapshots/`、`results/post-dream-pi-final/`。
- 启动：`.venv\Scripts\python.exe run.py`（激活虚拟环境后即 `python run.py`）；单独运行 Dream：`.venv\Scripts\python.exe dream\run.py`。

## 第二层迭代验收（2026-12-18）

- 工程实现：`src/capability_store.py` 新增能力存储、Curator、验证、快照和变更审计；
  `src/dream_runtime.py` 在原有 Analyzer/Organizer 后增加独立 Curator；`src/session_logs.py`、
  `src/experiment.py`、`src/agent_runtime.py` 接通新 Session 的能力副本、索引和 `bash` 调用。
- 离线验收：`results/capability-iteration-validation/full-test-output.txt` 记录
  `.venv\Scripts\python.exe -m unittest discover -s tests -v`，46 项测试全部通过（含原有链路测试）。
  覆盖 Skill/Tool 引入、创建、修改、Session 发现与调用、合法 no-op、失败不破坏当前环境、
  路径越界/未知 manifest 字段/Tool 逃逸原语拒绝、浮点测试容差、保护路径恢复和变更溯源。
- 能力记录：Canonical 项目仍为 `workspace/state.json` 的 `v0000`，本次编码和测试没有凭空
  发布生产能力。真实 Pi Session 验证在隔离 fixture 项目
  `results/capability-iteration-validation/session-project-5/` 中产生
  `dream/capability-changes/session-validation-v0001.json`，包含 `return-check` Skill 与
  `price-return` Tool 的前后哈希、来源 Session `validation-session` 及“独立生成”来源标记。
- 真实模型观察：`dream/runs/capability-probe-real/validation-outcome.json` 是一次真实 Curator
  调用；由于只有 Session 元数据、没有足够转录证据，模型合法选择无更新。
  `results/capability-iteration-validation/pi-session-evidence.json` 是一次真实 Pi Session
  （fixture 能力）主动读取 Skill 索引、Tools 索引并执行 `price-return` Tool 的观察；
  证据标记 `read_skill_index=true`、`read_tools_index=true`、`invoked_tool=true`，返回
  `{"return": 0.05}`。这两个观察说明工程链路接通，不等价于自然实验已产生有价值的能力进化。
