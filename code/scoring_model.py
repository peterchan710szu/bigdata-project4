# -*- coding: utf-8 -*-
"""
v2.0 评分模型（唯一计算真源）：把「文本 + 指标」的多维信息降成 0-100 风险系数

课堂依据（2026-12-10 项目四二次说明）：
  「我们要给出风险的系数……需要涉及到降维，把文本的多维信息降成一个低维度的数字信息」
  「非常像我们创建一些指数……需要有很多维度的统计数据，但是最终你只报告一个数据」

本模块把「降维」拆成两层，每一步都可复算：
  第一层（维度内）：一条公告的 措施类型 / 进展阶段 / 措施方向 / 时间远近 四个文本特征
                    → 加权求和成「贸易合规指数」；其余维度取一个公开指标值。
                    再做极端值变换（取对数）与 min-max 标准化 → 该维度的 0-100 分。
  第二层（跨维度）：5 个维度分 → 按权重合成综合分（等权基线，或按业务描述加权）。

v2.0 相对 v1.0（已提交报告版）的四处修订：
  1. 贸易合规：由「首页国名出现次数」改为「结构化公告加权指数」（新闻结构化后再量化）。
  2. 合同法务：由「开办企业所需天数」改为 World Bank 法治指数（WGI Rule of Law，GOV_WGI_RL.EST）。
  3. 资本流动及结算：由「FDI 净流入占 GDP 比重」改为 Chinn-Ito 资本账户开放度指数（KAOPEN）。
  4. 极端值处理：计数类指标先取 log(1+x) 再归一化，避免个别极端值压缩其余国家。

诚信约束：所有数值来自真实抓取结果；权重表是执行层的建议默认值，公开可查、可调整，
不含法律判断。权重与口径的最终确认属本人职责。
"""
from __future__ import annotations

import datetime as dt
import json
import math
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
MODEL_VERSION = "v2.0"

DIMENSIONS = ["贸易合规", "地缘政治合规", "合同法务", "物流航运合规", "资本流动及结算"]

# 维度 → 指标定义。direction：正向 = 数值越大越不利；负向 = 数值越大越有利。
# transform：log1p = 先取 log(1+x) 压缩极端值；none = 不变换。
SPEC = {
    "贸易合规": dict(
        direction="正向", transform="log1p", source_key="trade_index",
        metric="商务部贸易救济局结构化公告加权指数（类型 × 阶段 × 方向 × 时间衰减）", unit="加权指数",
        source="商务部贸易救济局 trb.mofcom.gov.cn（首页公告，结构化后累积）",
        license="政府公开信息 · 注明来源 · 控频抓取", freq="随站点更新（每日抓取）",
        grade="B+", note="仅首页样本，非全量公告库；公告按日累积进知识库，不因滚出首页而丢失。",
    ),
    "地缘政治合规": dict(
        direction="正向", transform="log1p", source_key="sanctions",
        metric="三大制裁清单中该国相关目标数合计（UN + OFAC SDN + EU FSF）", unit="个",
        source="OpenSanctions statistics.json（按国 targets.countries）",
        license="CC BY-NC 4.0 · 限本课程非商业用途 · 须署名", freq="每日（index run_time）",
        grade="A", note="公开统计值；先取对数再归一化，避免个别极端值把其余国家压缩到接近 0 分。",
    ),
    "合同法务": dict(
        direction="负向", transform="none", source_key="GOV_WGI_RL.EST",
        metric="法治指数（World Bank WGI Rule of Law 估计值，GOV_WGI_RL.EST）", unit="−2.5~2.5",
        source="World Bank Open Data API（WGI）", license="World Bank 开放数据 · 免费 · 须署名",
        freq="年度", grade="A−",
        note="法治水平越高，合同履行与争议解决越有保障，故按负向计分；仍是国别制度环境代理，不是单个合同的胜负预测。",
    ),
    "物流航运合规": dict(
        direction="负向", transform="none", source_key="LP.LPI.OVRL.XQ",
        metric="物流绩效指数 LPI 总体得分（LP.LPI.OVRL.XQ）", unit="1-5 分",
        source="World Bank Open Data API", license="World Bank 开放数据 · 免费 · 须署名",
        freq="2022 年版", grade="A",
        note="LPI 越高物流越顺畅，故按负向计分；版本有滞后。",
    ),
    "资本流动及结算": dict(
        direction="负向", transform="none", source_key="kaopen",
        metric="资本账户开放度指数（Chinn-Ito KAOPEN，数值越高越开放）", unit="指数",
        source="Chinn-Ito 官网数据集（作者 Hiro Ito 维护，年度）",
        license="学术公开数据集 · 注明引用 Chinn & Ito (2006) · 非商业教学用途",
        freq="年度", grade="B+",
        note="衡量外汇与资本管制强度（法律层面的开放程度），越开放结算摩擦越小，故按负向计分；取值呈阶梯状，同档国家会同分。",
    ),
}

