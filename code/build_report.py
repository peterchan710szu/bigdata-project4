# -*- coding: utf-8 -*-
"""
阶段 4 · 生成 10 页内 PDF 报告框架 report/bigdata-project4-report.pdf

- 图表全部由 data/risk-score-ledger.xlsx 与真实抓取证据生成，无编造数值。
- 结构按课程要求：问题与背景 / 数据与来源 / 方法与代码 / 结果与解释 /
  局限与稳健性 / 复现说明 / AI 使用声明。
- 课程红线：概念构想、流程设计、口径与权重定稿、报告核心论述不得由 AI 完成，
  五段核心论述由本人手写录入 ESSAYS，AI 仅做排版与 HTML / PDF 导出。
- HTML 源保留在 report/report.html，重跑本脚本即可重出 PDF。

复现：python code/build_report.py
依赖：Python 标准库 + openpyxl + matplotlib + Microsoft Edge（本机已验证）
"""
from __future__ import annotations

import base64
import html
import json
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
import numpy as np
import openpyxl

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
REPORT = ROOT / "report"
FIGS = REPORT / "figs"
REPORT.mkdir(exist_ok=True)
FIGS.mkdir(exist_ok=True)
EDGE = Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe")

# 中文字体
FONT_PATH = Path("C:/Windows/Fonts/simhei.ttf")
if FONT_PATH.exists():
    font_manager.fontManager.addfont(str(FONT_PATH))
    plt.rcParams["font.sans-serif"] = ["SimHei"]
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["figure.dpi"] = 130

# ── 1. 读真实数据 ─────────────────────────────────────────────────────
wb = openpyxl.load_workbook(DATA / "risk-score-ledger.xlsx", data_only=True)
ws = wb["10 评分台账"]
CELLS = []
for r in ws.iter_rows(min_row=2, max_row=41, values_only=True):
    CELLS.append(dict(name=r[1], iso3=r[2], dim=r[3], metric=r[4], value=r[5],
                      unit=r[6], period=r[7], date=r[8], source=r[9], license=r[10],
                      freq=r[11], lo=r[12], hi=r[13], direction=r[14],
                      score=r[17], grade=r[18]))
assert len(CELLS) == 40

DIMS = ["贸易合规", "地缘政治合规", "合同法务", "物流航运合规", "资本流动及结算"]
ISOS, NAMES = [], []
for c in CELLS:
    if c["iso3"] not in ISOS:
        ISOS.append(c["iso3"]); NAMES.append(c["name"])
CM = {(c["iso3"], c["dim"]): c for c in CELLS}
SC = lambda iso, d: (None if not isinstance(CM[(iso, d)]["score"], (int, float))
                     else float(CM[(iso, d)]["score"]))
OVERALL = {}
for iso in ISOS:
    v = [SC(iso, d) for d in DIMS]
    ok = [x for x in v if x is not None]
    OVERALL[iso] = sum(ok) / len(ok) if ok else None

REPLAY = json.loads((DATA / "replay_evidence.json").read_text(encoding="utf-8"))
SRC = json.loads(sorted(DATA.glob("risk_sources_*.json"))[-1].read_text(encoding="utf-8"))
CHG = json.loads((DATA / "change_log.json").read_text(encoding="utf-8"))
WEBHTML = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
_m = re.search(r"const D = (\{.*?\});\nconst CM", WEBHTML, re.S)
D = json.loads(_m.group(1)) if _m else {"firm_profiles": {}, "firms": [], "meta": {}}

FETCH = str(SRC.get("fetched_at", ""))[:16]
JUMP = REPLAY.get("score_jump_example", {})
KEYS = CHG.get("key_count", len(CHG.get("keys", {})))
SCORED = sum(1 for c in CELLS if isinstance(c["score"], (int, float)))

# ── 2. 出图 ───────────────────────────────────────────────────────────
def b64(path: Path) -> str:
    return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode()


def fig_heatmap():
    """左：合规世界地图逐国填色（综合分）；右：8×5 可逐格复算热力图。
    两图合成一张，替换原单张热力图，PDF 页数保持不变。"""
    import sys
    sys.path.insert(0, str(ROOT / "code"))
    import map_lib
    M = np.full((len(ISOS), len(DIMS)), np.nan)
    for i, iso in enumerate(ISOS):
        for j, d in enumerate(DIMS):
            v = SC(iso, d)
            if v is not None: M[i, j] = v
    from matplotlib.colors import LinearSegmentedColormap
    cmap = LinearSegmentedColormap.from_list("risk", ["#e8f5ee", "#f0f7e6", "#fff6dd", "#fdeada", "#fde8e8"])
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.7, 3.0), dpi=150,
                                   gridspec_kw={"width_ratios": [1.55, 1]})
    map_lib.fig_world_map(ax=ax1, dim="综合分")
    ax2.imshow(np.ma.masked_invalid(M), cmap=cmap, vmin=0, vmax=100, aspect="auto")
    ax2.set_xticks(range(len(DIMS)), ["贸易", "地缘", "合同", "物流", "资本"], fontsize=8.5)
    ax2.set_yticks(range(len(ISOS)), NAMES, fontsize=8.5)
    for i in range(len(ISOS)):
        for j in range(len(DIMS)):
            v = M[i, j]
            ax2.text(j, i, "NA" if np.isnan(v) else f"{v:.1f}", ha="center", va="center",
                     fontsize=7.6, color="#8b95a1" if np.isnan(v) else "#1c2733")
    ax2.set_title("8 国 × 5 维（可逐格复算）", fontsize=10, pad=8)
    for s in ax2.spines.values(): s.set_visible(False)
    ax2.tick_params(length=0)
    fig.tight_layout(); fig.savefig(FIGS / "heatmap.png", bbox_inches="tight"); plt.close(fig)


