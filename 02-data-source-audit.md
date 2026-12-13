# 项目四 · 数据源可得性审计与数据字典（阶段 0，含阶段 2 / 2b 勘误与追加）

> **文件性质**：事实核查与工程可行性验证，**不含**概念构想、流程设计、风险维度权重与风险系数口径——按课程规定，这些必须由团队本人完成。
> **实抓日期**：2026-11-09（GMT+8）　｜　**环境**：Python 3.13.14 + curl 8.13.0，仅用标准库
> **复现命令**：`python code/probe_sources.py`　｜　**原始证据**：`data/probe_results.json`　｜　**补记**：`data/probe_notes.md`
> **诚信声明**：所有 HTTP 状态、字段与时间戳来自真实请求；失败项如实记录，未把失败处理成成功，也未生成伪造样本。

## 1. 结论速览

1. 15 个探测目标中 **12 个返回 HTTP 200**；其中 `worldbank_wgi_api` 虽 200 但业务层返回「指标不存在」，故**实际业务可用 11 个**。
2. 足以支撑「可自动更新的数据库」的主源有四类：**OpenSanctions 每日 bulk**、**商务部贸易救济局中文公告**、**WTO 结构化数据集（XLSX/API）**、**World Bank keyless API**。四者都有明确的更新时间或最新公告证据。
3. **GDELT 2.0 有频率限制**：首次实抓 200 并返回 5 篇文章，复跑与单独低频复测均 429。结论是「可用但必须服务端低频定时抓取 + 本地缓存」，绝不能做成用户每次输入都实时调用。
4. 两个隐患已定位：商务部站点被 Python 默认 OpenSSL 拒绝握手（脚本已加 curl 回退解决）；World Bank WGI 治理指标已从标准 API 下架（需人工下载 Excel，并在报告中注明非自动更新部分）。
5. 课程自带样例可直接复用：`code.html` 与 `map_world_choropleth.html` 均返回 200、Last-Modified 为 2026-11-05，且课程明确「全部用 Python，不用 Power BI/Tableau」。

## 2. 探测总览

| 源 | HTTP | 传输 | 更新／时效证据 | 许可与获取 | 自动化判断 |
|---|---|---|---|---|---|
| GDELT DOC 2.0 API | 首次 200／复跑 **429** | urllib + curl 回退 | 15 分钟更新（官方声明）；首篇 `seendate=20261106T113000Z` | 全库免费开放、免 key；不提供全文再分发 | **B**：可用，必须低频+缓存 |
| WTO Data Portal | 200 | urllib | 首页含 Tariff / API | 公开数据集 | **A** |
| WTO goods datasets 列表 | 200 | urllib | 检出 Anti-Dumping、Safeguard、ePing、XLSX | XLSX/HTML/API/PDF 多格式 | **A** |
| WTO API Developer Portal | 200 | urllib | 页面含 Timeseries API / API key / free | 免费注册 API key | **C**：需一次性注册 |
| 商务部贸易救济局 | 200 | **curl 回退** | 首页含「反倾销」40 处、「2026」93 处 | 政府公开信息；需注明来源、控频 | **B**：需 curl 回退 |
| 商务部公告 2026 第 57 号 | 200 | urllib | `Last-Modified: 2026-11-06` | 政府公开信息 | **A** |
| 商务部海外综合服务平台 | 200 | **curl 回退** | 含「国别」「指南」「对外投资」 | 政府公开信息 | **B**：需 curl 回退 |
| OpenSanctions 许可页 | 200 | urllib | 检出 BY-NC / non-commercial / student project / bulk | CC BY-NC 4.0，学生项目免费 | **A** |
| OpenSanctions bulk（HEAD） | 200 | urllib | **`Last-Modified: 2026-11-09 01:56:57 GMT`**（当日） | bulk data 免注册；免费 API key 不覆盖 coursework | **A**：每日更新证据最强 |
| World Bank 标准 API | 200 | urllib | `lastupdated=2026-10-08`；`Last-Modified: 2026-11-08` | keyless JSON，免费 | **A** |
| World Bank WGI 指标 API | 200（业务失败） | urllib | 返回 "The indicator was not found" | — | **D**：WGI 指标已下架 |
| World Bank WGI 门户 | **502** | urllib + curl 回退 | 当前网络 CONNECT tunnel 失败 | — | **D**：本环境不可达 |
| World Bank LPI | **403** | urllib + curl 回退 | 返回 Cloudflare "Just a moment..." | — | **D**：反爬，仅人工下载 |
| 课程 `code.html` | 200 | urllib | `Last-Modified: 2026-11-05` | 课程公开资源 | 复用样例 |
| 课程 `map_world_choropleth.html` | 200 | urllib | `Last-Modified: 2026-11-05`；含 plotly / choropleth | 课程公开资源 | 复用样例（须先核对国界合规） |