# ── 新闻结构化：公告标题 → 四个文本特征 ───────────────────────────────────
# 措施类型权重：对出口经营的约束强度（执行层建议值）
TYPE_W = {
    "反倾销": 1.0, "反补贴": 1.0, "保障措施": 1.0, "反规避": 0.9,
    "337调查": 0.8, "国家安全调查": 0.9, "贸易壁垒调查": 0.7,
    "其他动态": 0.3, "程序性文件": 0.3, "制度性信息": 0.0,
}
# 进展阶段权重：越接近落地，影响越确定
STAGE_W = {
    "发起/立案": 1.0, "初裁": 0.8, "终裁/裁定/实施": 1.2,
    "复审": 0.8, "延长": 0.6, "程序性": 0.3, "不适用": 0.0,
}
# 措施方向权重
DIR_W = {
    "他国对华": 1.0,       # 目标市场对中国产品采取措施，直接影响出口
    "未明确针对中国": 0.6,  # 面向所有来源的调查 / 措施
    "中国对该市场": 0.4,   # 中国对该市场采取措施，反映双边贸易摩擦
    "不适用": 0.0,
}
HALF_LIFE_DAYS = 180      # 时间衰减半衰期：180 天后权重减半
UNDATE_W = 0.5            # 无日期条目的时间权重

NAME2ISO = [
    ("印度尼西亚", "IDN"), ("美国", "USA"), ("欧盟", "EUU"), ("欧洲", "EUU"), ("越南", "VNM"),
    ("印度", "IND"), ("巴西", "BRA"), ("阿联酋", "ARE"), ("墨西哥", "MEX"), ("俄罗斯", "RUS"),
    ("韩国", "KOR"), ("日本", "JPN"), ("土耳其", "TUR"), ("加拿大", "CAN"), ("澳大利亚", "AUS"),
    ("英国", "GBR"), ("泰国", "THA"), ("马来西亚", "MYS"), ("南非", "ZAF"), ("阿根廷", "ARG"),
    ("埃及", "EGY"), ("新西兰", "NZL"), ("美对", "USA"),
]
BATCH_ISO = ["USA", "DEU", "VNM", "IND", "BRA", "ARE", "MEX", "RUS"]
# 欧盟层面的措施适用于全部成员国；本批 8 国中受其影响的是德国
EU_MEMBER_IN_BATCH = ["DEU"]
PRODUCT_LEXICON = [
    "汽车", "电动汽车", "电池", "动力电池", "芯片", "半导体", "钢铁", "钢", "铝", "铜", "家电", "家具",
    "纺织", "服装", "光伏", "化工", "化学", "镁", "纸", "木制", "栅栏", "压缩机", "钢丝", "网", "醇",
    "芳纶", "磁线", "吸奶器", "摇椅", "自行车", "炊具", "牛肉", "猪肉", "打印", "办公设备", "多元醇",
    "对硝基甲苯", "正丙醇", "丙烯酸", "乙叉降冰片烯",
]