def fig_firms():
    fs = D.get("firms", [])
    labels = [f["name"] for f in fs]
    vals = [D["firm_profiles"][f["key"]]["overall"] if f["key"] in D.get("firm_profiles", {}) else 0
            for f in fs]
    fig, ax = plt.subplots(figsize=(8.6, 2.7))
    bars = ax.bar(labels, vals, color=["#2f5597", "#4a72b8", "#7b9ad0"], width=.55)
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width() / 2, v + .6, f"{v:.1f}", ha="center", fontsize=10)
    ax.set_ylim(0, max(vals + [40]) * 1.25)
    ax.set_ylabel("综合分（5 维等权）", fontsize=9)
    ax.set_title("三家样例企业综合风险分（所选重点市场平均）", fontsize=11)
    ax.grid(axis="y", alpha=.25)
    fig.tight_layout(); fig.savefig(FIGS / "firms.png", bbox_inches="tight"); plt.close(fig)


def fig_sensitivity():
    dim = "资本流动及结算"
    vals = [SC(iso, dim) for iso in ISOS]
    flipped = [100 - v if v is not None else None for v in vals]
    x = np.arange(len(ISOS)); w = .36
    fig, ax = plt.subplots(figsize=(9.2, 2.9))
    ax.bar(x - w / 2, [v or 0 for v in vals], w, label="当前口径（正向 · 资本敞口）", color="#b91c1c")
    ax.bar(x + w / 2, [v or 0 for v in flipped], w, label="翻转口径（资本开放度）", color="#2f5597")
    ax.set_xticks(x, NAMES, fontsize=9)
    ax.set_ylabel("分数", fontsize=9); ax.set_ylim(0, 105)
    ax.set_title("稳健性：同一批真实数据，仅改变口径方向，8 国排序几乎完全反转", fontsize=11)
    ax.legend(fontsize=8.5, loc="upper right"); ax.grid(axis="y", alpha=.25)
    fig.tight_layout(); fig.savefig(FIGS / "sensitivity.png", bbox_inches="tight"); plt.close(fig)


def fig_replay():
    days = REPLAY.get("announcement_replay", [])[-14:]
    dates = [d["date"] for d in days]
    br = [d.get("scores", {}).get("巴西") for d in days]
    if any(v is None for v in br):
        br = [d.get("scores", {}).get("巴西", 0) for d in days]
    fig, ax = plt.subplots(figsize=(9.2, 2.6))
    ax.plot(range(len(dates)), br, marker="o", color="#b91c1c", linewidth=1.8, markersize=4)
    ax.set_xticks(range(len(dates)), [d[5:] for d in dates], rotation=45, fontsize=7.5)
    ax.set_ylabel("巴西 · 贸易合规分", fontsize=9)
    ax.set_title("真实公告按日累积重放：数据更新 → 分数更新（非模拟）", fontsize=11)
    ax.grid(alpha=.25)
    fig.tight_layout(); fig.savefig(FIGS / "replay.png", bbox_inches="tight"); plt.close(fig)


fig_heatmap(); fig_firms(); fig_sensitivity(); fig_replay()
IMG = {k: b64(FIGS / f"{k}.png") for k in ("heatmap", "firms", "sensitivity", "replay")}

# ── 3. 组装 HTML ──────────────────────────────────────────────────────
def table(headers, rows, widths=None):
    h = "<table><thead><tr>" + "".join(f"<th>{html.escape(str(x))}</th>" for x in headers) + "</tr></thead><tbody>"
    for r in rows:
        h += "<tr>" + "".join(f"<td>{html.escape(str(x))}</td>" for x in r) + "</tr>"
    return h + "</tbody></table>"


ESSAYS = {'研究问题、选题动机与业务背景': '在过往所任职的半导体贸易行业，我有观察到：业务端在进入一个市场（比如进入中东、以色列市场）的时候，往往先依赖集团口径，接着通过手工查询消息、同事间转述和也许早已经过期的合规清单，去进行一个前置判断。对于出口管制、制裁清单、反倾销调查分散在不同官方站点，人工跟踪完全无法做到及时性，也无法做到复算。而通过项目四的设计，把全球合规信息做成可自动更新的数据库，并把文本转成风险系数，就是把"有没有变化、变化多大、依据在哪"变成可追溯的数字。作为一个demo，最终目标是能让业务人员在选市场前先看到相对风险画像，在法务介入之前已经能形成一个足够结构化且全面的判断。', '口径与权重的最终定稿理由': '五维代理变量只按一条标准选：官方来源、API接口允许可自动采集、可署名且长期稳定。商务部公告国名命中反映贸易摩擦线索密度；OpenSanctions 按国目标数反映制裁暴露；世界银行的开办企业天数作制度摩擦代理；LPI作物流顺畅度；FDI占GDP作跨境资本敞口。方向由指标定义决定而非主观偏好：LPI 越高越安全必须翻转，其余四维正向。归一化用同维度 8 国 min–max，是为了让不同单位的指标落在同一 0–100 尺度，且每步能手算复核；锚点取本批真实数据而非人工设定，避免主观阈值。综合分暂用五维等权，因为当前每维只有一个代理指标，没有依据给任何一维加权；若后续接入多指标，权重应按信息量与可信度分级重新论证。', '结果解读与业务含义': '40 行中 39 行有真实分数，其中阿联酋×合同法务记作NA（Not available，世界银行无该指标值），NA 不等于 0 分。美国贸易合规 100 分是同批 8 国里公告国名命中最密集，属相对位置而非绝对风险值；德国 0 分同理，只说明本批最低。三家样例企业综合分 30.8 / 30.6 / 24.8，差异有限，说明当前口径能区分市场、但对企业属性的区分度偏弱，作为印证"业务描述只调阅读优先级、不进口径权重"的设计边界。最需警惕的是代理变量与真实法律风险的差距：公告频次高不等于违法风险高，制裁目标数多也不等于该企业会被牵连。平台输出应作为"优先核查清单"，并非具有建议指向性的法律结论。', '稳健性讨论与改进方案': '结论对三个环节敏感：min–max 锚点、指标替换、权重。锚点来自本批 8 国，换一批国家分数会整体平移，因此只能批内比较，不能跨批、跨年直接对比。指标替换方面，合同法务与资本流动都是代理变量，换成 WGI 法治指标或外汇管制条款计数，排序可能改变；WGI 已从标准 API 下架、LPI 需人工下载，这些不可自动化的替代目前只能列为扩展位。验证层面，148 键快照逐键 diff 与 2026-10-08 巴西 3 条反倾销公告使分数 +42.9 的历史重放，证明的是"上游变化 → 分数变化"链路可跑通，并不证明分数预测了真实法律事件；11-06 新增公告未触发跳变也如实记录。在未来改进方案的方向上，拟考虑：全量公告正文、按 HS 编码与国别结构化、多指标加权并做跨期稳健性检验。', '结论与建议': '结论：根据本项目的交付标准，已验证：数据库可自动更新、文本可转为可复算系数（40 行台账逐格展开）、五维可视化地图与交互界面可用、三家样例企业端到端报告跑通。建议：① 把平台当监测层，公告与清单变化自动推送，法律结论仍由人复核；② 建立"数据来源＋抓取时间＋归一化过程"留痕习惯，任何分数都能倒推回原始值；③ 按季度重审代理变量与权重，指标下架或口径变更时先冻结对外输出。'}