## 3. 已确认字段字典

| 源／资源 | 已确认字段 | 类型／示例 | 备注 |
|---|---|---|---|
| GDELT `articles[]` | `url`, `url_mobile`, `title`, `seendate`, `socialimage`, `domain`, `language`, `sourcecountry` | `seendate=20261106T113000Z`（字符串） | 只有元数据与链接，不含正文全文 |
| World Bank API（metadata） | `page`, `pages`, `per_page`, `total`, `sourceid`, `lastupdated` | `lastupdated=2026-10-08` | 列表第 1 元素 |
| World Bank API（record） | `indicator{id,value}`, `country{id,value}`, `countryiso3code`, `date`, `value`, `unit`, `obs_status`, `decimal` | `date="2025"`, `value=1406585000` | 列表第 2 元素为记录数组 |
| 商务部公告页 | 标题、发布机构、发布日期、正文、涉案国家／地区、HS 税则号 | `商务部公告2026年第57号…`；UTF-8 | 后三项需从正文抽取，非结构化字段 |
| 商务部贸易救济局列表页 | 公告标题、日期、栏目 | UTF-8，28,997 bytes | 样本存 `data/mofcom_trb_sample.html` |
| WTO 数据集列表 | 数据集名称、可用格式（XLSX / HTML / API / PDF） | Anti-Dumping、Safeguard、ePing、Countervailing | 具体字段需注册 API key 后确认，**标记为待验证** |
| OpenSanctions bulk | FollowTheMoney 实体 JSON | `Content-Type: application/json+ftm` | 仅做 HEAD 验证，未下载；字段**待验证** |
| 课程地图样例 | Plotly choropleth HTML | 含 `plotly` / `choropleth`；未在前 500KB 命中 `geojson` | 边界数据须核对国家标准后再复用 |

> 标为「待验证」的字段不得写进最终报告当作已确认事实；需在下一阶段实际下载一条样本后补录。

## 4. 自动更新可行性分级

| 级别 | 源 | 依据 |
|---|---|---|
| **A · 可直接自动** | OpenSanctions bulk、商务部公告页、WTO 数据集、World Bank 标准 API | 200 + 明确更新时间／最新公告 + 免密或一次性注册 |
| **B · 自动但需适配** | 商务部 trb / fec（curl 回退）、GDELT（低频+缓存） | TLS 握手失败已绕过；GDELT 限流已确认 |
| **C · 一次性人工动作** | WTO API key 注册 | 门户明确免费注册 |
| **D · 不宜自动** | WGI 指标 API／门户、LPI 站点 | 指标下架／门户 502／Cloudflare 403 |

**对「自动更新」的实证建议（工程层，非流程设计）**：把每次抓取的原始响应带时间戳落盘，保存前后快照的 diff 与变更日志；这样「自动更新」有可展示、可复核的证据链，而不是一句口头声明。

## 5. 五个风险维度的候选数据源（仅事实层）

> 下表只回答「哪些已验证的源可能覆盖哪些维度」，**不涉及**维度权重、风险系数公式与流程设计，这些由团队本人决定。

