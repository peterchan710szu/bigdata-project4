# -*- coding: utf-8 -*-
"""
阶段 2b · 扩展观察层数据抓取（只读、可复现、无推测值）

背景：8 国 × 5 维评分台账是本人已确认的口径，不改动、不外推。
但地图上其余国家全灰会让使用者误以为「没有数据 = 没有风险」。本脚本从
**同一批已实抓、已在 02-data-source-audit.md 登记的官方源**中，取 OpenSanctions
三大清单 statistics.json 的全量 `targets.countries`（UN 78 国 / OFAC SDN 195 国 /
EU FSF 114 国，去重 199 个统计口径地区），生成一层**线索级**观察数据。

关键边界（务必与评分层区分）：
- 观察层是 **官方清单按国目标数（计数）**，不是 0–100 分，不进 40 行台账，
  不与 8 国分数混算、不参与综合分、不改动任何归一化系数或权重。
- 只为「灰色国家是否值得提示」提供可核验的线索；0 表示三大清单无该国记录，
  不等于该国无法律风险。
- 按国家版图合规要求，官方统计中 hk / mo / tw 等条目**不作为独立国家**纳入
  观察名单；cn 亦不列入（本项目评分对象为境外目标市场）。
- 观察国名单由本人/团队按「高信号 + 常见出海市场 + 各洲覆盖」选定，脚本只做
  事实层抓取与落盘，不生成任何推测数值。

输出：data/watchlist_<YYYY-MM-DD>.json
复现：python code/fetch_watchlist.py
"""
from __future__ import annotations

import datetime as dt
import json
import subprocess
import time
import urllib.request
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
TODAY = dt.datetime.now().astimezone().strftime("%Y-%m-%d")
STAMP = dt.datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %z")
UA = "Mozilla/5.0 (compatible; SZU-BigData-CourseProject/1.0; academic non-commercial)"
LICENSE = "CC BY-NC 4.0（OpenSanctions），限本课程非商业用途，须署名；仅落盘聚合计数，不含个人信息"

DATASET_KEY = {"un_sc_sanctions": "un", "us_ofac_sdn": "ofac", "eu_fsf": "eu"}

# 8 个已评分目标市场（不重复列入观察层，但会在观察层 tooltip 中给出对照值）
SCORED = {"us", "de", "vn", "in", "br", "ae", "mx", "ru"}
# 国家版图合规：这些官方统计条目不得作为独立国家出现在地图观察名单中
EXCLUDE_TERRITORY = {"cn", "hk", "mo", "tw"}

# 观察名单：24 国 = 12 个「高信号」+ 12 个「常见出海市场」，覆盖六大洲。
# geo_name 必须与 data/world_compliant.json 的 properties.nameEn 精确一致（脚本会断言）。
WATCH_SELECTION = [
    # A · 高信号观察（三清单合计居前，且非已评分目标市场）
    ("ir", "伊朗", "Iran", "高信号", "三清单合计居首"),
    ("kp", "朝鲜", "Dem. Rep. Korea", "高信号", "UN 清单目标数居前"),
    ("sy", "叙利亚", "Syria", "高信号", "EU / OFAC 双清单高位"),
    ("by", "白俄罗斯", "Belarus", "高信号", "EU 清单目标数居前"),
    ("ua", "乌克兰", "Ukraine", "高信号", "EU / OFAC 双清单高位"),
    ("iq", "伊拉克", "Iraq", "高信号", "UN 清单目标数居前"),
    ("pa", "巴拿马", "Panama", "高信号", "OFAC 清单高位（航运/注册地相关）"),
    ("tr", "土耳其", "Turkey", "高信号", "OFAC 清单高位"),
    ("lb", "黎巴嫩", "Lebanon", "高信号", "OFAC 清单高位"),
    ("af", "阿富汗", "Afghanistan", "高信号", "UN 清单目标数居首"),
    ("co", "哥伦比亚", "Colombia", "高信号", "OFAC 清单高位"),
    ("ve", "委内瑞拉", "Venezuela", "高信号", "OFAC 清单高位"),
    # B · 常见出海市场（数值高低不一，用于说明「主流市场同样存在可核验线索」）
    ("gb", "英国", "United Kingdom", "常见出海市场", "欧洲代表"),
    ("sg", "新加坡", "Singapore", "常见出海市场", "东南亚 / 结算枢纽"),
    ("id", "印度尼西亚", "Indonesia", "常见出海市场", "东南亚代表"),
    ("th", "泰国", "Thailand", "常见出海市场", "东南亚制造业承接地"),
    ("my", "马来西亚", "Malaysia", "常见出海市场", "半导体封测承接地"),
    ("ph", "菲律宾", "Philippines", "常见出海市场", "东南亚代表"),
    ("jp", "日本", "Japan", "常见出海市场", "东亚发达市场"),
    ("sa", "沙特阿拉伯", "Saudi Arabia", "常见出海市场", "中东代表"),
    ("eg", "埃及", "Egypt", "常见出海市场", "北非 / 苏伊士通道"),
    ("za", "南非", "South Africa", "常见出海市场", "撒哈拉以南非洲代表"),
    ("ca", "加拿大", "Canada", "常见出海市场", "北美代表"),
    ("au", "澳大利亚", "Australia", "常见出海市场", "大洋洲代表"),
]


