# -*- coding: utf-8 -*-
"""
阶段 3 · 生成静态网站 web/index.html 与 05-样例企业端到端报告.md

设计要点
- 唯一数据真源：data/risk-score-ledger.xlsx「10 评分台账」40 行（阶段 2 产物）。
  网页所有分数、原始值、min/max、方向、来源、许可均直接来自台账，
  因此「网页数字 = 台账数字」天然一致，可逐格手工复算。
- 元数据/证据：data/risk_sources_*.json、replay_evidence.json、change_log.json、CHANGELOG.md。
- 纯 Python 生成、纯原生 HTML/CSS/JS，零外部依赖、零 CDN、零 fetch：
  数据内嵌，file:// 直接双击可开，GitHub Pages 亦可开。
- 「各风险维度可视化」用 ECharts 逐国填色世界地图（web/map.html，
  双地图对比 / 统一色阶 / 点击联动 / 排行榜 / 数据说明 / 页脚边界声明），本页以 iframe 内嵌；
  中国大陆、台湾省、港澳、南海诸岛与九段线采用阿里云 DataV.GeoAtlas（源自高德，白名单）合规边界，
  其余国家轮廓仅作地理示意；不使用境外瓦片服务、不内置任何 API key，见 06-地图合规与实现说明.md。
  8 国 × 5 维矩阵热力图保留作可逐格复算的视图。
- 不编造企业法律事实：企业信息为公开常识级描述，仅用于口径演示；
  建议文本由分数机械映射，不构成法律意见。

课堂口述（第七周逐字稿 P20–P25）已落地的功能：
  P21 输入公司名「或描述它的业务」即可感知各国风险 → 经营范围关键词 → 维度关注优先级（只调阅读顺序，不改分数 / 权重）
  P21 「先得获取一个全球的、大致的法律数据库」 → data/legal_rules.json 框架级规则 / 事件索引（111 条，零编造）
  P24 「根据风险评估提供法务咨询 / 解决方案」 → 按 5 维 × 3 档的合规处置清单（流程性动作，非法律结论）
  P22 「所有东西本地化」「实时更新 / 自动发布」 → 本地内嵌 + 刷新校验 + GitHub Actions 定时管道（见 README）
  P23 风险 = 规则变化带来的「不确定性损失」 → 方法区明确「水平分 = 暴露基线，公告 delta = 风险事件」
  P21 只关注主要出口市场 → 8 国选国依据与「未覆盖维度 / 框架扩展位」如实列出

复现：python code/build_legal_rules.py && python code/build_web.py
"""
from __future__ import annotations

import html
import json
import math
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import scoring_model as sm  # noqa: E402

try:
    import openpyxl
except ImportError:
    import subprocess
    import sys
    subprocess.check_call([sys.executable, "-m", "pip", "install", "--quiet", "openpyxl>=3.1.0"])
    import openpyxl

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
WEB = ROOT / "web"
WEB.mkdir(exist_ok=True)
OUT_HTML = WEB / "index.html"
OUT_MD = ROOT / "05-样例企业端到端报告.md"

DIMENSIONS = ["贸易合规", "地缘政治合规", "合同法务", "物流航运合规", "资本流动及结算"]

# ── 1. 读台账（唯一计算真源） ──────────────────────────────────────────
wb = openpyxl.load_workbook(DATA / "risk-score-ledger.xlsx", data_only=True)
ws = wb["10 评分台账"]
CELLS = []
for r in ws.iter_rows(min_row=2, max_row=41, values_only=True):
    CELLS.append(dict(
        seq=r[0], name=r[1], iso3=r[2], dim=r[3], metric=r[4], value=r[5],
        unit=r[6], period=r[7], date=r[8], source=r[9], license=r[10],
        freq=r[11], lo=r[12], hi=r[13], direction=r[14], norm=r[15],
        weight=r[16], score=r[17], grade=r[18], state=r[19], note=r[20],
        transform=r[21], tvalue=r[22], tlo=r[23], thi=r[24],
    ))
assert len(CELLS) == 40, f"台账应为 40 行，实际 {len(CELLS)}"
# NA 行（上游缺数，score=='NA'）的变换列为空属如实记录；非 NA 行必须带 V–Y 变换列
assert all(c["tvalue"] is not None for c in CELLS if c["score"] != "NA"), \
    "台账缺少 V–Y 列（v2.0 变换列），请重跑 build_ledger.py"

COUNTRIES = []
for c in CELLS:
    if c["iso3"] not in [x["iso3"] for x in COUNTRIES]:
        COUNTRIES.append(dict(iso3=c["iso3"], name=c["name"]))

# ── 2. 读元数据与证据 ─────────────────────────────────────────────────
SRC = json.loads(sorted(DATA.glob("risk_sources_*.json"))[-1].read_text(encoding="utf-8"))
REPLAY = json.loads((DATA / "replay_evidence.json").read_text(encoding="utf-8"))
CHG = json.loads((DATA / "change_log.json").read_text(encoding="utf-8"))
# 选国依据：UN Comtrade 真实实抓的中国对 8 国出口额 / 份额（零编造）
TRADE = json.loads(sorted(DATA.glob("trade_scope_*.json"))[-1].read_text(encoding="utf-8"))
CHANGELOG_MD = (DATA / "CHANGELOG.md").read_text(encoding="utf-8")
# 框架级「全球合规规则 / 事件索引」：由 code/build_legal_rules.py 从实抓数据派生
RULES_PATH = DATA / "legal_rules.json"
if not RULES_PATH.exists():
    raise SystemExit("缺少 data/legal_rules.json，请先运行：python code/build_legal_rules.py")
RULES = json.loads(RULES_PATH.read_text(encoding="utf-8"))

# ── 3. 口径与方向（见 04 文档，逐条依据来自指标官方定义） ───────────────
METHOD = [
    dict(dim="贸易合规", proxy="商务部贸易救济局公告结构化加权指数（措施类型 × 进展阶段 × 措施方向 × 时间衰减）",
         semantic="针对该国的措施公告越多、越接近落地、越新 → 贸易合规越不利", direction="正向", transform="log(1+x)",
         grade="B+", collect="A · 每日可抓", source="商务部贸易救济局 trb.mofcom.gov.cn（首页公告，结构化后累积）",
         license="政府公开信息 · 注明来源 · 控频抓取", freq="随站点更新（每日抓取）",
         why="政府一手中文公告；先结构化成知识条目（事件类型 / 进展阶段 / 措施方向 / 涉及市场），再按权重汇总成指数",
         limit="仅首页样本、非全量公告库；字段按标题规则抽取，不含公告正文；权重为执行层建议值，可调整"),
    dict(dim="地缘政治合规", proxy="三大制裁清单按国目标数合计（UN / OFAC SDN / EU FSF）",
         semantic="涉制裁实体越密集 → 地缘政治暴露越高", direction="正向", transform="log(1+x)",
         grade="A", collect="A · 每日 index + 官方 delta", source="OpenSanctions statistics.json（按国 targets.countries）",
         license="CC BY-NC 4.0 · 限本课程非商业用途 · 须署名", freq="每日",
         why="官方统计值，三大清单覆盖，版本与增量可追溯",
         limit="衡量目标市场涉制裁实体密度，非中国企业自身风险；目标数跨度大，先取对数再归一化"),
    dict(dim="合同法务", proxy="World Bank 法治指数（WGI Rule of Law）GOV_WGI_RL.EST",
         semantic="法治水平越高 → 合同履行与争议解决越有保障 → 风险越低", direction="负向", transform="无",
         grade="A−", collect="A · keyless API", source="World Bank Open Data API",
         license="World Bank 开放数据 · 免费 · 须署名", freq="年度",
         why="官方治理指标，8 国全覆盖；语义比「开办企业天数」更贴近合同法务",
         limit="国别制度环境的代理变量，不是单个合同的胜负预测；年度更新，滞后于实际变化"),
    dict(dim="物流航运合规", proxy="World Bank 物流绩效指数 LPI 总体得分 LP.LPI.OVRL.XQ",
         semantic="LPI 越高 → 通关与物流越顺畅 → 风险越低", direction="负向", transform="无",
         grade="A", collect="A · keyless API", source="World Bank Open Data API",
         license="World Bank 开放数据 · 免费 · 须署名", freq="2022 年版",
         why="官方指标，8 国全覆盖，方向由指标定义唯一确定（越高越好，必须翻转）",
         limit="2022 版有滞后，属低频年度类数据"),
    dict(dim="资本流动及结算", proxy="Chinn-Ito 资本账户开放度指数 KAOPEN",
         semantic="资本账户越开放 → 收付与结算的制度摩擦越小 → 风险越低", direction="负向", transform="无",
         grade="B+", collect="A · 官网 xls 自动下载（失败回退本地缓存并标注）",
         source="Chinn-Ito 官网数据集（Hiro Ito 维护，年度）",
         license="学术公开数据集 · 注明引用 Chinn & Ito (2006) · 非商业教学用途", freq="年度",
         why="直接衡量外汇与资本管制的法律层面开放程度，8 国全覆盖",
         limit="取值呈阶梯状，同档国家会同分；年度更新；不反映短期结算操作风险"),
]
M_BY_DIM = {m["dim"]: m for m in METHOD}

# ── 3b. 课堂口述 P21：输入「公司名或业务描述」即可感知各国风险 ───────────
# 边界：这是执行层的「阅读优先级」规则表，只调整关注维度排序与提示顺序，
#       不改变任何分数、不改 min/max、不改归一化方向、不改 5 维权重（均由本人定稿）。
#       规则表完整展示在网页上，本人可复核 / 调整；不含任何法律判断。
BUSINESS_RULES = [
    dict(dim="贸易合规", keys=["出口", "进口", "报关", "关税", "贸易救济", "反倾销", "反补贴",
                       "配额", "原产地", "海关", "跨境电商", "零售平台", "货代"],
         why="涉及货物/服务跨境流动，贸易救济公告与关税规则变动直接影响业务"),
    dict(dim="地缘政治合规", keys=["制裁", "出口管制", "管制", "实体清单", "芯片", "半导体",
                         "军工", "双用途", "能源", "敏感技术", "动力电池", "整车"],
         why="涉及受管制技术或敏感地区，制裁清单变化可能改变可交易对手范围"),
    dict(dim="合同法务", keys=["设立", "子公司", "建厂", "本地化", "并购", "合资", "经销",
                       "代理", "合同", "用工", "注册", "实体", "平台与消费者"],
         why="涉及在当地设立实体或签订长期合同，制度摩擦影响设立与履约成本"),
    dict(dim="物流航运合规", keys=["物流", "航运", "海运", "空运", "仓储", "清关", "供应链",
                         "港口", "运输", "小额包裹", "货代"],
         why="涉及跨境物流执行，通关效率与航运限制影响交付"),
    dict(dim="资本流动及结算", keys=["结算", "跨境支付", "外汇", "融资", "投资", "并购", "资金",
                           "汇款", "资本", "上市", "分红"],
         why="涉及资金跨境，结算与资本流动规则变化影响回款与资金安排"),
]

# ── 3c. 课堂口述 P24：根据风险评估提供「法务咨询 / 解决方案」 ────────────
# 边界：以下全部是流程性动作（监测 / 核验 / 复核 / 提请），不是法律结论，
#       不含法条适用、处罚判断或合规结论；具体法务咨询意见由本人或执业律师出具。
#       此项属执行层模板，不替代报告核心论述。
ACTION_PLAN = {
    "贸易合规": dict(
        monitor="商务部贸易救济局公告、WTO 贸易救济通报",
        trigger="目标市场出现含本国 / 本品类关键词的新公告；或本维度分数单次跳变 ≥ 20 分",
        freq="每日（公告源可日更）", owner="外贸合规岗 · 业务负责人",
        levels={
            "高": ["核对最新公告标题 / 涉案品类是否覆盖本企业出口清单",
                   "在新规则确认前提请业务负责人复核报价与税则归类",
                   "把该市场列入下一轮快照的重点 diff 观察名单"],
            "中": ["把该市场公告源加入常规监测清单", "下次快照后复核本维度分数是否变化"],
            "低": ["保持现有监测频率，无需额外动作"],
        }),
    "地缘政治合规": dict(
        monitor="OpenSanctions 三大清单每日版本与官方 delta",
        trigger="清单版本更新且目标国按国目标数变化；或交易对手命中名单",
        freq="每日（清单每日发版）", owner="合规岗 · 法务",
        levels={
            "高": ["核对交易对手 / 最终用户是否在最新清单内（由合规岗执行）",
                   "把新增目标国列入扩展观察层，跟踪按国计数变化",
                   "在内部流程中留存本次清单版本与核对记录"],
            "中": ["订阅清单版本变更提醒", "下次快照后复核按国计数"],
            "低": ["保持现有监测频率，无需额外动作"],
        }),
    "合同法务": dict(
        monitor="World Bank 法治指数（年度）、目标国合同与商事法律的公开变动",
        trigger="指标年度值更新；或当地设立 / 合同规则发生公开变动",
        freq="按数据源更新频率（年度 / 随 API）", owner="法务 · 海外业务负责人",
        levels={
            "高": ["核对当地设立流程与所需材料清单是否变化",
                   "提请法务复核长期合同模板与争议解决条款",
                   "把制度摩擦变化写入下一期风险快照说明"],
            "中": ["纳入季度复核清单", "下次快照后复算本维度分数"],
            "低": ["保持定期更新即可"],
        }),
    "物流航运合规": dict(
        monitor="World Bank LPI、目标国海关与航运公开通告",
        trigger="LPI 版本更新；或出现航线 / 港口 / 清关规则变动公告",
        freq="按数据源更新频率（LPI 2022 版）", owner="供应链 · 物流负责人",
        levels={
            "高": ["核对通关时效与航线可用性", "提请供应链准备备选物流路径",
                   "把变动公告存入规则库并标注日期与来源"],
            "中": ["纳入月度物流复核", "下次快照后复核 LPI 翻转后的分数"],
            "低": ["保持定期更新即可"],
        }),
    "资本流动及结算": dict(
        monitor="Chinn-Ito 资本账户开放度（年度）、目标国外汇与结算公开规则",
        trigger="年度指标更新；或结算 / 外汇规则出现公开变动",
        freq="按数据源更新频率（年度）", owner="财务 · 资金岗",
        levels={
            "高": ["核对收付款路径与币种安排是否受影响",
                   "提请财务复核跨境资金计划的备选方案",
                   "注意本维度衡量的是制度开放程度，不得据此对外作风险评级"],
            "中": ["纳入季度资金复核", "下次快照后复算本维度分数"],
            "低": ["保持定期更新即可"],
        }),
}

