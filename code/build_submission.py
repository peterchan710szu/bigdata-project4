"""按项目四「交付内容」5 项分类生成「提交材料/」提交包（不使用序号）。

分类依据：课程《项目指南与评分规则》项目四「交付内容」原文 5 条。
本人拍板：按这 5 条交付内容分目录，不再使用 01–10 提交序号。

设计取舍（务必保留，避免以后误改）：
1. 原工程文件名一律不动。README.md / app.json / project.config.json /
   .github/workflows/ 是 GitHub 与微信小程序的约定名；code/ 与 data/
   是复现链的输入，改名会让 build_*.py 全部失效。
2. 提交包按 5 类重组：每类目录放该类可直接评阅的产物；另设
   「过程留痕与复现」放不属于 5 类、但评分标准点名要交的佐证
   （源代码 / Prompt 记录 / Markdown 文档 / 复现说明）。
   同一文档在类别目录内用语义名副本、在佐证目录内保留工程原名，
   两份内容一致。
3. 两个网页移到不同类别目录后，只改写 5 处相对链接/路径文本；
   数据载荷（window.MD / const D）与工程原件一致，见 rewrite_html_links。
4. 提交包每次**全量重建**：目录内每份文档只出现一次，不含历史清单副本、
   重复文档副本、__pycache__ 等过程残留。只有本轮最终要交出去的内容。
5. 报告五段核心论述已由本人手写录入 code/build_report.py 的 ESSAYS；改动工程文件后
   必须重跑本脚本刷新提交包与 zip。

复现：python code/build_submission.py
"""
from __future__ import annotations

import hashlib
import re
import shutil
import zipfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "提交材料"

# 5 类交付内容（目录名即类别，不带任何序号）
C_DB = "可自动更新的全球营商风险数据库"
C_MAP = "各风险维度的可视化地图"
C_UI = "用户交互界面"
C_QUANT = "文本信息量化为风险系数"
C_REPORT = "法律风险与法务咨询报告"
C_AUX = "过程留痕与复现"          # 评分佐证，不属于 5 类交付内容
CATEGORIES = [C_DB, C_MAP, C_UI, C_QUANT, C_REPORT]

DELIVERABLES = [
    (C_DB, "可自动更新中国企业全球营商风险的数据库。"),
    (C_MAP, "各个风险维度的可视化地图。"),
    (C_UI, "用户交互界面：通过输入公司和业务信息输出各个风险维度的风险系数。"),
    (C_QUANT, "使用大数据量化工具把文本信息转化为风险系数的数值。"),
    (C_REPORT, "根据风险评估，给出该公司全球（或指定市场）法律风险与法务咨询的报告。"),
]

# （类别, 包内相对文件名, 工程来源, 类型）
ITEMS = [
    (C_DB, "数据库与自动更新说明.md", None, "doc:db"),
    (C_DB, "legal_rules.json", "data/legal_rules.json", "file"),
    (C_DB, "risk-score-ledger.xlsx", "data/risk-score-ledger.xlsx", "file"),
    (C_DB, "live-feed.json", "web/data/live-feed.json", "file"),
    (C_DB, "CHANGELOG.md", "data/CHANGELOG.md", "file"),
    (C_DB, "change_log.json", "data/change_log.json", "file"),
    (C_DB, "replay_evidence.json", "data/replay_evidence.json", "file"),
    (C_DB, "watchlist_2026-11-09.json", "data/watchlist_2026-11-09.json", "file"),
    (C_DB, "trade_scope_2026-11-09.json", "data/trade_scope_2026-11-09.json", "file"),
    (C_DB, "数据源审计.md", "02-data-source-audit.md", "file"),
    (C_DB, "snapshots", "data/snapshots", "dir"),

    (C_MAP, "map.html", "web/map.html", "html"),
    (C_MAP, "map_app.js", "code/map_app.js", "file"),
    (C_MAP, "world_compliant.json", "data/world_compliant.json", "file"),
    (C_MAP, "地图合规与实现说明.md", "06-地图合规与实现说明.md", "file"),

    (C_UI, "index.html", "web/index.html", "html"),
    (C_UI, "miniprogram", "miniprogram", "dir"),
    (C_UI, "界面与交互说明.md", None, "doc:ui"),

    (C_QUANT, "文本量化链路说明.md", None, "doc:quant"),
    (C_QUANT, "口径与方向决策说明.md", "04-口径与方向决策说明.md", "file"),
    (C_QUANT, "评分台账说明.md", "03-评分台账说明.md", "file"),
    (C_QUANT, "量化脚本", None, "scripts"),
    (C_QUANT, "校验脚本", None, "verify"),

    (C_REPORT, "bigdata-project4-report.pdf", "report/bigdata-project4-report.pdf", "file"),
    (C_REPORT, "report.html", "report/report.html", "file"),
    (C_REPORT, "样例企业端到端报告.md", "05-样例企业端到端报告.md", "file"),

    (C_AUX, "prompts-2026-11-09至11-30.md", "prompts/2026-11-09至11-30.md", "file"),
    (C_AUX, "源代码与原始数据", None, "bundle"),
]