def essay(title, compact=False):
    """本人手写的核心论述：逐字排版，不改写、不代写。"""
    cls = "essay compact" if compact else "essay"
    return (f'<div class="{cls}"><b>{html.escape(title)}</b>'
            f'<p>{html.escape(ESSAYS[title])}</p></div>')


src_rows = [
    ["贸易合规", "商务部贸易救济局首页中文国名命中 + 70 条结构化公告", "政府公开信息 · 注明来源 · 控频", "随站点更新", "首页样本，非全量"],
    ["地缘政治合规", "OpenSanctions 三大清单 statistics.json 按国目标数", "CC BY-NC 4.0 · 限非商业 · 须署名", "每日 + 官方 delta", "官方统计值"],
    ["合同法务", "World Bank IC.FRM.DURS 开办企业天数", "WB 开放数据 · 免费 · 须署名", "随 API 更新", "阿联酋缺值 → 1 个 NA"],
    ["物流航运合规", "World Bank LP.LPI.OVRL.XQ 物流绩效指数", "WB 开放数据 · 免费 · 须署名", "2022 版", "有滞后"],
    ["资本流动及结算", "World Bank BX.KLT.DINV.WD.GD.ZS FDI/GDP", "WB 开放数据 · 免费 · 须署名", "随 API 更新", "语义最弱"],
]
method_rows = [
    [d, CM[(ISOS[0], d)]["direction"], CM[(ISOS[0], d)]["lo"], CM[(ISOS[0], d)]["hi"],
     CM[(ISOS[0], d)]["grade"]] for d in DIMS
]
country_rows = [[NAMES[i], ISOS[i], f"{OVERALL[iso]:.1f}"] for i, iso in enumerate(ISOS)]
firm_rows = []
for f in D.get("firms", []):
    p = D.get("firm_profiles", {}).get(f["key"], {})
    mk = "、".join(m["name"] for m in p.get("markets", []))
    firm_rows.append([f["name"], f["industry"], mk, f"{p.get('overall', 0):.1f}"])

code_rows = [
    ["code/probe_sources.py", "阶段 0 数据源可达性实抓（含 curl 回退）", "data/probe_results.json"],
    ["code/fetch_indicators.py", "阶段 1 World Bank 指标与商务部文本抓取", "data/indicators_*.json"],
    ["code/fetch_risk_sources.py", "五维真实数据统一抓取", "data/risk_sources_*.json"],
    ["code/snapshot_pipeline.py", "时间戳快照 + 逐键 diff + 历史重放", "data/snapshots/, CHANGELOG.md"],
    ["code/build_ledger.py", "从实抓数据生成评分台账 xlsx", "data/risk-score-ledger.xlsx"],
    ["code/build_web.py", "生成平台主页与样例企业报告", "web/index.html, 05-*.md"],
    ["code/verify_web.py", "网页数据一致性与 JS 运行时校验", "校验输出"],
    ["code/build_map.py", "生成合规世界地图页", "web/map.html"],
    ["code/build_miniprogram_data.py", "生成小程序内嵌数据与标记图标", "miniprogram/data, assets"],
    ["code/build_report.py", "生成图表、报告 HTML 与 PDF", "report/*.png, *.html, *.pdf"],
]

PROMPTS = [
    "请阅读课程项目的说明、要求，如果需要我介入判断的时候随时问我，请先初步研究一下",
    "③样例企业不需要虚构脱敏（可选用公开比较广泛知道的企业）。请执行下一步动作",
    "归一化方向我不太懂，按照符合课程评分标准的选定即可；代理变量请以可信、可采集标准去思考",
    "坚持使用世界地图，或者参考一下其它项目作业是如何使用的；载体除了网站，可再开发出来一个微信小程序；PDF 可以输出了",
    "补充老师课堂上关于四个项目作业的逐字稿，根据老师口述的要求，看看当前项目的产物里面有没有需要补充、调整的地方",
    "选国依据里的出口额/份额数字留白，请帮忙核实海关总署 / UN Comtrade 数据后引用填入；并根据《课程项目指南与评分规则》检查交付产物、书写标准是否都已满足要求",
]