# ── 3d. 课堂口述 P21「只要关注主要的出口市场就行了」：选国依据 ──────────
# 数字全部来自 data/trade_scope_*.json 的真实实抓（UN Comtrade 公开预览端点），零编造。
_TS = TRADE["summary"]
_TY = TRADE["meta"]["fetch_at"][:10]
_TL = TRADE["years"][_TS["latest_year"]]
_TP = _TL["partners"]
_fmt_yi = lambda v: f"{v / 1e8:,.0f} 亿美元"
_order = sorted([i for i in _TP if _TP[i]["usd"] is not None],
                key=lambda i: -_TP[i]["usd"])
_share_list = "、".join(f"{_TP[i]['name']} {_TP[i]['share_pct']}%" for i in _order)

SCOPE_BASIS = [
    "聚焦主要出口市场：本批保留 8 个重点市场（5 维 × 8 国 = 40 行台账），其余市场列入扩展观察层。",
    (f"规模依据（Source: UN Comtrade，{_TS['latest_year']} 年年度值，抓取日 {_TY}）："
     f"中国出口总额 {_fmt_yi(_TL['world_usd'])}；本批 8 国中数据可得的 "
     f"{len(_TS['covered'])} 国合计 {_fmt_yi(_TS['covered_sum_usd'])}，"
     f"占中国出口总额 {_TS['covered_share_pct']}%。"),
    f"按份额排序：{_share_list}；印度在该公开端点逐年返回 0 条，份额留空、不填造数字（见下表）。",
    ("区域覆盖：北美（美国、墨西哥）、欧盟（德国）、东盟（越南）、南亚（印度）、拉美（巴西）、"
     "中东（阿联酋）、欧亚（俄罗斯）；兼顾主要出口目的地与贸易救济 / 制裁事件相对高发、"
     "便于验证「自动更新 → 分数跳变」的市场。"),
    ("口径与许可：reporter=156 中国 / flow=X 出口 / cmd=TOTAL / HS / 年度 / USD FOB；"
     "API 返回 isReported=false、isAggregate=true，属 Comtrade 聚合口径，与中国海关直接上报口径"
     "可能不一致，仅作相对规模说明。海关总署 stats.customs.gov.cn 实测 HTTP 412 未取得数据，"
     "按本人授权改用 UN Comtrade 替代、不混用两套口径。数据版权归联合国统计司，"
     "仅引用少量汇总值并标注 Source: UN Comtrade，不整体再分发原始记录。"),
    "上述贸易数字只用于说明「为何选这 8 国」，不进入 40 行评分、不参与归一化、不改变任何系数与权重。",
    "8 国之外另设 24 国「扩展观察层」（官方清单计数线索，非评分），回应「灰色国家是否就没有风险」的疑问。",
]

# 供网页表格渲染：8 国 × 3 年出口额、2025 份额、三年变化
TRADE_ROWS = []
for iso3, p in _TP.items():
    series = []
    for y in sorted(TRADE["years"].keys()):
        v = TRADE["years"][y]["partners"].get(iso3, {}).get("usd")
        series.append(dict(year=y, yi=round(v / 1e8) if v else None))
    first, last = series[0]["yi"], series[-1]["yi"]
    TRADE_ROWS.append(dict(
        iso3=iso3, name=p["name"], code=p["comtrade_code"], series=series,
        share=p["share_pct"],
        trend=(round((last - first) / first * 100, 1)
               if first and last else None),
    ))
TRADE_ROWS.sort(key=lambda r: -(r["share"] or -1))

# ── 4. 样例企业（公开知名、本人已确认；企业信息为公开常识级描述） ──
FIRMS = [
    dict(key="byd", name="比亚迪 BYD", industry="新能源汽车 / 动力电池",
         scope="整车与动力电池出口、海外本地化建厂", markets=["DEU", "BRA"],
         topics="贸易合规 / 地缘政治合规",
         note="建议市场仅取本批 8 个目标市场中的德国、巴西；原建议含匈牙利，本批未覆盖"),
    dict(key="shein", name="SHEIN", industry="跨境电商平台",
         scope="跨境零售平台、小额包裹、平台与消费者合规", markets=["USA", "DEU", "BRA"],
         topics="贸易合规 / 合同法务 / 资本流动及结算",
         note="平台型业务同时触发多个维度，适合检验 5 维口径是否可区分"),
    dict(key="haier", name="海尔智家", industry="家电制造 / 海外并购",
         scope="家电出口、海外并购与多国本地化经营", markets=["USA", "DEU", "VNM"],
         topics="合同法务 / 物流航运合规 / 资本流动及结算",
         note="与前述两家行业跨度大，可检验平台对「通用行业」是否有效"),
]

CELLMAP = {(c["iso3"], c["dim"]): c for c in CELLS}


def num(v):
    return v if isinstance(v, (int, float)) else None


def jr1(x):
    """与页面 JS 的 Math.round(x*10)/10（正值 half-up）一致。

    Python 的 round() 是银行家舍入（round(34.65,1)→34.6），JS 是 34.7；
    此处对齐，避免注入的 firm_profiles 与页面动态重算在 .x5 边界差 0.1。
    """
    return math.floor(x * 10 + 0.5) / 10


BIZ_BOOST = 1.5   # 业务加权综合分：业务描述命中的维度权重（其余维度为 1）


def market_score(iso3, focus=()):
    """返回 (综合分, 有效维数)。focus 为业务描述命中的维度集合：命中维度权重 1.5，其余 1。"""
    pairs = [(num(CELLMAP[(iso3, d)]["score"]), BIZ_BOOST if d in focus else 1.0) for d in DIMENSIONS]
    pairs = [(v, w) for v, w in pairs if v is not None]
    if not pairs:
        return None, 0
    return sum(v * w for v, w in pairs) / sum(w for _v, w in pairs), len(pairs)


def profile(firm):
    isos = firm["markets"]
    by_dim = {}
    for d in DIMENSIONS:
        vs = [num(CELLMAP[(i, d)]["score"]) for i in isos]
        vs = [v for v in vs if v is not None]
        by_dim[d] = jr1(sum(vs) / len(vs)) if vs else None
    focus = sorted({r["dim"] for r in BUSINESS_RULES if any(k in firm["scope"] for k in r["keys"])})
    mk = []
    for i in isos:
        s, n = market_score(i)
        sw, _nw = market_score(i, focus)
        mk.append(dict(iso3=i, name=next(c["name"] for c in COUNTRIES if c["iso3"] == i),
                       score=jr1(s) if s is not None else None,
                       score_w=jr1(sw) if sw is not None else None, n_dim=n))
    overall_vals = [m["score"] for m in mk if m["score"] is not None]
    overall = jr1(sum(overall_vals) / len(overall_vals)) if overall_vals else None
    weighted_vals = [m["score_w"] for m in mk if m["score_w"] is not None]
    overall_w = jr1(sum(weighted_vals) / len(weighted_vals)) if weighted_vals else None
    alerts = []
    for d in DIMENSIONS:
        v = by_dim[d]
        if v is None:
            continue
        level = "高" if v >= 70 else ("中" if v >= 40 else "低")
        advice = ("本批 8 国相对位置偏高，建议优先核对最新公告 / 数据"
                  if v >= 70 else "建议纳入常规监控，下次快照后复核" if v >= 40
                  else "相对位置较低，保持定期更新即可")
        alerts.append(dict(dim=d, score=v, level=level, advice=advice,
                           source=M_BY_DIM[d]["source"]))
    na_dims = [d for d in DIMENSIONS if by_dim[d] is None]
    highest = max((m for m in mk if m["score"] is not None), key=lambda x: x["score"], default=None)
    return dict(key=firm["key"], name=firm["name"], industry=firm["industry"],
                scope=firm["scope"], markets=mk, by_dim=by_dim, overall=overall,
                overall_w=overall_w, focus=focus,
                alerts=alerts, na_dims=na_dims, highest=highest, topics=firm["topics"],
                note=firm["note"])


PROFILES = {f["key"]: profile(f) for f in FIRMS}

# ── 5. 组装注入数据 ────────────────────────────────────────────────────
diff = CHG.get("diff") or {}
delta = REPLAY.get("opensanctions_delta") or {}
jump = REPLAY.get("score_jump_example") or {}
demo = REPLAY.get("announcement_diff_demo") or {}
wb_replay = REPLAY.get("worldbank_year_replay") or []
_REP = REPLAY.get("announcement_replay") or []
_ZERO = next((d for d in reversed(_REP) if d.get("comparable", True)
              and not any((d.get("score_delta_vs_prev") or {}).values())), None)
ZERO_NOTE = (f"稳健性观察：{_ZERO['date']} 新增 {_ZERO['new_announcements']} 条公告后分数未变——并非每次更新都触发跳变。"
             if _ZERO else "公告按日重放未出现「新增公告但分数不变」的日期。")
JUMP_TEXT = (f"{jump.get('date')} 新增 {jump.get('new_announcements')} 条公告 → 最大分数变化 {jump.get('max_delta')} 分。"
             if jump else "")
JUMP_SHORT = (f"{jump.get('date')} 最大变化 {jump.get('max_delta')} 分" if jump else "暂无跳变案例") + \
             (f" / {_ZERO['date']} 分数不变" if _ZERO else "")
# ── 新闻结构化与降维检查（与台账同源） ──
_ROWS, EVENTS = sm.build_rows(SRC)
TYPE_COUNTS = {}
for _e in EVENTS:
    TYPE_COUNTS[_e["mtype"]] = TYPE_COUNTS.get(_e["mtype"], 0) + 1
_ok = [c["iso3"] for c in COUNTRIES
       if all(num(CELLMAP[(c["iso3"], d)]["score"]) is not None for d in DIMENSIONS)]
if len(_ok) >= 3:
    PCA = sm.pca_check([[num(CELLMAP[(i, d)]["score"]) for d in DIMENSIONS] for i in _ok])
else:
    PCA = {"available": False,
           "note": "有效分数的国家或维度不足（上游指标缺失时如实降级，未填充推测值），本轮未做主成分检查"}
PCA["countries"] = _ok
KB_PATH = DATA / "knowledge_base.json"
KB = json.loads(KB_PATH.read_text(encoding="utf-8")) if KB_PATH.exists() else None
KB_SUMMARY = (dict(version=KB["meta"]["version"], built=KB["meta"]["built_at"][:10],
                   entries=len(KB["entries"]), categories=KB["categories"], eval=KB.get("eval"),
                   alpha=KB["retrieval"]["alpha"], threshold=KB["retrieval"]["threshold"])
              if KB else None)

PAYLOAD = dict(
    meta=dict(
        generated=datetime.now().strftime("%Y-%m-%d %H:%M"),
        fetch_stamp=SRC.get("fetched_at", ""),
        os_run=SRC["opensanctions"].get("run_time", ""),
        wb_lastupdated=SRC["worldbank"].get("lastupdated", ""),
        key_count=CHG.get("key_count"),
        snapshot=CHG.get("snapshot"), baseline=CHG.get("baseline"),
        diff_added=len(diff.get("added", {})), diff_removed=len(diff.get("removed", {})),
        diff_changed=len(diff.get("changed", {})),
        announcements=SRC["mofcom"].get("announcement_count", 0),
        scored=sum(1 for c in CELLS if num(c["score"]) is not None),
        na=sum(1 for c in CELLS if num(c["score"]) is None),
        replay_days=REPLAY.get("announcement_replay_total_days"),
        wb_replay_rows=len(wb_replay), zero_note=ZERO_NOTE, jump_short=JUMP_SHORT,
        ann_total=len(EVENTS), dated=sum(1 for e in EVENTS if e["date"]), types=TYPE_COUNTS,
    ),
    countries=COUNTRIES, dimensions=DIMENSIONS, cells=CELLS, method=METHOD,
    firms=FIRMS, firm_profiles=PROFILES,
    business_rules=BUSINESS_RULES, action_plan=ACTION_PLAN, scope_basis=SCOPE_BASIS,
    trade_scope=dict(
        rows=TRADE_ROWS,
        latest_year=_TS["latest_year"], world_yi=round(_TL["world_usd"] / 1e8),
        covered_count=len(_TS["covered"]), covered_share=_TS["covered_share_pct"],
        fetch=_TY, citation="Source: UN Comtrade.",
        citation_url="https://comtradeplus.un.org/",
        license=TRADE["meta"]["license_note"], caveats=TRADE["meta"]["caveats"],
        india_checks=TRADE["india_checks"],
    ),
    rules=dict(meta=RULES["meta"], sources=RULES["sources"],
               not_covered=RULES["not_covered"], items=RULES["rules"]),
    struct=dict(types=TYPE_COUNTS, type_w=sm.TYPE_W, stage_w=sm.STAGE_W, dir_w=sm.DIR_W,
                half_life_days=sm.HALF_LIFE_DAYS, pca=PCA, model_version=sm.MODEL_VERSION),
    kb=KB_SUMMARY,
    evidence=dict(
        delta=dict(dataset=delta.get("dataset"), version=delta.get("version"),
                   ops=delta.get("operation_counts"), fmt=delta.get("format"), note=delta.get("note")),
        jump=dict(date=jump.get("date"), new=jump.get("new_announcements"),
                  max_delta=jump.get("max_delta"), score_delta=jump.get("score_delta"),
                  titles=jump.get("new_titles"), note=jump.get("note")),
        diff_demo=dict(from_date=demo.get("from_date"), to_date=demo.get("to_date"),
                       added_count=demo.get("added_count"), added_keys=demo.get("added_keys"),
                       note=demo.get("note")),
        wb_replay=wb_replay[:12],
        method_note=REPLAY.get("method_note", ""),
    ),
)