QUANT_SCRIPTS = [
    "build_ledger.py", "build_legal_rules.py", "build_miniprogram_data.py",
    "fetch_indicators.py", "fetch_risk_sources.py", "fetch_trade_partners.py",
    "fetch_watchlist.py", "snapshot_pipeline.py",
]
VERIFY_SCRIPTS = ["verify_web.py", "verify_map.py"]

P_UI = Path(C_UI) / "index.html"
P_MAP = Path(C_MAP) / "map.html"
MAP_REL = f"../{C_MAP}/map.html"
UI_REL = f"../{C_UI}/index.html"
FEED_REL = "../data/live-feed.json"

# 与工程原件必须一致的关键产物
KEY_HASH = [
    (f"{C_REPORT}/bigdata-project4-report.pdf", "report/bigdata-project4-report.pdf"),
    (f"{C_REPORT}/report.html", "report/report.html"),
    (f"{C_DB}/risk-score-ledger.xlsx", "data/risk-score-ledger.xlsx"),
    (f"{C_DB}/legal_rules.json", "data/legal_rules.json"),
    (f"{C_DB}/live-feed.json", "web/data/live-feed.json"),
    (f"{C_MAP}/map_app.js", "code/map_app.js"),
    (f"{C_MAP}/world_compliant.json", "data/world_compliant.json"),
    (f"{C_AUX}/prompts-2026-11-09至11-30.md", "prompts/2026-11-09至11-30.md"),
    (f"{C_REPORT}/样例企业端到端报告.md", "05-样例企业端到端报告.md"),
]


DB_DOC = """# 可自动更新的中国企业全球营商风险数据库 · 说明

> 对应项目四交付内容第 1 条：「可自动更新中国企业全球营商风险的数据库」。
> 本目录是该条交付内容的**可直接评阅副本**；完整工程真源见
> `../过程留痕与复现/源代码与原始数据/data/`，两者内容一致。

## 一、库里有什么

| 文件 | 内容 | 规模 / 口径 |
|---|---|---|
| `legal_rules.json` | 全球合规规则 / 事件框架级索引 | **111 条**＝70 条商务部贸易救济公告 + 36 条官方清单条目 + 5 条指标口径说明 |
| `risk-score-ledger.xlsx` | **唯一评分真源**，7 个工作表 | 8 国 × 5 维 = **40 行**，39 行真实分数 + 1 个 NA（阿联酋 × 合同法务） |
| `snapshots/` | 带时间戳的键值快照 | **148 键**，逐键 diff 后写入 `CHANGELOG.md` / `change_log.json` |
| `live-feed.json` | 网页刷新按钮与「上次更新时间」的数据源 | 由 `build_map.py` 从真实实抓结果生成 |
| `watchlist_2026-11-09.json` | 扩展观察层 | OpenSanctions 官方 `statistics.json` 按国计数，**199 个地区全量**，其中 **24 国观察名单**（计数线索，非评分） |
| `trade_scope_2026-11-09.json` | 选国依据 | UN Comtrade 中国→8 国 2023/2024/2025 出口额；2025 中国出口总额 3.7764 万亿美元，7 个可得市场合计 28.47%；印度 `count=0` 如实留 NA |
| `replay_evidence.json` | 真实公告按日重放证据 | 2026-10-08 巴西 3 条反倾销公告 → 该国分数 **+42.9** |
| `数据源审计.md` | 15 个源的可得性审计与数据字典 | **12 个 HTTP 200 / 11 个业务可用**；GDELT 429、WGI 下架、海关总署 HTTP 412、IMF DOTS 域名不可解析均如实记录 |

> 边界：这是**框架级规则 / 事件索引 + 量化台账**，不是完整法条库；未取得的源不编造、不以 0 填充。
> NA ≠ 0 分；分数是同批 8 国的相对排序，不构成法律意见。

## 二、怎么「自动更新」

1. **每日定时**：`.github/workflows/auto-update.yml`（见 `../过程留痕与复现/源代码与原始数据/.github/workflows/`）
   依次实抓公开源 → 148 键快照逐键 diff → 写 CHANGELOG 与官方 delta → 重建台账 / 网页 / 小程序数据 → 跑校验 → 自动提交。
2. **当场可验证**：打开 `../各风险维度的可视化地图/map.html` → 点「刷新数据」
   （联网时真实请求 2 个 World Bank keyless API，显示 HTTP 状态、源 `lastupdated`、与台账的数值差异；
   离线则如实标注，不伪造成功）；「上次更新时间」与刷新日志同步更新。
   → 点「临时事件验证」注入真实公告做历史重放，当场看到分数跳变。
3. **口径不变**：刷新只更新数据快照与时间戳，**不改** 5 维口径、归一化方向、系数与权重；
   这些属于本人定稿的创造性过程，AI 未代做。

## 三、可核验的一致性

网页、地图、小程序、xlsx 四端 40 行分数**零差异**；24 国观察层三端一致；
规则库 111 条与源数据一致；UN Comtrade 8 国份额网页 ↔ 落盘一致。
校验脚本见 `../文本信息量化为风险系数/校验脚本/`。
"""


