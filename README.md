# Chronos — 可自我演化的金融研究智能体

[![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square&logo=python&logoColor=white)](#快速体验) [![Agent](https://img.shields.io/badge/Agent-Pi-324E99?style=flat-square)](#核心机制) [![Dream](https://img.shields.io/badge/Memory-Dream-C36141?style=flat-square)](#核心机制) [![Context](https://img.shields.io/badge/Context-Engineering-556B57?style=flat-square)](#核心机制) [![MCP](https://img.shields.io/badge/Tools-MCP-4B5563?style=flat-square)](#平台集成) [![HackFlows](https://img.shields.io/badge/HackFlows-2026-F0B34D?style=flat-square)](#) [![Status](https://img.shields.io/badge/Status-Research%20Prototype-8B7760?style=flat-square)](#研究边界与未来方向)

> **让金融智能体在历史市场中实践，在 Dream 中复盘，在下一次决策中使用新经验，甚至重塑自己的工具箱。**

Chronos 是一个面向金融研究的自改进智能体实验系统。我们没有试图直接编写一套最优交易策略，而是为智能体构建一个可反复实践、获得反馈、积累经验和更新能力的环境，探索其持续学习的可能性。

**HackFlows 2026 · Agent A 组 · 金融投研与企业风控**

[快速体验](#快速体验) · [核心机制](#核心机制) · [真实实验](#真实实验与可审计证据) · [技术证据索引](EVIDENCE.md) · [A Studio 与 TokenPay](#平台集成)

**路演展示：** [最终版 HTML 演示文稿](docs/chronos-presentation.html)（下载后用浏览器打开，支持离线全屏与键盘翻页；含真实实验日志回放与证据链接）。

---

## 为什么做 Chronos？

一个金融智能体今天分析了一次市场，明天开启新会话时，昨天的经验往往不会自然保留下来。即使开发者为它配置大量金融技能和计算工具，也很难预先知道哪些能力真正有用、哪些应该在实践中修正。

我们希望改变的不是某一个交易指标，而是智能体获取能力的方式：

- **从一次性决策到跨会话学习：** 过去的判断、错误和市场反馈能够转化为下一轮可用的经验。
- **从固定工具箱到动态能力环境：** 智能体能够选择、创建或修改自己的技能与计算工具，而不是完全依赖人工维护。
- **从模型自我评价到外部反馈：** 交易结果由确定性的模拟环境结算，反思有原始执行记录和可核验的市场数据作为依据。

例如，开发者无需规定智能体一定要使用均线金叉策略。如果它在实践中反复需要计算 5 日和 10 日均线，就可以在反思阶段考虑把计算逻辑沉淀为工具、把使用方法整理为技能，再由后续会话按需调用。这是设计目标的一个例子，并非已观察到的自主策略发现结果。

## 核心机制

### 1. 历史市场回放：给智能体一个可以实践的环境

Chronos 基于 `gym-trading-env` 构建历史市场回放环境，使用本地日线行情，模拟真实时间向前推进的过程。

| 环境参数 | 当前实现 |
| --- | --- |
| 行情信息 | 开盘价、最高价、最低价、收盘价、成交量（OHLCV） |
| 实验标的 | AAPL、MSFT、NVDA，单次实验选择一个标的 |
| 可见窗口 | 截至当前决策日的约 30 根日线 |
| 初始资金 | 10,000 美元模拟资金 |
| 决策空间 | 0%、50%、100% 目标仓位 |
| 风控约束 | 不做空、不借贷、不使用杠杆，计入 0.1% 交易手续费 |
| 结果结算 | 程序按历史行情执行并记录下一交易日账户状态 |

每个交易日由新的独立模型会话进行研究和决策，模型负责分析，程序负责成交与结算。模拟市场、记忆和能力版本均按模拟日期控制可见性，不主动向当前决策会话提供未来结果。

该约束属于程序层的时点控制，而非操作系统级安全沙箱；无法排除模型预训练知识或外部工具绕过约束的可能。

### 2. Dream：让经验跨越会话生命周期

Chronos 将 Anthropic 的 Dream 工作流引入金融研究场景，并扩展了对智能体能力环境的维护机制。

研究参考：[The components of agent memory（Anthropic，2026-11-06）](https://www.anthropic.com/research/components-of-agent-memory) · [Effective context engineering for AI agents（Anthropic，2025-09-29）](https://www.anthropic.com/research/effective-context-engineering-for-ai-agents)。[路演文稿](docs/chronos-presentation.html) 中附有 Dreaming 原文截图与 Context Engineering 研究链接，并区分原始研究与本项目的扩展。

```mermaid
flowchart TD
    A["历史市场回放"] --> B["独立决策会话"]
    B --> C["模拟交易与程序结算"]
    C --> D["原始会话、成交结果与反馈"]
    D --> E["Dream：分析与整理经验"]
    E --> F["L1：更新持久记忆"]
    E --> G["L2：能力候选变更"]
    G --> H["校验、测试与版本发布"]
    F --> I["下一交易日的新会话"]
    H --> I
    I --> B
```

Dream 采用独立于交易决策的模型会话，由三个阶段组成：

| 阶段 | 具体职责 |
| --- | --- |
| 分析器（Analyzer） | 阅读历史会话与执行结果，核查事实、识别错误、提炼经验与假设 |
| 整理器（Organizer） | 合并重复记忆、修正冲突、维护索引与文件间的引用关系 |
| 能力整理器（Capability Curator） | 评估技能与工具需求，提出导入、创建、修改或移除方案 |

记忆以带索引的 Markdown 文件存储，包含来源、观察结果、假设及置信度边界。新会话先读取索引，再自主选择相关内容，而不是将所有历史日志直接塞入上下文。

能力变更必须经过候选目录验证、工具测试、版本快照和发布流程。普通能力候选失败不会丢弃已经验证通过的记忆；涉及越权或完整性的失败仍严格回滚。

### 3. 三层自改进

| 层次 | 改进对象 | 当前状态 |
| --- | --- | --- |
| **L1 · 策略与经验** | 金融判断、策略假设、研究经验与记忆 | 已实现，有真实模型跨会话读写证据 |
| **L2 · 能力环境** | 工作规范（Skill）、计算工具（Tool）与能力索引 | 已实现，有能力注册测试及真实模型调用证据 |
| **L3 · 迭代机制** | Dream 自身的反思流程、提示词与评价方法 | 研究愿景，尚未实现 |

为了避免人工穷举金融能力，项目从 7 个开源仓库收集并索引了金融技能与工具，涵盖技术指标、估值、回测、组合分析和风险管理等方向。其中包含 139 个原始技能条目（不代表 139 个独立且已验证的能力）。这些资源作为待选择的候选材料，而非全部预装进智能体上下文。

第二层机制能够导入或生成能力，并在验证通过后将其加入后续会话的工作环境。完整资源来源及许可证见 [资源索引](resources/INDEX.md)；第三方资源按固定版本获取，没有把受限源码直接重新分发。

这也是 Chronos 对 **上下文工程（Context Engineering）** 和 **递归自改进（Recursive Self-Improvement）** 的探索：不仅优化智能体读到什么，也使其有机会决定未来应该拥有什么能力。当前验证的是前两层的工程机制，不代表已经实现完整递归自改进。

## 真实实验与可审计证据

### 案例一：从市场反馈中修正旧判断

我们使用 AAPL 历史行情进行跨会话实验。智能体在 2026 年 7 月 31 日和 8 月 3 日围绕同一次跳空下跌事件作出空仓判断，随后 Dream 将两次观察整理为持久记忆。

8 月 5 日，新启动的模型会话主动读取记忆索引及相关文件，识别出两次历史观察来自同一市场事件，不能被计为两份独立证据。结合当时可见行情，智能体选择了 50% 模拟仓位；下一交易日程序结算后，新的 Dream 又更新记忆，修正此前结论并审计决策理由中的数值误差。

| 关键环节 | 可直接查看的证据 |
| --- | --- |
| 后续会话读取并使用记忆 | [真实交易会话](sessions/trading/trade-20261218-213024-834142-75223323/transcript.txt) |
| 程序结算与账户变化 | [执行结果](results/post-dream-pi-final/episodes.jsonl) |
| Dream 执行与更新 | [原始运行记录](dream/runs/dream-20261218-213129-149081/run.json) |
| 更新后的记忆 | [交易经验文件](memory/current/trade-episode-003.md) |
| 更新前后的差异 | [更新前](memory/snapshots/dream-20261218-213129-149081-before/) · [更新后](memory/snapshots/dream-20261218-213129-149081-after/) |
| 完整案例解读 | [AAPL 记忆迭代案例](docs/evidence/AAPL-memory-iteration.md) |

该案例证明经验可以在独立会话间被实际读取、使用和更新；单个历史事件不足以证明策略收益提升或记忆具有普遍增益。

### 案例二：新能力能够被后续智能体调用

第二层能力迭代通过独立集成测试验证了技能和工具的创建、修改、验证、注册与调用链路。一个真实 Pi 模型会话读取技能和工具索引，主动调用测试环境中新注册的收益率计算工具，输入 100 和 105 后获得正确结果 0.05。

对应的 [真实工具调用记录](results/capability-iteration-validation/pi-session-integrated-evidence.json) 和 [能力迭代验证说明](docs/evidence/capability-iteration-pi.md) 均已公开。

该案例证明了能力发布与复用机制，而不是证明模型已经通过长期自主探索发现了最优工具。测试中的候选能力来自专门构造的验证环境，真实探索中也存在不产生新能力的情况。

### 实验规模

| 实验 | 结果与范围 |
| --- | --- |
| 早期真实模型回放 | 10 次独立交易决策、2 次旧版 Dream；10,000 → 9,874.94 美元（−1.2506%） |
| 多文件记忆 Dream | 已完成真实模型调用、记忆更新及后续会话使用验证 |
| 能力环境迭代 | 通过离线机制验证和真实 Pi 工具复用案例 |
| TokenDance | 3 次真实模型调用，共 3,107 Token，其中一次通过历史回放入口完成模拟决策 |
| 离线工程验证 | 提交前工程测试与无 API 的独立目录运行验证；[验收记录](docs/submission-hardening.md) |

早期收益结果来自旧版单文件记忆机制，不应作为新版 Dream 的效果评估。项目目前没有进行严格的有无记忆对照实验。

**评审入口：** [EVIDENCE.md](EVIDENCE.md) 按技术主张、实现代码、原始运行记录及证据边界组织，适合人工和自动化评审逐项核查。

## 平台集成

### A Studio（讯飞星火）

- **开发使用：** 实际使用 A Studio Desktop 的 Spark-X2.6 完成仓库与交付文档整理，保留了模型及工具执行记录。
- **能力复用：** 通过本地 MCP Server 暴露市场状态、历史查询、账户、模拟交易、时间推进、记忆查询、Dream 等 9 个工具；已完成 MCP 协议联调与 8 项代表性工具调用验证。
- **边界：** A Studio 原生模型侧 MCP 端到端调用未验证成功；现有开发会话未包含原生 `/init` 记录。两类证据不混用。

详见 [A Studio 配置与使用](astudio/README.md)、[MCP 联调报告](results/astudio-validation/REPORT.md) 与 [真实开发使用说明（会话压缩包与截图）](docs/astudio-development-evidence.md)。

### TokenPay（词元跳动）

Chronos 将 TokenDance 接入模型调用层，支持直接模型决策和可选的 Pi 决策备用入口，另提供本地授权与计费工作台：

- OAuth 授权及 PKCE 回调，支持复用已有 API Key。
- 稳定的应用标识 `app://chronos-historical-agent`，随模型请求发送。
- 余额、用量及折扣查询；余额不足时确认充值金额、生成二维码、轮询到账状态并自动重试原请求。

已实际完成模型调用、历史回放决策及扣费对账；新 OAuth 授权、后台应用绑定和真实付款重试尚无完整实测记录，相关逻辑已有离线验证。直接 TokenDance 模式不提供 Pi 的工具、记忆及 Dream 能力。

[接入说明](docs/tokenpay.md) · [真实调用与计费证据](results/tokendance-validation/INDEX.md) · [TokenDance 后台调用截图](results/tokendance-validation/dashboard-calls.webp)

## 快速体验

### 方式一：离线验证（不需要模型 API）

以下为 Windows PowerShell 示例，使用 Python 3.12。仓库包含合成行情夹具，便于评审验证基础运行链路，无需金融数据接口和模型账号。

```powershell
git clone https://github.com/siri666942/Chronos.git
cd Chronos
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe scripts\verify_offline.py
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

离线脚本在临时目录执行 3 次模拟决策，采用确定性的 Mock 模型替身，不属于真实模型实验。

### 方式二：真实模型与 Dream

安装并配置 Pi（外部 Agent，本仓库不分发），复制 [模型配置模板](config/pi.example.toml) 为本地 `config/pi.toml`，填写自己的模型与启动配置。准备合规的历史行情 CSV，或运行已有下载脚本。

```powershell
.\.venv\Scripts\python.exe scripts\download_data.py
.\.venv\Scripts\python.exe run.py --backend pi --dream-mode local --decisions 10 --dream-every 5
```

也可通过 `--data-dir` 指定本地行情目录，使用 `--start-date`、`--symbol`、`--dream-mode off` 等参数控制实验。同一仓库公开了历史真实实验产物，但未重新分发第三方原始行情 CSV；下载脚本的相对时间窗口不保证与历史实验完全一致。

独立运行 Dream：

```powershell
.\.venv\Scripts\python.exe dream\run.py --status
.\.venv\Scripts\python.exe dream\run.py
```

### 方式三：TokenPay 本地工作台

```powershell
.\.venv\Scripts\python.exe -m src.tokenpay_web
```

按终端提示打开本地页面完成授权或配置已有凭证。具体环境变量见 [配置模板](config/tokenpay.example.env)。

## 项目结构

```text
Chronos/
├── run.py              # 历史回放、独立决策与 Dream 调度
├── mcp_server.py       # A Studio 兼容 MCP 服务
├── src/                # 模拟环境、智能体运行、记忆和能力管理
├── dream/              # Dream 提示词、执行流程及运行记录
├── memory/             # 持久记忆、索引、时点记录和历史快照
├── workspace/          # 当前技能与工具工作环境
├── resources/          # 外部金融能力索引及来源
├── sessions/           # 真实会话与执行记录
├── results/            # 实验结果及验证证据
├── scripts/            # 数据准备、资源初始化、离线验证
├── tests/              # 回归测试
├── astudio/            # A Studio 集成配置
├── docs/               # 实现说明及案例解读
└── EVIDENCE.md         # 技术证据审查入口
```

## 研究边界与未来方向

当前 Chronos 是本地研究原型，不是实盘交易系统，也没有证明存在稳定超额收益。

真实市场是一个多维信息环境，远不止价格时间序列。未来可以引入具有严格发布时间约束的财报、研报、新闻、跨资产信息和市场情绪，提高环境真实性；进一步通过独立历史事件和多标的实验，评估记忆与能力演化的实际价值。现有完整 Dream 流程仍可能因模型行为触发校验失败，需要在可追溯的约束下提升稳定性。

更远的研究方向是让智能体在验证机制和人工监督下反思、修改 Dream 本身，形成第三层迭代，而不只是改善策略或工具。

Chronos 的长期动机与 Richard Sutton 的 [《The Bitter Lesson》](http://www.incompleteideas.net/IncIdeas/BitterLesson.html) 一致：相比不断手工编码领域知识，更值得研究的是能够随实践规模扩展的学习与探索机制。

## 参考与致谢

- Anthropic：[Claude Cookbooks 中的 Dream 工作流](https://github.com/anthropics/claude-cookbooks/blob/6456e20168a6041444f863c702f8b742497b27a1/managed_agents/CMA_dreaming_with_a_dynamic_workflow.ipynb)（本项目将其分析器与整理器适配至本地金融场景，并扩展能力整理阶段）。
- Gym-Trading-Env：模拟成交及账户结算基础，使用 0.3.5 版本。
- 开源金融技能与工具项目：[来源、版本与许可证索引](resources/SOURCES.json)。
- 讯飞 A Studio 与词元跳动 TokenDance：开发及模型服务接入。

本项目仅用于研究和模拟，不提供投资建议，不执行真实证券交易。