| 风险维度 | 已验证可用候选 | 供给强度 |
|---|---|---|
| 贸易合规 | WTO 反倾销／反补贴／保障措施／ePing 通报／关税数据；商务部贸易救济局公告（含 HS 税则号） | **强**（结构化 + 中文全文） |
| 地缘政治合规 | OpenSanctions 每日 bulk（当日 Last-Modified）；GDELT 事件元数据（需限流） | **强** |
| 合同法务 | 商务部海外综合服务平台国别指南（200）；WGI 法治指标（人工 Excel，D 级） | 中／部分待验证 |
| 物流航运合规 | WTO TFA 数据库（列表页可见）；LPI（403，仅人工）；GDELT 港口／航线关键词 | 弱／待验证 |
| 资本流动及结算 | 商务部国别指南；World Bank keyless 指标；GDELT 外汇管制关键词 | 弱／待验证 |

## 6. 风险清单与处理边界

| # | 事项 | 处理建议 |
|---|---|---|
| 1 | **GDELT 429 限流** | 服务端每日低频抓取 + 本地缓存 + 原始响应落盘；前端只读本地库，不实时调 API |
| 2 | **商务部 TLS 握手失败** | 正式抓取层固定用 curl 子进程或适配 TLS 的客户端；脚本已内置回退 |
| 3 | **政府网站抓取合规** | 控频、注明来源与获取时间、遵守 robots 与版权；只存结构化抽取结果与链接，不二次分发全文 |
| 4 | **OpenSanctions 许可** | CC BY-NC 4.0，仅限本课程非商业用途；用 bulk data（免费 API key 明确不覆盖 coursework）；报告须署名并注明许可 |
| 5 | **地图合规** | 底图／位置服务只用腾讯／高德／百度／天地图，禁用 Google／OSM／Mapbox；国界、中国台湾、南海诸岛须符合国家标准画法；课程 world GeoJSON 用前先核对边界 |
| 6 | **WGI / LPI 不可自动** | 若被选为基线，须人工下载并在报告中明确标注「非自动更新部分」，避免与「自动更新数据库」承诺冲突 |
| 7 | **WGI 门户 502** | 属当前网络环境问题，换网络复核；不要据此断言站点永久不可用 |
| 8 | **学术诚信** | 概念构想、流程设计、系数口径与权重、核心论述由本人完成；AI 使用见 `prompts/` 留痕 |

## 7. 复现说明

```
cd bigdata-project4
python code/probe_sources.py
```

- 依赖：Python 3.13 标准库 + 系统 `curl`；**无第三方包、无 API key、无随机种子**
- 输出：`data/probe_results.json`（覆盖式，仅保留最后一次运行）
- 行为：每个源只请求 1 次，GET 最多读 500KB，OpenSanctions 仅发 HEAD；urllib 失败时自动用 curl 回退
- 已知不确定性：GDELT 可能被限流；政府站点 TLS 与网络策略随环境变化；重跑结果与本文件表格可能不同，以当次 JSON 为准

## 8. AI 使用边界

- AI 仅用于执行层：资料检索、数据源实抓、Python 脚本、图表与排版、Prompt 留痕整理；完整记录见 `prompts/2026-11-09至11-30.md`。
- 选题与题目细化、五维口径与权重、风险系数公式、验证方案、样例企业与报告核心论述由本人完成，AI 未代做。


## 9. 阶段 2 勘误（2026-11-09 复测，重要）

> 阶段 0 的结论基于「探测目标可达性」，阶段 2 真正接入数据时发现两处判断需要更正。原记录保留不改，此处追加更正，供报告「数据与来源」章节引用。