_RE_INST = re.compile(r"^中国-[^，。]{1,12}$|阿泽维多|WTO争端解决|培训班|工作会议|交流会议|合作机制|会议.*(?:召开|举行)|协定|自贸区|提案|案文|磋商|贸易政策审议|网址|世界贸易报告|秘书处.*报告|限制措施数量|综述")
_RE_PROC = re.compile(r"问卷|听证会|提示信息|征求意见|应诉|信息披露|接收公众评论")
_RE_TYPES = [
    ("反规避", re.compile(r"反规避")),
    ("反倾销", re.compile(r"反倾销")),
    ("反补贴", re.compile(r"反补贴")),
    ("保障措施", re.compile(r"保障措施")),
    ("337调查", re.compile(r"337")),
    ("国家安全调查", re.compile(r"国家安全")),
    ("贸易壁垒调查", re.compile(r"贸易壁垒调查")),
]
_RE_AGAINST_CN = re.compile(r"对[华我](?:国)?|对中国")
_RE_CN_ON = re.compile(r"原产于(.{1,14}?)的进口")
_RE_SOFT = re.compile(r"不对.*(?:采取|实施)|取消|终止|中止|不采取")


def structure_announcement(a: dict) -> dict:
    """把一条公告（编号 / 标题 / 日期 / 链接）结构化为知识条目。

    返回字段即知识库「新闻事件类」的标准字段：事件类型、进展阶段、措施方向、
    涉及市场、产品标签、性质（客观制度信息 / 动态事件）与四个权重。
    """
    t = a.get("title", "")
    hit = next(((k, rx) for k, rx in _RE_TYPES if rx.search(t)), None)
    if _RE_INST.search(t):
        mtype, stage, direction = "制度性信息", "不适用", "不适用"
    elif _RE_PROC.search(t) and not re.search(r"发起|立案|作出|裁定|启动", t):
        mtype, stage, direction = "程序性文件", "程序性", "未明确针对中国"
    elif hit:
        mtype = hit[0]
        if re.search(r"复审|日落|期终|期中", t):
            stage = "复审"
        elif "初裁" in t:
            stage = "初裁"
        elif re.search(r"发起|立案|启动|提起.*申请", t):
            stage = "发起/立案"
        elif "延长" in t:
            stage = "延长"
        elif re.search(r"终裁|裁定|决定|实施|采取|作出", t):
            stage = "终裁/裁定/实施"
        else:
            stage = "发起/立案"
        if _RE_AGAINST_CN.search(t):
            direction = "他国对华"
        elif _RE_CN_ON.search(t):
            direction = "中国对该市场"
        else:
            direction = "未明确针对中国"
        # 缓和型结果（决定不采取措施 / 取消 / 终止）：不构成新的风险事件，不计分
        if _RE_SOFT.search(t) and "调查" not in t:
            stage = "不适用"
    elif _RE_PROC.search(t):
        mtype, stage, direction = "程序性文件", "程序性", "未明确针对中国"
    else:
        mtype, stage, direction = "其他动态", "程序性", "未明确针对中国"

    # 涉及市场
    markets = []
    if direction == "中国对该市场":
        m = _RE_CN_ON.search(t)
        seg = m.group(1) if m else ""
        for name, iso in NAME2ISO:
            if name in seg:
                if iso == "EUU":
                    markets += EU_MEMBER_IN_BATCH
                elif iso in BATCH_ISO and iso not in markets:
                    markets.append(iso)
    else:
        if mtype == "337调查":
            markets.append("USA")          # 337 调查由美国国际贸易委员会发起
        else:
            # 措施发起方 = 标题里最先出现的国家 / 地区名（同一位置时长名称优先，避免「印度」误匹配「印度尼西亚」）
            pos = sorted((t.find(name), -len(name), iso) for name, iso in NAME2ISO if name in t)
            if pos:
                iso = pos[0][2]
                if iso == "EUU":
                    markets += EU_MEMBER_IN_BATCH
                elif iso in BATCH_ISO:
                    markets.append(iso)
        if direction == "他国对华":
            # 被一并针对的其他本批市场（如「美国对中国、越南和马来西亚……」中的越南）
            for name, iso in NAME2ISO:
                if iso in BATCH_ISO and iso != "USA" and name in t and iso not in markets:
                    markets.append(iso)
    products = [p for p in PRODUCT_LEXICON if p in t]
    return dict(
        key=a.get("key", ""), no=a.get("announcement_no", ""), title=t, date=a.get("date", ""),
        url=a.get("url", ""), mtype=mtype, stage=stage, direction=direction,
        markets=markets, products=products,
        nature="客观制度信息" if mtype == "制度性信息" else "动态事件",
        w_type=TYPE_W[mtype], w_stage=STAGE_W[stage], w_dir=DIR_W[direction],
    )


