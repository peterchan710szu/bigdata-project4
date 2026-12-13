# -*- coding: utf-8 -*-
"""
阶段 4 · 生成微信小程序静态数据 miniprogram/data/risk-data.js 与标记图标

数据真源：web/index.html 内嵌的 D（其唯一真源是 data/risk-score-ledger.xlsx）。
因此「网页数字 = 小程序数字 = 台账数字」，并可在校验脚本中逐项比对。
复现：python code/build_web.py && python code/build_miniprogram_data.py
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web" / "index.html"
MP = ROOT / "miniprogram"
(MP / "data").mkdir(parents=True, exist_ok=True)
(MP / "assets").mkdir(parents=True, exist_ok=True)

html = WEB.read_text(encoding="utf-8")
m = re.search(r"const D = (\{.*?\});\nconst CM", html, re.S)
if not m:
    raise SystemExit("未找到网页内嵌数据，请先运行 python code/build_web.py")
D = json.loads(m.group(1))

# 首都公开坐标（与 build_map.py 保持一致，教学演示点）
GEO = {
    "USA": (38.90, -77.04, "华盛顿"), "DEU": (52.52, 13.41, "柏林"),
    "VNM": (21.03, 105.85, "河内"), "IND": (28.61, 77.21, "新德里"),
    "BRA": (-15.79, -47.88, "巴西利亚"), "ARE": (24.45, 54.38, "阿布扎比"),
    "MEX": (19.43, -99.13, "墨西哥城"), "RUS": (55.75, 37.62, "莫斯科"),
}

HINT = {
    "贸易合规": "公告结构化加权指数越高（措施越多、越近落地、越新）→ 分越高",
    "地缘政治合规": "三大制裁清单按国目标数越多 → 暴露越高 → 分越高",
    "合同法务": "法治指数越高 → 合同履行越有保障 → 分反而越低",
    "物流航运合规": "LPI 越高越顺畅（负向已翻转）→ 分反而越低",
    "资本流动及结算": "资本账户越开放 → 结算摩擦越小 → 分反而越低",
}

countries = []
for c in D["countries"]:
    lat, lng, cap = GEO[c["iso3"]]
    scores = {}
    for d in D["dimensions"]:
        cell = next(x for x in D["cells"] if x["iso3"] == c["iso3"] and x["dim"] == d)
        scores[d] = None if cell["score"] in (None, "NA") else round(float(cell["score"]), 1)
    ok = [v for v in scores.values() if v is not None]
    countries.append(dict(iso3=c["iso3"], name=c["name"], lat=lat, lng=lng, capital=cap,
                          scores=scores, overall=round(sum(ok) / len(ok), 1) if ok else None,
                          n=len(ok)))

cells = [dict(iso3=x["iso3"], name=x["name"], dim=x["dim"], metric=x["metric"],
              value=x["value"], unit=x["unit"], lo=x["lo"], hi=x["hi"],
              transform=x.get("transform"), tvalue=x.get("tvalue"), tlo=x.get("tlo"), thi=x.get("thi"),
              direction=x["direction"], score=x["score"], source=x["source"],
              license=x["license"], freq=x["freq"], period=x["period"],
              date=x["date"], grade=x["grade"])
         for x in D["cells"]]

firms = []
for f in D["firms"]:
    p = D["firm_profiles"][f["key"]]
    firms.append(dict(key=f["key"], name=f["name"], industry=f["industry"],
                      scope=f["scope"], topics=f["topics"], overall=p["overall"],
                      markets=[dict(name=m["name"], iso3=m["iso3"], score=m["score"])
                               for m in p["markets"]],
                      byDim=p.get("byDim", {})))

# 自动更新证据（来自网页元数据，真实抓取结果）
meta = D["meta"]
jump = (D.get("evidence", {}) or {}).get("jump", {}) or {}

# 扩展观察层：与网页端同一份真实抓取文件，线索级计数，不参与 8 国 × 5 维评分
wl_files = sorted((ROOT / "data").glob("watchlist_*.json"))
wl = json.loads(wl_files[-1].read_text(encoding="utf-8")) if wl_files else None
watch = [dict(iso2=w["iso2"], name=w["name_zh"], group=w["group"], why=w["why"],
              un=w["un"], ofac=w["ofac"], eu=w["eu"], total=w["total"],
              date=w["data_date"])
         for w in (wl["watch"] if wl else [])]
watch_meta = (dict(
    count=len(watch), fetched=str(wl.get("fetched_at", ""))[:10],
    statistics_regions=wl.get("coverage", {}).get("statistics_regions", 0),
    license=wl.get("license", ""),
) if wl else {})

# 「上次更新时间」初值取真实快照生成时间（UTC → UTC+8）
chg = json.loads((ROOT / "data" / "change_log.json").read_text(encoding="utf-8"))
try:
    from datetime import timedelta, timezone
    last_update = (datetime.fromisoformat(chg["created_at"])
                   .astimezone(timezone(timedelta(hours=8)))
                   .strftime("%Y-%m-%d %H:%M:%S"))
except Exception:  # noqa: BLE001
    last_update = str(chg.get("created_at", ""))[:19].replace("T", " ")

payload = dict(
    countries=countries, dimensions=D["dimensions"], hints=HINT, cells=cells,
    firms=firms, watch=watch, watch_meta=watch_meta,
    meta=dict(
        fetch_stamp=meta.get("fetch_stamp", ""), scored=meta.get("scored", 0),
        na=meta.get("na", 0), keys=meta.get("key_count", 0),
        replay_days=meta.get("replay_days", 0),
        jump_date=jump.get("date", ""), jump_delta=jump.get("max_delta", 0),
        model_version=D.get("struct", {}).get("model_version", ""),
        zero_note=meta.get("zero_note", ""),
        ann_total=meta.get("ann_total", 0), types=meta.get("types", {}),
        generated=datetime.now().strftime("%Y-%m-%d %H:%M"),
        last_update=last_update,
    ),
)

js = ("// 本文件由 code/build_miniprogram_data.py 从 web/index.html 自动生成，请勿手工编辑。\n"
      "// 评分唯一真源：data/risk-score-ledger.xlsx「10 评分台账」40 行；\n"
      "// 观察层唯一真源：data/watchlist_*.json（官方三大清单按国计数，线索级、非评分）。\n"
      "module.exports = " + json.dumps(payload, ensure_ascii=False, indent=1, default=str) + ";\n")
(MP / "data" / "risk-data.js").write_text(js, encoding="utf-8")

# 5 档风险色圆点（小程序 map marker 只能用本地图片）
for i, col in enumerate(["#2f855a", "#6b9b37", "#c9a227", "#d97706", "#b91c1c"], 1):
    im = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse((4, 4, 60, 60), fill=col, outline="#ffffff", width=4)
    im.save(MP / "assets" / f"pin_{i}.png")

print(f"生成 miniprogram/data/risk-data.js · {len(js.encode('utf-8'))} bytes · "
      f"评分 {len(countries)} 国 · 维度 {len(D['dimensions'])} · 企业 {len(firms)} · "
      f"观察 {len(watch)} 国 · 上次更新 {last_update}")
print("生成 5 个标记图标 assets/pin_1..5.png")