| # | 阶段 0 原结论 | 阶段 2 复测事实 | 影响 |
|---|---|---|---|
| 1 | 「World Bank LPI 站点 403 → 物流航运合规只能人工下载，D 级」 | **测的是 LPI 门户站点，不是标准 API**。标准 API 的 `LP.LPI.OVRL.XQ` / `LP.LPI.CUST.XQ` / `LP.LPI.INFR.XQ` / `LP.LPI.TIME.XQ` 均 HTTP 200，8 个目标国 2022 年数值齐全；`IS.SHP.GOOD.TU`（集装箱港口流量）也可用 | 物流航运合规由 **D → A**，已接入真实数据并计分 |
| 2 | 「OpenSanctions bulk 只做 HEAD 验证，字段待验证，需下载全量」 | 无需下载几十 MB 全量实体：`index.json`（约 2.1MB，503 个数据集）给出每个数据集的 `statistics_url` 与 `delta_url`；`statistics.json` 的 `targets.countries` 是官方按国统计值；`entities.delta.json` 是逐条 ADD/DEL/MOD 增量（JSON Lines，约 2.4KB） | 地缘政治合规由「待接入」→ **A**，且获得官方增量作为自动更新证据 |
| 3 | 「WGI 治理指标已从标准 API 下架」 | 复核 `PV/RL/CC/GE/VA/RQ.EST` 六项，均返回「指标不存在」，结论**成立** | 合同法务仍不可自动取法治指标，改用 `IC.FRM.DURS` 作制度摩擦代理 |
| 4 | 「GDELT 429 限流」 | 本轮 HEAD 复测仍 429，结论**成立** | 本轮未调用；正式版必须低频抓取 + 本地缓存 |

**更正后的自动更新分级**：A = World Bank 标准 API（含 LPI）、OpenSanctions statistics/delta、商务部公告页、WTO 数据集；B = 商务部 trb/fec（curl 回退）、GDELT（低频）；C = WTO API key 一次性注册；D = WGI 治理指标（人工 Excel）、LPI 门户站点（403，但已被标准 API 取代，不再需要）。

**另新增**：商务部贸易救济局首页可结构化抽出 70 条公告（编号 / 标题 / 日期 / 链接），使「快照 diff」有真实的变更对象；阶段 2 实抓共 0 错误。详见 `data/risk_sources_2026-11-09.json`、`data/CHANGELOG.md`。

## 10. 阶段 2b 追加：扩展观察层与在线实时校验（2026-11-09）

> 起因：8 国 × 5 维评分之外，地图上其余国家全灰，容易被误读为「没有数据 = 没有风险」；
> 同时需要让「自动更新」在课堂演示中可被当场验证。以下两项均为**真实请求**，不改动 40 行台账口径。

### 10.1 扩展观察层（线索，非评分）

| 项 | 事实 |
|---|---|
| 脚本 | `code/fetch_watchlist.py`（urllib 优先、curl 回退；只读、无推测值、无随机种子） |
| 源 | 与评分层同源的 OpenSanctions 三大清单官方 `statistics.json`；URL 与版本取自 `data/risk_sources_2026-11-09.json` |
| 覆盖 | UN 78 / OFAC SDN 195 / EU FSF 114 个统计口径地区，去重 **199**；本轮三次请求全部 HTTP 200 |
| 观察名单 | **24 个主权国家**：12 个高信号（三清单合计居前）+ 12 个常见出海市场，覆盖六大洲 |
| 落盘 | `data/watchlist_2026-11-09.json`（44 KB，含全量 199 条、24 国选中项、来源版本、许可、排除规则） |
| 口径 | 官方**按国目标数（计数）**；不归一化、不设权重、不算综合分、不进 40 行台账；0 = 三大清单无该国记录，≠ 无法律风险 |
| 许可 | CC BY-NC 4.0（OpenSanctions），限本课程非商业用途、须署名；仅落盘聚合计数，不含个人信息 |

**国家版图合规**：官方统计中有 `hk` / `mo` / `tw` 等条目，按国家标准不作为独立国家出现；
脚本在 `EXCLUDE_TERRITORY` 中整组排除并写入 `exclusions` 字段；`code/map_lib.py` 另断言
`data/world_compliant.json` 中不存在独立 Taiwan / Hong Kong / Macao 要素。
全量清单如实保留官方统计口径中的非主权地区/属地，但观察名单只选主权国家。

### 10.2 在线实时校验与刷新