def esc(s):
    return html.escape(str(s if s is not None else ""))


# ── 6. 静态区块（Python 生成，JS 渲染交互区） ──────────────────────────
def evidence_html():
    m, e = PAYLOAD["meta"], PAYLOAD["evidence"]
    cards = []
    cards.append(f"""<div class="ev"><div class="ev-h">时间戳快照 + 逐键 diff</div>
      <div class="ev-b">本次快照 <code>{esc(m['snapshot'])}</code>，基线 <code>{esc(m['baseline'])}</code>，
      共 <b>{m['key_count']}</b> 个键。与上一份相比：新增 {m['diff_added']} / 删除 {m['diff_removed']} / 数值变化 {m['diff_changed']}。
      <span class="muted">两次快照完全一致属正常结果，如实记录，不伪造变更。</span></div></div>""")
    d = e["delta"]
    cards.append(f"""<div class="ev"><div class="ev-h">上游确实在变 · 官方增量文件</div>
      <div class="ev-b">OpenSanctions <code>{esc(d['dataset'])}</code> 版本 <code>{esc(d['version'])}</code>，
      逐条操作 <b>{esc(d['ops'])}</b>（ADD / DEL / MOD），格式 {esc(d['fmt'])}。
      <span class="muted">{esc(d['note'])}</span></div></div>""")
    j = e["jump"]
    cards.append(f"""<div class="ev hl"><div class="ev-h">真实分数跳变 · {esc(j['date'])}</div>
      <div class="ev-b">当日新增 <b>{j['new']}</b> 条公告，最大分数变化 <b class="red">{j['max_delta']} 分</b>。
      各国变化：<code>{esc(j['score_delta'])}</code>。<br>
      公告标题：{esc('；'.join((j['titles'] or [])[:2]))}<br>
      <span class="muted">{esc(j['note'])}</span></div></div>""")
    dd = e["diff_demo"]
    cards.append(f"""<div class="ev"><div class="ev-h">变更检测 · 历史重放</div>
      <div class="ev-b">把真实公告切成「截至 {esc(dd['from_date'])}」与「截至 {esc(dd['to_date'])}」两份视图做 diff，
      检出 <b>{dd['added_count']}</b> 个新公告键：<code>{esc('、'.join((dd['added_keys'] or [])[:4]))}</code>。
      <span class="muted">{esc(dd['note'])}</span></div></div>""")
    cards.append(f"""<div class="ev"><div class="ev-h">年度序列重放 · 数据更新 → 分数更新</div>
      <div class="ev-b">World Bank 法治指数 <code>GOV_WGI_RL.EST</code> 共 {m['wb_replay_rows']} 行真实年度切片
      （2015 / 2020 / 2025），同一国家分数随年份变化。公告按日重放覆盖 {m['replay_days']} 个有公告的日期。<br>
      <span class="muted">{esc(m['zero_note'])}</span></div></div>""")
    t = m["types"]
    types = "、".join(f"{k} {v} 条" for k, v in sorted(t.items(), key=lambda kv: -kv[1]))
    cards.append(f"""<div class="ev"><div class="ev-h">新闻结构化 · 公告 → 知识条目 → 系数</div>
      <div class="ev-b">商务部贸易救济局 {m['ann_total']} 条公告已结构化入库：{esc(types)}。<br>
      带发布日期的 {m['dated']} 条按「措施类型 × 进展阶段 × 措施方向 × 时间衰减」加权后按国求和，得到贸易合规指数。
      <span class="muted">制度性信息权重为 0，只进知识库、不计分；无发布日期的条目不推测日期。</span></div></div>""")
    return "\n".join(cards)


def method_html():
    rows = []
    for x in METHOD:
        badge = "neg" if x["direction"] == "负向" else "pos"
        rows.append(f"""<tr><td><b>{esc(x['dim'])}</b></td><td>{esc(x['proxy'])}</td>
          <td>{esc(x['semantic'])}</td><td><span class="dir {badge}">{esc(x['direction'])}</span></td>
          <td><span class="grade g{esc(x['grade']).replace('−','m')}">{esc(x['grade'])}</span></td>
          <td>{esc(x['collect'])}</td><td class="small">{esc(x['limit'])}</td></tr>""")
    trs = "\n".join(rows)
    return f"""<table class="mt"><thead><tr><th>维度</th><th>选定代理变量</th><th>数值变大意味着</th>
      <th>方向</th><th>可信度</th><th>可采集</th><th>必须写进报告的局限</th></tr></thead>
      <tbody>{trs}</tbody></table>"""


SECTIONS = dict(
    evidence=evidence_html(),
    method=method_html(),
)


def _dim(name):
    # 只取有真实数值且已算出分数的行；NA 行（缺数据或同维度无差异未归一化）不参与极值示例
    return sorted((c for c in CELLS if c["dim"] == name
                   and num(c["value"]) is not None and num(c["score"]) is not None),
                  key=lambda c: -c["value"])


_trs, _lps = _dim("贸易合规"), _dim("物流航运合规")
if _trs:
    _tr, _lo = _trs[0], _trs[-1]
    EX_TEXT = (f"公告加权指数 {_lo['value']:.3f} → log(1+x)={_lo['tvalue']:.3f} → 同维 8 国变换后 min={_lo['tlo']:.3f}、"
               f"max={_lo['thi']:.3f} → ({_lo['tvalue']:.3f}−{_lo['tlo']:.3f})/({_lo['thi']:.3f}−{_lo['tlo']:.3f})="
               f"{_lo['norm']:.2f} → <b>{_lo['score']} 分</b>。")
    DIR_POS = (f"贸易合规加权指数：{_tr['name']} <b>{_tr['value']:.2f}</b>（最高）、{_lo['name']} <b>{_lo['value']:.2f}</b>（最低）→ "
               f"针对该国的措施公告越多、越新 → 分数越高。")
else:
    _tr = _lo = None
    EX_TEXT = "本轮贸易合规维度无有效数据（NA，未填充推测值），示例复算从略。"
    DIR_POS = "本轮贸易合规维度无有效数据（NA，未填充推测值）。"
if _lps:
    DIR_NEG = f"{_lps[0]['name']} <b>{_lps[0]['value']}</b>（最高）、{_lps[-1]['name']} <b>{_lps[-1]['value']}</b>（最低）"
else:
    DIR_NEG = "本轮物流航运合规维度无有效数据（NA，未填充推测值）。"
KB_BADGE = (f"{KB_SUMMARY['entries']} 条 · {len(KB_SUMMARY['categories'])} 类" if KB_SUMMARY
            else "尚未生成（先运行 build_knowledge_base.py）")


def dimred_html():
    """降维三层说明 + 公告结构化权重表 + 主成分分析结果（数字与台账同源）"""
    ev = EVENTS
    tables = []
    for title, table, key in (("措施类型权重", sm.TYPE_W, "mtype"), ("进展阶段权重", sm.STAGE_W, "stage"),
                              ("措施方向权重", sm.DIR_W, "direction")):
        trs = "".join(
            f"<tr><td>{esc(k)}</td><td>{w}</td><td>{sum(1 for e in ev if e[key] == k)}</td>"
            f"<td>{sum(1 for e in ev if e[key] == k and e['date'])}</td></tr>" for k, w in table.items())
        tables.append(f"<div><b class='small'>{title}</b><table style='margin-top:6px'>"
                      f"<thead><tr><th>取值</th><th>权重</th><th>条数</th><th>带日期</th></tr></thead>"
                      f"<tbody>{trs}</tbody></table></div>")
    pca = PCA
    if pca.get("available"):
        vr = pca["explained_variance_ratio"]
        same = len({v > 0 for v in pca["pc1_loadings"]}) == 1
        reading = ("五个维度在第一主成分上载荷同号，说明同向变动，等权综合分与数据的主要差异方向一致。"
                   if same else
                   "第一主成分上贸易合规与其余维度载荷符号相反，说明维度间存在方向差异，等权综合分会抵消一部分差异，适合配合分维度得分一起看。")
        pca_html = (f"<p class='small' style='margin:12px 0 0'><b>跨维度检查（主成分分析，{pca['n_countries']} 国 × {pca['n_dims']} 维）</b>："
                    f"第一主成分解释方差 <b>{vr[0]:.1%}</b>，前两个主成分合计 <b>{vr[0] + vr[1]:.1%}</b>。{reading}"
                    f"国家数少，只作降维有效性的参考，不作统计推断。</p>")
    else:
        pca_html = ""
    return (
        "<p class='small' style='margin:0 0 8px'>风险系数的做法是把文本的多维信息「降维」成一个数，类似构建指数："
        "多个维度的信息，最终只报告一个数。本平台分三层完成，每一步可复算：</p>"
        "<ol class='small' style='margin:0 0 10px;padding-left:20px'>"
        "<li><b>维度内（文本 → 指数）</b>：每条公告先结构化为 措施类型 / 进展阶段 / 措施方向 / 涉及市场 / 发布日期，"
        "四个特征相乘得到加权强度；一国相关公告的加权强度求和 = 该国贸易合规指数。</li>"
        "<li><b>维度内（指标 → 0-100 分）</b>：计数类指标先取 log(1+x) 压缩极端值，再在同维度 8 国内 min-max 归一化并处理方向。</li>"
        "<li><b>跨维度（5 维 → 综合分）</b>：等权综合分（每维 0.2）或业务加权综合分（命中维度权重 1.5）。</li></ol>"
        f"<div class='scopegrid' style='grid-template-columns:1fr 1fr 1fr;gap:10px'>{''.join(tables)}</div>"
        f"<p class='small muted' style='margin:8px 0 0'>时间衰减半衰期 {sm.HALF_LIFE_DAYS} 天；权重为执行层建议默认值，公开可查、可调整；"
        f"「制度性信息」权重为 0，只进知识库、不计分。逐条结果见台账「70 新闻结构化」。</p>{pca_html}")


def kb_html():
    """知识库概览；检索与 20 问评测在 web/kb.html"""
    if not KB_SUMMARY:
        return "<div class='card'><p class='small muted' style='margin:0'>尚未生成知识库，请先运行 <code>python code/build_knowledge_base.py</code>。</p></div>"
    cats = "".join(
        f"<tr><td><b>{esc(c['name'])}</b></td><td>{esc(c['nature'])}</td><td>{c['count']}</td>"
        f"<td class='small'>{esc(c['description'])}</td></tr>" for c in KB_SUMMARY["categories"])
    ev = KB_SUMMARY.get("eval") or {}
    return (
        f"<div class='scopegrid'><div class='card'><h3 style='margin:0 0 8px;font-size:15px;color:var(--p)'>知识库分类（版本 {esc(KB_SUMMARY['version'])}）</h3>"
        f"<table><thead><tr><th>类别</th><th>性质</th><th>条数</th><th>内容</th></tr></thead><tbody>{cats}</tbody></table>"
        f"<p class='small muted' style='margin:8px 0 0'>每条知识带七个字段：问题、答案、适用市场、适用品类 / 维度、生效与失效日期、负责人与复核日期、版本与来源链接。"
        f"新闻经结构化后写入「新闻事件类」，每日抓取后按日累积；滚出首页的旧条目保留并标记归档，不删除。</p></div>"
        f"<div class='card'><h3 style='margin:0 0 8px;font-size:15px;color:var(--p)'>检索方式与拒答</h3>"
        f"<ul class='checklist' style='font-size:12.5px'>"
        f"<li>混合检索：score = {KB_SUMMARY['alpha']} × BM25 + {round(1 - KB_SUMMARY['alpha'], 2)} × 向量余弦相似度；可用类别、市场等元数据过滤。</li>"
        f"<li>相似度低于 {KB_SUMMARY['threshold']} 时拒答并提示换词或查看原始来源，不编造答案。</li>"
        f"<li>作答方式：返回知识库原条目并标注引用编号与来源，不调用大模型生成内容。</li>"
        f"<li>20 个真实问题的检索评测：命中 {ev.get('hits', '-')} / {ev.get('total', '-')}，平均首位得分 {ev.get('mean_score', '-')}。</li>"
        f"<li>向量由字符切分后的本地 TF-IDF 计算，不依赖外部模型；不调用大模型生成内容。</li></ul>"
        f"<p style='margin:12px 0 0'><a class='btn' href='kb.html'>打开知识库检索问答页 →</a></p></div></div>")

