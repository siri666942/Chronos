# Memory 时序可见性与 Dream Off 修复说明

## 问题

1. 交易 Session 的 `workspace/memory/current/` 由 `new_trading_session` 整体复制
   `memory/current/`，早于记忆生效日期的历史回放（如从 2026-07-31 启动）也会看到
   含 2026-08-06 结算结果的记忆文件与索引。
2. `--dream-mode off` 只在 prompt 文本上停用 Dream；Session 仍复制 Memory，Pi system prompt
   仍要求先读 `memory/current/_index.md`，且 `dream_enabled` 与 `dream_mode` 分离导致
   off 模式下仍可能构建 Dream 运行器。

## 修复

- 新增 `src/memory_timeline.py`（程序侧账本，不改 Dream 核心）：
  - 每个完成且 `valid=true` 的 Dream 记一条可见性条目，生效日期取该次 Dream 处理的
    Session 的最新结算日（`program.execution_result.after.date`，无则回退 `meta.as_of_date`）；
  - 记录当时 `memory/after` 快照中各文件的 sha256，同一文件后由新 Dream 改写时，
    旧日期仍读取旧版本（从对应 after 快照恢复）；版本无法恢复时宁可隐藏，不用新内容顶替；
  - 条目按日期排序，重放早期日期产生的新 Dream 不会让日期回退（钳制到已记录的最新日期）；
  - 首次访问时从 `dream/runs/*/run.json` 与 `memory/snapshots/*-after` 自动重建台账，
    并对已存在的 `memory/visibility.json` 与自动推导结果做合并，已有记录不丢；
  - 台账落盘为 `memory/visibility.json`，是项目自身的元数据，不是 Dream 写入的记忆文件。
- 交易 Session：`src/session_logs.py::new_trading_session` 增加
  `as_of_date` 与 `include_memory` 关键字参数（保持向后兼容）；`src/experiment.py`
  传入当前模拟日期与 `include_memory=(dream_mode != "off")`，并只复制生效日期不晚于
  `as_of_date` 的记忆文件，同时生成过滤后的 `_index.md`（剔除不可见条目及未来叙述）。
- 能力副本：`src/capability_store.py::visible_for_sessions` 按来源 Session 的结算日
  选择对应不可变快照，`new_trading_session` 只复制该时点可知的能力版本；运行时也
  记录实际挂载的版本/哈希，未来版本不会写进早期 Session 元数据。Memory Off 只
  关闭 Memory/Dream，能力仍按同一模拟时点规则挂载并如实记录。
- `--dream-mode off`：
  - 不创建记忆目录、不复制任何 Memory 文件、`memory_context.mode == "disabled"`；
  - 不创建 `LocalDreamRunner`，不调用 `_run_dream`，`dream_log.jsonl` 为空；
  - Pi system prompt 明确“Persistent memory is disabled”，不再要求读 `_index.md`
    （`src/agent_runtime.py::PiAgent(memory_enabled=False)`）。
- MCP 入口（`mcp_server.py` 的 `memory_index` / `memory_read`）同样按当前模拟日期过滤；
  不可见文件返回 `File not found` 语义。

## 其他数据路径检查（任务 3）

- 行情：`LocalMarket.visible_history()` 截断到当前 `_idx`（含当日），`--start-date`
  通过空仓预热推进，不暴露更晚行情（既有行为，未改动）。
- 历史交易记录：Session 只挂载记忆副本和能力工作区，不挂载项目 `sessions/` 或 `results/`；
  `PiAgent` 的 prompt 禁止读取 `sessions/transcripts`。
- 工作目录：交易 Session 的 `cwd` 是隔离 `workspace/`，不含项目级 `results/`、`dream/`；
  `workspace/` 能力副本同样按模拟时点选择版本。MCP 的 `memory_index`/`memory_read`
  已加日期过滤，旧版本文件从对应 after 快照读取而不是要求 canonical 文件仍存在。
- 尚未解决/不涉及：Pi 使用 `read,grep,find,ls,bash`，真实模型若主动用绝对路径探测项目目录
  不属于程序当前控制范围（与既有“非 OS 沙箱”边界一致）；也不解决模型预训练数据污染。

## 兼容与联调点（其他 Session 正在改动的文件）

- `src/experiment.py`：仅在 `Experiment.__init__` 增加可选 `dream_mode` 参数与 Session
  创建处的关键字参数、`_read_memory_selection(as_of_date)`；其余逻辑未动。
- `src/session_logs.py`：`new_trading_session` 新增两个关键字参数，默认值保持旧行为；
  其他 Session 若新增调用方需传入 `as_of_date`/`include_memory` 才能获得时点过滤。
- `src/capability_store.py`：`visible_for_sessions(as_of_date, use_memory_policy=...)`
  保留旧调用兼容；能力可见性始终按 `as_of_date` 门控，不再由 Memory Off 关闭。
- `mcp_server.py`：`memory_index`/`memory_read` 接入 `src.memory_timeline`。
- `src/dream_runtime.py`：最终未做修改（日期登记由自动推导完成，不依赖 Dream 钩子）。
- `README.md`：补充 `--dream-mode off` 与 Memory 时点过滤说明。

## 测试

`tests/test_memory_visibility.py`（30 个用例）覆盖：

- 正常交易：可见记忆被挂载、`memory_context` 反映可见文件列表；
- 重启重放：已有含未来结算的 Dream 记忆时，从 2026-07-31 重跑，Session 目录不含未来
  记忆文件、索引不含未来条目；旧版本文件不被新版本顶替；日期不回退；
- `--dream-mode off`：不复制/不注入任何 Memory、不启动 Dream、system prompt 禁止读取；
- `--dream-mode off` 与第二层能力合并：已按模拟日期可见的能力仍挂载并被元数据记录；
- 从 `dream/runs` 与 `snapshots` 自动重建台账；Dream 完成后自动推导生效日期；
- 能力副本：早期 Session 不挂载未来能力、只读取上一版本快照，运行时元数据不记录
  不可见版本；
- MCP 记忆入口：后续 Dream 改写/删除 canonical 文件后，早期时点仍从对应快照读取
  当时可见版本，未来文件保持不可读；
- 旧的无 `dream_mode` 参数调用（`dream_enabled=False`）保持挂载记忆但跳过 Dream。

运行：`.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py"`
结果：54 个测试全部通过（含其他 Session 的既有测试）。

## 未进行

不涉及收益率实验、Memory A/B、Dream 核心机制、AStudio、前端；未解决模型预训练污染
或 OS 级沙箱。