| 项 | 事实 |
|---|---|
| 浏览器直连源 | World Bank 标准 API `IC.FRM.DURS` / `LP.LPI.OVRL.XQ`，8 国一次请求 |
| CORS 实测 | 响应头 `Access-Control-Allow-Origin: *`、`Access-Control-Allow-Methods: GET`（2026-11-09 本机 curl 实测） |
| 刷新动作 | 并行 2 个 GET → 显示 HTTP 状态 / 耗时 / 源 `lastupdated` / 返回记录数 / 与台账基准值的数值差异 |
| 快照 diff | `web/data/live-feed.json`（由 `build_map.py` 从真实 148 键快照写出）与页面内嵌快照逐键比对；`file://` 下不请求本地 JSON，降级为内嵌快照并如实标注 |
| 时间戳 | 初值 = 真实快照生成时间 `2026-11-09 14:39:40`（UTC+8）；刷新后改为本机当前时间并写入 localStorage，日志保留最近 6 条 |
| 事件验证 | 2 条真实公告历史重放：2026-10-08 巴西 3 条 → +42.9；2026-11-06 第 56/57 号 → 分数不变（变更检测的诚实负例） |
| 失败处理 | 网络不可达时如实显示「离线 · 本地快照」，**不伪造成功、不伪称实时数据变更** |

**实测**（`code/verify_map.py`，Edge headless 真实渲染）：刷新取得 2/2 个 HTTP 200；
`IC.FRM.DURS` 源 `lastupdated 2026-10-08`、返回 88 条、可比 7 国、与台账数值差异 0 项；
临时事件重放巴西 0 → 42.9，恢复基线回到台账 25.0。

### 10.3 明确不改动的东西

- `data/risk-score-ledger.xlsx` 的 40 行、min/max、方向、系数与权重**一律不动**；
- PDF 报告（10 页）口径不变，扩展观察层与刷新是网页端增量能力；
- 观察层数值与评分层分数不得相加、不得互相换算、不得混用色阶；
- 临时事件是**历史重放**，用于验证「事件 → 刷新 → 分数变化 → 时间戳」链路，不是实时新事件。

## 11. 阶段 7 追加：框架级「全球合规规则 / 事件索引」（2026-11-09）

**课堂依据**（第七周逐字稿，PDF 页序）：

- P21「你先得获取一个全球的、大致的这样一个法律数据库」「你只要关注主要的这个出口市场就行了」；
- P22「我这个项目是要求所有的这个东西的本地化……你可以调用其他的一些数据库，只要能满足它的功能就行了」；
- P23「不需要你了解所有的各个地方的法律，而是法律对你的业务造成的损失存在的风险」「评估法律变化 / 规则变化带来现有业务的风险」。

### 11.1 输入与输出（全部本地派生，无新增联网抓取）

| 项 | 内容 |
|---|---|
| 生成脚本 | `code/build_legal_rules.py` |
| 输入 | `data/risk_sources_*.json`（15 源实抓产物）、`data/watchlist_*.json`（3 次官方 statistics.json 实抓） |
| 输出 | `data/legal_rules.json`（76.8 KB，**111 条**） |
| 网页消费 | `code/build_web.py` 把索引内嵌进 `web/index.html`「⑤ 全球合规规则库」，可按类型 / 维度 / 国家 / 关键词筛选 |
| 小程序消费 | 关于页 ③-d 说明规则库范围与边界 |

### 11.2 条目构成（逐项可回溯到已落盘的真实抓取结果）

| 类型 | 条数 | 来源 | 备注 |
|---|---|---|---|
| 规则动态 · 公告 | 70 | 商务部贸易救济局首页结构化抽取 | 标题含 8 个目标国中文名时归入该国，否则归「全球 / 未分国」；**标题未带日期则留空并注明，不推测** |
| 清单 · 数据集 | 3 | OpenSanctions 官方 `index.json` | UN / OFAC SDN / EU FSF，含版本、`last_change`、覆盖国家数、目标数与实体数 |
| 清单 · 增量文件 | 1 | OpenSanctions 官方 `entities.delta.json` | 只保留聚合操作计数，不落盘实体标识 |
| 清单 · 按国线索 | 32 | OpenSanctions 官方 `statistics.json`（按国 `targets.countries`） | 8 个评分市场 + 24 个扩展观察国；计数线索，非 0–100 评分 |
| 指标 · 口径定义 | 5 | World Bank 标准 API 指标元数据 | 指标代码 / 中文名 / 单位 / 用途 / 源 `lastupdated` / 官方 URL |

