# -*- coding: utf-8 -*-
"""
世界地图公共模块：合规边界构造 + 数据载荷 + 前端资产 + 报告用静态地图图。

被 code/build_map.py（网页地图仪表盘）与 code/build_report.py（PDF 插图）共用，
保证网页、报告、台账三处看到的分数完全一致。

合规要点（与老师示范作业 dashboard/index.html 页脚声明一致）
- 中国大陆 / 中国台湾省 / 香港 / 澳门 / 南海诸岛与九段线：阿里云 DataV.GeoAtlas
  （边界数据源自高德地图，属课程允许白名单），按国家标准画法绘制。
- 其余国家轮廓：ECharts 4.9 官方附带的世界示意边界，仅作地理示意，不作境界依据；
  原数据中不含独立 Taiwan 要素，且本项目已把 China 整体替换为上述合规边界。
- 不使用 Google / OSM / Mapbox / 境外瓦片服务，不内置任何 API key。
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
WEB = ROOT / "web"
MAP_SRC = DATA / "map_src"
GEO_OUT = DATA / "world_compliant.json"

# 8 个目标市场：ECharts 世界图英文要素名 → 中文名（与台账一致）
NAME_MAP = {
    "United States": "美国",
    "Germany": "德国",
    "Vietnam": "越南",
    "India": "印度",
    "Brazil": "巴西",
    "United Arab Emirates": "阿联酋",
    "Mexico": "墨西哥",
    "Russia": "俄罗斯",
}
ISO_OF = {
    "美国": "USA", "德国": "DEU", "越南": "VNM", "印度": "IND",
    "巴西": "BRA", "阿联酋": "ARE", "墨西哥": "MEX", "俄罗斯": "RUS",
}


def watch_name_map():
    """观察层 24 国：GeoJSON 英文要素名 → 中文名。

    唯一真源是 data/watchlist_*.json（由 code/fetch_watchlist.py 真实抓取生成），
    此处不重复维护一份名单，避免网页与数据文件不一致。
    """
    files = sorted(DATA.glob("watchlist_*.json"))
    if not files:
        return {}
    wl = json.loads(files[-1].read_text(encoding="utf-8"))
    return {w["geo_name"]: w["name_zh"] for w in wl["watch"]}


BOUNDARY_NOTE = (
    "地图边界：中国大陆、中国台湾省、香港特别行政区、澳门特别行政区及南海诸岛与九段线"
    "采用阿里云 DataV.GeoAtlas（边界数据源自高德地图，符合国家版图标准）；"
    "其余国家轮廓仅作地理示意，不作境界依据。"
)


def _round_coords(o, nd=2):
    """递归压缩坐标精度，把 1 MB 世界边界压到可内嵌的体积。"""
    if isinstance(o, float):
        return round(o, nd)
    if isinstance(o, list):
        return [_round_coords(x, nd) for x in o]
    return o


def _as_polygons(geom):
    """把 Polygon / MultiPolygon 统一拆成 polygon 列表。"""
    coords = geom["coordinates"]
    if geom["type"] == "Polygon":
        return [coords]
    return list(coords)


def build_geo():
    """构造合规世界 GeoJSON，落盘 data/world_compliant.json 并返回对象。"""
    world = json.loads((MAP_SRC / "echarts_world.json").read_text(encoding="utf-8"))
    china = json.loads((MAP_SRC / "datav_china_full.json").read_text(encoding="utf-8"))

    watch = watch_name_map()
    feats = []
    for f in world["features"]:
        en = f["properties"].get("name", "")
        if en == "China":
            continue  # 用高德 DataV 合规边界整体替换
        if en in ("Taiwan", "Hong Kong", "Macao", "Macau"):
            continue  # 不得作为独立国家/实体出现
        feats.append({
            "type": "Feature",
            "properties": {
                # 8 个评分国 + 24 个观察国统一显示中文名；其余保留英文，仅作地理示意
                "name": NAME_MAP.get(en) or watch.get(en) or en,
                "nameEn": en,
                "target": en in NAME_MAP,
                "watch": en in watch,
            },
            "geometry": {
                "type": f["geometry"]["type"],
                "coordinates": _round_coords(f["geometry"]["coordinates"]),
            },
        })

    polys = []
    for f in china["features"]:
        polys.extend(_as_polygons(f["geometry"]))
    # 最后一个 name 为空的要素即南海诸岛 / 九段线，已一并纳入
    feats.append({
        "type": "Feature",
        "properties": {"name": "中国", "nameEn": "China", "target": False, "watch": False},
        "geometry": {"type": "MultiPolygon", "coordinates": _round_coords(polys)},
    })

    geo = {"type": "FeatureCollection", "features": feats}
    GEO_OUT.write_text(json.dumps(geo, ensure_ascii=False, separators=(",", ":")),
                       encoding="utf-8")
    return geo


def payload():
    """读台账 40 行 + 证据文件，产出前端单一数据真源。"""
    import openpyxl
    wb = openpyxl.load_workbook(DATA / "risk-score-ledger.xlsx", data_only=True)
    ws = wb["10 评分台账"]
    cells = []
    for r in ws.iter_rows(min_row=2, max_row=41, values_only=True):
        cells.append(dict(
            name=r[1], iso3=r[2], dim=r[3], metric=r[4], value=r[5],
            unit=r[6], date=r[8], source=r[9], license=r[10], freq=r[11],
            lo=r[12], hi=r[13], direction=r[14], norm=r[15], score=r[17],
            grade=r[18], note=r[20],
            transform=r[21], tvalue=r[22], tlo=r[23], thi=r[24],
        ))
    assert len(cells) == 40

    dims = []
    for c in cells:
        if c["dim"] not in dims:
            dims.append(c["dim"])
    countries = []
    for c in cells:
        if c["iso3"] not in [x["iso3"] for x in countries]:
            countries.append(dict(iso3=c["iso3"], name=c["name"]))

    src = json.loads(sorted(DATA.glob("risk_sources_*.json"))[-1].read_text(encoding="utf-8"))
    rep = json.loads((DATA / "replay_evidence.json").read_text(encoding="utf-8"))
    chg = json.loads((DATA / "change_log.json").read_text(encoding="utf-8"))
    jump = rep.get("score_jump_example") or {}

    # 真实公告按日重放：用于「自动更新 → 分数变化」折线
    replay = []
    for d in rep.get("announcement_replay", []):
        replay.append(dict(date=d["date"], new=d["new_announcements"],
                           scores=d.get("scores", {}),
                           index=d.get("cumulative_index", {})))

    # ── 扩展观察层：官方清单按国计数（线索级，不参与 0–100 评分）──────────
    wl_files = sorted(DATA.glob("watchlist_*.json"))
    wl = json.loads(wl_files[-1].read_text(encoding="utf-8")) if wl_files else None
    watch = wl["watch"] if wl else []
    watch_meta = (dict(
        fetched_at=wl.get("fetched_at", ""), license=wl.get("license", ""),
        coverage=wl.get("coverage", {}), sources=wl.get("sources", []),
        exclusions=wl.get("exclusions", {}), notes=wl.get("notes", []),
    ) if wl else {})

    # ── 刷新 feed：真实快照的全部键，供前端逐键 diff ──────────────────
    snap_files = sorted((DATA / "snapshots").glob("*.json"))
    snap = json.loads(snap_files[-1].read_text(encoding="utf-8")) if snap_files else {}
    generated_at = chg.get("created_at", "")
    try:
        from datetime import datetime, timedelta, timezone
        last_update = (datetime.fromisoformat(generated_at)
                       .astimezone(timezone(timedelta(hours=8)))
                       .strftime("%Y-%m-%d %H:%M:%S"))
    except Exception:  # noqa: BLE001
        last_update = generated_at[:19].replace("T", " ")
    feed = dict(
        snapshot=snap_files[-1].name if snap_files else "",
        generated_at=generated_at,
        source_fetched_at=snap.get("source_fetched_at", ""),
        key_count=snap.get("key_count", 0),
        keys=snap.get("flat", {}),
        announcement_days=rep.get("announcement_replay_total_days", len(replay)),
        watch_fetched_at=str(wl.get("fetched_at", "")) if wl else "",
        watch_count=len(watch),
        last_update=last_update,
    )

    # ── 临时事件：两个真实日期（分数变化最大的一天、新增公告但分数未变的一天；均为历史重放）──
    events = []

    def _event(d, title):
        delta = d.get("score_delta_vs_prev") or {}
        changed = {k: v for k, v in delta.items() if v}
        top = max(changed, key=lambda k: abs(changed[k])) if changed else ""
        return dict(
            date=d["date"], title=title, new=d.get("new_announcements", 0),
            titles=d.get("new_titles", [])[:3], scores=d.get("scores", {}),
            delta=delta, max_delta=round(max((abs(v) for v in delta.values()), default=0), 1),
            changed=len(changed), top=top,
            top_delta=round(delta.get(top, 0), 1) if top else 0, note=d.get("note", ""),
        )

    if jump:
        events.append(_event(jump, "结构化加权后分数变化最大的一天"))
    for d in reversed(rep.get("announcement_replay", []) or []):
        if d.get("comparable", True) and d.get("score_delta_vs_prev") and not any(d["score_delta_vs_prev"].values()):
            events.append(_event(d, "新增公告但分数未变的一天"))
            break

    # ── 在线实时校验：World Bank keyless API（响应头 Access-Control-Allow-Origin: *）─
    iso_all = ";".join(c["iso3"] for c in countries)
    wb_tpl = ("https://api.worldbank.org/v2/country/{iso}/indicator/{ind}"
              "?format=json&per_page=200&date=2015:2026")
    online_checks = [
        dict(key="contract", label="World Bank · 法治指数（WGI Rule of Law）",
             indicator="GOV_WGI_RL.EST", dim="合同法务",
             url=wb_tpl.format(iso=iso_all, ind="GOV_WGI_RL.EST")),
        dict(key="logistics", label="World Bank · 物流绩效指数 LPI",
             indicator="LP.LPI.OVRL.XQ", dim="物流航运合规",
             url=wb_tpl.format(iso=iso_all, ind="LP.LPI.OVRL.XQ")),
    ]

    scored = sum(1 for c in cells if isinstance(c["score"], (int, float)))
    return dict(
        cells=cells, countries=countries, dimensions=dims,
        replay=replay, watch=watch, watch_meta=watch_meta,
        feed=feed, events=events, online_checks=online_checks,
        meta=dict(
            fetch=str(src.get("fetched_at", ""))[:16],
            scored=scored, na=40 - scored,
            keys=chg.get("key_count", 0),
            replay_days=len(replay),
            jump_date=jump.get("date", ""), jump_delta=jump.get("max_delta", 0),
            osm_version=(src.get("opensanctions") or {}).get("run_time", ""),
            last_update=last_update, watch_count=len(watch),
        ),
        dim_desc={
            "贸易合规": "商务部贸易救济局公告结构化加权指数（措施类型 × 进展阶段 × 措施方向 × 时间衰减；越大越不利）",
            "地缘政治合规": "OpenSanctions 三大清单按国制裁目标数（越大越不利）",
            "合同法务": "World Bank 法治指数（越高越有利，已翻转）",
            "物流航运合规": "World Bank 物流绩效指数 LPI（越高越顺畅，已翻转）",
            "资本流动及结算": "Chinn-Ito 资本账户开放度指数（越开放越有利，已翻转）",
        },
    )


def assets_scripts():
    """把 ECharts 与合规世界边界内嵌进 HTML，保证离线双击可开、零外链。"""
    echarts_js = (WEB / "assets" / "echarts.min.js").read_text(encoding="utf-8")
    echarts_js = echarts_js.replace("</script", "<\\/script")
    geo = build_geo()
    geo_js = json.dumps(geo, ensure_ascii=False, separators=(",", ":")).replace("</script", "<\\/script")
    return ("<script>/* Apache ECharts 5.x · Apache-2.0 · 与课程示范作业 vendor 同源 */\n"
            + echarts_js + "\n</script>\n"
            + "<script>window.WORLD_GEO=" + geo_js + ";</script>")


def fig_world_map(out_png: Path = None, dim: str = "综合分", ax=None):
    """用同一份合规边界，matplotlib 画逐国填色世界地图，供 PDF 报告插图。

    ax=None：独立成图并保存 out_png；ax 非空：画进外部子图（用于「世界地图 + 热力图」组合图）。
    """
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Polygon as MplPolygon
    from matplotlib.colors import LinearSegmentedColormap
    from matplotlib.font_manager import FontProperties
    import openpyxl

    font_path = Path("C:/Windows/Fonts/simhei.ttf")
    fp = FontProperties(fname=str(font_path)) if font_path.exists() else None
    if font_path.exists():
        plt.rcParams["font.sans-serif"] = ["SimHei"]
    plt.rcParams["axes.unicode_minus"] = False

    geo = build_geo()
    wb = openpyxl.load_workbook(DATA / "risk-score-ledger.xlsx", data_only=True)
    ws = wb["10 评分台账"]
    rows = [r for r in ws.iter_rows(min_row=2, max_row=41, values_only=True)]
    score = {}
    for r in rows:
        if dim == "综合分":
            continue
        if r[3] == dim and isinstance(r[17], (int, float)):
            score[r[1]] = float(r[17])
    if dim == "综合分":
        agg = {}
        for r in rows:
            if isinstance(r[17], (int, float)):
                agg.setdefault(r[1], []).append(float(r[17]))
        score = {k: sum(v) / len(v) for k, v in agg.items()}

    cmap = LinearSegmentedColormap.from_list(
        "risk", ["#dcefe4", "#eaf4dc", "#fff3cf", "#fbd9b8", "#ef9a8e", "#c0392b"])
    own_fig = ax is None
    if own_fig:
        fig, ax = plt.subplots(figsize=(9.6, 3.5), dpi=150)
        fig.patch.set_facecolor("white")
    else:
        fig = ax.figure
    for f in geo["features"]:
        polys = _as_polygons(f["geometry"])
        nm = f["properties"]["name"]
        v = score.get(nm)
        color = cmap((v or 0) / 100) if v is not None else "#eceff3"
        edge = "#a9b4c2" if v is not None else "#cfd6df"
        for poly in polys:
            for ring in poly:
                if len(ring) < 3:
                    continue
                ax.add_patch(MplPolygon(ring, closed=True, facecolor=color,
                                        edgecolor=edge, linewidth=.35))
    ax.set_xlim(-180, 180)
    ax.set_ylim(-62, 85)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_title(f"世界地图 · {dim}（8 国逐国填色；灰色为非目标市场／无数据）",
                 fontsize=11, fontproperties=fp, pad=6)
    if not own_fig:
        ax.text(.5, -.03, "0 = 本批最有利 → 100 = 最不利（相对排序）",
                transform=ax.transAxes, ha="center", va="top", fontsize=8,
                color="#5a6678", fontproperties=fp)
        return ax
    # 色标（仅独立成图时绘制）
    sm = plt.cm.ScalarMappable(cmap=cmap, norm=plt.Normalize(0, 100))
    cb = fig.colorbar(sm, ax=ax, fraction=.018, pad=.01, orientation="horizontal",
                      ticks=[0, 25, 50, 75, 100])
    cb.ax.tick_params(labelsize=8)
    cb.set_label("0 = 本批最有利　→　100 = 本批最不利（相对排序，非绝对风险）",
                 fontsize=8.5, fontproperties=fp)
    fig.savefig(out_png, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return out_png


if __name__ == "__main__":
    g = build_geo()
    names = [f["properties"]["name"] for f in g["features"]]
    print(f"合规世界边界：{len(g['features'])} 个要素 · {GEO_OUT.stat().st_size:,} bytes")
    print("8 目标国中文名齐备：", all(n in names for n in NAME_MAP.values()))
    print("中国要素：", "中国" in names, "| 独立台湾要素：", "Taiwan" in names or "台湾" in names)
    p = payload()
    print("台账 40 行 · 有分数", p["meta"]["scored"], "· NA", p["meta"]["na"],
          "· 重放天数", p["meta"]["replay_days"])
