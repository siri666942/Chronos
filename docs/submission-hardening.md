# 提交前工程封盘记录

本记录只描述代码验收，不替代对外 README。历史实验目录、Session 记录、Dream 快照
和原有 `results/` 均未覆盖。

## 配置与依赖

- Python 依赖仍由根目录 `requirements.txt` 管理，使用项目虚拟环境。
- Pi 是外部 Agent，不随仓库分发。复制 `config/pi.example.toml` 为本地（已忽略）
  `config/pi.toml`，或使用 `HACKFLOWS_PI_LAUNCHER`、`HACKFLOWS_PI_PROVIDER`、
  `HACKFLOWS_PI_MODEL`、`HACKFLOWS_NODE` 等环境变量。默认从 PATH 查找 `pi`，
  不再包含开发机绝对路径、个人 provider 或默认模型。
- 真实 Pi 入口仍是 `run.py --backend pi` 和 `dream/run.py`；运行前需要用户自行安装
  Pi、配置模型与认证。仓库不保存 API Key、Pi 本体或个人认证配置。
- `--data-dir`（或 `HACKFLOWS_MCP_DATA_DIR`）允许把历史 CSV 放在项目外；运行时只读
  本地文件，不自动联网下载。

## 离线验证命令

在仓库根目录执行全量回归（无需真实模型）：

```powershell
python -m unittest discover -s tests -p "test_*.py" -v
```

无需模型 API 的最小 Mock 交易链路（使用仓库中的合成历史夹具；输出写到临时目录）：

```powershell
$data = Join-Path $env:TEMP "chronos-data"
$run = Join-Path $env:TEMP "chronos-mock-run"
New-Item -ItemType Directory -Force -Path $data | Out-Null
Copy-Item data\fixtures\AAPL.csv (Join-Path $data "AAPL.csv")
python run.py --backend mock --dream-mode off --data-dir $data --run-dir $run --decisions 3 --dream-every 0
# 等价的一键验收脚本：
python scripts\verify_offline.py
```

真实 Pi 的最小入口（必须先完成本机 Pi/provider/model 配置；不要把个人配置提交到仓库）：

```powershell
python run.py --backend pi --dream-mode off --data-dir data\raw --decisions 1 --dream-every 0 --provider <provider> --model <model>
python dream\run.py --status
python dream\run.py
```

## 本轮修复与验收

- `src/config.py` 统一读取 TOML/env/CLI 配置；PiAgent、Dream、MCP 和验证脚本共享同一
  启动规则，移除机器绝对路径和个人模型默认值。MCP 保持原有工具名与 stdio 接口。
- `src/dream_runtime.py` 将第一层 Memory 验证与第二层 Capability Curator 的普通失败
  解耦：无效/缺失候选能力、非法计划或普通阶段异常只写入 `capability-rejected.json`，
  保留已验证 Memory；路径逃逸、未审计工具、疑似凭据、发布完整性等安全信号仍 fail
  closed 并恢复 Memory。
- `src/capability_store.py` 加固候选树符号链接拒绝、凭据检查、v0 回滚和发布路径记录；
  `memory_timeline` 原有的时点可见性及 `dream-mode off` 禁挂载/禁持久化规则保持。
- `data/fixtures/AAPL.csv` 与 `tests/fixtures.py` 提供合成历史夹具，使干净 checkout
  不依赖被忽略的开发机 CSV；真实历史行情仍只由本地 CSV/`hackflows-finance` MCP 提供。

本次命令结果：全量 `unittest` **70/70 通过**；单独的临时空目录 Mock 链路退出码 0，
生成 3 个独立交易 Session，`dreams=0`，未调用真实模型/API，未写入历史实验目录。
真实 Pi 入口已通过配置/命令构造单元测试和原有离线集成替代测试验证；本轮未重新大量
调用真实模型，个人 provider/model 与认证状态不作为仓库验收条件。

## 明确保留的限制

- 仍是非生产级、研究型本地系统；没有 OS 级强沙箱，真实外部 Agent 的工具访问边界
  依赖仓库约束与程序审计。
- 行情夹具只用于机制/回归测试，不是开发机上的 AAPL 历史实验数据；完整真实回放仍需
  用户提供合规的历史 CSV。
- 不新增金融策略、数据源、第三层 RSI、AStudio 私有接口、前端或 A/B 实验；既有真实
  Session、Memory 快照、Dream 日志和报告保持原样。