def announcement_weight(ev: dict, asof: str) -> float:
    """单条公告的加权强度：类型 × 阶段 × 方向 × 时间衰减"""
    base = ev["w_type"] * ev["w_stage"] * ev["w_dir"]
    if base <= 0:
        return 0.0
    if ev["date"]:
        d = (dt.date.fromisoformat(asof) - dt.date.fromisoformat(ev["date"])).days
        return base * (0.5 ** (max(d, 0) / HALF_LIFE_DAYS))
    return base * UNDATE_W


def trade_index(anns: list[dict], iso3_list: list[str], asof: str | None = None) -> tuple[dict, list[dict]]:
    """贸易合规指数：各国相关公告的加权强度之和（降维第一层的文本量化）"""
    evs = [structure_announcement(a) for a in anns]
    # 只有带日期的公告进入评分：时间衰减需要日期，无日期条目不推测日期，只进知识库。
    dated = [e for e in evs if e["date"]]
    asof = asof or (max(e["date"] for e in dated) if dated else dt.date.today().isoformat())
    idx = {i: 0.0 for i in iso3_list}
    for e in dated:
        w = announcement_weight(e, asof)
        for i in e["markets"]:
            if i in idx:
                idx[i] += w
    return idx, evs


def transform(v: float, mode: str) -> float:
    return math.log1p(max(v, 0.0)) if mode == "log1p" else float(v)


def normalize(v, lo, hi, direction: str):
    """变换后 min-max 归一化 + 方向处理；返回 (归一化, 得分)。缺值或无法比较时返回 (None, 'NA')"""
    if v is None or lo is None or hi is None or hi == lo:
        return None, "NA"
    norm = max(0.0, min(1.0, (v - lo) / (hi - lo)))
    if direction == "负向":
        norm = 1.0 - norm
    return norm, round(norm * 100, 1)


def load_kaopen(src: dict) -> dict:
    """risk_sources 里的 KAOPEN 最新值：{iso3: (value, year)}"""
    out = {}
    for iso3, rec in (src.get("kaopen") or {}).get("latest", {}).items():
        out[iso3] = (rec["value"], str(rec["year"]))
    return out


