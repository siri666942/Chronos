# A Studio 开发使用证据（非 MCP 模型调用验证）

本项目区分两种 A Studio 事实：

1. `results/astudio-validation/REPORT.md` 记录的是 Chronos 作为 MCP server 的协议与
   CLI 配置验证。曾到达模型网关，但该次网关返回 401，没有模型侧工具调用。
2. 本项目实际使用 A Studio Desktop（Spark-X2.6，`astudio_desktop`）完成最终仓库整理
   与交付文档工作。这是产品开发使用证据，不是 MCP 模型侧协议验证。

选取的真实会话位于 A Studio 应用用户数据目录：

`sessions/2026/12/19/rollout-2026-12-19T13-13-42-01a28cb8-57af-7672-be61-081f3034bb40.jsonl`

- 会话 ID：`01a28cb8-57af-7672-be61-081f3034bb40`。
- 原始文件大小：1,478,225 字节；SHA-256 记录在提交包的 `astudio-evidence/manifest.json`。
- 模型通道：`astron_gateway`；`turn_context.model` 为
  `builtin/c3BhcmsteDIuNg`，其解码名为 `spark-x2.6`。
- 会话工作目录：`C:\Users\KC\Desktop\hackflows`。
- 真实工具调用记录包括读文件、shell、编辑、写文件和计划更新；任务为重写 README、
  新增 EVIDENCE、整理证据与资产、编写交付文件，并提交到独立 `docs/submission-cleanup`
  worktree。
- 该会话中**没有**用户输入 `/init` 的记录；此文本若出现在检索内容中只是读到文档。
  项目不补造该记录。

提交包的 `astudio-evidence/` 保留未修改的原始 JSONL 副本、两张用户截图、会话说明和
哈希清单；压缩为 `Chronos-AStudio-Evidence.zip`。应用目录里的认证缓存和其他会话
不会被打包。