### 11.3 真实性与合规边界（重要）

- **零编造**：不含任何法条全文、判例、当地语言法规、生造的生效日期或处罚事实；所有条目由已落盘实抓结果派生。
- **不是完整法条库**：按老师口述定位为「大致的、框架级」索引，只优先覆盖主要出口市场，并保留全球级数据集 / 指标口径。
- **不参与评分**：索引只用于检索与变化监测，0–100 分的唯一真源仍是 `data/risk-score-ledger.xlsx` 的 40 行；规则库条目不与分数相加、不互相换算。
- **零外链 / 零 key**：来源 URL 在网页上以**纯文本**给出（可复制到浏览器核验），不加载任何外部资源；所有语料与依赖本地内嵌，符合老师「所有东西本地化」。
- **企业输入不出本机**：业务描述关键词匹配在浏览器本地完成，不上传、不落盘；刷新只访问 World Bank keyless 公开 API，请求不含企业标识。
- **未覆盖维度 · 框架扩展位（7 项，如实列出、不填造数据）**：知识产权 / 技术出口管制、数字服务 / AI 出口管制、投资审查 / 海外资产管理、海外劳工 / 当地用工、环境保护、数据跨境 / 隐私、反海外腐败。老师口述 P22–P23 提到这些出海合规外延，本批未纳入 40 行评分。

### 11.4 自动更新与发布（P22）

`.github/workflows/auto-update.yml` 每日 UTC 01:00 或手动触发：实抓 → 快照 diff → **`build_legal_rules.py` 重建索引** → 重建台账 / 网页 / 地图 / 小程序数据 → `verify_web.py` + `verify_map.py` → 有变化才自动提交。
PDF 报告含本人手写的核心论述且需本机 Edge 打印，不进自动管道；小程序真机发布仍需微信审核，教学原型不声称已上线。上游业务数据无变化时，变更日志如实标注“无实质变化”，每日快照仅作为管道持续运行的记录，不伪造数据。

### 11.5 复现

```bash
python code/fetch_risk_sources.py && python code/fetch_watchlist.py \
  && python code/snapshot_pipeline.py && python code/build_legal_rules.py \
  && python code/build_web.py
```

## 12. 阶段 9 追加：选国依据的贸易规模数据（UN Comtrade，2026-11-09 实抓）

### 12.1 需求与实抓结果

按本人要求核实「选国依据」中当时未填列的出口额 / 份额数字，并授权「无法打开就找替代或去掉」。

| 源 | 请求 | 实测 | 处理 |
|---|---|---|---|
| 海关总署 `http://stats.customs.gov.cn/` | GET | **HTTP 412**（反爬页面，非 JSON / 非统计表） | 未取得数据；按授权改用 UN Comtrade，**不混用两套口径** |
| IMF DOTS `dataservices.imf.org` | DNS | 域名不可解析 | 未采用 |
| UN Comtrade 公开预览端点 `https://comtradeapi.un.org/public/v1/preview/C/A/HS` | GET（无需 key） | **HTTP 200 × 6**（3 年 × 多伙伴 + 3 次印度复查） | 采用；中间遇 429 已按官方提示退避重试 |

抓取脚本 `code/fetch_trade_partners.py`，汇总落盘 `data/trade_scope_2026-11-09.json`（8.5 KB）。
口径：`reporterCode=156`（中国）、`flowCode=X`（出口）、`cmdCode=TOTAL`、`classificationCode=H6`（HS）、
`freqCode=A`（年度）、`partner2Code=0`、`customsCode=C00`、`motCode=0`；数值取 `primaryValue`（USD, FOB）。
预览端点限制「单次仅 1 个 period」，故逐年分开请求；多伙伴用逗号列表。

