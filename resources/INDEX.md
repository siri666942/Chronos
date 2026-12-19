# 开源金融资源池（Chronos）

阶段：**仅收集、整理与索引**。未注册 Skills，未做 MCP 封装，未评估或运行第三方工具，未安装第三方项目的完整依赖。

> 分发边界：第三方仓库、原始 Skill 目录和 Tool 源码不随公开仓库提交。公开仓库只保留资源索引、
> 来源/Commit/许可证元数据与校验记录。需要完整资源池时，用 `scripts/setup_resources.py` 从
> `SOURCES.json` 中记录的上游地址按固定 Commit 重新获取，并保留各上游的许可证与声明。

## 目录导航

- `repos/`（本地生成，不提交）：上游仓库的 `--depth 1` 单分支浅克隆。原始代码未修改，保留
  `.git`、README、LICENSE/NOTICE 与来源信息。
- `skills/`（本地生成，不提交）：从上游复制的真实 `SKILL.md` 目录，保留原相对路径、脚本、
  引用/模板、许可证和必要附件。完整逐条清单由 `scripts/setup_resources.py` 生成到本地
  `skills/INDEX.md`。
- `tools/`（本地生成，不提交）：实际实现的金融计算、估值、回测、风险与技术指标模块索引；
  可独立复用者复制到 `tools/`，耦合或授权受限者仅保留源码引用。完整条目由
  `scripts/setup_resources.py` 生成到本地 `tools/INDEX.md`。
- `SOURCES.json`：七个仓库的 URL、固定 Git commit、许可证、对应仓库/Skills/Tools 路径（机器可读）。
- `VERIFY.json`：资源校验脚本的工作树提交、清洁状态、许可证文件及本地行情完整性结果。

## 仓库状态与可复用内容

| 原始仓库 | 固定 Commit | 许可证 | 工作树文件数 | 可复用内容 |
|---|---|---|---:|---|
| `repos/financial-services/` | `18162e3e891fc005e5e44523e392e73a1a202da8` | Apache-2.0 | 363 | `plugins/` 下的真实金融 Skills：DCF/LBO/3-statement/comps、投研、PE/投行、基金运营、审计及 LSEG/S&P partner-built Skills；`managed-agent-cookbooks/` 工作流；不运行其插件。 |
| `repos/ai-hedge-fund/` | `4b9a91e472baa05fe7c6fed0804fee8370b2fdb0` | MIT | 151 | `hedge_fund/backtesting/` 回测、`risk/` 暴露与限额、`portfolio/` 组合、`signals/` 多风格信号、`paper/` 纸面交易；面向多股票，未在本项目中运行。 |
| `repos/TradingAgents/` | `1d94c9c3a81567987d56b14b093f98fa995b71cd` | Apache-2.0 | 236 | `src/compute/` 的指标/风险/组合/DCF/优化纯计算模块；`src/tools/` 的 Agent 适配层；`specs/skills/` 的 16 个投研 Skills。 |
| `repos/TradingAgents-CN/` | `7f7afac61695d599edb7b579af004c236d940aa2` | Apache-2.0 + proprietary source-available (hybrid; see LICENSE) | 1636 | `skills/` 的 A股数据/资讯/筹码 Skills；`core/tools/implementations/` 的金融风险与绩效工具（但 `core/` 授权受限，只读引用）；混合授权详见 LICENSE。 |
| `repos/dexter/` | `534f6be455523c5926eba72bdaf4f914555be5c9` | MIT (see README; repository does not include a standalone LICENSE file at this commit) | 239 | `src/tools/finance/` 基本面/财报/筛选工具；`src/skills/` 的 DCF、投资 memo、X 研究 3 个 Skills；README 声明 MIT，固定提交中没有独立 LICENSE 文件。 |
| `repos/daily_stock_analysis/` | `17f4631ae19c71db76d9e58fea0e66457b6b8abd` | MIT | 1472 | `plugin/` 与根目录的股票分析 Skill；`src/core/backtest_engine.py`、`etf_rotation.py` 回测计算；`src/services/portfolio_risk_service.py`、`alert_indicators.py` 风险/指标服务。 |
| `repos/claude-cookbooks/` | `6456e20168a6041444f863c702f8b742497b27a1` | MIT | 726 | `skills/custom_skills/` 的 2 个金融示例 Skills（DCF/敏感性/比率）；`managed_agents/CMA_dreaming_with_a_dynamic_workflow.ipynb` 和 `dreaming_nightly.py` 为官方 Dream 参考，非本项目运行依赖。 |

## Skills 总览

共发现并复制 **139** 个真实 `SKILL.md` 目录，未自编任何 Skill。`financial-services` 的同一 Skill 会在不同 plugin 中重复安装，本池按原路径全部保留并逐条索引，未去重。