UI_DOC = """# 用户交互界面 · 说明

> 对应项目四交付内容第 3 条：「用户交互界面：通过输入公司和业务信息输出各个风险维度的风险系数」。

## 一、两个界面

| 界面 | 入口 | 覆盖 |
|---|---|---|
| 平台主页（网页） | `index.html`（零外链，双击即可离线打开） | 输入公司 / 业务信息 → 五维风险系数、逐格复算、规则库、处置清单、选国依据、自动更新与合规说明 |
| 微信小程序 | `miniprogram/`（5 页：index / detail / firms / watch / about） | 同一批 40 行分数 + 24 国观察层 + 快照时间 + 本地化 / 自动发布说明 |

## 二、输入如何生效（确定性规则，不是大模型猜测）

1. 企业下拉：比亚迪、SHEIN、海尔智家（公开知名企业，非虚构脱敏样本）。
2. 经营内容输入框：命中预置的确定性关键词规则表 → **调整关注优先级与阅读次序**，
   输出对应国家 / 维度的提示与合规处置清单。
3. **不改分数、不改归一化方向、不改系数与权重**：输入只影响"先看哪里"，
   40 行分数始终来自 `../可自动更新的全球营商风险数据库/risk-score-ledger.xlsx`。
   口径设计属本人定稿的创造性过程，UI 不越权代做。
4. 输出：5 个维度（贸易合规 / 地缘政治合规 / 合同法务 / 物流航运合规 / 资本流动及结算）
   的 0–100 分、逐格复算过程、5 维 × 3 档合规处置清单（流程性动作，非法律意见）。

## 三、本地化与合规边界

语料、规则索引、ECharts、合规边界 GeoJSON、台账全部本地内嵌；
企业输入**不出本机**；零外链、零 API key、零云端大模型、零境外瓦片。
中国大陆、台湾省、香港、澳门、南海诸岛与九段线采用阿里云 DataV.GeoAtlas
（课程白名单，边界源自高德），按国家标准画法绘制；其余国家轮廓仅作地理示意。

## 四、课堂演示顺序

双击 `index.html` → 选企业 + 输入业务描述 → 看五维系数与处置清单 →
页内 iframe 世界地图点任一国家看联动 → 在地图页点「刷新数据」看
HTTP 状态 / 「上次更新时间」→ 点「临时事件验证」看巴西公告重放分数跳变。
"""