def http_get(url: str, timeout: int = 50) -> bytes:
    """urllib 优先，失败回退系统 curl（与 fetch_risk_sources.py 一致）。"""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read(3_000_000)
    except Exception:  # noqa: BLE001
        pass
    p = subprocess.run(["curl", "-sS", "-L", "--max-time", "60", "-A", UA, url],
                       capture_output=True, timeout=90)
    if p.returncode == 0 and p.stdout:
        return p.stdout[:3_000_000]
    raise RuntimeError(f"抓取失败：{url} | curl rc={p.returncode} {p.stderr[:160]!r}")


def main() -> int:
    DATA.mkdir(parents=True, exist_ok=True)
    src_files = sorted(DATA.glob("risk_sources_*.json"))
    if not src_files:
        raise SystemExit("缺少 data/risk_sources_*.json，请先运行 code/fetch_risk_sources.py")
    src = json.loads(src_files[-1].read_text(encoding="utf-8"))
    os_src = src.get("opensanctions") or {}
    ds_meta = list(os_src.get("datasets") or [])
    have = {d.get("name") for d in ds_meta}
    if len(ds_meta) != 3:
        # 上游瞬时超时可能让某个数据集的 statistics.json 在 fetch_risk_sources 中抓取失败；
        # 这里按索引里的 statistics_url 对缺失数据集补抓（最多 3 次），仍失败则如实中止。
        idx_url = os_src.get("index_url") or "https://data.opensanctions.org/datasets/index.json"
        try:
            idx = json.loads(http_get(idx_url).decode("utf-8"))
            idx_ds = {x["name"]: x for x in idx.get("datasets", [])}
        except Exception as e:  # noqa: BLE001
            raise SystemExit(f"risk_sources 缺少三大清单数据集，且索引补抓失败：{e}")
        for name in DATASET_KEY:
            if name in have:
                continue
            x = idx_ds.get(name) or {}
            st_url = x.get("statistics_url")
            if not st_url:
                continue
            stats = None
            for attempt in range(1, 4):
                try:
                    stats = json.loads(http_get(st_url).decode("utf-8"))
                    break
                except Exception as e:  # noqa: BLE001
                    print(f"[OS] {name} 补抓 statistics 第 {attempt}/3 次失败：{e}")
                    time.sleep(4 * attempt)
            if stats and "targets" in stats:
                ds_meta.append(dict(
                    name=name, title=x.get("title"), version=x.get("version"),
                    last_export=x.get("last_export"), statistics_url=st_url,
                    _stats=stats,
                ))
                print(f"[OS] {name} 补抓 statistics OK（{len(stats['targets'].get('countries', []))} 个地区）")
    if len(ds_meta) != 3:
        raise SystemExit("risk_sources 中缺少三大清单 statistics_url（补抓后仍不完整，未生成观察层）")

    # 合规边界校验：GeoJSON 中不得出现独立台湾/港澳要素
    geo = json.loads((DATA / "world_compliant.json").read_text(encoding="utf-8"))
    geo_names = {f["properties"].get("nameEn", "") for f in geo["features"]}
    forbidden = {"Taiwan", "Hong Kong", "Macao", "Macau"} & geo_names
    assert not forbidden, f"合规边界异常：发现独立要素 {forbidden}"

    agg: dict[str, dict] = defaultdict(lambda: {"un": 0, "ofac": 0, "eu": 0, "total": 0, "label": ""})
    sources = []
    for ds in ds_meta:
        url = ds["statistics_url"]
        stats = ds.pop("_stats", None)
        if stats is None:
            stats = None
            for attempt in range(1, 4):
                try:
                    stats = json.loads(http_get(url).decode("utf-8"))
                    break
                except Exception as e:  # noqa: BLE001
                    print(f"[OS] {ds['name']} statistics 第 {attempt}/3 次失败：{e}")
                    time.sleep(4 * attempt)
            if stats is None:
                raise SystemExit(f"OpenSanctions statistics 抓取失败：{ds['name']} {url}")
        countries = stats["targets"]["countries"]
        key = DATASET_KEY[ds["name"]]
        for e in countries:
            code = (e.get("code") or "").lower().strip()
            if not code:
                continue
            agg[code][key] = int(e["count"])
            agg[code]["total"] += int(e["count"])
            if not agg[code]["label"]:
                agg[code]["label"] = e.get("label") or code.upper()
        sources.append(dict(
            name=ds["name"], title=ds["title"], version=ds["version"],
            last_export=ds.get("last_export"), last_change=stats.get("last_change"),
            target_count=stats.get("target_count"),
            countries_in_stats=len(countries), statistics_url=url,
        ))
        print(f"[OS] {ds['name']:18s} {len(countries):3d} 个统计地区 · 版本 {ds['version']}")

    # 全量清单（如实保留官方统计口径中的地区/属地，仅在观察名单中排除）
    all_countries = [
        dict(code=k, label=v["label"], un=v["un"], ofac=v["ofac"], eu=v["eu"], total=v["total"])
        for k, v in sorted(agg.items(), key=lambda kv: (-kv[1]["total"], kv[0]))
    ]

    watch = []
    for iso2, name_zh, geo_name, group, why in WATCH_SELECTION:
        assert geo_name in geo_names, f"GeoJSON 缺少观察国要素：{geo_name}"
        assert iso2 not in SCORED, f"{iso2} 属于已评分 8 国，不应重复"
        assert iso2 not in EXCLUDE_TERRITORY, f"{iso2} 违反国家版图合规"
        v = agg.get(iso2, {"un": 0, "ofac": 0, "eu": 0, "total": 0})
        watch.append(dict(
            iso2=iso2, name_zh=name_zh, geo_name=geo_name, group=group, why=why,
            un=v["un"], ofac=v["ofac"], eu=v["eu"], total=v["total"],
            source="OpenSanctions 三大清单官方 statistics.json（按国 targets.countries）",
            data_date=str(src.get("fetched_at", ""))[:10],
            license=LICENSE,
            note="计数线索，非 0–100 评分；0 = 三大清单无该国记录，不等于无风险",
        ))

    out = dict(
        fetched_at=STAMP,
        stage="2b",
        purpose="为灰色国家补充可核验的官方清单线索；线索层不参与 8 国 × 5 维评分",
        license=LICENSE,
        sources=sources,
        coverage=dict(
            statistics_regions=len(all_countries),
            scored_targets=len(SCORED),
            watch_selected=len(watch),
            group_a=sum(1 for w in watch if w["group"] == "高信号"),
            group_b=sum(1 for w in watch if w["group"] == "常见出海市场"),
        ),
        exclusions=dict(
            scored_targets=sorted(SCORED),
            territory_not_as_country=sorted(EXCLUDE_TERRITORY),
            reason="官方统计含 hk/mo/tw 等条目；按国家版图标准不得作为独立国家出现在地图观察名单中，故整组排除",
        ),
        boundary_note="观察层沿用同一份 data/world_compliant.json 合规边界；未新增任何境外边界或瓦片服务",
        all_countries=all_countries,
        watch=watch,
        notes=[
            "全部数值来自真实 HTTP 200 响应，未做任何推测、插值或人工编造。",
            "观察层为计数线索，不归一化、不设权重、不计算综合分，与 40 行台账严格隔离。",
            "官方统计口径含非主权地区/属地，全量清单如实保留；观察名单只选主权国家。",
            "0 值表示该国未出现在三大清单 targets.countries 中，不能解读为无风险。",
        ],
    )
    dest = DATA / f"watchlist_{TODAY}.json"
    dest.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"→ {dest.relative_to(ROOT)}  ({dest.stat().st_size:,} bytes)")
    print(f"   官方统计地区 {len(all_countries)} · 观察名单 {len(watch)} 国"
          f"（高信号 {out['coverage']['group_a']} / 常见市场 {out['coverage']['group_b']}）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
