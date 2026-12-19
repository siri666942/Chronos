# 本地行情数据

这些 CSV 由 yfinance 的 `download` 函数在下载当日（运行时的 UTC 日期
2026-12-18）请求下载，然后再在本地过滤掉当日和未来日期。请求窗口为
`2026-06-18` 至 `2026-12-18`（`end` 为不包含端点），实际保留最近半年已结束交易日。之后交易程序只读本地 CSV，不再请求金融数据接口。

| 文件 | 来源 | 日期范围（含端点） | 行数 | 列 |
|---|---|---|---:|---|
| `raw/AAPL.csv` | yfinance `AAPL` 日线 | 2026-06-18 至 2026-12-17 | 127 | `Date, Open, High, Low, Close, Adj Close, Volume` |
| `raw/MSFT.csv` | yfinance `MSFT` 日线 | 2026-06-18 至 2026-12-17 | 127 | 同上 |
| `raw/NVDA.csv` | yfinance `NVDA` 日线 | 2026-06-18 至 2026-12-17 | 127 | 同上 |

三只都一次下载成功（没有触发重试，也没有触发 Backtesting.py GOOG.csv 兜底）。
数据保留原始数值，没有匿名化、复杂清洗或特征工程；模拟器只把列名统一为小写，
并从 `Close` 生成环境用的 `feature_close`。`Adj Close` 保留在 CSV 中，但模拟器
用未复权的 `Close` 作为成交价格（与 Gym-Trading-Env 的默认价格字段一致）。
若不考虑复权，历史收益率会有拆股/分红导致的偏差；这是最小版本的已知限制。

数据下载命令（不是交易流程的一部分）：

```powershell
.\.venv\Scripts\python.exe scripts\download_data.py
```

第三方法行情数据仍受其原始条款约束。本项目默认只在本机实验使用，不把
CSV 作为公开数据集再分发。数据完整性与日期范围可重查：`resources/VERIFY.json`。
