# -*- coding: utf-8 -*-
"""
课堂口述（第七周逐字稿 P21–P24）落地 · 框架级「全球合规规则 / 事件索引」

老师原话要点：
  P21「你先得获取一个全球的、大致的这样一个法律数据库」
  P21「你只要关注主要的这个出口市场就行了」（很多国家不是主要出口目的地）
  P22「我这个项目是要求所有的这个东西的本地化…你可以调用其他的一些数据库，只要能满足它的功能」
  P23「不需要你了解所有的各个地方的法律，而是法律对你的业务造成的损失存在的风险」

因此本脚本**不编造任何法条**：只把已经真实抓取、已落盘、许可清晰的公开源，
结构化成一个「框架级规则 / 规则变动 / 清单 / 指标定义」索引，作为平台的规则库底座。
  - 完整法条全文、判例、当地语言法规不在本批范围，明确写入 not_covered / boundary_note。
  - 所有语料与索引本地落盘（data/legal_rules.json），网页内嵌，不依赖云端大模型或境外法条服务。
  - 未纳入本批 40 行评分的维度（海外劳工 / 环境 / 数据跨境 / 知识产权 / 数字服务出口管制 /
    投资审查 / 反贿赂）作为「框架扩展位」列出，不填造数据。

输入：data/risk_sources_*.json、data/watchlist_*.json、data/CHANGELOG.md（均为前序实抓产物）
输出：data/legal_rules.json
复现：python code/build_legal_rules.py
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"

SRC = json.loads(sorted(DATA.glob("risk_sources_*.json"))[-1].read_text(encoding="utf-8"))
WL = json.loads(sorted(DATA.glob("watchlist_*.json"))[-1].read_text(encoding="utf-8"))

ISO2ISO3 = {
    "美国": "USA", "德国": "DEU", "越南": "VNM", "印度": "IND",
    "巴西": "BRA", "阿联酋": "ARE", "墨西哥": "MEX", "俄罗斯": "RUS",
}

rules = []


def add(kind, country, iso3, dimension, title, date, source, url, note):
    rules.append(dict(
        id=f"R{len(rules) + 1:03d}", kind=kind, country=country, iso3=iso3,
        dimension=dimension, title=title, date=date, source=source, url=url, note=note,
    ))


# ── 1. 商务部贸易救济局：真实抽取的首页公告（规则变动 / 贸易救济动态） ──
mof = SRC.get("mofcom") or {}
for a in mof.get("announcements", []):
    title = (a.get("title") or "").strip()
    if not title:
        continue
    hits = [zh for zh in ISO2ISO3 if zh in title]
    country = "、".join(hits) if hits else "全球 / 未分国"
    iso3 = ISO2ISO3[hits[0]] if hits else ""
    no = (a.get("announcement_no") or "").strip()
    prefix = f"[第 {no} 号] " if no else ""
    add(
        kind="规则动态·公告", country=country, iso3=iso3, dimension="贸易合规",
        title=prefix + title, date=(a.get("date") or "").strip(),
        source="商务部贸易救济局 trb.mofcom.gov.cn（政府公开信息）",
        url=a.get("url") or mof.get("base_url", ""),
        note="首页结构化抽取样本；标题未含日期时以公告正文页为准，本索引不推测日期。"
             "命中目标国中文名时归入该国，否则归为全球/未分国；同一公告可被多国检索。",
    )

# ── 2. OpenSanctions 三大清单：数据集级（可版本追溯） ──
osd = SRC.get("opensanctions") or {}
for ds in osd.get("datasets", []):
    add(
        kind="清单·数据集", country="全球", iso3="", dimension="地缘政治合规",
        title=f"{ds['name']} · {ds.get('title', '')} · 版本 {ds.get('version', '')}",
        date=str(ds.get("last_change", ""))[:10],
        source="OpenSanctions 官方 index.json / statistics.json（CC BY-NC 4.0，限非商业，须署名）",
        url=ds.get("statistics_url") or osd.get("index_url", ""),
        note=f"官方统计覆盖 {ds.get('countries_in_stats', 0)} 个国家/地区，"
             f"目标数 {ds.get('target_count', 0)}、实体数 {ds.get('entity_count', 0)}；"
             "本索引只落盘聚合计数，不落盘任何实体姓名或标识。",
    )

# ── 3. 官方增量文件（自动更新证据） ──
delta = osd.get("delta") or {}
if delta:
    add(
        kind="清单·增量文件", country="全球", iso3="", dimension="地缘政治合规",
        title=f"OpenSanctions {delta.get('dataset', '')} 官方 entities.delta.json（{delta.get('version', '')}）",
        date=str(osd.get("run_time", ""))[:10],
        source="OpenSanctions 官方 delta 文件（CC BY-NC 4.0，限非商业，须署名）",
        url=delta.get("url", ""),
        note=f"仅保留聚合操作计数 {delta.get('operation_counts', {})}；{delta.get('note', '')}",
    )

# ── 4. 按国清单线索：8 个评分市场 + 24 个扩展观察国 ──
for iso3, v in (osd.get("country_targets") or {}).items():
    zh = next((k for k, x in ISO2ISO3.items() if x == iso3), iso3)
    bd = v.get("by_dataset", {})
    add(
        kind="清单·按国线索", country=zh, iso3=iso3, dimension="地缘政治合规",
        title=f"{zh}：三大清单按国目标数合计 {v.get('total', 0)} 个",
        date=str(osd.get("run_time", ""))[:10],
        source="OpenSanctions 官方 statistics.json（按国 targets.countries）",
        url="https://data.opensanctions.org/datasets/latest/index.json",
        note=f"UN {bd.get('un_sc_sanctions', 0)} ｜ OFAC SDN {bd.get('us_ofac_sdn', 0)} ｜ "
             f"EU FSF {bd.get('eu_fsf', 0)}。计数线索，非 0–100 评分；"
             "该值是「目标市场涉制裁实体密度」，不是企业自身风险。",
    )
for w in WL.get("watch", []):
    add(
        kind="清单·按国线索", country=w["name_zh"], iso3=w.get("iso2", "").upper(),
        dimension="地缘政治合规",
        title=f"{w['name_zh']}：三大清单按国目标数合计 {w['total']} 个（扩展观察层）",
        date=w.get("data_date", ""),
        source=w.get("source", ""),
        url="https://data.opensanctions.org/datasets/latest/index.json",
        note=f"UN {w['un']} ｜ OFAC SDN {w['ofac']} ｜ EU FSF {w['eu']}。"
             f"选入理由：{w.get('why', '')}。{w.get('note', '')}"
             "；不进 40 行评分台账。",
    )

# ── 5. World Bank 指标定义（五维口径的规则化元数据） ──
wb = SRC.get("worldbank") or {}
IND_DIM = {
    "NE.TRD.GNFS.ZS": "贸易合规", "IC.FRM.DURS": "合同法务",
    "LP.LPI.OVRL.XQ": "物流航运合规", "LP.LPI.CUST.XQ": "物流航运合规",
    "BX.KLT.DINV.WD.GD.ZS": "资本流动及结算",
    "GOV_WGI_RL.EST": "合同法务",
}
for code, meta in (wb.get("indicators") or {}).items():
    add(
        kind="指标·口径定义", country="全球（本批 8 国）", iso3="", dimension=IND_DIM.get(code, "贸易合规"),
        title=f"World Bank {code} · {meta.get('name_zh', '')}（{meta.get('unit', '')}）",
        date=str(wb.get("lastupdated", "")),
        source="World Bank Open Data API（免费·须署名，keyless）",
        url=meta.get("url", ""),
        note=f"用途：{meta.get('usage', '')}。指标定义决定归一化方向，"
             "口径与权重由本人定稿（见 04-口径与方向决策说明.md）。",
    )

# ── 5b. Chinn-Ito 资本账户开放度（v2.0 口径，按国数值） ──
KA_META = SRC.get("kaopen") or {}
for iso3, rec in sorted((KA_META.get("latest") or {}).items()):
    zh = next((c["name_zh"] for c in SRC.get("countries", []) if c["iso3"] == iso3), iso3)
    add(
        kind="指标·国别数值", country=zh, iso3=iso3, dimension="资本流动及结算",
        title=f"{zh}：资本账户开放度指数 {rec.get('value')}（{rec.get('year')} 年）",
        date=str(KA_META.get("version_year", "")),
        source="Chinn-Ito 官网数据集（Hiro Ito 维护，年度；引用 Chinn & Ito 2006）",
        url=KA_META.get("page_url", "https://web.pdx.edu/~ito/Chinn-Ito_website.htm"),
        note="数值越高表示资本账户越开放；v2.0 口径按负向计分。学术公开数据集，非商业教学用途。",
    )

NOT_COVERED = [
    dict(name="知识产权 / 技术出口管制", basis="课堂口述 P22：知识产权、技术出口属出口管制外延",
         status="框架扩展位，未纳入本批 40 行评分，不填造数据"),
    dict(name="数字服务 / AI 出口管制", basis="课堂口述 P22：数字服务、AI 相关出口管制",
         status="框架扩展位，未纳入本批 40 行评分，不填造数据"),
    dict(name="投资审查 / 海外资产管理", basis="课堂口述 P22–P23：投资合规、海外资产",
         status="框架扩展位；本批仅有资本账户开放度作制度环境代理，不含审查规则"),
    dict(name="海外劳工 / 当地用工", basis="课堂口述 P23：海外工厂的劳工合规",
         status="框架扩展位，未纳入本批 40 行评分，不填造数据"),
    dict(name="环境保护 / 当地环保合规", basis="课堂口述 P23：环境保障合规",
         status="框架扩展位，未纳入本批 40 行评分，不填造数据"),
    dict(name="数据跨境 / 隐私与信息安全", basis="课堂口述 P22：本地化与信息安全要求",
         status="本批在工程层落实（数据本地落盘、零外链），未作为风险维度计分"),
    dict(name="反海外腐败 / 反贿赂", basis="出海合规常见外延，老师未点名，属框架可扩位",
         status="框架扩展位，未纳入本批 40 行评分，不填造数据"),
]

SOURCES = [
    dict(id="mofcom", name="商务部贸易救济局", kind="政府公开信息", freq="随站点更新",
         license="政府公开信息 · 注明来源 · 控频抓取", url="https://trb.mofcom.gov.cn/",
         count=sum(1 for r in rules if r["kind"] == "规则动态·公告")),
    dict(id="opensanctions", name="OpenSanctions 三大清单官方统计", kind="官方清单 / 增量", freq="每日",
         license="CC BY-NC 4.0 · 限本课程非商业用途 · 须署名",
         url="https://data.opensanctions.org/datasets/latest/index.json",
         count=sum(1 for r in rules if r["kind"].startswith("清单"))),
    dict(id="kaopen", name="Chinn-Ito 资本账户开放度", kind="学术数据集", freq="年度",
         license="学术公开数据集 · 注明引用 Chinn & Ito (2006) · 非商业教学用途",
         url=KA_META.get("page_url", "https://web.pdx.edu/~ito/Chinn-Ito_website.htm"),
         count=sum(1 for r in rules if r["kind"] == "指标·国别数值")),
    dict(id="worldbank", name="World Bank Open Data API", kind="宏观指标口径", freq="随 API 更新",
         license="World Bank 开放数据 · 免费 · 须署名",
         url="https://api.worldbank.org/v2/",
         count=sum(1 for r in rules if r["kind"] == "指标·口径定义")),
]

OUT = dict(
    meta=dict(
        generated=datetime.now().strftime("%Y-%m-%d %H:%M"),
        title="全球合规规则 / 事件索引（框架级）",
        classroom_basis="第七周课堂逐字稿 P21「先得获取一个全球的、大致的法律数据库」；"
                        "P21「只要关注主要的出口市场」；P22「所有东西本地化」；P23「评估法律/规则变化带来的风险」",
        scope_note="本索引是「大致的、框架级」规则与规则变动索引：按老师口述，只优先覆盖"
                   "主要出口市场（8 个评分市场）与 24 个扩展观察国，并保留全球级数据集 / 指标口径。"
                   "它不是完整法条库，不含任何法条全文、判例或当地语言法规。",
        boundary_note="所有条目均由已落盘的真实抓取结果派生，未编造任何法律条文、生效日期或处罚事实；"
                      "首页公告若无日期则留空并注明，不推测。规则库只用于检索与变化监测，"
                      "不构成法律意见，也不直接参与 0–100 分计算（分数唯一真源为 xlsx 台账 40 行）。",
        localization="索引与网页全部本地内嵌（data/legal_rules.json → web/index.html），"
                     "不调用云端大模型或境外法条服务，不上传任何企业名称 / 经营内容。",
        rule_count=len(rules),
        scored_markets=8, watch_countries=len(WL.get("watch", [])),
        source_stamp=str(SRC.get("fetched_at", ""))[:16],
    ),
    sources=SOURCES,
    dimensions=["贸易合规", "地缘政治合规", "合同法务", "物流航运合规", "资本流动及结算"],
    not_covered=NOT_COVERED,
    rules=rules,
)

path = DATA / "legal_rules.json"
path.write_text(json.dumps(OUT, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"生成 {path.relative_to(ROOT)} · {path.stat().st_size:,} bytes")
print(f"规则/事件条目 {len(rules)} 条 · 公告 {SOURCES[0]['count']} · 清单 {SOURCES[1]['count']} · 指标 {SOURCES[2]['count']}")
print(f"覆盖：8 个评分市场 + {len(WL.get('watch', []))} 个扩展观察国 + 全球级数据集；未覆盖维度 {len(NOT_COVERED)} 项（框架扩展位）")
