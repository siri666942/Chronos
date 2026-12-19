# TokenDance / TokenPay：可选模型故障切换

TokenPay 是 TokenDance（词元跳动）的模型 API 余额账户。它不是证券账户，也不是
Chronos 的交易资金。官方文档给出了 OpenAI 兼容网关
`https://tokendance.space/gateway/v1/chat/completions`、Bearer API Key、每次请求的
`X-App-URL` 归因请求头，以及 OAuth、充值和失败后重试流程。

## 已实现的范围

`src/tokenpay.py` 提供一个小型、无状态的 HTTP 备用 Provider，仅在 Pi 交易决策的调用
因超时、断线、HTTP 408/429/5xx 等暂时性故障失败时尝试一次。正常的 Pi 决策、Dream、
文件编辑、Skills/Tools 和 MCP 流程都保持原来的载体；主调用成功时备用 Provider 不会
被调用。没有配置 API Key 和模型名时，行为与原项目完全一致。备用输出会标记为
`backend = "tokendance"` 并使用配置的模型名，不会伪装成 Pi 的工具会话。

TokenDance 备用接口只处理一次纯文本决策请求，不读取 Memory/能力文件，不能编辑文件。
因此它不能作为 Dream 或工具型 Agent 的替代实现，也不会因切换而自动进行格式纠正。
无效模型输出、认证错误和本地程序错误不会触发切换。HTTP 错误正文、请求头和 API Key
均不写入运行日志。

## 配置与使用

复制 `config/tokenpay.example.env` 作为变量清单，或在你自己的终端设置实际值。
`config/tokenpay.env`、`.env` 已被忽略；不要把真实凭证提交到仓库。

```powershell
$env:HACKFLOWS_TOKENDANCE_API_KEY = "your-key"
$env:HACKFLOWS_TOKENDANCE_MODEL = "model-id-from-console"
$env:HACKFLOWS_TOKENDANCE_BASE_URL = "https://tokendance.space/gateway/v1"
$env:HACKFLOWS_TOKENDANCE_APP_URL = "app://your-registered-app-url"
$env:HACKFLOWS_TOKENDANCE_TIMEOUT = "30"
.\.venv\Scripts\python.exe run.py --backend pi --decisions 10 --dream-every 5
```

不设置 `HACKFLOWS_TOKENDANCE_API_KEY` 或 `HACKFLOWS_TOKENDANCE_MODEL` 即可完全停用。
Base URL 默认使用官方地址；`X-App-URL` 默认是本地占位值
`app://chronos-historical-agent`。正式参评 TokenPay 时，应由人工在 TokenDance 后台
登记并替换成唯一绑定的 APP URL。

## 验证状态与边界

- 已核对官方文档的端点和请求头约定，并对无凭证占位请求确认了网关的 401 错误形状。
- **已实现接口适配，已通过 Mock 请求测试；没有完成真实 TokenPay API 联调，也没有
  使用真实 Key、消耗 Token 或产生真实模型调用记录。**
- 主赛道的 A Studio 原生执行证据与此适配无关，不能被此适配替代。
- TokenPay 专项要求的三项必做——OAuth + PKCE 授权获取 API Key、后台绑定并每次携带
  唯一 APP URL、余额不足充值后自动重试原请求——**未全部实现**。目前只有可选
  Bearer 备援和归因请求头，没有 OAuth 流程、后台绑定、充值 UI 或自动重试编排。
  因而不能把本次适配宣称为具备 TokenPay 专项获奖资格。

## 官方资料

- [文档索引](https://www.tokendance.space/llms.txt)
- [OpenAI Chat Completions 协议](https://www.tokendance.space/docs/protocol-openai-chat-completions.md)
- [应用归因与 X-App-URL](https://www.tokendance.space/docs/app-attribution.md)
- [OAuth 式 API Key 授权](https://www.tokendance.space/docs/api-key-oauth.md)
- [Agent 支付与失败重试](https://www.tokendance.space/docs/agent-payment.md)
- [模型故障回退](https://www.tokendance.space/docs/model-fallbacks.md)

官方资料用于确认接口，并未用于查询或引入当前/未来金融行情。