| 来源 | 目录数 | 存放位置 |
|---|---:|---|
| financial-services | 111 | `skills/financial-services/plugins/`（完整保留 plugins 的 agent-plugins / vertical-plugins / partner-built 结构） |
| TradingAgents | 16 | `skills/TradingAgents/specs/skills/` |
| dexter | 3 | `skills/dexter/src/skills/` |
| TradingAgents-CN | 5 | `skills/TradingAgents-CN/skills/` |
| daily_stock_analysis | 2 | `skills/daily_stock_analysis/plugin/`（可安装插件）与 `repo-root/SKILL.md`（仓库根副本） |
| ai-hedge-fund | 0 | 无 `SKILL.md`；保留空来源目录，不伪造 |
| claude-cookbooks | 2 | `skills/claude-cookbooks/skills/custom_skills/`（附随财务示例数据） |

完整清单（名称、用途、复制路径、原路径、随附文件、重复分发位置）见 `skills/INDEX.md`。

## Tools 与复用边界

- **已复制的独立模块**：`TradingAgents` 的 `series.ts`, `risk.ts`, `portfolio.ts`, `valuation.ts`, `indicators.ts`, `optimize.ts`, `correlation.ts`（连同内部 `limits.ts`）到 `tools/TradingAgents/compute/`；`daily_stock_analysis` 的 `backtest_engine.py` 与 `etf_rotation.py` 到 `tools/daily_stock_analysis/core/`。
- **仅源码引用**：`ai-hedge-fund` 回测/风控（耦合 fund/broker/data/pipeline）、`daily_stock_analysis` 服务层风险/指标、`TradingAgents-CN` 的 `core/` 工具（混合授权中的专有 source-available 目录）、`TradingAgents` Agent 工具适配层。完整条目与依赖见 `tools/INDEX.md`。
- `financial-services` 的 DCF 验证脚本和 `claude-cookbooks` 的 DCF/财务比率脚本是 Skill 自带文件，随完整 Skill 目录保留，未拆成或测试为独立 Tools。
- 不把普通 Python 函数、通用工具或纯展示代码计入 Tools；没有为了凑数量自编工具。

## Dream 参考实现

- 上游 Notebook：`repos/claude-cookbooks/managed_agents/CMA_dreaming_with_a_dynamic_workflow.ipynb`
- 夜间脚本：`repos/claude-cookbooks/managed_agents/dreaming_nightly.py`
- 辅助代码：`repos/claude-cookbooks/managed_agents/memory_distill_utils.py`
- 提示词与示例数据：`repos/claude-cookbooks/managed_agents/example_data/memory_distill/`

官方教程的流程是：导出已完成会话 transcript → analyzer agents 逐份提炼小型互链记忆文件 → organizer 统一整理与校验 → 下一 session 只读挂载记忆。本项目的本地版本已阅读并复用其 Analyzer/Organizer Prompt 与 Memory Store 组织方式，只将 Claude Managed Agents 替换为本机 Pi CLI，将云端 Memory Store 替换为本地 Markdown 目录，将动态 workflow 替换为 `dream/run.py` 的串行调度；未申请 Anthropic API、未使用 Claude 云服务。本地 Dream 已真实运行（成功 run：`dream/runs/dream-20261218-213129-149081/`）。旧单文件 `memory.md` 仅作为显式 fallback 保留。资源池仍未注册 MCP/Skills，也未安装第三方项目的全部依赖。

## 获取资源池

公开仓库不附带第三方源码、Skill 目录或 Tool 源码。运行以下脚本即可按 `SOURCES.json`
中固定的 Commit 从上游重新获取完整资源池（含 `repos/`、`skills/`、`tools/`），并重新生成
本地 `skills/INDEX.md` 与 `tools/INDEX.md`：

```powershell
.\.venv\Scripts\python.exe scripts\setup_resources.py
```

脚本只做浅克隆和按 `SOURCES.json` 复制，不修改上游代码，不安装第三方项目依赖，也不运行
第三方 Agent。获取前请确认各上游许可证（见下文）允许你的用途。

## 许可证与复用提示

- `financial-services`：Apache-2.0；partner-built 目录（LSEG、S&P）及部分插件附有自己的 LICENSE/NOTICE，复用前需一并保留并遵守。
- `ai-hedge-fund`、`daily_stock_analysis`：MIT。
- `TradingAgents`：Apache-2.0。
- `claude-cookbooks`：MIT（Copyright 2023 Anthropic）。
- `dexter`：README 写明 MIT，但固定 commit 未包含独立 LICENSE/LICENCE/COPYING 文件；复用或分发前需向上游确认许可证原文与适用版本，本池没有补造许可证。
- `TradingAgents-CN`：混合授权。LICENSE 将 `tradingagents/`、`cli/`、`docs/`、`tests/`、`web/` 与根配置归为 Apache-2.0，将 `app/`、`frontend/`、`core/` 标为源码可见专有组件（仅个人/教育/评估用途，禁止再分发、修改后分发和商业使用，需商业许可）。`skills/` 不在 LICENSE 明示任一目录类别内，复用前需确认授权；本次没有复制 `core/` 工具，仅做源码引用。