CSS = r"""
@page{size:A4;margin:12mm 14mm 12mm 14mm}
*{box-sizing:border-box}
body{font-family:"Microsoft YaHei","PingFang SC",sans-serif;font-size:10pt;line-height:1.48;color:#1c2733;margin:0}
.page{page-break-after:always;break-after:page}
.page:last-child{page-break-after:auto}
h1{font-size:22pt;color:#1d3c6e;margin:0 0 6pt}
h2{font-size:13.5pt;color:#1d3c6e;border-bottom:2px solid #1d3c6e;padding-bottom:4pt;margin:0 0 10pt}
h3{font-size:11pt;color:#2f5597;margin:10pt 0 5pt}
p{margin:5pt 0}
.small{font-size:8.6pt;color:#637083}
.muted{color:#637083}
.hl{background:#eef4fc;border-left:3px solid #2f5597;padding:8pt 10pt;margin:8pt 0;font-size:9.4pt}
table{border-collapse:collapse;width:100%;font-size:8.3pt;margin:5pt 0}
th{background:#2f5597;color:#fff;font-weight:500;text-align:left;padding:3pt 5pt}
td{border:1px solid #d9e0ea;padding:2.6pt 5pt;vertical-align:top}
tr:nth-child(even) td{background:#f8fafc}
img{width:100%;max-height:70mm;object-fit:contain;border:1px solid #e2e8f0;border-radius:4pt}
.cap{font-size:8.2pt;color:#637083;text-align:center;margin:2pt 0 7pt;line-height:1.35}
.essay{background:#f5f9fe;border-left:3px solid #2f5597;padding:7pt 11pt;margin:7pt 0;
  font-size:9pt;line-height:1.5;color:#22344a;text-align:justify}
.essay b{display:block;font-size:10pt;color:#1d3c6e;margin-bottom:3pt}
.essay p{margin:0}
.essay.compact{padding:5pt 10pt;margin:5pt 0;font-size:8.8pt;line-height:1.44}
.cover{height:232mm;display:flex;flex-direction:column;justify-content:center}
.cover .meta{font-size:11pt;line-height:2.1;margin:16pt 0}
.kicker{font-size:10pt;letter-spacing:1pt;color:#637083}
.box{background:#fff8e6;border:1px solid #f0dca8;border-radius:5pt;padding:9pt 11pt;font-size:9.2pt;color:#7a5800;margin:10pt 0}
code{background:#f0f3f8;padding:1pt 4pt;border-radius:3pt;font-size:8.6pt}
.formula{background:#0f2540;color:#dbe8f7;border-radius:5pt;padding:8pt 12pt;font-family:Consolas,monospace;font-size:9.4pt;line-height:1.9}
.sig{border-top:1px solid #ccd6e3;margin-top:12pt;padding-top:6pt;font-size:9pt}
.two{display:grid;grid-template-columns:1fr 1fr;gap:12pt}
footer{border-top:1px solid #ccd6e3;margin-top:10pt;padding-top:5pt;font-size:8pt;color:#8a95a3}
"""

PAGES = []

# P1 封面
PAGES.append(f"""
<div class="page cover">
  <div class="kicker">深圳大学 · 管理学院 ·《大数据分析》2026 秋 · 课程项目四</div>
  <h1>全球企业出海法律合规风险<br>自动更新平台</h1>
  <p style="font-size:12pt;color:#41546e">基于公开数据的「文本 → 风险系数」可解释量化与自动更新验证</p>
  <div class="meta">
    姓名：Zhugan<br>
    组队：独立完成　提交日期：2026-11-09<br>
    指导教师：戴谢尔　｜　课程：《大数据分析》2026 秋 · 项目四
  </div>
  <h3>交付物清单</h3>
  {table(['类别', '文件 / 位置', '状态'], [
      ['报告', 'report/bigdata-project4-report.pdf（≤10 页）', '本文件'],
      ['平台网页', 'web/index.html（0 外部引用，双击即开）', '已完成'],
      ['世界地图', 'web/map.html（ECharts 逐国填色 · 高德 DataV 合规边界）', '已完成'],
      ['微信小程序', 'miniprogram/（静态原生工程，无云后端）', '已完成'],
      ['评分台账', 'data/risk-score-ledger.xlsx（7 表 · 40 行）', '已完成'],
      ['源码与数据', 'code/、data/（含快照、变更日志、原始响应）', '已完成'],
      ['AI 留痕', 'prompts/2026-11-09至11-30.md', '已完成'],
  ])}
  <p class="small">数据抓取时间：{html.escape(FETCH)}　｜　台账有真实分数：{SCORED}/40 行　｜　快照键：{KEYS}</p>
  <p class="small"><b>报告结构</b>：
  一 问题与背景、研究目标 → 二 数据与来源 → 三 方法与代码 → 四 结果与解释 →
  五 局限与稳健性 → 六 结论与建议 → 七 复现说明 → 八 AI 使用声明与参考文献。</p>
</div>
""")

# P2 问题与背景
PAGES.append(f"""
<div class="page">
  <h2>一、问题与背景 · 研究目标</h2>
  {essay('研究问题、选题动机与业务背景')}
  <h3>1.1 研究目标</h3>
  <p class="small">① 建一个<b>可自动更新</b>的中国企业全球营商风险规则 / 事件索引（框架级，不编造法条）；
  ② 用公开数据把文本与统计信息<b>量化为各国各维度的风险系数</b>并可逐格复算；
  ③ 以<b>逐国填色地图 + 交互界面</b>呈现，输入企业或业务描述即可查看五维风险画像；
  ④ 输出<b>法务咨询 / 合规处置清单</b>与样例企业端到端报告；
  ⑤ 用真实公告重放<b>验证「规则变化 → 分数变化」</b>链路。以上为目标陈述，非结论。</p>
  <div class="hl"><b>选题与流程设计</b>由本人完成，AI 仅承担资料检索、抓取、代码、图表与排版（见第八章 AI 使用声明）。</div>
  <h3>本报告的证据链（客观）</h3>
  <p class="small">公开数据实抓 → 结构化落盘（时间戳快照）→ 逐键 diff / 历史重放 → 五维 min–max 归一化 → 40 行评分台账 →
  网页 / 小程序 / 地图同源展示 → 手工复算与稳健性检验。所有步骤均由 <code>code/</code> 下脚本可复现，无人工填写分数。</p>
  <footer>第 2 页 · 问题与背景</footer>
</div>
""")

