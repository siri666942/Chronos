# AStudio 专用工具速览

## 搜索和金融

| 工具 | 做什么 | 输入示例 | 输出大概是什么 |
|---|---|---|---|
| `web_search` | 网页、论文、行情、公司搜索 | `{"general_query":[{"q":"讯飞公告"}]}` | 标题、摘要或正文、URL |
| `financial_market_query` | A 股行情、历史、涨跌榜、新闻 | `{"finance_query":[{"market":{"type":"real_time_quotation","ticker":"002230.SZ"}}]}` | 行情数据、更新时间、市场状态 |
| `tonghuashun_search` | 同花顺搜索入口 | 同上行情参数 | 行情查询结果 |
| `qichacha_search` | 企查查搜索入口 | `{"finance_query":[{"company":{"type":"baseinfo","key_word":"科大讯飞"}}]}` | 企业基本信息或股权信息 |
| `web_search_tian` | 另一网页搜索入口 | `{"general_query":[{"q":"检索增强生成"}]}` | 搜索结果及正文 |
| `astron_web_fetch` | 读指定网页，支持 JS 和登录态 | `{"url":"https://example.com","mode":"quality"}` | 网页正文，默认 Markdown |

搜索还支持 `academic_query: [{topic}]`（论文）和 `finance_query`（金融）。三个查询数组合计最多 4 条。历史行情类型为 `history_quotation`，可加 `freshness`；公司查询类型为 `baseinfo` 或 `ownership`。

同花顺、企查查的本地插件指引要求通过 `web_search` 的金融分支调用。会话中确实看到一次行情搜索；参数必须把行情字段放在 `market` 下。

## 浏览器

| 工具 | 输入 | 输出 / 用途 |
|---|---|---|
| `astron_browser_tab` | `action`，如打开时传 `url` | 标签页信息、tabId |
| `astron_browser_observe` | 可选 `tabId`、`query`、`view` | 页面内容、可操作元素及 ref |
| `astron_browser_act` | `{"action":"click","ref":"元素引用"}` | 操作结果、页面变化；也支持输入、按键、选择 |
| `astron_browser_inspect` | `action`，如 screenshot、logs、upload | 截图文件、日志或上传结果 |
| `astron_browser_run` | `{"code":"..."}` | 执行浏览器读取脚本，返回 JSON |

## 其他专用工具

| 工具 | 输入 | 输出 / 用途 |
|---|---|---|
| `search_images` | `{"queries":[{"q":"城市夜景","count":5}]}` | 图片搜索结果 |
| `understand_image` | `images` 文件信息、`prompt` 问题 | 图片理解结果 |
| `xfyun_invoice_recognize` | `image` 文件信息 | 发票识别结果 |
| `xfyun_ocr_recognize` | `image`，可选结果格式 | 图片文字，支持 JSON / Markdown |
| `xfyun_speed_transcribe` | `audio`，可选 `pd` 行业 | 音频转写文本 |
| `xfyun_synthesize_speech` | `text`，可选音色、语速 | 合成音频 |
| `xfyun_translate_text` | `text`、目标语言 | 翻译文本 |
| `xfyun_text_proofread` | `text` 或文档信息 | 校对结果 |

文件信息通常包含 `file_id`、`file_name`、`download_url`。

## 证据范围

网页抓取和浏览器定义来自本地会话的 `dynamic_tools`；金融、搜索及其他连接器来自 `acode-home-overlay/cache/acode_apps_tools/` 缓存。缓存存在不代表每个会话均启用。上表输出为用途概括，未逐一调用验证。
