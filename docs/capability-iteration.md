# 第二层迭代：Dream 迭代 Skills 与 Tools

本文档说明在现有 Anthropic Dream 工作流上新增的 Agent 能力迭代层。核心机制仍然是
Analyzer → Organizer → Memory Store；能力迭代不改变前三者职责，也不修改实验、
结算、时间边界、原始日志或评测代码。

## 工作环境

```text
resources/skills/                 初始开源 Skill 资源池（只读，不重新下载）
resources/tools/                  初始开源 Tool 资源池（只读，现有静态索引）
workspace/                        Agent 可自主迭代的当前受控环境
  INDEX.md                        Skill 发现索引（按需读取）
  TOOLS.md                        Tool 发现索引（按需读取 manifest）
  skills/<name>/SKILL.md         当前可用 Skill
  tools/<name>/{tool.json,*.py}  当前可用 Python Tool 与冒烟测试清单
  state.json                     当前已发布版本号
  provenance.json                当前版本的来源与变更记录
versions/capabilities/            每次发布的不可变 before/after 快照
dream/capability-changes/         每次能力变更的机器可读记录
dream/capability-changes.md       变更记录摘要
memory/current/                   既有 Dream Memory Store（原样沿用）
```

如果项目已有类似目录，代码优先使用现有 `resources/`、`memory/` 与 `dream/`，没有为了命名
迁移既有资源。原始资源池中的 Skill 是完整目录；Tool 资源池保留现有静态模块文件，只有
带 `tool.json` 的资源目录可作为独立 Tool 直接导入，其他资源可由 Curator 包装成新脚本或
作为 Skill 附带脚本使用。

## Dream 扩展

Analyzer 在保持 Memory 校验、富化和 `_index.md` 维护的同时，可选输出一段
`capability-observation`，记录重复研究流程、重复代码、工作流摩擦和值得引入或修改的
能力。空的 observation 列表是合法的。

Organizer 继续完成 Memory 的去重、合并、索引和冲突整理。Organizer 结束后，Dream 新增
一个独立的 **Capability Curator** 阶段：

- Curator 只读取临时候选 `workspace/` 中的资源清单、既有能力索引和观察摘要；
- Curator 只能生成受控变更计划，不能直接改动 Canonical Memory、Skill、Tool、Prompt、
  交易实验或日志；
- 程序侧 `CapabilityCurator` 在一次性候选树中执行 `import/create/edit/remove` 操作；
- 有 `tool.json` 的 Tool 必须明确声明入口和至少一个隔离冒烟测试；测试在临时目录中运行，
  不接触原工作区；manifest 只接受已声明字段，入口 Python 只允许标准库安全子集，拒绝
  文件、进程、网络和反射逃逸原语；JSON 数值期望使用容差比较；
- 候选通过结构、内容、路径越界、key 泄露和冒烟测试后才发布；失败候选不改变当前
  `workspace/`，不增加版本，也不破坏当前可用版本；
- Curator 可以返回空操作并明确说明理由，这被记录为成功的“无能力变更”；
- 当前版本只能通过已验证的发布路径进入不可变版本快照与审计记录。

## 后续 Pi Session

每个新 Session 的工作目录中会包含当前 `memory/current/` 和当前 `workspace/` 的副本。
Pi 的工具集在原有 `read/grep/find/ls` 基础上加入现有 `bash`，但不会动态注册 Tool
Schema 或动态接入 MCP。新 Session 按以下顺序：

1. 先读 `memory/current/_index.md`；
2. 再读 `workspace/INDEX.md` 与 `workspace/TOOLS.md`；
3. 仅按需读取相关的 `SKILL.md` 或 `tool.json`；
4. 自主决定是否通过现有 shell 使用一个 Tool；
5. 仍返回原来的交易决策 JSON，并在 `reason` 中说明是否使用能力。

能力副本对 Session 是隔离的：Session 中的试改不会写回 Canonical `workspace/`。`bash`
是现有 Shell/代码执行能力，不动态注册 Tool Schema，也不连接 MCP；Pi 原生 shell 本身不是
操作系统强沙箱。程序侧会对 Dream 受保护项目路径做调用前指纹、调用后校验与越权恢复，
越权会标记本次 run 失败；交易 Session 只拿到能力副本，不改 Canonical workspace 和原始日志。
Capability
只能作为辅助信息或工具使用，不能覆盖实验代码、模拟盘结算、时间边界、原始日志或评测规则。
实现只记录能力索引和版本引用，不改变 harness 的动态工具注册机制。

## 版本、来源与可追溯

每次能力发布都写入：

- `versions/capabilities/<run-id>-before/` 和 `<run-id>-vNNNN/`：发布前后不可变副本；
- `dream/capability-changes/<change-id>.json`：完整机器可读变更记录；
- `dream/capability-changes.md`：面向人的追加摘要；
- `workspace/state.json` 与 `provenance.json`：当前版本、快照和来源指针；
- 变更记录包含修改的文件、变更类型、原因、来源（开源资源或自主生成）、来源 Session、
  前后 SHA-256、能力级记录与工具测试结果。

当前没有修改 Prompt 文件或 Dream 自身的迭代策略；这属于第三层迭代，仅作为后续研究。

## 验证与真实观察

离线测试使用 Python `unittest`，覆盖引入、创建、修改 Skill/Tool、新 Session 发现与执行、
合法无更新、无效候选不发布、路径越界拒绝、manifest 非法字段、Tool 逃逸原语、浮点冒烟
测试、Dream 受保护路径恢复、来源记录与隔离工作区。运行：

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

可选的真实模型验证脚本：

```powershell
.\.venv\Scripts\python.exe scripts\run_capability_validation.py
.\.venv\Scripts\python.exe scripts\run_pi_capability_session_validation.py
```

本次实际观察、测试输出和原始样例位于
`results/capability-iteration-validation/`；其中包含：

- 真实 Curator 在只有元数据、没有会话转录证据时选择“不更新”的 JSON 输出与理由；
- 用临时隔离 fixture 验证真实 Pi Session 发现索引、读取 Skill/Tool 并经 `bash` 调用 Tool
  的证据；
- 失败候选的结构/测试失败记录及当前工作区未变化的校验；
- 测试运行输出快照。

当前全量回归结果为 46 项全部通过，原始输出在
`results/capability-iteration-validation/full-test-output.txt`。Canonical `workspace/`
保持 `v0000`，没有在测试或真实观察中凭空写入生产能力；真实 Session 的资源引入证据位于
隔离 fixture `session-project-5/`，其能力记录明确标注为 fixture / `independent-generation`。
这些验证证明第二层工程能力已经接通；它们不证明真实实验中一定产生有价值的能力迭代，
也不表示进行了收益率优化、A/B 实验、前端或 AStudio 接入。
