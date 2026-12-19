# 第二层能力迭代验证产物

本目录是第二层迭代的验证证据，不是收益率实验，也不代表生产部署。

## 测试

\[
\text{离线测试：见 \`test-output.txt\`}
\]

`full-test-output.txt` 保存了包含原有链路测试的最终全量 `unittest` 输出（46 项通过）；
`test-output.txt` 是此前第二层专项测试输出。测试覆盖：

- Skill 的开源资源引入、创建和修改；
- Tool 的开源资源引入、创建、Python 入口修改及隔离冒烟测试；
- 新 Session 的能力索引副本、Skill 按需读取、manifest 可见性和 Tool 隔离执行；
- 合法的无能力变更；
- 无效 Skill/Tool 候选被拒绝且当前工作区字节不变；
- 路径越界和能力目录范围外写操作被拒绝；
- 未知 Tool manifest 字段、Tool 逃逸原语和非法浮点期望被正确处理；
- Dream 模型调用期间受保护路径的改动被检测并恢复；
- 变更文件、原因、来源 Session、来源类型、前后哈希和快照可追溯。

## 真实 Curator 探测

`dream/runs/capability-probe-real/` 保存一次真实 Pi Curator 调用。当时没有可用于支撑能力
判断的完整 Session 转录/日志，模型没有捏造 Skill 或 Tool，而是选择无操作，理由保存在
`validation-outcome.json` 和 `run.json` 中。这验证了“不更新能力也是合法行为”以及真实
模型输出链路。

## 真实 Session 能力复用验证

`session-project-5/` 是一个隔离的临时项目，包含由程序创建并发布到其中的验证 fixture；
不是对本项目生产 `resources/` 的修改，也不属于交易实验。

真实 Pi Session
`trade-20261218-222622-222035-13de27d5`：

- 先读取 `memory/current/_index.md`；
- 读取 `workspace/INDEX.md` 与 `workspace/TOOLS.md`；
- 按需读取 `skills/return-check/SKILL.md`、`tools/price-return/tool.json` 和入口脚本；
- 通过现有 `bash` 调用 `tools/price-return/main.py 100 105`；
- Tool 返回 `{"return": 0.05}`，Session 最终 JSON 的 `reason` 明确记录了该调用。

程序侧事件流和证据摘要分别在 Session 目录的 `pi-events.jsonl` 与
`pi-session-evidence.json`。`session-project-4/` 是较早的探索日志：模型读到了索引和 Skill，
但在没有正式工具调用约束下只做了说明，没有把“准备调用”当作“已经调用”；最终验收以
`session-project-5/` 的 `invoked_tool=true` 和返回值为准。

## 失败与不改动范围

测试中的失败候选只存在于隔离的 run workspace 和记录文件，Canonical `workspace/` 保持原样。
测试明确覆盖了路径逃逸、凭据模式、损坏 frontmatter、缺少 Tool 测试或测试失败等拒绝路径。
实验代码、模拟盘结算、时间边界、原始 Session 日志和评测代码均不在 Dream 的可写范围内。