QUANT_DOC = """# 文本信息 → 风险系数：量化链路说明

> 对应项目四交付内容第 4 条：「使用大数据量化工具把文本信息转化为风险系数的数值」。
> 口径与权重由本人定稿；本文件只说明已实现的执行链路，不代替本人的方法论述。

## 一、文本从哪来（真实实抓，不编造）

15 个公开源实抓，**12 个 HTTP 200、11 个业务可用**：商务部贸易救济局 29,283 bytes
中文首页语料 + **70 条结构化公告**（编号 / 标题 / 日期 / 链接）、OpenSanctions
`index.json` 与 3 个数据集 `statistics.json` 及官方 delta、OFAC、World Bank
8 个真实指标、WGI / LPI 口径核查、UN Comtrade 出口额、GDELT（429 限流，不入主数据）等。
失败与下架的源（GDELT 429、WGI 下架、海关总署 HTTP 412、IMF DOTS 域名不可解析）
如实记录于 `../可自动更新的全球营商风险数据库/数据源审计.md`。

## 二、文本如何变成数值

1. **命中**：中文公告标题 / 清单条目按国名与实体名做确定性命中，得到按国、按维度的事件计数与原始指标值。
2. **归一化**：`score = clamp((x - min) / (max - min), 0, 1) × 100`；
   负向维度取 `1 - norm`。5 维中 **4 个正向 + 物流航运负向**，方向定稿见 `口径与方向决策说明.md`。
3. **落表**：8 国（USA / DEU / VNM / IND / BRA / ARE / MEX / RUS）× 5 维 = **40 行** 0–100 分，
   写入 `risk-score-ledger.xlsx`（唯一评分真源）；1 个 NA 如实留空，**NA ≠ 0**。
4. **分发**：同一批分数由 `build_web.py` / `build_map.py` / `build_miniprogram_data.py`
   写入网页、地图、小程序，四端**零差异**。
5. **事件增量**：水平分是暴露基线，公告 delta 是风险事件；148 键快照逐键 diff，
   真实公告按日重放（2026-10-08 巴西 3 条反倾销公告 → **+42.9**），证据在 `replay_evidence.json`。

> 0–100 分越高 = 本批 8 国相对越不利；是**相对排序**而非绝对概率，不构成法律意见。

## 三、脚本与验证

| 环节 | 脚本（本目录内） |
|---|---|
| 实抓 | `量化脚本/fetch_risk_sources.py`、`fetch_watchlist.py`、`fetch_indicators.py`、`fetch_trade_partners.py` |
| 派生 | `量化脚本/build_legal_rules.py`（111 条）、`snapshot_pipeline.py`（快照 + diff + 重放） |
| 落表 | `量化脚本/build_ledger.py`（xlsx 7 表）、`build_miniprogram_data.py` |
| 校验 | `校验脚本/verify_web.py`（主页一致性 + JS 运行时）、`verify_map.py`（地图 / 观察层 / 刷新链路 + Edge 真实交互） |

已通过：40 行分数四端零差异、规则库 111 条与源一致、24 国观察层三端一致、
UN Comtrade 8 国份额网页 ↔ 落盘一致、Edge headless 真实渲染。
"""


TEXT_DOCS = {"doc:db": DB_DOC, "doc:ui": UI_DOC, "doc:quant": QUANT_DOC}


def copy_file(src: Path, dst: Path) -> int:
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    return dst.stat().st_size


def copy_dir(src: Path, dst: Path) -> int:
    shutil.copytree(src, dst, dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".risk-score-ledger.ref"))
    return sum(p.stat().st_size for p in dst.rglob("*") if p.is_file())


ZIP_NAME = "全球企业出海法律合规风险自动更新平台_提交包.zip"


def build_zip() -> Path:
    """把提交包打成单个 zip：解压即得 `提交材料/`，可直接提交。"""
    zp = ROOT / ZIP_NAME
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for p in sorted(OUT.rglob("*")):
            if p.is_file():
                z.write(p, str(Path("提交材料") / p.relative_to(OUT)))
    return zp


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def reset_out() -> None:
    """全量重建：清掉上一版目录，包内不留任何历史清单 / 重复副本 / 缓存。"""
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)


