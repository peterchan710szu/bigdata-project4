# 实抓观察补记（人工整理，2026-11-09）

> `data/probe_results.json` 只保存最后一次脚本运行的原始结果。本文件补记被覆盖的首次运行观察与额外人工复测，供报告溯源。均为真实观察，未作成功化处理。

## 1. 首次运行（本日项目开工后的第一次探测）

- `gdelt_doc_api` 返回 **HTTP 200**，`application/json`，2,722 bytes，耗时 16.4 秒
- 顶层键：`["articles"]`，返回 5 篇文章
- 首篇文章字段：`url`, `url_mobile`, `title`, `seendate`, `socialimage`, `domain`, `language`, `sourcecountry`
- 首篇 `seendate` = `20261106T113000Z`；标题为 "ELP Delhi indirect tax advisory head Kumar Visalaksh ( Nalsar 06 ) resigns"
- 请求参数：query=`"export control" sourcelang:english`，mode=artlist，maxrecords=5，format=json，timespan=7d
- 结论：API 返回的是新闻元数据（链接、标题、时间、来源国、语言），**不含文章全文**

## 2. 后续运行与限流

- 第二次运行（修复 TLS 回退后）：`gdelt_doc_api` 返回 **429 Too Many Requests**，curl 回退同样 429
- 单独低频复测（query=`"sanctions"`，timespan=3d，maxrecords=3）：仍返回 429，未写入样本文件
- **工程结论**：GDELT 存在请求频率限制，不能用于用户每次查询时实时调用。若采用该源，必须改为「服务端低频定时抓取 + 本地缓存 + 原始响应落盘」，并在报告中说明降级策略

## 3. 商务部站点 TLS 复测

- Python 3.13 的 urllib/OpenSSL 对 `trb.mofcom.gov.cn` 与 `fec.mofcom.gov.cn` 均报 `SSLV3_ALERT_HANDSHAKE_FAILURE`
- 系统 curl 8.13.0（Windows Schannel）返回 **HTTP 200**，`ssl_verify_result=0`
- `trb.mofcom.gov.cn/index.html` 实测 28,997 bytes，UTF-8 可解码，页面标题「商务部贸易救济调查局」，正文含「反倾销」40 处、「2026」93 处，样本存 `data/mofcom_trb_sample.html`
- `fec.mofcom.gov.cn` 页面标题「国家层面海外综合服务平台」，含「国别」「指南」「对外投资」关键词
- **工程结论**：正式抓取层应固定使用 curl 子进程或可适配该 TLS 配置的客户端，不要依赖 Python 默认 SSL 上下文

## 4. World Bank 指标逐个人工复测

| 指标 | 结果 |
|---|---|
| `PV.EST`（政治稳定） | `[{"message":[{"id":"175","key":"Invalid format","value":"The indicator was not found..."}]}]` |
| `RL.EST`（法治） | 同上 |
| `CC.EST`（腐败控制） | 同上 |
| `GE.EST`（政府效能） | 同上 |
| `SP.POP.TOTL`（人口） | 正常返回，metadata 含 `page/pages/per_page/total/sourceid/lastupdated`，`lastupdated=2026-10-08` |

- WGI 门户 `https://info.worldbank.org/governance/wgi/` 在当前网络返回 `CONNECT tunnel failed, response 502`
- **工程结论**：WGI 治理指标无法通过标准 keyless API 自动获取；如用作基线，只能人工下载官方 Excel 并在报告中注明「非自动更新部分」

## 5. 未生成的文件

- `data/gdelt_sample.json`：因复测仍为 429，**未生成**，避免留下伪造的成功样本