### 12.2 数据（真实值，无估算）

中国出口总额：2023 **3,379,747,834,884** USD；2024 **3,576,543,293,842** USD；2025 **3,776,380,766,122** USD。
2025 年 7 个可得市场合计 **1,075,086,344,414** USD，占 **28.47%**；份额：美国 11.15%、越南 5.26%、
德国 3.13%、俄罗斯 2.74%、墨西哥 2.36%、阿联酋 1.93%、巴西 1.90%。完整 8 国 × 3 年明细见
`data/trade_scope_2026-11-09.json` 与网页「主要出口市场规模核实」表。

**印度（partnerCode=356）数据缺口（如实记录）**：2023 / 2024 / 2025 逐年单独请求均返回 HTTP 200 但
`count=0`（`data: []`）；`cmdCode=AG2`、不带 cmdCode、以及镜像口径（reporter=356 / flow=M / partner=156）
同样为 0 条。故印度份额留 **NA**，不填造数字；其入选是南亚代表市场与贸易救济事件高发的**定性依据**。

### 12.3 许可、引用与合规边界（课程「数据合规 15」）

- **引用**：`Source: UN Comtrade.`；来源入口 https://comtradeplus.un.org/ ，访问日期 2026-11-09。
- **许可**：数据版权归**联合国统计司（UNSD）**。按其 *Policy on use and re-dissemination* 与
  *Re-dissemination of data*：数据供内部使用，**不得整体再分发原始数据集**；但「在少量表格 / 图表 /
  可视化中发表有限量数据（印刷或数字平台，无论营利与否）」无需另行许可；免费可视化 / 分析应用豁免。
  本项目为课程非商业教学演示，仅引用 **8 国 × 3 年共 24 个汇总值**，属于 limited amounts 豁免范围。
- **落盘边界**：只保存派生汇总数值、请求 URL、HTTP 状态与缺口说明，**不落盘大批量 Comtrade 原始记录**；
  网页与报告中的表格均标注来源，不把原始数据集打包进 GitHub 仓库。
- **口径诚实**：API 返回 `isReported=false` / `isAggregate=true`，属 Comtrade 聚合口径，
  与中国海关直接上报口径可能不一致；2025 年度值可能随各国报送继续修订。这些数字**只用于说明选国依据**，
  **不进入 40 行评分、不参与归一化、不改变系数与权重**，也不作为精确贸易统计对外引用。

### 12.4 复现

```bash
python code/fetch_trade_partners.py   # 3 年 × 9 伙伴真实实抓 → data/trade_scope_*.json
python code/build_web.py              # 网页表格 + 选国依据引用
python code/build_report.py           # 报告 2.2 / 2.3 / [5] 引用同步
```


## 10. 阶段 3（2026-12-10）：v2.0 替换两个不可自动获取的指标

| 维度 | v1.0 指标 | v2.0 指标 | 获取方式 | 覆盖 | 许可 |
|---|---|---|---|---|---|
| 合同法务 | World Bank `IC.FRM.DURS`（开办企业天数，7/8） | World Bank WGI 法治指数 `GOV_WGI_RL.EST` | 标准 API 自动抓取 | 8/8 | CC BY 4.0 |
| 资本流动及结算 | World Bank FDI 净流入占 GDP 比重 | Chinn-Ito 资本账户开放度 KAOPEN（2023 版） | 每次运行从作者主页下载 `kaopen_*.xls`，失败时回退仓库内缓存文件并标注 | 8/8 | 学术公开数据集，引用 Chinn & Hiro Ito |

探测过但放弃的来源：IMF DataMapper（403）、IMF AREAER SDMX（不可达）、GDELT（429 限流）。因此合同法务、物流航运合规、资本流动及结算三个维度仍为年度数据。
v1.0 指标继续抓取并保留在原始数据中，作为对照口径，不参与 v2.0 计分。