# P3 数据与来源
PAGES.append(f"""
<div class="page">
  <h2>二、数据与来源</h2>
  <div class="hl"><b>原则</b>：只使用「已实抓成功、许可清晰、可自动更新」的公开数据源；
  抓不到的指标一律留 NA，不填推测值；所有第三方数据注明来源、许可与获取方式。</div>
  <h3>2.1 五个维度的数据源、许可与更新频率</h3>
  {table(['维度', '数据源与指标', '许可 / 使用边界', '更新频率', '已知边界'], src_rows)}
  <h3>2.2 本轮实抓规模（真实请求结果）</h3>
  {table(['数据源', '实抓结果', '验证状态'], [
      ['World Bank Open Data API', '5 指标 8 国最新值 39 条 + 361 条年度序列（keyless）', 'HTTP 200 · 0 错误'],
      ['OpenSanctions', 'index.json + 3 个数据集 statistics.json + 官方 delta', 'HTTP 200 · 含 ADD/DEL/MOD'],
      ['商务部贸易救济局', '首页 29,283 bytes 中文语料 + 70 条结构化公告（编号/标题/日期/链接）', 'HTTP 200（curl 回退）'],
      ['课程 code.html / 地图示例', 'l4_08_geo_maps.py、map_world_choropleth.html 可访问', 'HTTP 200（2026-11-05 更新）'],
      ['GDELT DOC 2.0', '首抓 200 返回 5 篇，复跑与低频复测均 429', '限流 → 不入主数据'],
      ['World Bank WGI / LPI', 'WGI 六项已从标准 API 下架；LPI 门户不可达，但标准 API 指标 LP.LPI.OVRL.XQ 可用', 'WGI 排除；LPI 改用标准 API（见 02 第 9 节勘误）'],
      ['UN Comtrade 公开预览端点', '中国→8 国 2023/2024/2025 年度出口额（选国依据），共 24 个汇总值', 'HTTP 200；印度逐年 count=0 → NA'],
      ['海关总署 stats.customs.gov.cn', 'HTTP 412（反爬），未取得数据', '按授权改用 UN Comtrade，不混用口径'],
  ])}
  <h3>2.3 数据合规</h3>
  <p class="small">① World Bank 开放数据：免费、须署名；② OpenSanctions：CC BY-NC 4.0，仅限本课程非商业用途并须署名，
  未再分发全量实体文件，仅使用官方索引与统计值；③ 商务部政府公开信息：注明来源、控制抓取频率、仅用于教学；
  ④ 地图：中国大陆、台湾省、港澳、南海诸岛与九段线采用阿里云 DataV.GeoAtlas（边界源自高德地图，课程白名单），
  按国家标准画法绘制；其余国家轮廓为 ECharts 附带的世界示意边界，仅作地理示意、不作境界依据。
  禁用 Google / OSM / Mapbox 与境外瓦片，未照搬 Plotly 内置 Natural Earth 国界（把中国台湾列为独立实体）；
  不内置任何 API key、不标注敏感坐标。⑤ <b>UN Comtrade</b>：数据版权归联合国统计司（UNSD），
  按其 Policy on use and re-dissemination 允许在少量表格 / 图表中发表有限量数据用于教学、非商业用途，
  须标注「Source: UN Comtrade.」；本报告仅引用 8 国 × 3 年汇总值说明选国依据 [5]，
  <b>不整体再分发原始记录</b>、不进入 40 行评分口径。</p>
  <div class="box">诚实记录：两次实时快照 diff 为 0（上游当时确无变化），未伪造变更；
  11-06 新增的第 56/57 号公告标题不含 8 国中文名，分数未变 —— 并非每次更新都触发跳变。</div>
  <footer>第 3 页 · 数据与来源</footer>
</div>
""")

# P4 方法与代码 1
PAGES.append(f"""
<div class="page">
  <h2>三、方法与代码（1）：口径与方向</h2>
  <h3>3.1 归一化：把不同单位的指标放到同一把尺子上</h3>
  <div class="formula">归一化 = clamp((x − min) / (max − min), 0, 1)<br>
  正向维度：得分 = 归一化 × 100　　负向维度：得分 = (1 − 归一化) × 100</div>
  <p class="small">min / max 由同维度 8 国真实数据自动求得；单指标阶段维度内权重 = 1.00；
  综合分 = 5 维等权平均，遇 NA 按有效维数平均。<b>NA = 该国无数据，不得解释为 0 分。</b></p>
  <h3>3.2 方向：由指标定义机械决定，不是主观偏好</h3>
  <div class="two">
    <div class="hl"><b>正向（数字越大越危险）</b><br>公告命中次数、制裁目标数、开办企业天数、FDI/GDP：
    数值越大 → 摩擦 / 暴露 / 耗时 / 敞口越大 → 分数越高。例：美国被提到 12 次 &gt; 德国 0 次。</div>
    <div class="hl"><b>负向（数字越大越安全，必须翻转）</b><br>LPI 物流绩效：德国 4.1（最好）、俄罗斯 2.6（最差）。
    不翻转会得出「德国风险最高」的荒谬结论，故用 1 − 归一化。</div>
  </div>
  <h3>3.3 五维口径与可信度分级</h3>
  {table(['维度', '方向', '本批 min', '本批 max', '数据等级'], method_rows)}
  <p class="small">可信度：地缘政治 A、物流 A、合同法务 A−、贸易合规 B（仅首页样本）、资本流动 B−（语义最弱）。
  筛选标准为「可信 × 可自动采集」；被排除项均有实抓依据（WGI 下架、GDELT 429、资本管制指数无公开 API、WTO API 需注册 key）。</p>
  <h3>3.4 给阅读者的一句话说明（已同步到网页 / 小程序 / 地图）</h3>
  <div class="hl"><b>0–100 分，分数越高 = 该维度在本批 8 国中相对越不利</b>；100 是本批最不利、0 是最有利。
  这是<b>相对排序</b>而非绝对风险值；不构成法律意见或可对外发布的风险评级。</div>
  {essay('口径与权重的最终定稿理由')}
  <footer>第 4 页 · 方法与代码（1）</footer>
</div>
""")