def rewrite_html_links() -> dict:
    """只改 5 处相对路径，数据载荷与工程原件保持一致。"""
    p3, p4 = OUT / P_UI, OUT / P_MAP
    s3 = p3.read_text(encoding="utf-8")
    s4 = p4.read_text(encoding="utf-8")

    # 主页 → 地图（iframe + 新窗口链接）
    s3 = s3.replace('src="map.html?embed=1"', f'src="{MAP_REL}?embed=1"')
    s3 = s3.replace('href="map.html"', f'href="{MAP_REL}"')
    # 地图 → 主页（返回按钮）
    s4 = s4.replace('href="index.html"', f'href="{UI_REL}"')
    # 地图 → 刷新数据（相对到提交包根 data/）
    s4 = s4.replace("fetch('data/live-feed.json?t='", f"fetch('{FEED_REL}?t='")
    s4 = s4.replace("<code>web/data/live-feed.json</code>", f"<code>{FEED_REL}</code>")

    p3.write_text(s3, encoding="utf-8")
    p4.write_text(s4, encoding="utf-8")

    src3 = (ROOT / "web/index.html").read_text(encoding="utf-8")
    src4 = (ROOT / "web/map.html").read_text(encoding="utf-8")
    expect3 = src3.replace('src="map.html?embed=1"', f'src="{MAP_REL}?embed=1"') \
                  .replace('href="map.html"', f'href="{MAP_REL}"')
    expect4 = src4.replace('href="index.html"', f'href="{UI_REL}"') \
                  .replace("fetch('data/live-feed.json?t='", f"fetch('{FEED_REL}?t='") \
                  .replace("<code>web/data/live-feed.json</code>", f"<code>{FEED_REL}</code>")
    assert s3 == expect3, "主页出现了预期之外的改写"
    assert s4 == expect4, "地图出现了预期之外的改写"
    assert re.search(r"const D = (\{.*?\});\nconst CM", s3, re.S).group(1) == \
           re.search(r"const D = (\{.*?\});\nconst CM", src3, re.S).group(1), "主页数据载荷被改动"
    assert re.search(r"<script>window\.MD = (\{.*?\});</script>", s4, re.S).group(1) == \
           re.search(r"<script>window\.MD = (\{.*?\});</script>", src4, re.S).group(1), "地图数据载荷被改动"
    return {"主页改写": 2, "地图改写": 3, "数据载荷": "与原件一致"}


def build_root_readme() -> str:
    return f"""# 项目四 · 提交材料（全球企业出海法律合规风险自动更新平台）

深圳大学《大数据分析》2026 秋季 · 戴谢尔老师 · 项目四　|　Zhugan（独立完成）

本目录按项目四「交付内容」5 条分目录组织：

| 交付内容 | 目录 |
|---|---|
| 可自动更新中国企业全球营商风险的数据库 | `{C_DB}/` |
| 各个风险维度的可视化地图 | `{C_MAP}/` |
| 用户交互界面（输入公司和业务信息 → 各维度风险系数） | `{C_UI}/` |
| 用大数据量化工具把文本信息转化为风险系数 | `{C_QUANT}/` |
| 法律风险与法务咨询报告 | `{C_REPORT}/` |

`{C_AUX}/` 存放源代码、原始数据、AI Prompt 记录与说明文档，不属于 5 类交付内容。

- **纸质报告** → `{C_REPORT}/bigdata-project4-report.pdf`（10 页以内，打印提交至学校信箱）。
- **网页展示** → 双击 `{C_UI}/index.html`（零外链，可离线打开）或 `{C_MAP}/map.html`。
- **网页依赖** → 根 `data/live-feed.json` 与 `assets/echarts.min.js` 为刷新与 ECharts 的相对资源。

## AI 使用说明

工具：WorkBuddy（Tencent Hunyuan Hy），2026-11-09。AI 用于资料检索、数据源实抓、Python 代码、
网页 / 小程序 / 地图生成、图表、PDF 排版与 Prompt 留痕整理；选题与题目细化、五维口径与权重定稿、
风险系数公式、流程设计、验证方案、报告核心论述及人工核验由本人完成。
完整留痕见 `{C_AUX}/prompts-2026-11-09至11-30.md`，报告第八章另有 AI 使用声明与参考文献。

> 本目录为提交快照。工程内改动文件后，重跑 `python code/build_submission.py` 刷新。
"""


