# TokenDance / TokenPay：模型调用、授权与充值重试

TokenPay 是 TokenDance（词元跳动）的模型 API 余额账户，不是证券账户、交易资金或加密
钱包。Chronos 的模拟交易环境与模型计费完全分离。依据官方文档，模型调用、账户余额、
用量和支付会话使用同一 Bearer API Key；官方文档确认了 OpenAI 兼容模型网关、OAuth
式 API Key 授权、`X-App-URL` 归因、充值到账后重试和折扣/额度查询。

## 实际实现

- **默认行为不变。** `run.py` 默认仍是工具型 Pi，未配置 TokenDance 时不会调用它。可选
  Pi 决策备援只在适合切换的临时调用故障（超时、断线、408/429/5xx 等）触发一次；
  认证失败和无效模型输出不切换。Dream、Skill/Tool 编辑和文件操作仍由主 Pi 承担。
- **直接模型入口。** `run.py --backend tokendance --decisions N` 通过
  `TokenDanceProvider` 调用官方 `/chat/completions`，记录实际 backend、模型、usage、
  trace ID 与请求 ID。它是无工具、无 Memory 注入、无 Dream 的纯文本决策适配，不是
  Pi 工具能力的替代；对 `--backend tokendance`，程序关闭 Dream 和记忆挂载。
- **本地工作台。** `src/tokenpay_web.py` 提供只绑定回环地址的单页入口：
  `python -m src.tokenpay_web`。支持余额与用量、发放原始会话内含的 30 日可见历史
  决策请求、OAuth 授权、充值金额确认、二维码、支付状态轮询，以及到账后自动重试。
- **OAuth + PKCE。** 每次授权在进程内存生成新的 S256 verifier/challenge、高熵 state
  和本地回调地址 `http://127.0.0.1:<port>/callback`，state 同步放在 HttpOnly、
  SameSite=Lax 的短期浏览器 Cookie 中校验。只接受一次授权码；交换的 Key 仅保存在进程
  内存，不写入浏览器存储、URL 或日志。关闭本地进程即丢弃 OAuth 新授权。
- **归因。** 每次模型请求发送 `X-App-URL`，默认选择稳定唯一地址
  `app://chronos-historical-agent`，也可用环境变量改成已绑定地址。官方公开 API 没有
  应用绑定的写入端点；后台是否已绑定该 URL 是独立的人工核对项，不能由请求头存在推断。
- **余额不足处理。** 保留官方响应头 `TokenDance-Recovery-Action` 的三个分支：
  `top_up_balance` 进入金额确认；`reauthorize_api_key` 清掉内存 Key 并提示重新授权；
  `api_key_quota` 提示等额度刷新或重新授权。充值金额必须是 1–100000 的整数元。
  创建会话后严格使用官方返回的 `status_url` 每 3 秒查询；只有收到 `paid` 才自动重试
  **同一个原始 prompt 一次**。`failed/closed/refunded` 或过期即停止。`payment_url` 被
  渲染成二维码而不是网页链接；`alipay_url` 仅在用户主动点击时作为可选余额宝 App 深链
  使用，且不等同于支付成功。
- **账户辅助。** 提供同 Key 的余额、当前 Key、用量与可选兑换码查询/兑换接口。用量
  展示包括官方微元 `cost` 和可核对折扣的 `reference_cost`；程序不会自动兑换或循环调用。

## 配置

复制 `config/tokenpay.example.env` 为已被 Git 忽略的 `config/tokenpay.env`；模板和仓库
只有占位符，没有真实凭据。进程环境变量优先于该文件；文件只允许列出的 TokenDance 键，
不会被复制进 `os.environ`、Pi 配置或运行记录。

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item config\tokenpay.example.env config\tokenpay.env -ErrorAction SilentlyContinue
# 只在本机 config/tokenpay.env 或当前终端填写：
# HACKFLOWS_TOKENDANCE_API_KEY=<your-key>
# HACKFLOWS_TOKENDANCE_MODEL=deepseek-v4.1-flash-1214
```

```powershell
# 本地工作台（OAuth 授权后 Server 进程内存持有 Key）
.\.venv\Scripts\python.exe -m src.tokenpay_web

# 可选 Pi 决策备援 / 直接无状态模型回放
.\.venv\Scripts\python.exe run.py --backend pi --dream-mode local
.\.venv\Scripts\python.exe run.py --backend tokendance --symbol AAPL --decisions 1 --dream-every 0
```

`HACKFLOWS_TOKENDANCE_BASE_URL`、`HACKFLOWS_TOKENDANCE_PORTAL_URL`、
`HACKFLOWS_TOKENDANCE_APP_URL`、`HACKFLOWS_TOKENDANCE_TIMEOUT` 分别覆盖网关、账户门户、
归因地址和超时。不要提交真实 Key、cookie、OAuth 授权码、请求头或个人身份信息。

## 验证状态（已实测与未实测严格分开）

**已通过真实官方接口的模型和账户链路：**

- `GET /portal/api/v1/key`、`GET /portal/api/v1/user/balance`、`GET
  /portal/api/v1/usage` 返回当前 Key 的有效信息。真实 Key 不写入仓库或证据文件。
- 真实 `/gateway/v1/chat/completions` 调用返回 HTTP 200、合法模型 JSON 决策，并在请求
  中发送稳定 `X-App-URL`。一次成功响应记录在
  `results/tokendance-validation/model-response.json`（无凭据原始响应副本）。
- 一次真实 `Experiment` 历史回放位于
  `results/tokendance-validation/direct-experiment/`，真实会话归档位于
  `sessions/trading/trade-20261219-074107-249876-a652e764/`：30 条历史可见窗口、1 个
  交易决策、backend/model、usage、trace/request ID 与程序结算均在。
- 官方余额与用量显示真实扣费且可对账：早期一次调用 218 微元、回放一次调用 1459 微元
  （原价 `reference_cost=2918` 微元），对应 trace 见 `results/tokendance-validation/INDEX.md`。

**已实现、用 Mock 验证，但尚无相同条件的完整真实链路：**

- OAuth 授权页真实账号登录、授权确认及真实授权码换 Key；PKCE/state/单次交换/回调由
  离线测试覆盖。
- 后台**绑定** `app://chronos-historical-agent` 及后台归因面板记录；请求头真实发出已
  观察到，但当前公开用量响应不返回 App URL，因此不能把发出或普通用量记录冒称绑定成功。
- 真实余额不足 → 用户确认金额 → 创建真实充值会话 → 扫码到账 → 自动重试。支付会话
  API、金额校验、二维码生成、轮询和 paid 单次重试均有 Mock 测试；本轮没有伪造付费、
  自动扣款或创建真实付款。账户真实余额与官方查询已验证。这三项都属于 TokenPay 专项
  核验边界，提交平台若要求三项真实闭环，需人工 OAuth + 后台绑定确认 + 真实付款测试。

离线回归覆盖 OAuth、归因 header、响应头恢复动作、金额边界、终端状态、过期、轮询、
paid 重试原 prompt 一次、默认 Pi 不变、直接入口无 Dream/Memory、敏感错误不外泄。

## 官方资料

- <https://tokendance.space/llms.txt>
- <https://tokendance.space/docs/protocol-openai-chat-completions.md>
- <https://tokendance.space/docs/app-attribution.md>
- <https://tokendance.space/docs/api-key-oauth.md>
- <https://tokendance.space/docs/agent-payment.md>
- <https://tokendance.space/docs/open-api.md>
- <https://tokendance.space/docs/model-fallbacks.md>

官方资料仅用于确认模型与计费接口，未用于查询或引入当前/未来金融行情。