def build_rows(src: dict) -> tuple[list[dict], list[dict]]:
    """由一份抓取结果计算 40 行评分。返回 (rows, 结构化公告)。"""
    countries = [(c["name_zh"], c["iso3"]) for c in src["countries"]]
    iso_list = [i for _n, i in countries]
    fetch_date = src["fetched_at"][:10]
    wb_latest = {(r["iso3"], r["indicator"]): r for r in src["worldbank"].get("latest", [])}
    sanctions = src["opensanctions"].get("country_targets", {})
    kaopen = load_kaopen(src)
    idx, evs = trade_index(src["mofcom"].get("announcements", []), iso_list)
    dated = [e["date"] for e in evs if e["date"]]
    trade_asof = max(dated) if dated else ""

    def raw(name_zh, iso3, dim):
        """返回 (原始值, 数据年份/日期, 补充说明, 缺失原因)"""
        s = SPEC[dim]
        k = s["source_key"]
        if k == "trade_index":
            return idx.get(iso3), trade_asof, f"截至 {trade_asof or '无日期公告'} 的加权累计", ""
        if k == "sanctions":
            agg = sanctions.get(iso3) or {}
            by = agg.get("by_dataset", {})
            v = agg.get("total") if agg else None
            return v, (src["opensanctions"].get("run_time") or "")[:10], \
                f"UN {by.get('un_sc_sanctions', 0)} / OFAC {by.get('us_ofac_sdn', 0)} / EU {by.get('eu_fsf', 0)}", ""
        if k == "kaopen":
            if iso3 in kaopen:
                v, y = kaopen[iso3]
                return v, y, f"数据版本 {(src.get('kaopen') or {}).get('version_year', '')} 年", ""
            return None, "", "", "Chinn-Ito 数据集无此国数值（未填充推测值）"
        rec = wb_latest.get((iso3, k))
        if rec:
            return rec["value"], str(rec["year"]), "", ""
        return None, "", "", "World Bank 该指标无此国数据（未填充推测值）"

    vals = {dim: {(n, i): raw(n, i, dim)[0] for n, i in countries} for dim in DIMENSIONS}
    rows = []
    seq = 0
    for name_zh, iso3 in countries:
        for dim in DIMENSIONS:
            seq += 1
            s = SPEC[dim]
            v, period, extra, missing = raw(name_zh, iso3, dim)
            present = [x for x in vals[dim].values() if x is not None]
            lo = min(present) if present else None
            hi = max(present) if present else None
            tv = transform(v, s["transform"]) if v is not None else None
            tp = [transform(x, s["transform"]) for x in present]
            tlo, thi = (min(tp), max(tp)) if tp else (None, None)
            norm, score = normalize(tv, tlo, thi, s["direction"])
            note = s["note"]
            if extra:
                note = f"[{extra}] {note}"
            if missing:
                note = f"[NA 原因] {missing}；{note}"
            rows.append(dict(
                seq=seq, name=name_zh, iso3=iso3, dim=dim, metric=s["metric"], value=v,
                unit=s["unit"], period=period, date=fetch_date, source=s["source"],
                license=s["license"], freq=s["freq"], lo=lo, hi=hi, direction=s["direction"],
                norm=norm, weight=1.00 if v is not None else None, score=score,
                grade=s["grade"], state="已算（真实数据）" if v is not None else "NA · 缺该国数据",
                note=note, transform=("log(1+x)" if s["transform"] == "log1p" else "无"),
                tvalue=(round(tv, 6) if tv is not None else None),
                tlo=(round(tlo, 6) if tlo is not None else None),
                thi=(round(thi, 6) if thi is not None else None),
            ))
    return rows, evs


def pca_check(score_matrix: list[list[float]]) -> dict:
    """降维有效性检查：对「国家 × 5 维」分数矩阵做主成分分析。

    回答一个问题：把 5 维压成 1 个综合分，会保留多少信息？各维度是否重复？
    """
    try:
        import numpy as np
    except ImportError:
        return {"available": False, "note": "未安装 numpy，未做主成分检查"}
    x = np.array(score_matrix, dtype=float)
    if x.ndim < 2 or x.shape[0] < 3 or x.shape[1] < 2 or not np.isfinite(x).all():
        return {"available": False,
                "note": "有效分数的国家或维度不足（上游指标缺失时如实降级，未填充推测值），本轮未做主成分检查"}
    z = (x - x.mean(axis=0)) / x.std(axis=0, ddof=1)
    u, s, vt = np.linalg.svd(z, full_matrices=False)
    var = s ** 2 / (s ** 2).sum()
    return {
        "available": True, "n_countries": int(x.shape[0]), "n_dims": int(x.shape[1]),
        "explained_variance_ratio": [round(float(v), 4) for v in var],
        "pc1_loadings": [round(float(v), 4) for v in vt[0]],
        "corr": [[round(float(v), 3) for v in row] for row in np.corrcoef(x, rowvar=False).tolist()],
        "note": "对 8 国 × 5 维分数矩阵做主成分分析（变量已中心化并标准化）。",
    }


def load_json(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))