# P5 方法与代码 2
PAGES.append(f"""
<div class="page">
  <h2>三、方法与代码（2）：系统与复现</h2>
  <h3>3.5 数据管道（全部 Python 标准库 + curl，无 API key）</h3>
  {table(['脚本', '职责', '产物'], code_rows)}
  <div class="formula">python code/fetch_risk_sources.py<br>python code/snapshot_pipeline.py<br>python code/build_ledger.py<br>python code/build_web.py && python code/build_map.py<br>python code/build_miniprogram_data.py && python code/build_report.py</div>
  <h3>3.6 自动更新机制</h3>
  <p class="small">每次运行按时间戳把各源原始响应落盘为快照（{KEYS} 个键），与上一份逐键比对，
  产出新增 / 数值变化 / 时间戳变化三类变更并写入 <code>data/CHANGELOG.md</code>；
  同时用同一批真实数据做「公告按日累积重放」与「World Bank 年度序列重放」，
  证明数据变化确实会传导到分数变化。官方 delta 文件另提供 ADD / DEL / MOD 逐条增量证据。</p>
  <h3>3.7 工程取舍（如实记录）</h3>
  <p class="small">① 本机无 LibreOffice / formulas 公式重算引擎，Excel 公式无缓存值会在预览器显示空白，
  故 xlsx 不写公式，改由 Python 计算并把 min / max / 归一化 / 方向 / 权重逐列摊开留痕，满足「可复算」与「全部用 Python」；
  ② 商务部站点被 Python 默认 OpenSSL 拒绝握手，脚本内置 curl 自动回退；
  ③ 网页、小程序、地图、PDF 四端数据同源，均由台账或网页内嵌数据生成，避免多处手改导致数字不一致。</p>
  <h3>3.8 交付形态</h3>
  <p class="small">平台主页为自包含单页 HTML（0 外部引用，file:// 双击可开，亦适配 GitHub Pages）；
  世界地图页为 ECharts 逐国填色 choropleth（对齐老师示范作业：双地图对比 / 统一色阶 / 点击联动 / 排行榜 / 数据说明），
  ECharts 与合规边界全部内嵌、零外链、无需 key，file:// 双击与 GitHub Pages 均可打开；
  微信小程序为静态原生工程（无登录、无云后端、数据内嵌），用微信原生 map 组件展示同一批分数；
  评分台账 xlsx 共 7 个工作表，含人工核验表与自动更新证据表。</p>
  <footer>第 5 页 · 方法与代码（2）</footer>
</div>
""")

# P6 结果与解释 1
PAGES.append(f"""
<div class="page">
  <h2>四、结果与解释（1）：国别风险分布</h2>
  <img src="{IMG['heatmap']}" alt="合规世界地图逐国填色与8国×5维风险热力图">
  <p class="cap">图 1　合规世界地图逐国填色（左）与 8 国 × 5 维风险热力图（右）　｜　数据来源：<code>data/risk-score-ledger.xlsx</code>「10 评分台账」40 行；地图边界：阿里云 DataV.GeoAtlas（源自高德，课程白名单）　｜　绘制：<code>code/build_report.py</code> + <code>code/map_lib.py</code>，非第三方图表</p>
  <div class="hl"><b>怎么读这两张图</b>：左为<b>世界地图逐国填色</b>（五维综合分，网页可切换任一维度），
  右为 8×5 可逐格复算热力图；颜色越红＝分数越高＝该维度在本批 8 国中相对越不利。
  分数是同批 8 国 min–max 归一化的结果，不是绝对风险。NA（阿联酋 × 合同法务）表示该国无此指标值。
  地图边界：中国大陆、台湾省、港澳、南海诸岛与九段线采用阿里云 DataV.GeoAtlas（源自高德，课程白名单），
  其余国家轮廓仅作地理示意，详见 <code>06-地图合规与实现说明.md</code>。</div>
  <h3>4.1 八国综合分（5 维等权）</h3>
  {table(['国家', 'ISO3', '综合分 / 100'], country_rows)}
  {essay('结果解读与业务含义')}
  <footer>第 6 页 · 结果与解释（1）</footer>
</div>
""")