# ── 7. HTML 模板 ───────────────────────────────────────────────────────
TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>全球企业出海法律合规风险自动更新平台 · 课程项目四</title>
<style>
:root{--bg:#f4f6fa;--card:#fff;--ink:#1c2733;--muted:#637083;--line:#e2e8f0;--p:#1d3c6e;--p2:#2f5597;--red:#b91c1c}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font-family:"Microsoft YaHei","PingFang SC",-apple-system,Segoe UI,sans-serif;font-size:14px;line-height:1.7}
.wrap{max-width:1180px;margin:0 auto;padding:0 24px}
a{color:var(--p2)}
.hero{background:var(--p);color:#fff;padding:38px 0 30px}
.hero h1{font-size:28px;margin:8px 0 8px;font-weight:600;letter-spacing:.5px}
.kicker{font-size:12px;opacity:.8;letter-spacing:1px}
.sub{font-size:14px;opacity:.9;max-width:860px;margin:0 0 18px}
.badges{display:flex;gap:10px;flex-wrap:wrap}
.badge{background:rgba(255,255,255,.13);border:1px solid rgba(255,255,255,.22);border-radius:20px;padding:4px 13px;font-size:12px}
.notice{background:#fff8e6;border:1px solid #f0dca8;color:#7a5800;border-radius:8px;padding:12px 16px;margin:22px 0;font-size:13px}
.nav{display:flex;gap:6px;flex-wrap:wrap;margin:0 0 22px;padding:14px 0;border-bottom:1px solid var(--line)}
.nav a{text-decoration:none;font-size:13px;padding:6px 12px;border-radius:6px;color:var(--p2);background:#eaf0f8}
.nav a:hover{background:#dbe6f5}
section{margin:0 0 34px}
h2{font-size:19px;margin:0 0 6px;font-weight:600;color:var(--p)}
h2 .no{font-size:12px;color:var(--muted);font-weight:400;margin-right:10px}
.lead{color:var(--muted);font-size:13px;margin:0 0 16px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:20px}
.grid2{display:grid;grid-template-columns:330px 1fr;gap:18px}
.grid3{display:grid;grid-template-columns:repeat(3,1fr);gap:14px}
label.f{display:block;font-size:12px;color:var(--muted);margin:0 0 5px}
select,textarea,input[type=text]{width:100%;border:1px solid #ccd6e3;border-radius:6px;padding:9px 10px;font-size:13px;font-family:inherit;background:#fff;color:var(--ink)}
textarea{resize:vertical;min-height:64px}
.fld{margin-bottom:16px}
.mkbox{display:grid;grid-template-columns:repeat(2,1fr);gap:6px 10px;border:1px solid #ccd6e3;border-radius:6px;padding:10px;background:#fbfcfe}
.mkbox label{font-size:13px;display:flex;gap:6px;align-items:center;cursor:pointer}
.btn{background:var(--p2);color:#fff;border:0;border-radius:6px;padding:10px 20px;font-size:14px;cursor:pointer;font-family:inherit}
.btn:hover{background:#244680}
.btn.ghost{background:#eef2f8;color:var(--p2)}
.score-hero{display:flex;align-items:center;gap:22px;border-bottom:1px solid var(--line);padding-bottom:16px;margin-bottom:16px}
.big{font-size:52px;font-weight:600;line-height:1;color:var(--p)}
.big small{font-size:16px;color:var(--muted);font-weight:400}
.score-hero .txt{font-size:13px;color:var(--muted)}
.dimrow{display:grid;grid-template-columns:120px 1fr 52px;gap:10px;align-items:center;margin:9px 0;font-size:13px}
.bar{height:14px;background:#eef1f5;border-radius:7px;overflow:hidden}
.bar i{display:block;height:100%;border-radius:7px}
.mkrow{display:flex;gap:8px;flex-wrap:wrap;margin:10px 0 4px}
.chip{border:1px solid var(--line);border-radius:16px;padding:4px 12px;font-size:12px;background:#fafbfd}
.alert{border-left:3px solid #ccc;background:#fafbfd;padding:8px 12px;margin:7px 0;font-size:13px;border-radius:0 6px 6px 0}
.alert.高{border-color:#d64545;background:#fdf2f2}
.alert.中{border-color:#d99a2b;background:#fffaf0}
.alert.低{border-color:#3a9d68;background:#f2faf5}
.tag{display:inline-block;font-size:11px;padding:1px 7px;border-radius:4px;background:#eef2f8;color:var(--p2);margin-right:6px}
.muted{color:var(--muted)}
.small{font-size:12px}
.red{color:var(--red)}
table{border-collapse:collapse;width:100%;font-size:13px}
th{background:var(--p2);color:#fff;font-weight:500;text-align:left;padding:9px 10px;font-size:12px}
td{border:1px solid var(--line);padding:8px 10px;vertical-align:top}
.heat td.c{cursor:pointer;text-align:center;font-weight:600;font-size:14px;user-select:none}
.heat td.c:hover{outline:2px solid var(--p2)}
.heat td.nm{background:#f7f9fc;font-weight:600;white-space:nowrap}
.calc{background:#f7f9fc;border:1px solid var(--line);border-radius:8px;padding:16px;margin-top:14px;font-size:13px}
.calc h3{margin:0 0 10px;font-size:15px;color:var(--p)}
.calc ol{margin:0 0 12px;padding-left:20px}
.calc ol li{margin:3px 0}
.kv{display:grid;grid-template-columns:repeat(2,1fr);gap:4px 18px;font-size:12px;color:var(--muted)}
.firmcard{background:#fff;border:1px solid var(--line);border-radius:10px;padding:16px;cursor:pointer}
.firmcard:hover{border-color:var(--p2)}
.firmcard h3{margin:0 0 4px;font-size:16px;color:var(--p)}
.firmcard .fs{font-size:30px;font-weight:600;color:var(--p);margin:8px 0 2px}
.firmcard .mk{font-size:12px;color:var(--muted)}
.ev{background:#fff;border:1px solid var(--line);border-radius:8px;padding:14px 16px;margin-bottom:10px}
.ev.hl{border-left:4px solid #d64545}
.ev-h{font-weight:600;color:var(--p);font-size:14px;margin-bottom:5px}
.ev-b{font-size:13px}
code{background:#f0f3f8;border-radius:3px;padding:1px 5px;font-size:12px;word-break:break-all}
.dir{display:inline-block;padding:1px 9px;border-radius:4px;font-size:12px}
.dir.pos{background:#e8f0fb;color:#1d4f91}
.dir.neg{background:#fdeee0;color:#a5530c}
.grade{display:inline-block;padding:1px 8px;border-radius:4px;font-size:12px;background:#e8f5ee;color:#146c43}
.grade.gB{background:#fff6dd;color:#8a6100}
.grade.gAm{background:#eef2f8;color:#41546e}
.grade.gBm{background:#fdeee0;color:#a5530c}
.formula{background:#0f2540;color:#dbe8f7;border-radius:8px;padding:14px 18px;font-family:Consolas,monospace;font-size:13px;line-height:1.9;margin:12px 0}
.dirdemo{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin:14px 0}
.dirdemo>div{border:1px solid var(--line);border-radius:8px;padding:14px;background:#fff}
.dirdemo h4{margin:0 0 8px;font-size:14px;color:var(--p)}
.checklist{padding-left:22px;font-size:13px}
.checklist li{margin:7px 0}
/* 功能增补：业务命中 / 处置清单 / 规则库 / 交付说明 */
.biz{background:#eef6ff;border:1px solid #cfe0f5;border-radius:8px;padding:10px 12px;margin:12px 0;font-size:12.5px}
.biz b{color:var(--p)}
.biz .kw{display:inline-block;background:#dbe9fb;border-radius:4px;padding:0 6px;margin:0 3px 2px 0;font-size:11.5px;color:#1d4f91}
.plan{border:1px solid var(--line);border-radius:8px;margin:8px 0;overflow:hidden}
.plan-h{background:#f7f9fc;padding:8px 12px;font-size:13px;font-weight:600;color:var(--p);display:flex;justify-content:space-between;flex-wrap:wrap;gap:6px}
.plan-b{padding:10px 12px;font-size:12.5px}
.plan-b ul{margin:4px 0 8px;padding-left:20px}
.plan-b li{margin:2px 0}
.plan-meta{display:grid;grid-template-columns:1fr 1fr;gap:3px 16px;color:var(--muted);font-size:12px;border-top:1px dashed var(--line);padding-top:8px}
.rulefilters{display:flex;gap:10px;flex-wrap:wrap;align-items:flex-end;margin-bottom:12px}
.rulefilters .fld{margin:0;flex:1;min-width:140px}
.rulewrap{max-height:430px;overflow:auto;border:1px solid var(--line);border-radius:8px}
.rulewrap table{font-size:12px}
.rulewrap thead th{position:sticky;top:0;z-index:1}
.rulewrap td{vertical-align:top}
.kind{display:inline-block;padding:1px 7px;border-radius:4px;font-size:11px;background:#eef2f8;color:var(--p2);white-space:nowrap}
.kind.n1{background:#fdeee0;color:#a5530c}.kind.n2{background:#e8f5ee;color:#146c43}
.detailbox{border:1px dashed #b9c9de;background:#fafcff;border-radius:8px;padding:12px 14px;margin-top:12px;font-size:12.5px}
.scopegrid{display:grid;grid-template-columns:1fr 1fr;gap:14px}
.rsrc{font-size:12px;color:var(--muted)}
footer{border-top:1px solid var(--line);padding:22px 0 40px;color:var(--muted);font-size:12px}
.readbar{background:#eef4fc;border:1px solid #cfe0f5;border-radius:8px;padding:14px 18px;margin:0 0 22px;font-size:13px}
.readbar b{color:var(--p)}
.readbar ul{margin:6px 0 0;padding-left:20px}
.readbar li{margin:2px 0}
.mapframe{width:100%;height:1500px;border:0;border-radius:10px}
@media(max-width:860px){.grid2,.grid3,.dirdemo{grid-template-columns:1fr}.hero h1{font-size:22px}.mapframe{height:1180px}}
</style>
</head>
<body>
<header class="hero"><div class="wrap">
  <div class="kicker">深圳大学 · 大数据分析 2026 秋 · 课程项目四 · 教学演示原型</div>
  <h1>全球企业出海法律合规风险自动更新平台</h1>
  <p class="sub">输入企业名称<b>或描述经营业务</b>、选择目标市场 → 输出五维风险系数、逐国填色世界地图、法务关注提示与<b>合规处置清单</b>；底层是框架级全球合规规则 / 事件索引，数据管道按时间戳快照自动比对上游更新。</p>
  <div class="badges">
    <span class="badge">数据抓取：__FETCH__</span>
    <span class="badge">OpenSanctions：__OSRUN__</span>
    <span class="badge">快照键：__KEYS__</span>
    <span class="badge">台账：__SCORED__ / 40 行有真实分数</span>
    <span class="badge">规则 / 事件索引：__RULECOUNT__ 条</span>
    <span class="badge">自动更新：快照 + diff + 定时管道</span>
    <span class="badge">评分口径：__MODEL__ · 新闻结构化 + 降维</span>
    <span class="badge">知识库：__KB__</span>
  </div>
</div></header>

<div class="wrap">
  <div class="notice"><b>使用前必读</b>：本平台为课程原型，五个维度全部使用<b>公开代理变量</b>，不是法律风险的直接度量，分数是「本批 8 国相对位置」，<b>不构成法律意见，也不可作为对外发布的风险评级</b>。评分口径为 v2.0（课堂二次说明后的修订：新闻结构化 + 降维），已提交的报告与提交包仍为 v1.0 口径。所有数字来自 <code>data/risk-score-ledger.xlsx</code>，可逐格手工复算。</div>
  <div class="readbar">
    <b>分数怎么读（30 秒版）</b>
    <ul>
      <li><b>0–100 分，分数越高 = 该维度在本批 8 国中相对越不利</b>；100 是本批最不利，0 是最有利。</li>
      <li>这是<b>同一批 8 国之间的相对排序</b>，不是绝对风险值，也不是可对外发布的风险评级。</li>
      <li>新闻先<b>结构化</b>（事件类型 / 进展阶段 / 措施方向 / 涉及市场），再按权重汇总成贸易合规指数；五个指标单位不同，计数类先取 log(1+x)，再做 min–max 归一化才能比较。</li>
      <li><b>法治指数、LPI、资本账户开放度都是「越高越安全」，已翻转</b>（1 − 归一化）。</li>
      <li><b>NA = 该国无数据，不等于 0 分</b>；综合分按有效维数平均。</li>
    </ul>
  </div>
  <nav class="nav">
    <a href="#query">① 风险查询</a><a href="#map">◎ 世界地图</a><a href="#matrix">② 国别 × 维度矩阵</a>
    <a href="#firms">③ 样例企业报告</a><a href="#updates">④ 自动更新证据</a>
    <a href="#rules">⑤ 全球合规规则库</a><a href="#method">⑥ 方法与口径</a>
    <a href="#delivery">⑦ 本地化 / 自动发布</a><a href="#kb">⑧ 知识库与检索问答</a><a href="#ai">⑨ AI 使用声明与复现</a>
  </nav>

  <section id="query">
    <h2><span class="no">01</span>风险查询 · 输入企业或描述业务即可感知各国风险</h2>
    <p class="lead">输入公司名，或描述业务，即可感知它在各个国家的风险。
      选企业、<b>改写经营内容</b>、勾选目标市场，即生成五维画像 + 法务关注提示 + <b>合规处置清单</b>。
      经营内容通过公开的关键词规则表<b>调整关注维度的阅读优先级</b>，并给出<b>业务加权综合分</b>（命中维度权重 1.5，其余 1）；<b>不改变任何维度的分数与方向</b>（分数唯一真源仍是台账 40 行）。</p>
    <div class="grid2">
      <div class="card">
        <div class="fld"><label class="f">企业（公开知名企业，本人已确认）</label>
          <select id="firmSel"></select></div>
        <div class="fld"><label class="f">经营内容和范围（可直接改写，输入即生效）</label>
          <textarea id="scope" placeholder="例：动力电池出口、海外建厂、跨境结算"></textarea>
          <p class="small muted" style="margin:5px 0 0">也可只填业务描述、不选企业：命中关键词即给出该业务应优先关注的维度与对应国家的分数。</p></div>
        <div class="fld"><label class="f">重点目标市场（可多选，勾选即生效）</label>
          <div class="mkbox" id="mkbox"></div></div>
        <button class="btn" id="runBtn">生成风险画像</button>
        <p class="small muted" style="margin:12px 0 0">选企业会自动带出建议市场（仅覆盖本批 8 个目标市场）；改勾选、改文本即刻重算。</p>
        <details class="detailbox" style="margin-top:12px">
          <summary style="cursor:pointer;color:var(--p);font-weight:600">查看「业务描述 → 关注维度」规则表（教学演示用，本人可复核调整）</summary>
          <div id="bizRules" style="margin-top:8px"></div>
        </details>
      </div>
      <div class="card" id="result"></div>
    </div>
  </section>

  <section id="map">
    <h2><span class="no">MAP</span>世界地图 · 各风险维度可视化（逐国填色）</h2>
    <p class="lead"><b>ECharts + 连续色阶逐国填色</b>，左右双地图可分别切换 5 个维度或综合分；切到<b>扩展观察层</b>可看 8 国之外 24 个国家的官方清单线索（三清单合计 / UN / OFAC SDN / EU FSF 四个指标分段对比）；顶栏<b>「刷新数据」</b>会真实校验公开源并逐键 diff 快照，「上次更新时间」与刷新日志同步更新，<b>「临时事件验证」</b>可注入真实公告重放、当场看到分数跳变。<b>点任一国家</b>联动五维雷达、逐维复算过程与排行榜，下方可看真实公告按日重放的分数变化。<a href="map.html" target="_blank" rel="noopener">在新窗口全屏打开 ↗</a></p>
    <div class="card" style="padding:0;overflow:hidden">
      <iframe class="mapframe" src="map.html?embed=1" title="合规世界地图逐国填色" loading="lazy"></iframe>
    </div>
    <p class="small muted" style="margin-top:10px"><b>两层数据的边界</b>：评分层仍是 <code>risk-score-ledger.xlsx</code> 的 8 国 × 5 维 40 行 0–100 分；扩展观察层是 OpenSanctions 官方 <code>statistics.json</code> 的按国目标数（<b>计数线索，非评分</b>），不归一化、不设权重、不进台账，用于回答「灰色国家 / NA 是否就没风险」。刷新中的临时事件为真实公告的历史重放，<b>不是实时新事件</b>；网络不可达时页面如实标注离线，不伪造成功。详见 <code>02-data-source-audit.md</code> 与 <code>06-地图合规与实现说明.md</code>。</p>
    <p class="small muted" style="margin-top:10px"><b>合规说明</b>：中国大陆、台湾省、香港、澳门、南海诸岛与九段线采用<b>阿里云 DataV.GeoAtlas（边界源自高德地图，课程白名单）</b>，按国家标准画法绘制；其余国家轮廓仅作地理示意、不作境界依据。官方统计中的 hk / mo / tw 等条目按国家版图标准整组排除，不作为独立国家出现在观察名单。未使用 Google / OSM / Mapbox / 境外瓦片服务，也未照搬课程示例 Plotly 内置的境外世界国界；<b>不内置任何 API key</b>。ECharts 与边界数据已内嵌，离线双击与 GitHub Pages 均可打开。详见 <code>06-地图合规与实现说明.md</code>。</p>
  </section>

  <section id="matrix">
    <h2><span class="no">02</span>国别 × 维度风险矩阵</h2>
    <p class="lead">8 国 × 5 维共 40 格，颜色越红表示本批相对风险越高。<b>点击任意格</b>可展开该分数从原始值到得分的完整计算过程（与台账 F→Y 列一致）。</p>
    <div class="card">
      <table class="heat" id="heat"></table>
      <div class="calc" id="calc"><h3>点击上方任意分数格查看计算过程</h3>
        <p class="muted" style="margin:0">例如「越南 × 贸易合规」：__EXTEXT__</p></div>
    </div>
    <p class="small muted" style="margin-top:10px"><b>为什么保留矩阵</b>：世界地图（上一节）展示地理分布与整体格局，矩阵则可精确到「国家 × 维度」并逐格展开原始值 → min/max → 方向 → 得分，信息量更大、便于中期检查手工复算。两者数据同源，均由 <code>data/risk-score-ledger.xlsx</code> 生成。</p>
  </section>

  <section id="firms">
    <h2><span class="no">03</span>三家样例企业 · 端到端报告</h2>
    <p class="lead">点击卡片即把该企业与其重点市场载入上方查询区。文字版报告见 <code>05-样例企业端到端报告.md</code>。企业信息为公开常识级描述，仅用于口径演示；建议文本由分数机械映射，不含具体法律结论。</p>
    <div class="grid3" id="firmcards"></div>
  </section>

  <section id="updates">
    <h2><span class="no">04</span>「自动更新」证据链</h2>
    <p class="lead">全部来自真实抓取与官方增量文件，无模拟数据。完整日志见 <code>data/CHANGELOG.md</code>。</p>
    __EVIDENCE__
  </section>

  <section id="rules">
    <h2><span class="no">05</span>全球合规规则 / 事件索引（框架级法律数据库）</h2>
    <p class="lead">先建立全球的、大致的（框架级）法律数据库，并聚焦主要出口市场。
      本索引把<b>已真实抓取、许可清晰</b>的公开源结构化为规则变动 / 清单 / 指标口径条目，覆盖 8 个评分市场 + 24 个扩展观察国 + 全球级数据集；
      <b>不是完整法条库</b>，不含任何法条全文、判例或当地语言法规，也未编造生效日期与处罚事实。</p>
    <div class="card">
      <div class="rulefilters">
        <div class="fld"><label class="f">条目类型</label><select id="rKind"></select></div>
        <div class="fld"><label class="f">风险维度</label><select id="rDim"></select></div>
        <div class="fld"><label class="f">国家 / 地区</label><select id="rCountry"></select></div>
        <div class="fld" style="flex:2"><label class="f">关键词（标题 / 来源 / 说明）</label><input type="text" id="rKw" placeholder="例：反倾销、巴西、制裁"></div>
        <button class="btn ghost" id="rReset" style="height:36px">重置</button>
      </div>
      <div class="biz" id="ruleStat"></div>
      <div class="rulewrap"><table id="ruleTable"></table></div>
      <p class="small muted" style="margin:10px 0 0">为保持<b>完全离线与零外链</b>，来源 URL 以纯文本给出（可复制到浏览器核验），不加载任何外部资源、不内置 API key。
        点开每条的「说明」可看该条目的边界备注与官方来源。原始索引见 <code>data/legal_rules.json</code>，生成脚本 <code>code/build_legal_rules.py</code>。</p>
    </div>
    <div class="scopegrid" style="margin-top:14px">
      <div class="card"><h3 style="margin:0 0 8px;font-size:15px;color:var(--p)">数据源与许可（本索引收录）</h3><div id="ruleSources"></div></div>
      <div class="card"><h3 style="margin:0 0 8px;font-size:15px;color:var(--p)">未覆盖维度 · 框架扩展位</h3>
        <p class="small muted" style="margin:0 0 8px">出海合规的外延远大于出口管制；以下维度<b>未纳入本批 40 行评分</b>，
          只保留扩展位，<b>不填造任何数据</b>。</p>
        <div id="notCovered"></div></div>
    </div>
    <p class="small muted" style="margin-top:10px"><b>口径边界</b>：规则库只用于检索与变化监测，<b>不直接参与 0–100 分计算</b>；
      分数唯一真源为 <code>data/risk-score-ledger.xlsx</code> 的 40 行。索引由已落盘实抓结果派生，
      首页公告若无日期则留空并注明，不推测。完整边界见 <code>02-data-source-audit.md</code> 与 <code>04-口径与方向决策说明.md</code>。</p>
  </section>

  <section id="method">
    <h2><span class="no">06</span>方法与口径</h2>
    <p class="lead">方向由指标定义决定，不是主观偏好；代理变量按「可信 × 可采集」筛选。完整依据见 <code>04-口径与方向决策说明.md</code>。</p>
    <div class="card">
      <h3 style="margin:0 0 8px;font-size:15px;color:var(--p)">归一化与方向（大白话）</h3>
      <div class="formula">第一层（文本 → 指数）：贸易合规指数 = Σ 公告权重（措施类型 × 进展阶段 × 措施方向 × 时间衰减）<br>
第二层（指标 → 0-100 分）：t = log(1+x)（仅计数类指标）；归一化 = clamp((t − min) / (max − min), 0, 1)<br>
正向维度：得分 = 归一化 × 100　｜　负向维度：得分 = (1 − 归一化) × 100<br>
第三层（5 维 → 综合分）：等权综合分 = 五维得分平均；业务加权综合分 = Σ(维度得分 × 权重) ÷ Σ权重</div>
      <div class="dirdemo">
        <div><h4>正向 · 数字越大越不利</h4><p class="small" style="margin:0">__DIRPOS__</p></div>
        <div><h4>负向 · 数字越大越安全（必须翻转）</h4><p class="small" style="margin:0">LPI 物流绩效：__DIRNEG__。<b>不翻转会得出「物流最顺畅的国家风险最高」的相反结论</b>，故用 1 − 归一化。</p></div>
      </div>
      <p class="small muted">五个指标单位不同（加权指数 / 个 / 法治指数 / 1–5 分 / 开放度指数），必须先归一化才能比较；计数类指标先取 log(1+x) 压缩极端值。min / max 由同维度 8 国真实数据自动求得。NA = 该国无数据，不得解释为 0 分。</p>
    </div>
    <div class="card" style="margin-top:14px;overflow-x:auto">
      <h3 style="margin:0 0 8px;font-size:15px;color:var(--p)">五维口径与可信度分级</h3>
      __METHOD__
      <p class="small muted" style="margin-top:12px">筛选原则：只从「已实抓成功、许可清晰、可自动更新」的池子里选。暂不可用的数据源：GDELT（429 限流）、IMF 数据接口（403）、需注册 key 的 WTO API。局限不隐藏，逐条写在右列。合同法务、物流航运、资本流动三个维度仍为年度数据，更新频率低于前两个维度。</p>
    </div>
    <div class="card" style="margin-top:14px">
      <h3 style="margin:0 0 8px;font-size:15px;color:var(--p)">降维：多维信息 → 一个风险系数</h3>
      __DIMRED__
    </div>
    <div class="scopegrid" style="margin-top:14px">
      <div class="card"><h3 style="margin:0 0 8px;font-size:15px;color:var(--p)">「风险」的定义</h3>
        <p class="small" style="margin:0 0 8px">关注点不是「了解所有国家的法律」，而是<b>法律对业务造成损失的不确定性</b>；
          「主要目的是评估<b>法律变化或规则变化</b>给你现有业务带来的风险」。</p>
        <p class="small" style="margin:0 0 8px">据此本平台把两者分开：<b>0–100 分 = 暴露基线</b>（静态相对位置），
          <b>公告 / 清单版本变化导致的分数跳变 = 风险事件</b>（动态 delta）。后者由真实公告按日重放验证：
          __JUMPTEXT__</p>
        <p class="small muted" style="margin:0">因此本报告<b>不把静态分数当作「法律变化风险」的充分度量</b>；这一差距如实写入「局限与稳健性」，属本人论述范围。</p>
      </div>
      <div class="card"><h3 style="margin:0 0 8px;font-size:15px;color:var(--p)">目标市场选择依据</h3>
        <p class="small muted" style="margin:0 0 8px">很多国家并非主要出口目的地，评分聚焦重点出口市场，其余市场列入观察层。</p>
        <ul id="scopeBasis" class="checklist" style="font-size:12.5px"></ul>
      </div>
    </div>
    <div class="card" style="margin-top:14px">
      <h3 style="margin:0 0 8px;font-size:15px;color:var(--p)">主要出口市场规模（UN Comtrade 实抓）</h3>
      <p class="small" style="margin:0 0 8px">下表全部数值来自 <b>UN Comtrade 公开预览端点</b>逐年实抓（HTTP 200），落盘于
        <code>data/trade_scope_2026-11-09.json</code>，生成脚本 <code>code/fetch_trade_partners.py</code>；
        <b>零编造、零估算</b>。海关总署站点返回 HTTP 412 未取得数据，故以其替代，不混用两套口径。</p>
      <div class="rulewrap" style="overflow-x:auto">
        <table id="tradeTable" style="font-size:12px"><thead><tr>
          <th>目标市场</th><th>ISO3</th><th>Comtrade 伙伴码</th>
          <th>2023 出口额（亿美元）</th><th>2024 出口额（亿美元）</th><th>2025 出口额（亿美元）</th>
          <th>2025 占中国出口总额</th><th>2023→2025 变化</th>
        </tr></thead><tbody id="tradeBody"></tbody></table>
      </div>
      <p class="small muted" style="margin:8px 0 0" id="tradeNote"></p>
      <p class="small muted" style="margin:6px 0 0">
        <b>引用格式</b>：Source: UN Comtrade.（UN Comtrade Database，
        <code>https://comtradeplus.un.org/</code>；reporter=156 中国 / flow=X 出口 / cmd=TOTAL /
        HS / 年度 / USD FOB；抓取日 <span id="tradeFetch"></span>；2023–2025 年度值）。
        许可：数据版权归联合国统计司（UNSD），按其 Policy on use and re-dissemination，
        允许在少量表格 / 图表中发表有限量数据用于教学、非商业用途且须标注来源；
        本平台仅引用 8 国 × 3 年汇总值，<b>不整体再分发原始记录</b>。
      </p>
    </div>
  </section>

  <section id="delivery">
    <h2><span class="no">07</span>本地化 / 实时更新与自动发布 / 交付形态</h2>
    <p class="lead">所有数据与依赖本地落盘，提供每日定时管道与刷新验证，实现实时更新与自动发布。</p>
    <div class="scopegrid">
      <div class="card"><h3 style="margin:0 0 8px;font-size:15px;color:var(--p)">本地化与信息安全</h3>
        <ul class="checklist" style="font-size:12.5px">
          <li>所有语料、规则索引、ECharts 库、合规 GeoJSON、台账数据<b>全部本地落盘并内嵌</b>，<code>file://</code> 双击与 GitHub Pages 均可离线打开。</li>
          <li>不使用云端大模型处理企业名称 / 经营内容；查询与关键词匹配<b>全部在浏览器本地完成</b>，输入不出本机、不写 localStorage。</li>
          <li>「刷新数据」仅访问 <b>World Bank keyless 公开 API</b> 作连通性与数值校验，请求 URL 不含任何企业标识；断网时如实标注离线，不伪造成功。</li>
          <li>零 API key、零境外瓦片、零外部脚本 / 样式；来源 URL 在规则库中以纯文本给出，不加载外部资源。</li>
          <li>数据源满足功能即可：本平台只调用公开、免费、可署名的开放数据源，不依赖付费或需授权的数据库，许可见 <code>02-data-source-audit.md</code>。</li>
        </ul>
      </div>
      <div class="card"><h3 style="margin:0 0 8px;font-size:15px;color:var(--p)">实时更新与「自动发布」</h3>
        <ul class="checklist" style="font-size:12.5px">
          <li><b>本地演示</b>：地图页「⟳ 刷新数据」→ 2 个真实 HTTP 校验（状态 / 耗时 / 源 lastupdated / 数值 diff）+ __KEYS__ 键快照逐键 diff + 时间戳与刷新日志。</li>
          <li><b>线上自动发布</b>：<code>.github/workflows/auto-update.yml</code> 定时（每日）或手动触发 → 实抓 → 快照 diff → 重建网页 / 小程序数据 → 有变化自动提交，GitHub Pages 随之更新；CHANGELOG 留痕。</li>
          <li><b>小程序</b>：随管道重建内嵌数据快照；真机发布仍需微信开发者工具上传与审核，教学原型<b>不含云端后台</b>，不声称已上线。</li>
          <li>「临时事件验证」注入的是<b>真实公告的历史重放</b>（__JUMPSHORT__），用于证明「变化 → 分数」链路，不是实时新事件。</li>
          <li>平台定位为教学演示原型：聚焦主要风险合规变化动态的把控，不宣称覆盖全部法规。</li>
        </ul>
      </div>
    </div>
  </section>

  <section id="kb">
    <h2><span class="no">08</span>知识库与检索问答（RAG 的「检索」部分）</h2>
    <p class="lead">用本地检索（RAG 思路）构建分类知识库；新闻结构化后更新进知识库。本平台把结构化公告与指标口径写入分类知识库，检索在浏览器本地完成，不调用大模型。</p>
    __KBSEC__
  </section>

  <section id="ai">
    <h2><span class="no">09</span>AI 使用声明 · 复现</h2>
    <div>
      <div class="card"><h3 style="margin:0 0 8px;font-size:15px;color:var(--p)">AI 使用声明（摘要）</h3>
        <p class="small" style="margin:0 0 10px"><b>工具</b>：WorkBuddy（Tencent Hunyuan Hy），2026-11-09 至 2026-12-10。<br>
        <b>用途</b>：资料检索、数据源实抓、Python 代码、图表与网页生成、Markdown / PDF 排版、Prompt 留痕。<br>
        <b>未使用 AI 的部分</b>：选题与题目细化、五维口径与权重的最终定稿、风险系数公式、流程设计、验证方案、报告核心论述；人工核验（手工复算 1 个分数、抽查 30 条）。<br>
        <b>人工核验方式</b>：台账 <code>50 人工核验表</code>；网页矩阵每格可展开复算；网页与台账数字同源。<br>
        <b>完整留痕</b>：<code>prompts/2026-11-09至11-30.md</code>（13 次记录：工具 / 版本 / 日期 / ≥3 条关键提示词 / 核验方式 / 未用 AI 部分）。<br>
        <b>承诺书</b>：同文件文末《原创性与 AI 使用承诺书》，由本人核实后亲笔签署。</p>
        <h3 style="margin:14px 0 8px;font-size:15px;color:var(--p)">复现</h3>
        <div class="formula" style="font-size:12px">python code/fetch_risk_sources.py<br>python code/snapshot_pipeline.py<br>python code/fetch_watchlist.py<br>python code/build_legal_rules.py<br>python code/build_ledger.py<br>python code/build_knowledge_base.py<br>python code/build_web.py<br>python code/build_map.py<br>python code/build_miniprogram_data.py<br>python code/build_report.py<br>python code/verify_web.py &amp;&amp; python code/verify_map.py</div>
        <p class="small muted" style="margin:0">依赖：Python 标准库 + 系统 curl + openpyxl / xlrd / numpy / matplotlib / Pillow，无需 API key；PDF 用本机 Microsoft Edge 打印。网页由 Python 生成，ECharts 与合规边界、台账数据全部内嵌，<code>file://</code> 双击与 GitHub Pages 均可离线打开。</p>
      </div>
    </div>
  </section>
</div>
<footer><div class="wrap">
  深圳大学《大数据分析》2026 秋 · 项目四教学原型　｜　数据抓取 __FETCH__　｜　生成 __GENERATED__<br>
  数据来源与许可：World Bank Open Data（免费·须署名）、OpenSanctions（CC BY-NC 4.0·限非商业·须署名）、商务部贸易救济局（政府公开信息·注明来源）、Chinn-Ito（学术公开数据集·注明引用）、<b>UN Comtrade（选国依据出口额；数据版权归联合国统计司，仅引用少量汇总值并标注 Source: UN Comtrade，不整体再分发）</b>、阿里云 DataV.GeoAtlas（边界源自高德）、Apache ECharts 5.x（Apache-2.0）。<br>
  本页所有分数为公开代理变量的相对排序，不构成法律意见或可对外发布的风险评级。
</div></footer>

<script>
const D = __DATA_JSON__;
const CM = {};
D.cells.forEach(c => CM[c.iso3 + '|' + c.dim] = c);
const NAME = {};
D.countries.forEach(c => NAME[c.iso3] = c.name);
const $ = id => document.getElementById(id);
function esc(s){return String(s===null||s===undefined?'':s).replace(/[&<>"']/g,function(c){
  return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c];});}

/* 输入公司名「或描述它的业务」→ 感知各国风险。
   业务描述调整关注优先级的阅读顺序，并决定业务加权综合分的维度权重；不改各维度分数与方向。 */
function matchBusiness(text){
  const t=String(text||''), hits=[];
  D.business_rules.forEach(function(r){
    const kw=r.keys.filter(function(k){return t.indexOf(k)>=0;});
    if(kw.length) hits.push({dim:r.dim,kw:kw,why:r.why,n:kw.length});
  });
  hits.sort(function(a,b){return b.n-a.n;});
  return hits;
}
function renderBizRules(){
  let h='<p class="small muted" style="margin:0 0 8px">规则表在教学演示中公开可查：命中关键词 → 把对应维度的关注提示与处置清单排到前面；'+
        '<b>各维度分数、归一化方向、min/max 一律不变</b>（唯一真源为台账 40 行）；命中的维度在「业务加权综合分」中权重取 1.5，其余为 1，等权综合分同时给出。规则表与权重为执行层建议值，本人可复核或调整。</p>'+
        '<table><thead><tr><th style="width:130px">关注维度</th><th>命中关键词</th><th>为什么该业务要关注</th></tr></thead><tbody>';
  D.business_rules.forEach(function(r){
    h+='<tr><td><b>'+esc(r.dim)+'</b></td><td class="small">'+r.keys.map(function(k){return '<span class="kw">'+esc(k)+'</span>';}).join('')+
       '</td><td class="small">'+esc(r.why)+'</td></tr>';
  });
  h+='</tbody></table><p class="small muted" style="margin:8px 0 0">关键词匹配为确定性字符串规则，不做语义推断、不调用云端模型、不含法律判断；企业名称与经营内容只在浏览器本地参与匹配。</p>';
  $('bizRules').innerHTML=h;
}
function bizHtml(scope,hits){
  let h='<div class="biz"><b>业务描述解析</b>（本地关键词规则 · 各维度分数不变）：';
  if(!scope) h+='未填写经营内容，按所选市场展示完整五维国别基线。';
  else if(!hits.length) h+='未命中规则表关键词，按所选市场展示完整五维基线，不额外调整优先级。';
  else{
    h+='命中 <b>'+hits.length+'</b> 个关注维度：<b>'+hits.map(function(x){return esc(x.dim);}).join('、')+
       '</b>；下方关注提示与处置清单按此优先级排列。<br>命中词：'+
       hits.slice(0,3).map(function(x){return x.kw.slice(0,4).map(function(k){return '<span class="kw">'+esc(k)+'</span>';}).join('');}).join('')+
       '<br><span class="muted">首要理由：'+esc(hits[0].why)+'</span>'+
       '<br><span class="muted">业务加权综合分：命中维度权重 1.5、其余维度 1，归一化后加权平均；等权综合分同时保留。</span>';
  }
  h+=' <span class="muted">输入不出本机、不上传、不落盘。</span></div>';
  return h;
}
/* 根据风险评估提供「法务咨询 / 解决方案」。
   以下为流程性动作模板（监测 / 核验 / 复核），不是法律结论。 */
function actionPlanHtml(alerts){
  let h='<div style="margin-top:14px"><b style="font-size:13px">合规处置清单 · 法务咨询 / 解决方案的执行层模板</b>'+
        ' <span class="small muted">按关注优先级排列；全部为流程动作，不是法律结论</span>';
  alerts.forEach(function(a){
    const p=D.action_plan[a.dim]; if(!p) return;
    const acts=p.levels[a.level]||[];
    h+='<div class="plan"><div class="plan-h"><span>'+esc(a.dim)+' · '+a.score.toFixed(1)+' 分 · '+esc(a.level)+'关注</span>'+
       '<span class="small muted">'+esc(p.freq)+'</span></div><div class="plan-b"><ul>';
    acts.forEach(function(x){h+='<li>'+esc(x)+'</li>';});
    h+='</ul><div class="plan-meta">'+
       '<div><b>监测源：</b>'+esc(p.monitor)+'</div><div><b>触发阈值：</b>'+esc(p.trigger)+'</div>'+
       '<div><b>复核频率：</b>'+esc(p.freq)+'</div><div><b>责任角色：</b>'+esc(p.owner)+'</div></div></div></div>';
  });
  h+='<p class="small muted" style="margin:8px 0 0">本清单为流程性提示，<b>不构成法律意见</b>；具体法务咨询意见与解决方案'+
     '由本人或执业律师出具。课程规定报告核心论述不得由 AI 代做。</p></div>';
  return h;
}

/* 框架级「全球的大致法律数据库」→ 规则 / 事件索引视图 */
function renderRuleSources(){
  let h='<table><thead><tr><th>数据源</th><th>许可 / 更新频率</th><th style="width:60px">条目</th></tr></thead><tbody>';
  D.rules.sources.forEach(function(s){
    h+='<tr><td><b>'+esc(s.name)+'</b><br><span class="rsrc">'+esc(s.kind)+'</span></td>'+
       '<td class="small">'+esc(s.license)+'<br><span class="muted">'+esc(s.freq)+'</span></td><td>'+s.count+'</td></tr>';
  });
  h+='</tbody></table><p class="small muted" style="margin:8px 0 0">'+esc(D.rules.meta.boundary_note)+'</p>';
  $('ruleSources').innerHTML=h;
}
function renderNotCovered(){
  let h='<table><thead><tr><th style="width:38%">维度 / 扩展位</th><th>依据与状态</th></tr></thead><tbody>';
  D.rules.not_covered.forEach(function(x){
    h+='<tr><td><b>'+esc(x.name)+'</b></td><td class="small">'+esc(x.basis)+'<br><span class="muted">'+esc(x.status)+'</span></td></tr>';
  });
  h+='</tbody></table>';
  $('notCovered').innerHTML=h;
}
function renderScopeBasis(){
  $('scopeBasis').innerHTML=D.scope_basis.map(function(x){return '<li>'+esc(x)+'</li>';}).join('');
  const T=D.trade_scope;
  let h='';
  T.rows.forEach(function(r){
    const cell=function(v){return v===null? '<span class="muted">NA · 该端点无数据</span>' : v.toLocaleString('zh-CN');};
    h+='<tr><td><b>'+esc(r.name)+'</b></td><td>'+esc(r.iso3)+'</td><td>'+esc(r.code)+'</td>'+
       r.series.map(function(s){return '<td>'+cell(s.yi)+'</td>';}).join('')+
       '<td>'+(r.share===null? '<span class="muted">NA</span>' : '<b>'+r.share.toFixed(2)+'%</b>')+'</td>'+
       '<td>'+(r.trend===null? '<span class="muted">NA</span>' :
         (r.trend>=0? '<span style="color:#c0392b">+'+r.trend.toFixed(1)+'%</span>' :
                      '<span style="color:#27865a">'+r.trend.toFixed(1)+'%</span>'))+'</td></tr>';
  });
  $('tradeBody').innerHTML=h;
  $('tradeFetch').textContent=T.fetch;
  const na=T.rows.filter(function(r){return r.share===null;}).map(function(r){return r.name;});
  $('tradeNote').innerHTML='<b>数据边界（如实标注）</b>：'+T.latest_year+' 年中国出口总额 '+
    T.world_yi.toLocaleString('zh-CN')+' 亿美元；'+T.covered_count+' 国数据可得，合计占 '+
    T.covered_share+'%。<b>'+esc(na.join('、')||'无')+'</b>：UN Comtrade 公开预览端点对 '+
    'partnerCode=356 的 2023 / 2024 / 2025 逐年请求均返回 count=0（HTTP 200，非请求失败），'+
    '镜像口径亦无数据，故该国份额按「NA」留空，不填造数字；印度入选依据是南亚代表市场与'+
    '贸易救济事件高发，属于定性依据。年度值可能随各国报送继续修订，已并列 2023–2025 三年供核对。'+
    'API 字段 isReported=false / isAggregate=true，为 Comtrade 聚合口径，'+
    '与中国海关直接上报口径可能不一致，仅作相对规模说明，不作为精确贸易统计对外引用。';
}
function initRuleFilters(){
  const uniq=function(a){return [...new Set(a)];};
  $('rKind').innerHTML='<option value="">全部类型</option>'+uniq(D.rules.items.map(function(r){return r.kind;})).map(function(x){return '<option>'+esc(x)+'</option>';}).join('');
  $('rDim').innerHTML='<option value="">全部维度</option>'+D.dimensions.map(function(x){return '<option>'+esc(x)+'</option>';}).join('');
  $('rCountry').innerHTML='<option value="">全部国家 / 地区</option>'+uniq(D.rules.items.map(function(r){return r.country;})).sort().map(function(x){return '<option>'+esc(x)+'</option>';}).join('');
  ['rKind','rDim','rCountry'].forEach(function(id){$(id).addEventListener('change',renderRules);});
  $('rKw').addEventListener('input',renderRules);
  $('rReset').addEventListener('click',function(){
    ['rKind','rDim','rCountry'].forEach(function(id){$(id).value='';}); $('rKw').value=''; renderRules();
  });
  renderRules();
}
function renderRules(){
  const k=$('rKind').value,d=$('rDim').value,c=$('rCountry').value,kw=$('rKw').value.trim().toLowerCase();
  const rows=D.rules.items.filter(function(r){
    return (!k||r.kind===k)&&(!d||r.dimension===d)&&(!c||r.country===c)&&
      (!kw||(r.title+' '+r.source+' '+r.note+' '+r.country+' '+r.dimension).toLowerCase().indexOf(kw)>=0);
  });
  $('ruleStat').innerHTML='当前筛选命中 <b>'+rows.length+'</b> / '+D.rules.items.length+' 条　｜　'+
    '覆盖 <b>8</b> 个评分市场 + <b>'+D.rules.meta.watch_countries+'</b> 个扩展观察国 + 全球级数据集　｜　'+
    '源数据时间 '+esc(D.rules.meta.source_stamp)+'。'+esc(D.rules.meta.scope_note);
  let h='<thead><tr><th style="width:52px">编号</th><th>类型</th><th>国家 / 地区</th><th>维度</th>'+
        '<th>条目（点开看说明与来源 URL）</th><th style="width:88px">日期</th></tr></thead><tbody>';
  if(!rows.length) h+='<tr><td colspan="6" class="muted">没有匹配条目，请放宽筛选条件。</td></tr>';
  rows.forEach(function(r){
    const cls=r.kind.indexOf('公告')>=0?'n1':(r.kind.indexOf('指标')>=0?'n2':'');
    h+='<tr><td class="small">'+esc(r.id)+'</td><td><span class="kind '+cls+'">'+esc(r.kind)+'</span></td>'+
       '<td class="small">'+esc(r.country)+'</td><td class="small">'+esc(r.dimension)+'</td><td>'+
       '<details><summary style="cursor:pointer">'+esc(r.title)+'</summary><div class="small muted" style="margin:6px 0 0">'+
       esc(r.note)+'<br><b>来源</b>：'+esc(r.source)+'<br><b>URL（纯文本，可复制核验）</b>：<code>'+esc(r.url)+'</code></div></details></td>'+
       '<td class="small">'+(r.date?esc(r.date):'<span class="muted">未标注</span>')+'</td></tr>';
  });
  h+='</tbody>';
  $('ruleTable').innerHTML=h;
}

function heat(s){
  if(s === null || s === undefined || s === 'NA') return {bg:'#f1f3f5', fg:'#8b95a1', txt:'NA'};
  const v = Number(s);
  let o = {bg:'#e8f5ee', fg:'#146c43'};
  if(v>=80) o={bg:'#fde8e8',fg:'#b91c1c'};
  else if(v>=60) o={bg:'#fdeada',fg:'#b45309'};
  else if(v>=40) o={bg:'#fff6dd',fg:'#8a6100'};
  else if(v>=20) o={bg:'#f0f7e6',fg:'#4d7c0f'};
  o.txt = v.toFixed(1);
  return o;
}
function marketScore(iso,focus){
  /* 等权综合分：五维得分平均；focus 传入命中的维度集合时为「业务加权综合分」（命中维度 1.5，其余 1） */
  let s=0,w=0,n=0;
  D.dimensions.forEach(d=>{const c=CM[iso+'|'+d]; if(c && typeof c.score==='number'){const wt=(focus&&focus[d])?1.5:1; s+=c.score*wt; w+=wt; n++;}});
  return w ? {s:s/w, n:n} : {s:null,n:0};
}
function renderMatrix(){
  let h='<thead><tr><th>国家</th>';
  D.dimensions.forEach(d=>h+='<th>'+d+'</th>');
  h+='<th>综合分（5 维等权）</th></tr></thead><tbody>';
  D.countries.forEach(c=>{
    h+='<tr><td class="nm">'+c.name+' <span class="muted small">'+c.iso3+'</span></td>';
    D.dimensions.forEach(d=>{
      const cell=CM[c.iso3+'|'+d], o=heat(cell?cell.score:null);
      h+='<td class="c" style="background:'+o.bg+';color:'+o.fg+'" onclick="showCalc(\''+c.iso3+'\',\''+d+'\')">'+o.txt+'</td>';
    });
    const m=marketScore(c.iso3), o=heat(m.s===null?null:m.s);
    h+='<td class="c" style="background:'+o.bg+';color:'+o.fg+'">'+o.txt+'</td></tr>';
  });
  h+='</tbody>';
  $('heat').innerHTML=h;
}
function fnum(v){return typeof v==='number'?Number(v.toFixed(4)):v;}
function showCalc(iso,dim){
  const c=CM[iso+'|'+dim]; if(!c) return;
  let steps=[];
  if(typeof c.value==='number'){
    steps.push('原始值 x = <b>'+fnum(c.value)+'</b> '+c.unit+'（'+c.metric+'）');
    if(c.transform && c.transform!=='无') steps.push('极端值变换：'+c.transform+' = <b>'+fnum(c.tvalue)+'</b>（压缩极端值；台账 W 列）');
    else steps.push('极端值变换：无（指标取值本身有界；台账 W 列与 F 列相同）');
    const norm=(c.tvalue-c.tlo)/(c.thi-c.tlo);
    steps.push('变换后本批最小 min = <b>'+fnum(c.tlo)+'</b>；最大 max = <b>'+fnum(c.thi)+'</b>（同维度 8 国，台账 X、Y 列）');
    steps.push('归一化 = ('+fnum(c.tvalue)+' − '+fnum(c.tlo)+') / ('+fnum(c.thi)+' − '+fnum(c.tlo)+') = <b>'+norm.toFixed(4)+'</b>');
    steps.push('方向 <b>'+c.direction+'</b>：'+(c.direction==='负向'?'翻转 → 1 − '+norm.toFixed(4)+' = <b>'+(1-norm).toFixed(4)+'</b>':'不翻转'));
    steps.push('× 100 → <b>'+Number(c.score).toFixed(1)+' 分</b>（与台账 R 列一致）');
  } else {
    steps.push('该国无此指标数据 → <b>NA</b>。不得解释为 0 分，报告须列明缺失原因。');
  }
  let h='<h3>'+c.name+' × '+c.dim+' = '+(typeof c.score==='number'?Number(c.score).toFixed(1)+' 分':'NA')+'</h3><ol>';
  steps.forEach(s=>h+='<li>'+s+'</li>');
  h+='</ol><div class="kv">';
  [['指标',c.metric],['数据来源',c.source],['许可与使用边界',c.license],['更新频率',c.freq],
   ['数据年份 / 日期',c.period+' · 抓取 '+c.date],['数据等级',c.grade],['状态',c.state],['备注',c.note]]
   .forEach(p=>h+='<div><b>'+p[0]+'：</b>'+p[1]+'</div>');
  h+='</div><p class="small muted" style="margin:12px 0 0">所有指标为公开代理变量，非法律风险的直接度量；方向、权重与降维步骤见台账「20 口径说明」。</p>';
  $('calc').innerHTML=h;
}
function computeProfile(key, isos, focus){
  const f=D.firms.find(x=>x.key===key);
  const byDim={}, mk=[];
  D.dimensions.forEach(d=>{
    let a=[]; isos.forEach(i=>{const c=CM[i+'|'+d]; if(c&&typeof c.score==='number') a.push(c.score);});
    byDim[d]=a.length?Math.round(a.reduce((x,y)=>x+y,0)/a.length*10)/10:null;
  });
  const fw={}; (focus||[]).forEach(d=>{fw[d]=1;});
  isos.forEach(i=>{const m=marketScore(i), w=marketScore(i,fw); mk.push({iso3:i,name:NAME[i],score:m.s===null?null:Math.round(m.s*10)/10,score_w:w.s===null?null:Math.round(w.s*10)/10,n:m.n});});
  const ov=mk.filter(m=>m.score!==null).map(m=>m.score);
  const overall=ov.length?Math.round(ov.reduce((x,y)=>x+y,0)/ov.length*10)/10:null;
  const ow=mk.filter(m=>m.score_w!==null).map(m=>m.score_w);
  const overallW=ow.length?Math.round(ow.reduce((x,y)=>x+y,0)/ow.length*10)/10:null;
  const alerts=[];
  D.dimensions.forEach(d=>{
    const v=byDim[d]; if(v===null) return;
    const level=v>=70?'高':(v>=40?'中':'低');
    const advice=v>=70?'本批 8 国相对位置偏高，建议优先核对最新公告 / 数据':(v>=40?'建议纳入常规监控，下次快照后复核':'相对位置较低，保持定期更新即可');
    const m=D.method.find(x=>x.dim===d);
    alerts.push({dim:d,score:v,level:level,advice:advice,source:m?m.source:''});
  });
  return {firm:f,isos:isos,byDim:byDim,mk:mk,overall:overall,overallW:overallW,focus:fw,alerts:alerts};
}
function renderProfile(){
  const key=$('firmSel').value;
  const isos=[...document.querySelectorAll('#mkbox input:checked')].map(x=>x.value);
  const scope=$('scope').value.trim();
  if(!isos.length){$('result').innerHTML='<p class="muted">请至少勾选一个目标市场。</p>';return;}
  const bh=matchBusiness(scope);
  const p=computeProfile(key,isos,bh.map(x=>x.dim));
  const focus={}; bh.forEach(function(x,i){focus[x.dim]=i;});
  const alerts=p.alerts.slice().sort(function(a,b){
    const fa=focus[a.dim]===undefined?99:focus[a.dim], fb=focus[b.dim]===undefined?99:focus[b.dim];
    return fa-fb || b.score-a.score;
  });
  let h='<div class="score-hero"><div><div class="big">'+(p.overall===null?'NA':p.overall)+'<small> / 100</small></div>'+
    '<div class="txt">所选市场综合风险（5 维等权）'+(bh.length?'　｜　业务加权 <b>'+(p.overallW===null?'NA':p.overallW)+'</b>':'')+'</div></div><div class="txt">'+
    '<b>'+p.firm.name+'</b> · '+p.firm.industry+'<br>重点市场 '+isos.length+' 个 ｜ 数据 '+D.meta.fetch_stamp.slice(0,10)+'</div></div>';
  h+=bizHtml(scope,bh);
  h+='<div><b style="font-size:13px">五维风险系数</b> <span class="small muted">（分数越高 = 本批 8 国中相对越不利；NA ≠ 0 分）</span>';
  D.dimensions.forEach(d=>{
    const v=p.byDim[d], o=heat(v);
    h+='<div class="dimrow"><span>'+d+'</span><div class="bar"><i style="width:'+(v===null?0:v)+'%;background:'+o.fg+'"></i></div>'+
      '<span style="text-align:right;color:'+o.fg+';font-weight:600">'+(v===null?'NA':v.toFixed(1))+'</span></div>';
  });
  h+='</div>';
  h+='<div style="margin-top:14px"><b style="font-size:13px">各市场综合分</b>'+(bh.length?' <span class="small muted">（等权 ｜ 业务加权）</span>':'')+'<div class="mkrow">';
  p.mk.forEach(m=>h+='<span class="chip">'+m.name+' <b>'+(m.score===null?'NA':m.score.toFixed(1))+'</b>'+(bh.length?' ｜ <b>'+(m.score_w===null?'NA':m.score_w.toFixed(1))+'</b>':'')+(m.n<5?' <span class="muted">('+m.n+' 维)</span>':'')+'</span>');
  h+='</div></div>';
  h+='<div style="margin-top:14px"><b style="font-size:13px">法务关注提示（由分数机械映射）</b> <span class="small muted">按业务描述命中优先级排列，分数不变</span>';
  alerts.forEach(a=>h+='<div class="alert '+a.level+'"><span class="tag">'+a.level+'</span><b>'+a.dim+' '+a.score.toFixed(1)+' 分</b>：'+a.advice+'。<br><span class="muted small">核对来源：'+a.source+(focus[a.dim]!==undefined?' ｜ <b>业务命中：优先关注</b>':'')+'</span></div>');
  h+='</div>';
  h+=actionPlanHtml(alerts);
  const na=p.mk.filter(m=>m.n<5);
  if(na.length) h+='<p class="small" style="color:#8a6100">注意：'+na.map(m=>m.name).join('、')+' 有维度无数据，综合分按有效维数计算；NA 不得解释为 0 分。</p>';
  h+='<p class="small muted" style="border-top:1px solid var(--line);padding-top:10px;margin-bottom:0">'+
    '口径边界：分数由目标市场国别基线决定，唯一真源为 <code>data/risk-score-ledger.xlsx</code> 40 行；'+
    '业务描述不改变各维度分数与方向；业务加权综合分只调整维度权重（命中维度 1.5，其余 1），等权综合分同时给出。'+
    '以上为公开代理变量的相对排序与流程性提示，<b>不构成法律意见</b>。</p>';
  $('result').innerHTML=h;
}
function renderFirmCards(){
  let h='';
  D.firms.forEach(f=>{
    const p=D.firm_profiles[f.key];
    h+='<div class="firmcard" onclick="pick(\''+f.key+'\')"><h3>'+f.name+'</h3>'+
      '<div class="small muted">'+f.industry+'</div><div class="fs">'+(p.overall===null?'NA':p.overall)+'</div>'+
      '<div class="mk">'+p.markets.map(m=>m.name+' '+(m.score===null?'NA':m.score.toFixed(1))).join(' · ')+'</div>'+
      '<p class="small muted" style="margin:8px 0 0">重点维度：'+f.topics+'</p></div>';
  });
  $('firmcards').innerHTML=h;
}
function pick(key){
  const f=D.firms.find(x=>x.key===key);
  $('firmSel').value=key; $('scope').value=f.scope;
  document.querySelectorAll('#mkbox input').forEach(x=>x.checked=f.markets.includes(x.value));
  renderProfile();
  document.getElementById('query').scrollIntoView({behavior:'smooth',block:'start'});
}
function init(){
  $('firmSel').innerHTML=D.firms.map(f=>'<option value="'+f.key+'">'+f.name+' · '+f.industry+'</option>').join('');
  $('mkbox').innerHTML=D.countries.map(c=>'<label><input type="checkbox" value="'+c.iso3+'"> '+c.name+'</label>').join('');
  $('firmSel').addEventListener('change',()=>{
    const f=D.firms.find(x=>x.key===$('firmSel').value);
    $('scope').value=f.scope;
    document.querySelectorAll('#mkbox input').forEach(x=>x.checked=f.markets.includes(x.value));
    renderProfile();
  });
  $('mkbox').addEventListener('change',renderProfile);
  $('scope').addEventListener('input',renderProfile);
  $('runBtn').addEventListener('click',renderProfile);
  document.querySelectorAll('.ck').forEach(x=>x.addEventListener('change',()=>{
    try{localStorage.setItem('p4-confirm',JSON.stringify([...document.querySelectorAll('.ck')].map(c=>c.checked)));}catch(e){}
  }));
  try{const s=JSON.parse(localStorage.getItem('p4-confirm')||'[]');document.querySelectorAll('.ck').forEach((c,i)=>c.checked=!!s[i]);}catch(e){}
  renderMatrix(); renderFirmCards();
  renderBizRules(); renderRuleSources(); renderNotCovered(); renderScopeBasis(); initRuleFilters();
  const f0 = D.firms[0];
  $('scope').value = f0.scope;
  document.querySelectorAll('#mkbox input').forEach(x=>x.checked=f0.markets.includes(x.value));
  renderProfile();
}
init();
</script>
</body>
</html>
"""

json_str = json.dumps(PAYLOAD, ensure_ascii=False, default=str).replace("</", "<\\/")
out = (TEMPLATE
       .replace("__DATA_JSON__", json_str)
       .replace("__FETCH__", esc(PAYLOAD["meta"]["fetch_stamp"]))
       .replace("__OSRUN__", esc(PAYLOAD["meta"]["os_run"]))
       .replace("__KEYS__", esc(PAYLOAD["meta"]["key_count"]))
       .replace("__SCORED__", esc(PAYLOAD["meta"]["scored"]))
       .replace("__RULECOUNT__", esc(RULES["meta"]["rule_count"]))
       .replace("__GENERATED__", esc(PAYLOAD["meta"]["generated"]))
       .replace("__EVIDENCE__", SECTIONS["evidence"])
       .replace("__METHOD__", SECTIONS["method"])
       .replace("__DIMRED__", dimred_html())
       .replace("__MODEL__", esc(sm.MODEL_VERSION))
       .replace("__KB__", esc(KB_BADGE))
       .replace("__EXTEXT__", EX_TEXT)
       .replace("__DIRPOS__", DIR_POS)
       .replace("__DIRNEG__", DIR_NEG)
       .replace("__JUMPTEXT__", esc(JUMP_TEXT))
       .replace("__JUMPSHORT__", esc(JUMP_SHORT))
       .replace("__KBSEC__", kb_html()))
OUT_HTML.write_text(out, encoding="utf-8")

# ── 8. 生成 05 样例企业端到端报告（与网页同源） ─────────────────────────
md = []
md.append("# 05 · 三家样例企业端到端风险报告（阶段 3）\n")
md.append("**性质**：教学演示。所有分数来自 `data/risk-score-ledger.xlsx` 的 40 行真实数据，"
          "与 `web/index.html` 完全同源，可逐格复算。\n")
md.append("**红线**：企业信息为公开常识级描述，仅用于口径演示；"
          "本文的「关注提示」由分数机械映射，**不含任何具体法律结论、处罚事实或未经核实的数字**，"
          "不构成法律意见，也不可作为对外发布的风险评级。\n")
md.append("**口径**：v2.0（新闻结构化 + 两层降维），5 维等权平均，另给出业务加权综合分；方向 2 正向 + 3 负向；"
          "遇 NA 按有效维数平均。依据见 `04-口径与方向决策说明.md`。\n")
md.append(f"**数据时间**：{PAYLOAD['meta']['fetch_stamp']}　｜　"
          f"**OpenSanctions 版本**：{PAYLOAD['meta']['os_run']}　｜　"
          f"**World Bank lastupdated**：{PAYLOAD['meta']['wb_lastupdated']}\n")
md.append("**功能与定位对照**：输入公司名或业务描述即可感知各国风险；"
          "先建一个「全球的大致法律数据库」、只关注主要出口市场；数据全部本地化、实时更新与自动发布；"
          "风险关注规则变化带来的不确定性损失；交付法务咨询 / 解决方案。"
          "对应实现见网页「⑤ 全球合规规则库」「⑦ 本地化 / 自动发布 / 交付」与本报告「合规处置清单」小节。\n")
md.append("\n---\n")

for f in FIRMS:
    p = PROFILES[f["key"]]
    md.append(f"## {f['name']}　`{f['key']}`\n")
    md.append(f"| 项 | 内容 |")
    md.append(f"|---|---|")
    md.append(f"| 行业 | {f['industry']} |")
    md.append(f"| 经营范围（示例输入） | {f['scope']} |")
    md.append(f"| 重点目标市场 | {('、'.join(m['name'] for m in p['markets']))}（仅本批 8 国内的建议市场） |")
    md.append(f"| 重点风险维度 | {f['topics']} |")
    md.append(f"| **综合风险分** | **{p['overall']} / 100**（所选市场 5 维等权平均） |")
    md.append(f"| **业务加权综合分** | **{p['overall_w']} / 100**（"
              + (f"命中维度 {'、'.join(p['focus'])} 权重 1.5，其余 1" if p["focus"] else "未命中规则表关键词，与等权相同") + "） |")
    md.append(f"| 最高分市场 | {p['highest']['name']} {p['highest']['score']} 分 |\n" if p["highest"] else "\n")
    md.append(f"> 备注：{f['note']}。本表不含企业法律风险的事实性断言。\n")

    md.append("### 五维风险系数\n")
    md.append("| 维度 | 跨市场均分 | 方向 | 数据来源 |")
    md.append("|---|---|---|---|")
    for d in DIMENSIONS:
        v = p["by_dim"][d]
        m = M_BY_DIM[d]
        md.append(f"| {d} | {v if v is not None else 'NA'} | {m['direction']} | {m['source']} |")
    md.append("")

    md.append("### 分市场明细\n")
    md.append("| 市场 | 等权综合分 | 业务加权综合分 | 有效维数 | " + " | ".join(DIMENSIONS) + " |")
    md.append("|---|---|---|---|" + "---|" * len(DIMENSIONS))
    for m in p["markets"]:
        vals = []
        for d in DIMENSIONS:
            c = CELLMAP[(m["iso3"], d)]
            vals.append(str(c["score"]) if isinstance(c["score"], (int, float)) else "NA")
        md.append(f"| {m['name']} | {m['score']} | {m['score_w']} | {m['n_dim']} / 5 | " + " | ".join(vals) + " |")
    md.append("")

    md.append("### 法务关注提示（由分数机械映射）\n")
    for a in p["alerts"]:
        md.append(f"- **[{a['level']}] {a['dim']} {a['score']} 分**：{a['advice']}。核对来源：{a['source']}。")
    if p["na_dims"]:
        md.append(f"- **数据缺失**：{'、'.join(p['na_dims'])} 在所选市场含 NA，综合分按有效维数计算；NA 不得解释为 0 分。")
    md.append("")

    md.append("### 合规处置清单 · 法务咨询 / 解决方案的执行层模板\n")
    md.append("> 依据「根据风险评估提供法务咨询 / 解决方案」的定位。"
              "以下**全部为流程性动作**（监测 / 核验 / 复核 / 提请），**不是法律结论**，"
              "不含法条适用、处罚判断或合规结论；具体法务咨询意见与解决方案由本人或执业律师出具，"
              "或由执业律师出具。课程规定报告核心论述不得由 AI 代做。\n")
    md.append("| 维度 | 分数 / 档位 | 建议动作（流程性） | 监测源 | 触发阈值 | 复核频率 | 责任角色 |")
    md.append("|---|---|---|---|---|---|---|")
    for a in p["alerts"]:
        ap = ACTION_PLAN[a["dim"]]
        acts = "；".join(ap["levels"][a["level"]])
        md.append(f"| {a['dim']} | {a['score']} / {a['level']} | {acts} | {ap['monitor']} | "
                  f"{ap['trigger']} | {ap['freq']} | {ap['owner']} |")
    md.append("")

    md.append("### 业务描述如何参与查询\n")
    biz = [r for r in BUSINESS_RULES if any(k in f["scope"] for k in r["keys"])]
    md.append(f"- 示例经营范围：`{f['scope']}`；按公开的确定性关键词规则表命中 **{len(biz)}** 个关注维度："
              f"{('、'.join(r['dim'] for r in biz)) if biz else '未命中，按完整五维基线展示'}。")
    md.append("- 该映射**调整关注提示与处置清单的阅读优先级**，并决定业务加权综合分的维度权重（命中维度 1.5，其余 1）；"
              "各维度分数与方向不变（口径见 `04-口径与方向决策说明.md`）；匹配在浏览器本地完成，输入不出本机。")
    md.append("- 目标是「输入公司名或描述业务即可感知各国风险」，本表即该功能的可核验记录；"
              "规则库（框架级全球合规规则 / 事件索引）见 `data/legal_rules.json` 与网页「⑤ 全球合规规则库」一节。\n")

    md.append("### 该画像与「自动更新」的关联\n")
    j = PAYLOAD["evidence"]["jump"]
    md.append(f"- 平台已跑通「新公告 → 分数跳变」：{j['date']} 新增 {j['new']} 条公告，"
              f"最大变化 {j['max_delta']} 分（{'、'.join((j['titles'] or [])[:2])}）。")
    md.append(f"- 该企业重点维度中，贸易合规来自商务部公告文本，属每日可更新源；"
              f"地缘政治合规来自 OpenSanctions 每日版本 + 官方 delta；"
              f"其余三维为年度数据：World Bank 法治指数与 LPI、Chinn-Ito 资本账户开放度（更新频率低于前两者）。")
    md.append(f"- 稳健性观察：{ZERO_NOTE}（公告按日重放共 {REPLAY.get('announcement_replay_total_days')} 个日期。）\n")
    md.append("---\n")

md.append("## 三家企业横向对比\n")
md.append("| 企业 | 行业 | 重点市场数 | 等权综合分 | 业务加权综合分 | 最高分维度 | 用途 |")
md.append("|---|---|---|---|---|---|---|")
for f in FIRMS:
    p = PROFILES[f["key"]]
    top = max((a for a in p["alerts"]), key=lambda x: x["score"], default=None)
    top_txt = f"{top['dim']} {top['score']}" if top else "NA（本轮无有效维度）"
    md.append(f"| {f['name']} | {f['industry']} | {len(p['markets'])} | {p['overall']} | {p['overall_w']} | "
              f"{top_txt} | 检验跨行业可区分性 |")
md.append("\n三家跨行业样例共同支撑「结果验证」：若 5 维口径有效，不同行业 × 不同市场应产生可解释的差异；"
          "若三者分数趋同，则说明口径区分度不足，需回到 `20 口径说明` 调整。\n")
md.append("\n## 复现\n")
md.append("```bash\npython code/fetch_risk_sources.py && python code/snapshot_pipeline.py \\\n"
          "  && python code/fetch_watchlist.py && python code/build_legal_rules.py \\\n"
          "  && python code/build_ledger.py && python code/build_knowledge_base.py && python code/build_web.py\n```\n")
md.append("本文件由 `code/build_web.py` 自动生成，请勿手工改动数字；改口径请改脚本后重跑。\n")

OUT_MD.write_text("\n".join(md), encoding="utf-8")

print(f"生成 {OUT_HTML.relative_to(ROOT)}  ({OUT_HTML.stat().st_size:,} bytes)")
print(f"生成 {OUT_MD.relative_to(ROOT)}  ({OUT_MD.stat().st_size:,} bytes)")
print(f"台账 40 行 · 有分数 {PAYLOAD['meta']['scored']} · NA {PAYLOAD['meta']['na']}")
for f in FIRMS:
    print(f"  {f['name']}: 综合分 {PROFILES[f['key']]['overall']} · 市场 {f['markets']}")