def main() -> None:
    reset_out()
    sizes: dict[str, int] = {}

    for cat, dst, src, kind in ITEMS:
        target = OUT / cat / dst
        if kind == "file" or kind == "html":
            sizes[f"{cat}/{dst}"] = copy_file(ROOT / src, target)
        elif kind == "dir":
            sizes[f"{cat}/{dst}"] = copy_dir(ROOT / src, target)
        elif kind.startswith("doc:"):
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(TEXT_DOCS[kind], encoding="utf-8")
            sizes[f"{cat}/{dst}"] = target.stat().st_size
        elif kind == "scripts":
            sizes[f"{cat}/{dst}"] = sum(
                copy_file(ROOT / "code" / s, target / s) for s in QUANT_SCRIPTS)
        elif kind == "verify":
            sizes[f"{cat}/{dst}"] = sum(
                copy_file(ROOT / "code" / s, target / s) for s in VERIFY_SCRIPTS)
        elif kind == "docs":
            sizes[f"{cat}/{dst}"] = sum(
                copy_file(p, target / p.name) for p in sorted(ROOT.glob("0[2-6]-*.md")))
        elif kind == "bundle":
            sizes[f"{cat}/{dst}"] = sum(
                copy_dir(ROOT / sub, target / sub) for sub in ("code", "data", ".github"))

    # 网页相对依赖资源（保持在包根，相对路径才能解析）
    copy_dir(ROOT / "web/data", OUT / "data")
    copy_dir(ROOT / "web/assets", OUT / "assets")

    checks = rewrite_html_links()

    hashes = {dst: sha256(OUT / dst)[:12] for dst, _ in KEY_HASH}
    for dst, src in KEY_HASH:
        assert sha256(OUT / dst) == sha256(ROOT / src), f"副本与工程原件不一致：{dst}"

    (OUT / "README.md").write_text(build_root_readme(), encoding="utf-8")

    # 核对：5 类齐备、无序号残留、链接目标存在、依赖资源存在
    for cat in CATEGORIES + [C_AUX]:
        d = OUT / cat
        assert d.is_dir() and any(p.is_file() for p in d.rglob("*")), f"空类别目录：{cat}"
    leftovers = [p.name for p in OUT.iterdir() if re.match(r"^(0\d|10)_", p.name)]
    assert not leftovers, f"仍有序号残留：{leftovers}"
    s3 = (OUT / P_UI).read_text(encoding="utf-8")
    s4 = (OUT / P_MAP).read_text(encoding="utf-8")
    assert f'src="{MAP_REL}?embed=1"' in s3 and f'href="{MAP_REL}"' in s3
    assert f'href="{UI_REL}"' in s4 and f"fetch('{FEED_REL}?t='" in s4
    assert (OUT / C_MAP / "map.html").is_file() and (OUT / C_UI / "index.html").is_file()
    assert (OUT / "data/live-feed.json").is_file() and (OUT / "assets/echarts.min.js").is_file()

    # 核对：没有历史清单 / 重复文档 / 序号文档 / 缓存残留
    for n in ("数据源审计.md", "评分台账说明.md", "口径与方向决策说明.md",
              "样例企业端到端报告.md", "地图合规与实现说明.md"):
        assert len(list(OUT.rglob(n))) == 1, f"文档重复或缺失：{n}"
    for pat in ("0[2-6]-*.md", "最终交付清单.md", "README_复现说明.md",
                "说明文档集", "__pycache__", "*.pyc"):
        assert not list(OUT.rglob(pat)), f"历史/重复残留：{pat}"

    total = sum(p.stat().st_size for p in OUT.rglob("*") if p.is_file())
    zp = build_zip()
    print(f"提交包：{total:,} bytes · 5 类交付内容 + 1 类过程佐证 · 无重复 / 无历史副本")
    print(f"核对：{checks} · 与工程原件一致 {len(hashes)} 项")
    print(f"最终交付（单个文件）：{zp.name} · {zp.stat().st_size:,} bytes")
    print("提示：改动工程文件后重跑本脚本，即可刷新提交包与 zip。")


if __name__ == "__main__":
    main()

# 注（2026-12-10）：本脚本生成的是 2026-11-30 已提交给老师的 v1.0 提交包。
# 提交后工程已按课堂二次说明升级为 v2.0（见 code/scoring_model.py、code/build_knowledge_base.py），
# 已提交的提交包与报告保持提交时原样，不再用本脚本重新生成；本脚本内的说明文字对应 v1.0。