# P7 结果与解释 2
PAGES.append(f"""
<div class="page">
  <h2>四、结果与解释（2）：样例企业与端到端复算</h2>
  <img src="{IMG['firms']}" alt="三家样例企业综合分">
  <p class="cap">图 2　三家样例企业五维等权综合分　｜　数据来源：<code>data/risk-score-ledger.xlsx</code> 与 <code>05-样例企业端到端报告.md</code>（企业信息为公开常识级描述）　｜　绘制：<code>code/build_report.py</code></p>
  {table(['企业', '行业', '重点市场（本批 8 国内）', '综合分'], firm_rows)}
  <p class="small">企业信息为公开常识级描述，仅用于口径演示；关注提示由分数机械映射，不含具体法律结论、处罚事实或未核实数字。
  文字版端到端报告见 <code>05-样例企业端到端报告.md</code>。</p>
  <h3>4.2 一条分数的完整来历（可手工复算）</h3>
  <div class="formula">越南 × 贸易合规：商务部首页「越南」命中 3 次<br>
  同维 8 国 min = 0（德国）、max = 12（美国）<br>
  (3 − 0) ÷ (12 − 0) = 0.2500 → 方向：正向（不翻转）<br>
  0.2500 × 100 = <b>25.0 分</b>　← 与台账 R 列、网页、小程序完全一致</div>
  <p class="small">网页矩阵与地图点任一格/任一国可展开同样过程；小程序「国别明细」页每维可展开复算；
  台账 <code>50 人工核验表</code> 已把这一步拆成 7 行，供中期检查手工复算。</p>
  <h3>4.3 自动更新 → 分数跳变（真实案例，非模拟）</h3>
  <p class="small">{html.escape(JUMP.get('date', '2026-10-08'))} 商务部新增 3 条涉巴西反倾销公告，
  同一口径下巴西分数变化 <b>+{html.escape(str(JUMP.get('max_delta', 42.9)))} 分</b>。
  重放使用同一批真实抓取数据中已存在的日期，不模拟、不伪造新数据。</p>
  <img src="{IMG['replay']}" alt="公告按日重放分数变化">
  <p class="cap">图 3　真实公告按日重放的分数变化　｜　数据来源：商务部贸易救济局 70 条结构化公告 + <code>data/replay_evidence.json</code>（历史重放，非实时新事件）　｜　绘制：<code>code/build_report.py</code></p>
  <footer>第 7 页 · 结果与解释（2）</footer>
</div>
""")

# P8 局限与稳健性
PAGES.append(f"""
<div class="page">
  <h2>五、局限与稳健性</h2>
  <img src="{IMG['sensitivity']}" alt="方向敏感性对照">
  <p class="cap">图 4　资本流动维方向翻转的敏感性对照　｜　数据来源：同一批 <code>data/risk-score-ledger.xlsx</code> 40 行，仅翻转归一化方向、不更换数据　｜　绘制：<code>code/build_report.py</code></p>
  <div class="hl"><b>最重要的稳健性发现</b>：资本流动维（FDI/GDP）语义最弱。
  若把解释从「资本敞口」改为「资本开放度」而翻转方向，同一批真实数据下阿联酋 100.0 → 0.0、
  俄罗斯 0.0 → 100.0、美国 7.2 → 92.8。<b>结论随口径明显变化</b>，因此平台分数只能作相对排序演示，
  不能当作可对外发布的风险评级。</div>
  <h3>5.1 必须写进报告的局限</h3>
  {table(['类别', '局限', '影响 / 处理'], [
      ['代理变量', '5 个指标都不是法律风险的直接度量', '只作相对排序，结论不得外推为法律判断'],
      ['贸易合规', '仅商务部首页样本，非全量公告库', '扩至全量正文后再做文本量化'],
      ['合同法务 / 物流', 'WGI 下架、阿联酋缺值；LPI 为 2022 版有滞后', '1 个 NA 不填推测值；注明年份'],
      ['资本流动', 'FDI/GDP 是敞口而非管制强度', '方向敏感性见图 4；建议更换指标'],
      ['地缘政治 / 更新链路', '按国目标数≠企业自身风险；GDELT 429 限流', '仅表征市场环境；低频缓存、如实记 0 变更'],
      ['地图 / 选国依据', '其余国家轮廓为示意边界；印度出口额端点无数据', '按国家标准画法绘制；份额留 NA，不混用海关口径'],
  ])}
  {essay('稳健性讨论与改进方案', compact=True)}
  <h2>六、结论与建议</h2>
  {essay('结论与建议', compact=True)}
  <footer>第 8 页 · 局限与稳健性 / 结论与建议</footer>
</div>
""")

# P9 复现说明
PAGES.append(f"""
<div class="page">
  <h2>七、复现说明</h2>
  <h3>7.1 环境与依赖</h3>
  <p class="small">Windows 10 / Python 3（标准库 + openpyxl + matplotlib + Pillow）、系统 curl、
  Microsoft Edge（HTML → PDF 打印）；无需任何 API key。世界地图使用内嵌 ECharts 5.x（Apache-2.0）
  与本地合规 GeoJSON，不依赖任何在线地图服务或 key，离线与公网部署均可直接打开。</p>
  <h3>7.2 一键复现顺序</h3>
  <div class="formula">python code/fetch_risk_sources.py　　　# 五维数据实抓<br>
  python code/fetch_watchlist.py　　　　 # 24 国观察层实抓<br>
  python code/fetch_trade_partners.py　　# 选国依据 UN Comtrade 实抓<br>
  python code/snapshot_pipeline.py　　　 # 快照 + diff + 重放<br>
  python code/build_ledger.py　　　　　 # 生成 xlsx 台账<br>
  python code/build_legal_rules.py　　　 # 111 条规则 / 事件索引<br>
  python code/build_web.py　　　　　　　 # 平台主页 + 企业报告<br>
  python code/build_map.py　　　　　　　 # 合规世界地图<br>
  python code/build_miniprogram_data.py　# 小程序数据<br>
  python code/build_report.py　　　　　 # 本 PDF<br>
  python code/verify_web.py && python code/verify_map.py　# 校验</div>
  <h3>7.3 文件索引</h3>
  {table(['路径', '内容'], [
      ['data/risk_sources_*.json', '五维原始抓取结果（含时间戳、许可、指标池）'],
      ['data/trade_scope_*.json', '选国依据：UN Comtrade 三年出口额 / 份额（仅汇总值，含许可与缺口说明）'],
      ['data/legal_rules.json', '111 条框架级规则 / 事件索引（不是完整法条库）'],
      ['data/snapshots/ · data/CHANGELOG.md', '时间戳快照、逐键 diff 与官方 delta 变更日志'],
      ['data/replay_evidence.json', '公告按日重放、年度重放、分数跳变案例'],
      ['data/risk-score-ledger.xlsx', '7 表：导读 / 40 行台账 / 口径 / 来源 / 企业 / 核验 / 证据'],
      ['web/index.html、web/map.html', '平台主页与合规世界地图'],
      ['miniprogram/ · .github/workflows/auto-update.yml', '静态原生小程序工程；每日自动更新与发布管道'],
      ['report/report.html · prompts/2026-11-09至11-30.md', '本 PDF 可编辑源；AI 留痕与承诺书模板'],
  ])}
  <h3>7.4 人工复算与核验</h3>
  <p class="small">台账 <code>50 人工核验表</code>列出 30 条逐格复算过程（原始值 → 本批 min / max → 归一化 → 得分），供本人手工核验时对照；
  网页国别 × 维度矩阵每格可展开同一过程。
  复算示例：越南 × 贸易合规，原始值 3、min 0、max 12，(3−0)/(12−0) × 100 = 25.0 分。</p>
  <footer>第 9 页 · 复现说明</footer>
</div>
""")

