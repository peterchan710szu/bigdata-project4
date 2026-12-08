# 大数据分析 2026 秋 · 项目四工作仓库

**题目**：全球企业出海法律合规风险自动更新平台　|　**授课**：David Dai　|　**作者**：Zhugan（独立完成）
**交付物**：见下方「30 秒速览」与 5 类交付对照表；完整提交包为根目录 `全球企业出海法律合规风险自动更新平台_提交包.zip`（解压后按项目四 5 条交付内容分目录，另附过程佐证）。

## 30 秒速览（评审入口）

| 想看什么 | 直接点 |
|---|---|
| **10 页课程报告 PDF** | [report/bigdata-project4-report.pdf](report/bigdata-project4-report.pdf) |
| **本人 Word 最终排版版报告** | [report/最终排版报告_本人Word定稿.pdf](report/最终排版报告_本人Word定稿.pdf) |
| **平台主页**（输入公司/业务 → 5 维风险系数） | [**在线演示**](https://peterchan710szu.github.io/bigdata-project4/web/index.html) · [源文件](web/index.html) |
| **逐国填色世界地图** | [**在线地图**](https://peterchan710szu.github.io/bigdata-project4/web/map.html) · [源文件](web/map.html) |
| **完整提交包 zip** | [全球企业出海法律合规风险自动更新平台_提交包.zip](全球企业出海法律合规风险自动更新平台_提交包.zip) |
| **AI 留痕与承诺书** | [prompts/2026-11-09至11-30.md](prompts/2026-11-09至11-30.md) |
| **每日自动更新运行记录** | [GitHub Actions](https://github.com/peterchan710szu/bigdata-project4/actions) · [工作流配置](.github/workflows/auto-update.yml) |
| **5 类交付对照** | 见下一节表格 |

**工作量一眼看**：15 个数据源实抓（12 个 HTTP 200 / 11 个业务可用）· 111 条合规规则索引 ·
8 国 × 5 维 = 40 行评分台账（39 行真实分数）· 24 国观察层 · 148 键时间戳快照与逐键 diff ·
10 页 PDF（4 图 / 8 条参考文献）· 17 个脚本 · 5 份说明文档 · 5 页微信小程序 · 定稿 97 个文件 / 12.6 MB（每日自动更新另增快照与变更日志）。

> 按课程要求，**纸质 PDF 报告另交学校信箱**（10 页以内）；本仓库为电子过程材料（源代码、数据说明、Prompt 记录）与展示成果，供评审与复现。
> 另附本人 Word 最终排版版报告（含报告结构框线图），仅用于对照最终版式，不作为纸质提交件。

## 一句话看懂本项目

输入企业**或描述经营业务** + 目标市场 → 网页吐出 5 个风险维度分数、一张**逐国填色的世界地图**、逐格可复算的矩阵、
**合规处置清单（法务咨询 / 解决方案的执行层模板）**；底层是 **111 条框架级全球合规规则 / 事件索引**，可按类型 / 维度 / 国家 / 关键词检索。
数据管道按时间戳快照自动比对上游更新（本地刷新按钮 + 每日定时自动发布工作流），分数随真实新公告变化。
报告解释分数怎么算、拿 3 家公开知名企业试算；五段核心论述由本人手写完成。

## 最终交付（按项目四 5 条交付内容分类）

| 交付内容（指南项目四原文） | 仓库内工程产物 | zip 内交付目录 |
|---|---|---|
| 可自动更新中国企业全球营商风险的数据库 | `data/legal_rules.json`（111 条）、`data/risk-score-ledger.xlsx`（40 行）、`data/snapshots/`、`data/CHANGELOG.md`、`web/data/live-feed.json`、`.github/workflows/auto-update.yml` | `可自动更新的全球营商风险数据库/` |
| 各个风险维度的可视化地图 | `web/map.html`、`code/map_app.js`、`data/world_compliant.json` | `各风险维度的可视化地图/` |
| 用户交互界面：输入公司和业务信息 → 各维风险系数 | `web/index.html`（iframe 内嵌地图、业务描述输入、规则库、处置清单）、`miniprogram/`（5 页） | `用户交互界面/` |
| 用大数据量化工具把文本信息转化为风险系数 | `code/fetch_*.py`、`build_ledger.py`、`build_legal_rules.py`、`snapshot_pipeline.py`、`verify_*.py` | `文本信息量化为风险系数/` |
| 法律风险与法务咨询报告 | `report/bigdata-project4-report.pdf`（10 页，含本人手写的 5 段核心论述）、`report/report.html`、`05-样例企业端到端报告.md` | `法律风险与法务咨询报告/` |
| **过程佐证**（非 5 类交付内容） | 全量 `code/` `data/` `.github/`、`prompts/2026-11-09至11-30.md`（12 次留痕＋承诺书）；复现说明即包根 `README.md`；5 份说明文档按类别归入 5 类目录、每份只出现一次 | `过程留痕与复现/` |

> 过程草稿与探针文件未纳入本仓库；`data/map_src/`、`report/figs/` 为过程支撑材料。

## 提交包

根目录 `全球企业出海法律合规风险自动更新平台_提交包.zip` 为最终提交包：解压后按项目四 5 条交付内容分目录，
另设 `过程留痕与复现/` 存放源代码、原始数据与 Prompt 记录；包内每份文档只出现一次，不含历史清单、重复副本与缓存。
仓库内保留可复现的工程原件（`code/` `data/` `web/` `miniprogram/` `report/` `prompts/`），便于评审逐项核对。

> 提交包是快照：改动工程文件后，重跑 `python code/build_submission.py` 刷新。

## 目录结构

```
bigdata-project4/
├── 02-data-source-audit.md        15 源实抓结果、许可、勘误
├── 03-评分台账说明.md             xlsx 怎么用、一行分数怎么读
├── 04-口径与方向决策说明.md       归一化方向、可信度分级、AI 使用边界
├── 05-样例企业端到端报告.md       比亚迪 / SHEIN / 海尔智家
├── 06-地图合规与实现说明.md       示范作业调研、边界构造、校验
├── README.md                     本文件
├── code/
│   ├── probe_sources.py           阶段 0 数据源可用性探测
│   ├── fetch_indicators.py        阶段 1 World Bank 指标实抓
│   ├── fetch_risk_sources.py      阶段 2 五维数据统一抓取
│   ├── fetch_watchlist.py         阶段 2b 观察层全量按国计数实抓
│   ├── fetch_trade_partners.py    ★ 阶段 9 选国依据：UN Comtrade 三年出口额实抓（零编造）
│   ├── snapshot_pipeline.py       快照 + 逐键 diff + 历史重放
│   ├── build_legal_rules.py       ★ 框架级全球合规规则 / 事件索引（111 条，零编造）
│   ├── build_ledger.py            生成 xlsx 评分台账（唯一计算真源）
│   ├── build_web.py               生成主页 + 05 报告（含规则库 / 业务输入 / 处置清单）
│   ├── map_lib.py                 ★ 合规世界边界 + 数据载荷 + PDF 地图图
│   ├── map_app.js                 ★ 地图页交互脚本（图层 / 刷新 / 事件，独立可校验）
│   ├── build_map.py               ★ 生成 ECharts 逐国填色地图仪表盘
│   ├── build_miniprogram_data.py  生成小程序内嵌数据
│   ├── build_report.py            生成 4 图 + 10 页 PDF
│   ├── verify_web.py              主页数据一致性与 JS 运行时校验
│   └── verify_map.py              ★ 地图页 / 观察层 / 刷新链路端到端校验
├── data/
│   ├── risk-score-ledger.xlsx     ★ 7 表 / 40 行
│   ├── risk_sources_*.json        五维原始实抓数据
│   ├── watchlist_*.json           ★ 观察层 199 地区全量计数 + 24 国观察名单
│   ├── trade_scope_*.json         ★ 选国依据：UN Comtrade 8 国 × 3 年出口额 / 份额（仅汇总值 + 许可边界）
│   ├── legal_rules.json           ★ 框架级规则 / 事件索引 111 条（规则库唯一数据真源）
│   ├── world_compliant.json       ★ 合规世界边界（217 要素 / 32 国中文名）
│   ├── snapshots/ CHANGELOG.md change_log.json replay_evidence.json
│   └── map_src/                   边界原始素材与渲染校验截图
├── web/
│   ├── index.html                 ★ 平台主页
│   ├── map.html                   ★ 逐国填色世界地图（自包含，1.91 MB）
│   ├── data/live-feed.json        刷新用真实 148 键快照（HTTP 模式下逐键 diff）
│   └── assets/echarts.min.js      Apache-2.0，与示范作业 vendor 同源
├── miniprogram/                   5 页静态原生小程序（含 24 国扩展观察页）
├── report/                        PDF、可编辑 HTML、4 张图表
├── prompts/                       AI 使用留痕 + 原创性与 AI 使用承诺书模板
├── .github/workflows/
│   └── auto-update.yml            ★ GitHub Actions 每日定时自动发布（已启用）
└── 全球企业出海法律合规风险自动更新平台_提交包.zip   ★ 最终提交包（解压后按 5 类交付内容分目录）
```

## 复现

```bash
python code/fetch_risk_sources.py      # 五维数据实抓（需联网）
python code/fetch_watchlist.py         # 观察层三大清单全量按国计数（需联网）
python code/fetch_trade_partners.py    # 选国依据 UN Comtrade 三年出口额（需联网，429 自动退避）
python code/snapshot_pipeline.py       # 快照 + diff + 真实重放
python code/build_legal_rules.py       # 规则库：从已落盘实抓结果派生 111 条索引
python code/build_ledger.py            # 重建 xlsx 台账（关闭预览器后）
python code/build_web.py               # 主页 + 05 报告
python code/build_map.py               # 地图页 + live-feed.json（内嵌 ECharts 与合规边界）
python code/build_miniprogram_data.py  # 小程序数据
python code/build_report.py            # 10 页 PDF（含本人手写论述）
python code/verify_web.py              # 主页一致性 + JS 运行时校验
python code/verify_map.py              # 地图页 / 观察层 / 刷新链路 + Edge 真实交互
python code/build_submission.py        # 最后一步：重建最终提交包 zip（解压后按 5 类分目录）
```

> **刷新怎么验证**：打开 `web/map.html` → 点「刷新数据」（联网时会真实请求 2 个 World Bank
> keyless API 并显示 HTTP 状态、源 `lastupdated`、与台账的数值差异；离线则如实标注）
> → 点「临时事件验证」注入 2026-10-08 巴西真实公告，可当场看到分数跳变与「上次更新时间」变化
> → 点「恢复台账基线」还原 40 行分数。完整链路见 `06` 第 3.6 节。

> **自动发布怎么验证**：`.github/workflows/auto-update.yml` 已在 GitHub Actions 启用，每日 UTC 01:00（北京 09:00）定时运行（GitHub 定时触发通常有延迟，实际运行约在北京时间 10:00-11:30，以 Actions 运行记录为准），也可在 Actions 页手动触发，
> 依次执行实抓 → 快照 diff → 重建规则库 / 台账 / 网页 / 地图 / 小程序数据 → `verify_web.py` + `verify_map.py`
> → **有变化才自动 commit 并 push**，仓库内容与在线演示随之更新，`CHANGELOG.md` 与 `data/snapshots/` 留完整痕迹。
> 运行记录见仓库 Actions 页；上游业务数据无实质变化时，变更日志如实标注“无实质变化”，每日仍保留时间戳快照，用于证明管道持续运行。
> 边界：PDF 含本人手写的 5 段核心论述且需本机 Edge 打印，**不进自动管道**；
> 选国依据的 UN Comtrade **年度值**为低频数据，仅在手动触发或本地复现时重抓（避免每日触发公开端点配额），
> 网页重建使用仓库中已落盘的 `data/trade_scope_*.json`；小程序内嵌数据随管道更新，
> 但真机发布仍需微信开发者工具上传审核，教学原型不声称已上线；上游业务数据无变化时，变更日志如实标注“无实质变化”，每日快照仅作为管道持续运行的记录，不伪造数据。

依赖：Python 标准库 + 系统 curl + `openpyxl` / `matplotlib` / `Pillow` + 本机 Microsoft Edge；**无需任何 API key**。
所有网页自包含、数据内嵌，`file://` 双击或在线演示链接均可打开，无需服务器或 API key。

## 最终成果速览

| 项 | 结果 |
|---|---|
| 世界地图 | **ECharts 逐国填色 choropleth**（对齐老师示范作业）：双地图对比 / 统一色阶 / 点击联动雷达与复算 / 8 国排行榜 / 真实公告重放趋势 / 数据说明弹层 / 异常提示条 / 页脚边界声明 |
| 扩展观察层 | 8 国之外 **24 国**官方清单计数线索（199 个统计地区中选取），分段色阶、4 个清单指标左右对比；**非评分、不进台账**；评分层下金边提示，NA 格列出替代线索 |
| 边界合规 | 中国大陆、台湾省、港澳、南海诸岛与九段线 = 阿里云 DataV.GeoAtlas（源自高德，白名单）；其余国家轮廓仅作示意；hk/mo/tw 统计条目整组排除；零 key、零外链、零境外瓦片 |
| 台账 | 8 国 × 5 维 = 40 行，**39 行有真实分数**，1 个 NA（阿联酋 × 合同法务） |
| 自动更新 | 148 键快照 + 逐键 diff + 官方 delta；**刷新按钮＋上次更新时间＋刷新日志**（在线校验 2 个 World Bank keyless API）；2026-10-08 巴西 3 条反倾销公告 → 分数 +42.9（真实重放，可点按钮当场重放） |
| 全球合规规则库 | `data/legal_rules.json` **111 条**框架级规则 / 事件索引（70 条商务部公告 + 36 条清单条目 + 5 条指标口径），覆盖 8 评分市场 + 24 观察国 + 全球级数据集；可按类型 / 维度 / 国家 / 关键词筛选；**不是完整法条库、零编造**，URL 以纯文本给出保持零外链 |
| 业务描述输入 | 「公司名或描述业务即可感知各国风险」：确定性关键词规则表调整关注优先级（浏览器本地匹配），**不改分数 / 方向 / 权重**；关注提示随之切换，分数不变 |
| 合规处置清单 | 按 5 维 × 3 档的流程性动作（监测源 / 核验动作 / 触发阈值 / 复核频率 / 责任角色），网页与 `05` 报告同源；**非法律意见**，具体咨询意见由本人或执业律师撰写 |
| 自动发布 | [`.github/workflows/auto-update.yml`](.github/workflows/auto-update.yml) 已启用 GitHub Actions：每日定时实抓 → diff → 重建 → 校验 → 自动提交（运行记录见 Actions 页）；本地刷新按钮为手动演示 |
| 样例企业 | 比亚迪 30.8 / SHEIN 30.6 / 海尔智家 24.8（5 维等权） |
| PDF | **10 页**；含世界地图 + 热力图合成图、企业、方向敏感性、公告重放 4 图（均已补编号图注）；八章结构含「研究目标」「结论与建议」要件、8 条规范参考文献；本人手写 5 段核心论述 |
| 验证证据 | 台账 40 行可逐格复算、148 键快照逐键 diff、真实公告按日重放、`code/verify_web.py` / `verify_map.py` 两份校验脚本 |


## AI 使用说明

- **工具**：WorkBuddy（Tencent Hunyuan Hy），2026-11-09。
- **使用范围**：资料检索、数据源实抓、Python 代码、网页 / 小程序 / 地图生成、图表、PDF 排版、Prompt 留痕整理。
- **未使用 AI 的部分**：选题与题目细化、五维口径与权重定稿、风险系数公式、流程设计、验证方案、报告核心论述；人工核验。
- **完整留痕**：`prompts/2026-11-09至11-30.md`（记录工具 / 日期 / 用途 / 关键提示词 / 核验方式 / 未用 AI 部分）与文末《原创性与 AI 使用承诺书》；报告第八章另有 AI 使用声明与参考文献。

## 提交说明

纸质 10 页 PDF 报告按课程要求提交至学校信箱；本仓库为电子过程材料与展示成果
（README、源代码、数据说明、Prompt 记录、网页与地图、最终提交包 zip），供评审与复现。
根目录 `README.md` 为 GitHub 入口，`data/` 与 `web/assets/` 是网页刷新与 ECharts 的相对依赖资源。
