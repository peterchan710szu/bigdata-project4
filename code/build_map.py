# -*- coding: utf-8 -*-
"""
阶段 5 · 生成 web/map.html —— ECharts 逐国填色世界地图仪表盘。

形式对齐老师示范作业（地区销量/dashboard/index.html）：
ECharts + 本地合规 GeoJSON + visualMap 连续色阶 + 双地图对比 + 统一色阶开关
+ 点击联动（雷达 / 复算 / 排行榜）+ 自动更新趋势 + 数据质量说明 + 页脚边界声明。

增量（本轮）：
- 扩展观察层：24 国官方清单按国计数线索（非评分、不进台账），回答「灰色 / NA 国家是否就没风险」；
- 刷新按钮 + 「上次更新时间」：真实请求 World Bank keyless API、快照逐键 diff、
  时间戳持久化与刷新日志；临时事件验证用真实公告历史重放，链路可验证、离线如实降级。

合规：中国大陆/台湾省/港澳/南海诸岛与九段线来自阿里云 DataV.GeoAtlas（源自高德，白名单），
其余国家轮廓仅作地理示意；不使用境外瓦片服务、境外地图瓦片，不内置任何 API key。
数据：评分唯一真源 data/risk-score-ledger.xlsx「10 评分台账」40 行；
观察层唯一真源 data/watchlist_*.json（code/fetch_watchlist.py 真实抓取）。
交互脚本独立为 code/map_app.js，便于 node --check 与单独复现。

复现：python code/fetch_watchlist.py && python code/build_map.py
"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import map_lib  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "web" / "map.html"
OUT.parent.mkdir(exist_ok=True)

P = map_lib.payload()
ASSETS = map_lib.assets_scripts()
DATA_JS = json.dumps(P, ensure_ascii=False, separators=(",", ":"))
BOUNDARY_NOTE = map_lib.BOUNDARY_NOTE

CSS = r"""
:root{--bg:#f4f6fa;--card:#fff;--ink:#1c2733;--mut:#637083;--line:#e2e8f0;--p:#1d3c6e;--p2:#2f5597;
--a:#b0392f;--b:#2f5597}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font-family:"Microsoft YaHei","PingFang SC",-apple-system,sans-serif;font-size:13px}
a{color:var(--p2);text-decoration:none}a:hover{text-decoration:underline}
.topbar{background:#fff;border-bottom:1px solid var(--line);padding:14px 22px;display:flex;
  justify-content:space-between;align-items:center;gap:18px;flex-wrap:wrap;position:sticky;top:0;z-index:20}
.brand h1{font-size:18px;margin:0;color:var(--p)}
.brand p{margin:3px 0 0;color:var(--mut);font-size:12px}
.controls{display:flex;gap:12px;align-items:flex-end;flex-wrap:wrap}
.ctrl{display:flex;flex-direction:column;gap:4px}
.ctrl label{font-size:11px;color:var(--mut)}
select,button.ghost{border:1px solid var(--line);background:#fff;color:var(--ink);
  border-radius:7px;padding:6px 10px;font-size:12.5px;font-family:inherit;outline:none}
select:focus{border-color:var(--p2)}
button.ghost{cursor:pointer}button.ghost:hover{background:#f0f4fa}
.switch{display:flex;align-items:center;gap:6px;font-size:12px;color:var(--mut);padding-bottom:6px}
.switch input{accent-color:var(--p2)}
.readbar{margin:12px 22px 0;background:#eef4ff;border:1px solid #d3e2fb;border-radius:9px;padding:10px 14px;
  font-size:12.3px;line-height:1.7;color:#29456f}
.readbar b{color:var(--p)}
.anomaly{margin:10px 22px 0;background:#fff8e6;border:1px solid #f2dfae;border-radius:8px;
  padding:8px 13px;font-size:12px;color:#7a5b16;line-height:1.65}
main{padding:16px 22px 8px}
.sec{margin-bottom:18px}
.sec-head{display:flex;justify-content:space-between;align-items:center;margin:0 0 10px;flex-wrap:wrap;gap:8px}
.sec-head h2{font-size:15px;margin:0;color:var(--p)}
.hint{font-size:11.5px;color:var(--mut);margin:8px 0 0}
.card{background:var(--card);border:1px solid var(--line);border-radius:11px;box-shadow:0 1px 3px rgba(20,40,80,.04)}
.card-head{padding:11px 14px;border-bottom:1px solid var(--line);display:flex;
  justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap}
.card-head h3{font-size:13.5px;margin:0;color:var(--p)}
.badge{background:#eef3fb;color:var(--p2);border-radius:20px;padding:3px 10px;font-size:11px}
.duo{display:grid;grid-template-columns:1fr 1fr;gap:14px}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:14px}
.map-card{border-top:3px solid var(--p2)}.map-card.a{border-top-color:var(--a)}.map-card.b{border-top-color:var(--b)}
.map-head{display:flex;justify-content:space-between;align-items:center;padding:9px 13px;gap:5px 10px;flex-wrap:wrap}
.dot{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:6px}
.dot.a{background:var(--a)}.dot.b{background:var(--b)}
.pick-label{font-weight:600;font-size:12.5px}
.stats{display:flex;gap:9px;flex-wrap:wrap;justify-content:flex-end;flex:1 1 auto}
.ms{display:flex;flex-direction:column;line-height:1.35;min-width:48px}
.ms b{font-size:13px;color:var(--p)}.ms span{font-size:10px;color:var(--mut)}
.chart{width:100%}.chart.map{height:360px}.chart.mid{height:270px}.chart.sm{height:230px}
.tbl{border-collapse:collapse;width:100%;font-size:11.8px}
.tbl th{background:#f3f6fb;color:var(--p);text-align:left;padding:7px 9px;font-weight:600;
  border-bottom:1px solid var(--line);white-space:nowrap}
.tbl td{padding:6px 9px;border-bottom:1px solid #eef1f6;vertical-align:top}
.tbl tr:last-child td{border-bottom:0}
.tbl tr.on td{background:#fff6db}
.tbl .num{text-align:right;font-variant-numeric:tabular-nums}
.tbl .risk-hi{color:#b0392f;font-weight:600}.tbl .risk-lo{color:#2c7a4b}
.table-wrap{padding:4px 6px 8px;max-height:290px;overflow:auto}
.detail{padding:12px 15px;font-size:12px;line-height:1.75;color:#3a4657}
.detail .formula{background:#f6f8fc;border-left:3px solid var(--p2);padding:8px 11px;margin:7px 0;
  font-family:Consolas,monospace;font-size:11.5px;white-space:pre-wrap}
.note{padding:13px 16px;font-size:12px;line-height:1.8;color:#3a4657}
.note h4{font-size:12.5px;margin:12px 0 5px;color:var(--p)}
.note ul{margin:4px 0;padding-left:20px}.note li{margin:3px 0}
.tag{display:inline-block;border-radius:4px;padding:1px 6px;font-size:10.5px;margin-right:5px}
.tag.err{background:#fdeaea;color:#b0392f}.tag.warn{background:#fff3cd;color:#8a6410}
.tag.ok{background:#e8f5ee;color:#2c7a4b}
.foot{margin:6px 22px 20px;padding-top:12px;border-top:1px solid var(--line);
  font-size:11px;color:var(--mut);line-height:1.8}
.modal{position:fixed;inset:0;background:rgba(16,26,44,.5);z-index:60;display:flex;
  align-items:center;justify-content:center;padding:20px}
.modal[hidden]{display:none}
.modal-box{background:#fff;border-radius:12px;width:min(760px,100%);max-height:84vh;overflow:auto}
.modal-head{padding:13px 17px;border-bottom:1px solid var(--line);display:flex;
  justify-content:space-between;align-items:center}
.modal-head h3{margin:0;font-size:15px;color:var(--p)}
.modal-body{padding:6px 18px 20px}
.chips{display:flex;gap:6px;flex-wrap:wrap;margin:8px 12px 0}
.chip{border:1px solid var(--line);border-radius:16px;padding:3px 10px;font-size:11px;cursor:pointer;background:#fff}
.chip.on{background:var(--p2);color:#fff;border-color:var(--p2)}
/* 刷新条 · 更新时间 · 演示态 */
.refreshbar{margin:12px 22px 0;background:#fff;border:1px solid var(--line);border-radius:11px;
  padding:11px 14px;display:flex;justify-content:space-between;align-items:center;gap:16px;flex-wrap:wrap}
.rb-left,.rb-right{display:flex;align-items:center;gap:13px;flex-wrap:wrap}
.btn-refresh{border:0;background:var(--p2);color:#fff;border-radius:8px;padding:9px 16px;
  font-size:13px;font-weight:600;font-family:inherit;cursor:pointer;white-space:nowrap}
.btn-refresh:hover{background:#24457e}.btn-refresh:disabled{opacity:.65;cursor:progress}
.btn-refresh .spin{display:inline-block;font-size:15px;margin-right:5px}
.btn-refresh.busy .spin{animation:sp 1s linear infinite}
@keyframes sp{to{transform:rotate(360deg)}}
.rb-meta{line-height:1.6}
.rb-time{font-size:12.5px;color:var(--mut)}
.rb-time b{color:var(--p);font-variant-numeric:tabular-nums}
.utag{background:#eef3fb;color:var(--p2);border-radius:4px;padding:1px 7px;font-size:10.5px;margin-left:5px}
.rb-src{font-size:11px;color:#8a95a5}
.pill{border-radius:20px;padding:4px 11px;font-size:11px;background:#f0f3f8;color:#637083}
.pill.ok{background:#e8f5ee;color:#2c7a4b}.pill.off{background:#fff3cd;color:#8a6410}
.rb-result{margin:8px 22px 0;background:#f7f9fc;border:1px solid var(--line);border-left:3px solid #9fb0c8;
  border-radius:7px;padding:9px 13px;font-size:11.8px;line-height:1.75;color:#48576b}
.rb-result.ok{border-left-color:#2c7a4b;background:#f4faf6}
.rb-result.warn{border-left-color:#d18b20;background:#fffaf0}
.rb-result.doing{border-left-color:var(--p2);background:#f2f6fd}
.rb-result b.ok{color:#2c7a4b}.rb-result b.bad{color:#b0392f}
.refresh-log{margin:8px 22px 0;background:#fff;border:1px solid var(--line);border-radius:8px;
  padding:9px 13px;font-size:11.5px;color:#48576b;line-height:1.8}
.refresh-log[hidden]{display:none}
.logrow{border-top:1px dashed #e6ebf2;padding-top:4px;margin-top:4px}
.logrow span{color:#8a95a5;margin-right:9px;font-variant-numeric:tabular-nums}
.demobar{margin:10px 22px 0;background:#fff4d6;border:1px solid #e8c877;border-radius:9px;
  padding:10px 14px;font-size:12.2px;color:#7a5b16;display:flex;justify-content:space-between;
  align-items:center;gap:12px;flex-wrap:wrap;line-height:1.7}
.demobar[hidden]{display:none}
.demo-inline{background:#fff4d6;border-left:3px solid #d18b20;padding:7px 10px;margin:7px 0;
  font-size:11.5px;color:#7a5b16;line-height:1.7}
.na-tip{background:#f0f6ff;border-left:3px solid #2f5597;padding:7px 10px;margin:6px 0;
  font-size:11.4px;color:#29456f;line-height:1.7}
.evtip{font-size:11.8px;color:#5a6678;line-height:1.8;margin:10px 0}
.evcard{border:1px solid var(--line);border-radius:9px;padding:12px 14px;margin:10px 0;background:#fbfcfe}
.evhead{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;
  font-size:12.5px;color:var(--p)}
.evcard ul{margin:7px 0;padding-left:20px;font-size:11.6px;line-height:1.75;color:#3a4657}
.evbtn{margin-top:4px}
#watchTable tbody tr{cursor:pointer}
#watchTable tbody tr:hover td{background:#f6f9fe}
@media(max-width:1100px){.duo,.grid2{grid-template-columns:1fr}}
"""

HTML = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>世界地图 · 各风险维度可视化 | 课程项目四</title>
<!--
  合规：中国大陆/台湾省/港澳/南海诸岛与九段线 = 阿里云 DataV.GeoAtlas（源自高德，白名单）；
  其余国家轮廓为 ECharts 附带的世界示意边界，仅作地理示意，不作境界依据。
  不使用 Google / OSM / Mapbox / 境外瓦片，不内置任何 API key。
  ECharts 5.x (Apache-2.0) 与课程示范作业 vendor 同源，已内嵌，离线可开。
-->
__ASSETS__
<style>__CSS__</style>
</head>
<body>
<div id="boot" style="padding:26px;text-align:center;color:#637083">正在载入地图边界与台账数据…</div>

<header class="topbar">
  <div class="brand">
    <h1>全球企业出海法律合规风险 · 可视化地图</h1>
    <p>8 个目标市场 × 5 个风险维度 · 24 国扩展观察 · 数据抓取 __FETCH__ · 与评分台账同源</p>
  </div>
  <div class="controls">
    <div class="ctrl"><label>地图 A · 维度</label><select id="selA"></select></div>
    <div class="ctrl"><label>地图 B · 维度</label><select id="selB"></select></div>
    <div class="ctrl"><label>图层</label><select id="selLayer">
      <option value="score">评分图层 · 8 国 × 5 维</option>
      <option value="watch">扩展观察层 · 24 国线索</option>
    </select></div>
    <label class="switch"><input type="checkbox" id="sameScale"><span>统一色阶</span></label>
    <button class="ghost" id="btnNote">数据说明</button>
    <a class="ghost" href="index.html" style="padding:6px 10px;border:1px solid var(--line);border-radius:7px">← 平台主页</a>
  </div>
</header>

<div class="refreshbar">
  <div class="rb-left">
    <button class="btn-refresh" id="btnRefresh"><span class="spin">⟳</span>刷新数据</button>
    <div class="rb-meta">
      <div class="rb-time">上次更新时间 <b id="lastUpdate">—</b><span class="utag" id="updateTag">快照</span></div>
      <div class="rb-src" id="refreshSource">数据源：本地快照 · 待载入</div>
    </div>
  </div>
  <div class="rb-right">
    <span class="pill" id="netPill">待刷新校验</span>
    <button class="ghost" id="btnEvents">临时事件验证</button>
  </div>
</div>
<div class="rb-result" id="refreshResult">点击「刷新数据」将并行校验 2 个公开源（显示 HTTP 状态、源更新时间、与台账的数值差异）并对快照逐键 diff；结果与本机时间会写在这里。</div>
<div class="refresh-log" id="refreshLog" hidden></div>
<div class="demobar" id="demoBar" hidden>
  <span><b>演示态 · 历史重放</b>　<span id="demoDesc"></span></span>
  <button class="ghost" id="btnRestore">恢复台账基线</button>
</div>

<div class="readbar">
  <b>分数怎么读</b>：0–100 分，<b>分数越高 = 该维度在本批 8 国中相对越不利</b>（100 最不利、0 最有利）；
  这是同批 8 国的相对排序，不是绝对风险或对外评级。五个指标单位不同，先做 min–max 归一化；
  <b>物流航运的 LPI「越高越安全」已翻转</b>；<b>NA = 无数据，不等于 0 分，也不等于没有风险</b>。不构成法律意见。
  <br>切到<b>「扩展观察层」</b>可看 8 国之外 24 个国家的官方清单线索（按国目标数，<b>计数，非评分</b>，不进 40 行台账）。
</div>

<div class="anomaly" id="anomaly"></div>

<main>
  <section class="sec">
    <div class="sec-head">
      <h2>风险维度对比 · 双地图（逐国填色）</h2>
      <span class="badge" id="dimBadge">—</span>
    </div>
    <div class="duo">
      <article class="card map-card a">
        <div class="map-head">
          <div><span class="dot a"></span><span class="pick-label" id="labA">地图 A</span></div>
          <div class="stats" id="statsA"></div>
        </div>
        <div class="chart map" id="mapA"></div>
      </article>
      <article class="card map-card b">
        <div class="map-head">
          <div><span class="dot b"></span><span class="pick-label" id="labB">地图 B</span></div>
          <div class="stats" id="statsB"></div>
        </div>
        <div class="chart map" id="mapB"></div>
      </article>
    </div>
    <p class="hint" id="mapHint">提示：颜色越红＝分数越高＝本批相对越不利；灰色＝非目标市场或该维度无数据（NA）。
      <b>点击任一国家</b>可联动下方五维雷达、复算过程与排行榜；两张地图可分别切换维度，勾选「统一色阶」后共用量程。</p>
  </section>

  <section class="sec grid2">
    <article class="card">
      <div class="card-head"><h3 id="radarTitle">选中市场 · 五维风险画像</h3><span class="badge" id="radarBadge">—</span></div>
      <div class="chart mid" id="radar"></div>
      <div class="detail" id="calc"></div>
    </article>
    <article class="card">
      <div class="card-head"><h3>风险排行榜</h3><span class="badge" id="rankBadge">—</span></div>
      <div class="table-wrap"><table class="tbl" id="rankTable">
        <thead><tr><th>#</th><th>市场</th><th class="num">原始值</th><th class="num">得分</th><th>数据来源</th><th>数据日期</th></tr></thead>
        <tbody></tbody></table></div>
      <div class="note" style="border-top:1px solid var(--line)">
        <b>怎么复算</b>：得分 = clamp((原始值 − min) ÷ (max − min), 0, 1) × 100；
        负向维度（物流航运 LPI）再取 1 − 归一化。min/max 为同维 8 国真实极值，过程列在
        <code>data/risk-score-ledger.xlsx</code>「10 评分台账」F→R 列，点击上方任一格也可展开。
      </div>
    </article>
  </section>

  <section class="sec">
    <article class="card">
      <div class="card-head"><h3>扩展观察名单 · 8 国之外的 24 国官方清单线索</h3>
        <span class="badge" id="watchBadge">—</span></div>
      <div class="chips" id="watchChips"></div>
      <div class="table-wrap" style="max-height:330px"><table class="tbl" id="watchTable">
        <thead><tr><th>#</th><th>国家</th><th>分组</th><th class="num">UN</th><th class="num">OFAC SDN</th>
          <th class="num">EU FSF</th><th class="num">合计</th><th>选入理由</th><th>数据日期</th></tr></thead>
        <tbody></tbody></table></div>
      <div class="note" style="border-top:1px solid var(--line)" id="watchNote"></div>
    </article>
  </section>

  <section class="sec">
    <article class="card">
      <div class="card-head"><h3>自动更新 → 分数变化（真实公告按日重放）</h3>
        <span class="badge" id="trendBadge">—</span></div>
      <div class="chips" id="trendChips"></div>
      <div class="chart sm" id="trend"></div>
      <div class="note" style="border-top:1px solid var(--line)">
        折线使用同一批<b>真实抓取</b>的商务部公告按发布日期逐日累积重算，非模拟数据。
        公告先结构化（措施类型 × 进展阶段 × 措施方向 × 时间衰减）再加权，点击上方国家标签可增删曲线；
        <b>并非每次更新都会引起分数变化</b>，具体日期与数值见「数据质量与口径说明」及 <code>data/CHANGELOG.md</code>。
      </div>
    </article>
  </section>

  <section class="sec notes">
    <article class="card">
      <div class="card-head"><h3>数据质量与口径说明</h3><span class="badge">与报告一致</span></div>
      <div class="note" id="noteBody"></div>
    </article>
  </section>
</main>

<footer class="foot">
  <div>数据来源：商务部贸易救济局公告、OpenSanctions 官方统计、World Bank 开放数据 API（许可与更新频率见「数据说明」弹层及 <code>02-data-source-audit.md</code>）。</div>
  <div>扩展观察层为三大制裁清单按国目标数（计数线索，非 0–100 评分，不进 40 行台账）；刷新中的临时事件为真实公告历史重放，不是实时新事件。</div>
  <div>__BOUNDARY__</div>
  <div>教学演示用途 · 分数为相对排序，不构成法律意见或对外风险评级 · 生成 __GEN__ · <a href="index.html">返回平台主页</a></div>
</footer>

<div class="modal" id="modal" hidden>
  <div class="modal-box">
    <div class="modal-head"><h3>数据说明</h3><button class="ghost" id="btnClose">关闭</button></div>
    <div class="modal-body" id="modalBody"></div>
  </div>
</div>

<div class="modal" id="eventModal" hidden>
  <div class="modal-box">
    <div class="modal-head"><h3>临时事件验证 · 真实公告历史重放</h3><button class="ghost" id="btnEventClose">关闭</button></div>
    <div class="modal-body" id="eventBody"></div>
  </div>
</div>

<script>window.MD = __DATA__;</script>
<script>__JS__</script>
</body>
</html>
"""

JS = (ROOT / "code" / "map_app.js").read_text(encoding="utf-8")

BOUNDARY_JS = "const BOUNDARY = " + json.dumps(BOUNDARY_NOTE, ensure_ascii=False) + ";"


def main():
    OUT.parent.mkdir(exist_ok=True)
    page = (HTML
            .replace("__ASSETS__", ASSETS)
            .replace("__CSS__", CSS)
            .replace("__FETCH__", P["meta"]["fetch"])
            .replace("__BOUNDARY__", BOUNDARY_NOTE)
            .replace("__GEN__", datetime.now().strftime("%Y-%m-%d %H:%M"))
            .replace("__DATA__", DATA_JS)
            .replace("__JS__", BOUNDARY_JS + "\n" + JS.replace("</script", "<\\/script")))
    OUT.write_text(page, encoding="utf-8")

    # 在线刷新用的 feed：与页面内嵌的同为一份真实快照，供逐键 diff 校验
    feed_out = ROOT / "web" / "data" / "live-feed.json"
    feed_out.parent.mkdir(parents=True, exist_ok=True)
    feed_out.write_text(json.dumps(P["feed"], ensure_ascii=False, indent=2), encoding="utf-8")

    geo = map_lib.build_geo()
    print(f"生成 {OUT.relative_to(ROOT)}  ({OUT.stat().st_size:,} bytes)")
    print(f"生成 {feed_out.relative_to(ROOT)}  ({feed_out.stat().st_size:,} bytes · {P['feed']['key_count']} 键)")
    print(f"地图：ECharts 逐国填色 · 合规边界 {len(geo['features'])} 个要素"
          f" · 评分 {len(P['countries'])} 国 / 观察 {len(P['watch'])} 国")
    print(f"台账 40 行 · 有分数 {P['meta']['scored']} · NA {P['meta']['na']}"
          f" · 重放 {P['meta']['replay_days']} 日 · 临时事件 {len(P['events'])} 条")


if __name__ == "__main__":
    main()