# P10 AI 声明
prompt_items = "".join(f"<li>{html.escape(p)}</li>" for p in PROMPTS[:4])
PAGES.append(f"""
<div class="page">
  <h2>八、AI 使用声明与参考文献</h2>
  <h3>8.1 工具与用途</h3>
  {table(['项', '内容'], [
      ['工具 / 版本 / 日期', 'WorkBuddy（Tencent Hunyuan Hy）· 2026-11-09（多次会话）'],
      ['使用 AI 的部分', '课程资料检索与事实核查、数据源实抓、Python 代码、网页 / 小程序 / 地图生成、图表、PDF 排版、Prompt 留痕'],
      ['未使用 AI 的部分', '选题与题目细化、五维口径与权重最终定稿、风险系数公式、流程设计、验证方案、报告核心论述；人工核验'],
      ['人工核验方式', '台账 50 人工核验表；网页矩阵逐格展开复算；代码按复现链可逐行说明'],
  ])}
  <h3>8.2 关键提示词（真实记录，≥3 条）</h3>
  <ol class="small">{prompt_items}</ol>
  <p class="small">完整留痕见 <code>prompts/2026-11-09至11-30.md</code>，含每次使用的工具、日期、用途与核验方式。</p>
  <h3>8.3 参考文献与数据来源</h3>
  <p class="small" style="line-height:1.35;margin:4pt 0">
  [1] 深圳大学《大数据分析》课程组. 课程项目指南与评分规则[EB/OL]. projects.html（2026-09-23 更新 / 2026-11-09 访问）。<br>
  [2] World Bank. Open Data API（keyless）[DB/OL]. data.worldbank.org，免费·须署名，2026-11-09 访问。<br>
  [3] OpenSanctions. Datasets index &amp; statistics.json[DB/OL]. data.opensanctions.org，CC BY-NC 4.0·限非商业·须署名。<br>
  [4] 商务部贸易救济局. 贸易救济调查公告[EB/OL]. trb.mofcom.gov.cn，政府公开信息·控频抓取。<br>
  [5] UNSD. UN Comtrade Database[DB/OL]. comtradeplus.un.org（预览端点 comtradeapi.un.org），版权归 UNSD，须标注 "Source: UN Comtrade."。<br>
  [6] 阿里云 DataV.GeoAtlas. 中国边界 GeoJSON[DB/OL]. geo.datav.aliyun.com，边界源自高德地图。<br>
  [7] Apache Software Foundation. Apache ECharts 5.x[CP/OL]. echarts.apache.org，Apache-2.0。<br>
  [8] 课程示例代码与示范作业[CP/OL]. code.html，仅作技术栈与呈现形式参照。<br>
  <span class="muted">全部条目访问日期均为 2026-11-09；图 1–4 由 <code>code/build_report.py</code> 基于台账与实抓证据自行绘制，
  非第三方图表；文献与数据仅用于本课程非商业教学演示。</span></p>
  <div class="sig">本人声明：本报告的概念构想、口径定稿、流程设计与核心论述由本人独立完成，AI 仅用于执行层工作。<br>
  姓名：Zhugan　日期：2026-11-09　｜　本人签名（亲笔）：____________</div>
  <footer>第 10 页 · AI 使用声明与参考文献（全报告共 10 页）</footer>
</div>
""")

HTML = ("<!DOCTYPE html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\">"
        "<title>全球企业出海法律合规风险自动更新平台 · 课程项目报告</title><style>" + CSS + "</style></head><body>"
        + "\n".join(PAGES) + "</body></html>")
(REPORT / "report.html").write_text(HTML, encoding="utf-8")

# ── 4. Edge 打印 PDF ──────────────────────────────────────────────────
PDF = REPORT / "bigdata-project4-report.pdf"
if PDF.exists():
    PDF.unlink()
cmd = [str(EDGE), "--headless", "--disable-gpu", "--no-sandbox", "--no-pdf-header-footer",
       f"--print-to-pdf={PDF}", (REPORT / "report.html").as_uri()]
proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
if not PDF.exists():
    sys.stderr.write(proc.stderr[-1500:] + "\n")
    raise SystemExit("Edge 未能生成 PDF")
raw = PDF.read_bytes()
pages = len(re.findall(rb"/Type\s*/Page[^s]", raw))
print(f"生成 {PDF.relative_to(ROOT)} · {len(raw)} bytes · 约 {pages} 页")
print(f"生成 {REPORT.joinpath('report.html').relative_to(ROOT)} · 五段核心论述已由本人录入")
print(f"图表：{', '.join(p.name for p in sorted(FIGS.glob('*.png')))}")
