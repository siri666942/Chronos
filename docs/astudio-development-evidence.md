# A Studio 开发使用证据（非 MCP 模型调用验证）

本项目区分两种 A Studio 事实：

1. `results/astudio-validation/REPORT.md` 记录的是 Chronos 作为 MCP server 的协议与
   CLI 配置验证。曾到达模型网关，但该次网关返回 401，没有模型侧工具调用。
2. 本项目实际使用 A Studio Desktop（Spark-X2.6，`astudio_desktop`）完成最终仓库整理
   与交付文档工作。这是产品开发使用证据，不是 MCP 模型侧协议验证。

选取的真实会话位于 A Studio 应用用户数据目录：

`sessions/2026/12/19/rollout-2026-12-19T13-13-42-01a28cb8-57af-7672-be61-081f3034bb40.jsonl`

- 会话 ID：`01a28cb8-57af-7672-be61-081f3034bb40`。
- 原始文件大小：1,478,225 字节；SHA-256 记录在[文件清单](evidence/astudio-2026-12-19/manifest.json)。
- 模型通道：`astron_gateway`；`turn_context.model` 为
  `builtin/c3BhcmsteDIuNg`，其解码名为 `spark-x2.6`。
- 会话工作目录：`C:\Users\KC\Desktop\hackflows`。
- 真实工具调用记录包括读文件、shell、编辑、写文件和计划更新；任务为重写 README、
  新增 EVIDENCE、整理证据与资产、编写交付文件，并提交到独立 `docs/submission-cleanup`
  worktree。
- 该会话中**没有**用户输入 `/init` 的记录；此文本若出现在检索内容中只是读到文档。
  项目不补造该记录。

## 评审材料

- [会话压缩包](evidence/astudio-2026-12-19/astudio-sessions-2026-12-19.zip)：A Studio 用户数据目录中 2026-12-19 的全部 10 个 JSONL 原始会话，以及下方截图和哈希清单。压缩包保留原始文件内容；会话创建时间按本地日期目录归档。
- [截图](evidence/astudio-2026-12-19/astudio-submission-screenshot.png)：A Studio 桌面端的 Chronos 提交整理任务与完成情况。
- [文件清单与 SHA-256](evidence/astudio-2026-12-19/manifest.json)：可用于核对各原始文件与截图。

截图中的开发整理任务对应上面列出的 13:13:42 会话。会话记录和截图说明实际使用了 A Studio；它们本身不证明 A Studio 模型侧 MCP 工具调用成功。
