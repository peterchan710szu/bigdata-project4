# -*- coding: utf-8 -*-
"""
阶段 2 · 生成「风险评分台账」xlsx（openpyxl 直写，一次性建表）

相对阶段 1 的变化：
- 数据源从 2 维扩展到 5 维（真实实抓，见 code/fetch_risk_sources.py）。
- 新增「60 自动更新证据」工作表，展示快照 diff、公告跳变、年度重放与官方增量。
- 归一化方向按「20 口径说明」逐维度设定（物流为负向）。

唯一计算真源：code/scoring_model.py（v2.0）。本脚本读取 data/risk_sources_<date>.json 与 data/replay_evidence.json，
调用 scoring_model.build_rows() 得到 40 行评分，再把过程（原始值 / 极端值变换 / min / max / 归一化 / 权重 / 得分）
分列写入，供人工复算。网页、地图、小程序均按本台账的固定列号读取。

v2.0（课堂二次说明后的修订）：
- 台账在原 21 列之后追加 4 列（变换方式 / 变换后数值 / 变换后 min / 变换后 max），前 21 列位置不变。
- 新增「70 新闻结构化」工作表：公告标题 → 事件类型 / 进展阶段 / 措施方向 / 涉及市场 / 性质 / 权重。
- 「20 口径说明」新增降维说明与主成分分析结果。

设计取舍：本机无 LibreOffice / formulas 重算引擎，Excel 公式无缓存值会在预览器
显示空白。因此不写 Excel 公式，改由 Python 计算 + 过程分列留痕；改口径 = 改脚本
重跑，满足课程「全部用 Python」与「代码可复现」。

诚信约束：不生成任何推测数值；无数据的维度写 NA 并注明原因。
维度口径、权重、方向已定稿，表内按定稿值呈现。
"""
from __future__ import annotations

import json
import sys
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

from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

HERE = Path(__file__).resolve()
ROOT = HERE.parents[2] if HERE.parent.name != "code" else HERE.parents[1]
DATA = ROOT / "data"
OUTPUT = DATA / "risk-score-ledger.xlsx"


def xl_color(css_hex: str) -> str:
    value = css_hex.removeprefix("#").upper()
    if len(value) != 6:
        raise ValueError(f"Expected #RRGGBB, got: {css_hex}")
    return "FF" + value


XL_PRIMARY = xl_color("#4472C4")
XL_DEEP = xl_color("#2F5597")
XL_WHITE = xl_color("#FFFFFF")
XL_LIGHT = xl_color("#D9E2F3")
XL_CALC = xl_color("#F2F2F2")
XL_WARN = xl_color("#FFEB9C")
XL_WARN_TXT = xl_color("#9C6500")
XL_GREEN = xl_color("#C6EFCE")
XL_BORDER = xl_color("#BFBFBF")
XL_TXT = xl_color("#1A1A1A")

FONT = "Microsoft YaHei"
thin = Side(style="thin", color=XL_BORDER)
BORDER = Border(left=thin, right=thin, top=thin, bottom=thin)


def newest(pattern: str) -> Path:
    files = sorted(DATA.glob(pattern))
    if not files:
        raise SystemExit(f"未找到 {pattern}，请先运行 code/fetch_risk_sources.py 与 code/snapshot_pipeline.py")
    return files[-1]


def style_header(ws, row: int, ncols: int):
    for c in range(1, ncols + 1):
        cell = ws.cell(row=row, column=c)
        cell.fill = PatternFill("solid", fgColor=XL_PRIMARY)
        cell.font = Font(name=FONT, size=10, bold=True, color=XL_WHITE)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = BORDER
    ws.row_dimensions[row].height = 30


def style_body(ws, r: int, ncols: int, wrap_cols=()):
    for c in range(1, ncols + 1):
        cell = ws.cell(row=r, column=c)
        cell.font = Font(name=FONT, size=10, color=XL_TXT)
        cell.border = BORDER
        cell.alignment = Alignment(
            horizontal="left" if c in wrap_cols else "center",
            vertical="center", wrap_text=c in wrap_cols,
        )


def set_widths(ws, widths: list[int]):
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w


def section_title(ws, row: int, text: str, last_col: int):
    ws.cell(row=row, column=1, value=text)
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=last_col)
    c = ws.cell(row=row, column=1)
    c.fill = PatternFill("solid", fgColor=XL_DEEP)
    c.font = Font(name=FONT, size=11, bold=True, color=XL_WHITE)
    c.alignment = Alignment(horizontal="left", vertical="center")
    ws.row_dimensions[row].height = 26


SRC_PATH = newest("risk_sources_*.json")
SRC = json.loads(SRC_PATH.read_text(encoding="utf-8"))
REPLAY = json.loads((DATA / "replay_evidence.json").read_text(encoding="utf-8"))
CHANGELOG = json.loads((DATA / "change_log.json").read_text(encoding="utf-8"))
FETCH_DATE = SRC["fetched_at"][:10]
FETCH_STAMP = SRC["fetched_at"]

COUNTRIES = [(c["name_zh"], c["iso3"]) for c in SRC["countries"]]
DIMENSIONS = sm.DIMENSIONS
DIRECTION = {d: sm.SPEC[d]["direction"] for d in DIMENSIONS}
rows, EVENTS = sm.build_rows(SRC)
# 公告分类计数（供说明页与知识库页引用）
TYPE_COUNTS = {}
for e in EVENTS:
    TYPE_COUNTS[e["mtype"]] = TYPE_COUNTS.get(e["mtype"], 0) + 1
DATED_EVENTS = [e for e in EVENTS if e["date"]]


def pca_result():
    """国家 × 5 维分数矩阵的主成分分析；缺任何一维的国家不进入矩阵"""
    ok = [(n, i) for n, i in COUNTRIES
          if all(isinstance(r["score"], float) for r in rows if r["name"] == n)]
    matrix = [[r["score"] for r in rows if r["name"] == n] for n, _i in ok]
    if len(ok) < 3 or (matrix and len(matrix[0]) < 2):
        return {"available": False, "countries": [i for _n, i in ok],
                "note": "有效分数的国家或维度不足（上游 World Bank 等指标缺失时如实降级，未填充推测值），"
                        "本轮未做主成分检查"}
    res = sm.pca_check(matrix)
    res["countries"] = [i for _n, i in ok]
    return res


PCA = pca_result()

OS_RUN = SRC["opensanctions"].get("run_time", "")
n_scored = sum(1 for r in rows if r["score"] != "NA")
n_na = len(rows) - n_scored

wb = Workbook()

# ─────────────────────────── 00 导读 ───────────────────────────
ws = wb.active
ws.title = "00 导读"
set_widths(ws, [24, 96, 16, 16, 16, 16, 16, 16])

def calc_steps(s):
    """逐格复算步骤：原始值 → 极端值变换 → 变换后 min/max → 归一化 → 方向 → 得分"""
    x, lo, hi = s["lo"], s["tlo"], s["thi"]
    t = s["tvalue"]
    steps = [
        ("选哪一行", f"台账序号 {s['seq']}（Excel 第 {s['seq'] + 1} 行）· {s['name']} × {s['dim']}"),
        ("① 原始值 x", f"{x}（{s['metric']}；来源：{s['source']}）"),
    ]
    if s["score"] == "NA" or t is None or lo is None or hi is None or hi == lo:
        steps.append(("结果", "NA：本轮该行无法归一化（缺上游数据，或同维度数值无差异导致 max=min），"
                              "按红线不填充推测值，不得解释为 0 分。"))
        steps.append(("⑧ 核验方式", "按下方对照表逐格复算；NA 行无需复算。"))
        return steps
    if s["transform"] != "无":
        steps.append(("② 极端值变换", f"log(1+x) = log(1+{x}) = {t:.4f}（V、W 列）"))
        steps.append(("③ 变换后本批最小 min", f"{lo:.4f}（同维度 8 国变换后数值的最小值，X 列）"))
        steps.append(("④ 变换后本批最大 max", f"{hi:.4f}（同维度 8 国变换后数值的最大值，Y 列）"))
    else:
        steps.append(("② 极端值变换", "无（指标本身取值有界，不变换；V 列）"))
        steps.append(("③ 本批最小 min", f"{lo:.4f}（同维度 8 国真实数据自动求得）"))
        steps.append(("④ 本批最大 max", f"{hi:.4f}（同维度 8 国真实数据自动求得）"))
    norm = (t - lo) / (hi - lo)
    steps += [
        ("⑤ (t−min)/(max−min)", f"({t:.4f}−{lo:.4f})/({hi:.4f}−{lo:.4f}) = {norm:.4f}"),
        ("⑥ 方向", f"{s['direction']}，" + ("本例取 1 − 归一化 = " f"{s['norm']:.4f}" if s["direction"] == "负向" else "本例不翻转")),
        ("⑦ × 100 得分数", f"{s['score']} 分 ← 应与台账 R 列一致"),
        ("⑧ 核验方式", "按下方对照表逐格复算；若有差异，先核对是否漏了 log(1+x) 变换，或 min/max 是否取错维度。"),
    ]
    return steps


EX = next(r for r in rows if r["name"] == "越南" and r["dim"] == "贸易合规")
JUMP = REPLAY.get("score_jump_example") or {}
TRADE_ASOF = max(e["date"] for e in DATED_EVENTS) if DATED_EVENTS else ""
DIM_STATE = {"贸易合规": "v2.0 修订", "合同法务": "v2.0 修订", "资本流动及结算": "v2.0 修订",
             "地缘政治合规": "v2.0 增加对数变换", "物流航运合规": "沿用 v1.0"}
QUANT = {
    "贸易合规": "公告标题 → 措施类型 × 进展阶段 × 措施方向 × 时间衰减（半衰期 180 天）→ 按国求和 → log(1+x)",
    "地缘政治合规": "按国目标数 → log(1+x)",
    "合同法务": "法治指数直接取值（年度）",
    "物流航运合规": "LPI 直接取值（2022 年版）",
    "资本流动及结算": "资本账户开放度直接取值（年度）",
}
section_title(ws, 1, "项目四 · 风险评分台账（v2.0 · 文本结构化 + 两层降维）", 8)
intro = [
    ("这份表回答什么", "多维的公开信息（公告文本、指标数值），是怎么降成一个 0–100 的风险系数的？从 F 列原始值、W 列变换后数值一路读到 R 列得分，每一步都摊开写了。"),
    ("v2.0 改了什么", "按课堂二次说明修订四处：① 贸易合规由首页国名计数改为公告结构化加权指数；② 合同法务改用 World Bank 法治指数；③ 资本流动及结算改用 Chinn-Ito 资本账户开放度；④ 计数类指标先取对数再归一化。已提交的报告与提交包仍为 v1.0 口径。"),
    ("怎么读", (f"「10 评分台账」40 行（8 国 × 5 维）。例：越南 × 贸易合规，公告加权指数 {EX['value']} → log(1+x)={EX['tvalue']} → "
              f"({EX['tvalue']}−{EX['tlo']})/({EX['thi']}−{EX['tlo']})={EX['norm']:.4f} → {EX['score']} 分。")
              if isinstance(EX["score"], float) else
              ("「10 评分台账」40 行（8 国 × 5 维）。例：越南 × 贸易合规本轮为 NA（上游公告/指标数据缺失，未填充推测值），"
               "NA 不得解释为 0 分。")),
    ("降维分几步", "三层：① 维度内：公告文本的 措施类型 / 进展阶段 / 措施方向 / 发布日期 四个特征加权成一个贸易合规指数；② 计数类指标取对数后，在同维度 8 国内 min-max 归一化成 0–100 分；③ 跨维度：5 维得分按权重合成综合分。详见「20 口径说明」。"),
    ("分数高低的含义", "0–100 分，分数越高 = 该维度在本批 8 国中相对越不利；100 = 本批最不利，0 = 最有利。这是相对排序，不是绝对风险值或法律评级。NA = 该国无数据，不得解释为 0 分；综合分按有效维数平均。"),
    ("黄色格子是什么", f"口径说明单元格，或该国确实无数据的 NA。当前 NA 共 {n_na} 个。"),
    ("归一化方向", "物流航运合规、合同法务、资本流动及结算按负向计分（数值越大越有利）；贸易合规、地缘政治合规按正向计分。"),
    ("真实数据有哪些", f"World Bank {len(SRC['worldbank']['indicators'])} 个指标 8 国最新值与年度序列；Chinn-Ito 资本账户开放度（{(SRC.get('kaopen') or {}).get('version_year', '')} 年版）；"
                     f"OpenSanctions 三大制裁清单按国目标数；商务部贸易救济局 {len(EVENTS)} 条公告。"),
    ("新闻结构化在哪", "「70 新闻结构化」：每条公告标注性质（客观制度信息 / 动态事件）、事件类型、进展阶段、措施方向、涉及市场、产品标签与权重，再按日累积进知识库。"),
    ("代理变量警告", "5 个指标都是公开代理变量，不是法律风险的直接度量，不得当作可对外发布的风险评级。"),
    ("自动更新证据", f"见「60 自动更新证据」：官方增量 ADD/DEL/MOD、公告按日重放"
                   + (f"（{JUMP.get('date')} 新增 {JUMP.get('new_announcements')} 条公告 → 最大分数变化 {JUMP.get('max_delta')} 分）" if JUMP else "")
                   + "、World Bank 年度序列重放。"),
    ("红线（课程规定）", "概念构想、流程设计、5 维口径与权重、归一化方向、风险系数公式、报告核心论述必须由本人完成。AI 只做检索、抓取、代码、图表、排版与留痕。"),
    ("人工核验要求", "「50 人工核验表」：手工复算 1 个分数 + 抽查 30 条。"),
    ("环境取舍", "本机无 LibreOffice / formulas，Excel 公式无缓存值会在预览器空白，故由 Python 计算 + 过程分列留痕，满足「全部用 Python」与可复现。"),
    ("口径确认", "v2.0 的权重表是执行层的建议默认值，公开可查、可调整；口径与权重的确认由本人完成。"),
]
r = 3
for k, v in intro:
    ws.cell(row=r, column=1, value=k)
    ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=8)
    ws.cell(row=r, column=2, value=v)
    ws.cell(row=r, column=1).font = Font(name=FONT, size=10, bold=True, color=XL_DEEP)
    ws.cell(row=r, column=1).fill = PatternFill("solid", fgColor=XL_LIGHT)
    ws.cell(row=r, column=1).alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
    ws.cell(row=r, column=2).font = Font(name=FONT, size=10, color=XL_TXT)
    ws.cell(row=r, column=2).alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
    ws.cell(row=r, column=1).border = BORDER
    ws.cell(row=r, column=2).border = BORDER
    ws.row_dimensions[r].height = 34
    r += 1

r += 1
ws.cell(row=r, column=1, value="完成度速览")
ws.cell(row=r, column=1).font = Font(name=FONT, size=11, bold=True, color=XL_DEEP)
r += 1
stats = [
    ("台账总行数", len(rows)),
    ("有真实数据并可算分", n_scored),
    ("NA（该国无数据）", n_na),
    ("评分口径版本", sm.MODEL_VERSION),
    ("World Bank 最新值记录", len(SRC["worldbank"]["latest"])),
    ("World Bank 年度序列点数", sum(len(v) for s in SRC["worldbank"]["series"].values() for v in s.values())),
    ("Chinn-Ito KAOPEN 覆盖国家数", len((SRC.get("kaopen") or {}).get("latest", {}))),
    ("OpenSanctions 数据集", len(SRC["opensanctions"]["datasets"])),
    ("商务部公告（已结构化）", len(EVENTS)),
    ("公告分类计数", "；".join(f"{k} {v}" for k, v in sorted(TYPE_COUNTS.items(), key=lambda kv: -kv[1]))),
    ("快照键总数", CHANGELOG.get("key_count")),
    ("数据抓取时间", FETCH_STAMP),
    ("OpenSanctions run_time", OS_RUN),
]
for k, v in stats:
    ws.cell(row=r, column=1, value=k)
    ws.cell(row=r, column=2, value=v)
    ws.cell(row=r, column=1).font = Font(name=FONT, size=10, bold=True)
    ws.cell(row=r, column=2).font = Font(name=FONT, size=10)
    ws.cell(row=r, column=1).fill = PatternFill("solid", fgColor=XL_CALC)
    ws.cell(row=r, column=1).border = BORDER
    ws.cell(row=r, column=2).border = BORDER
    r += 1

r += 1
ws.cell(row=r, column=1, value="工作表目录")
ws.cell(row=r, column=1).font = Font(name=FONT, size=11, bold=True, color=XL_DEEP)
r += 1
for k, v in [
    ("10 评分台账", "核心表：40 行，A–U 共 21 列位置不变；V–Y 列为 v2.0 追加的极端值变换过程"),
    ("20 口径说明", "5 维来源、量化方式、归一化方向、权重表、降维说明与主成分分析"),
    ("30 数据源与许可", "来源、许可、更新频率、验证状态 + 已实抓指标池"),
    ("40 样例企业", "3 家公开知名企业样例"),
    ("50 人工核验表", "1 个手工复算示例 + 30 行抽查位"),
    ("60 自动更新证据", "快照 diff、公告跳变案例、年度重放、官方增量"),
    ("70 新闻结构化", "公告 → 性质 / 事件类型 / 进展阶段 / 措施方向 / 涉及市场 / 产品标签 / 权重"),
]:
    ws.cell(row=r, column=1, value=k)
    ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=8)
    ws.cell(row=r, column=2, value=v)
    ws.cell(row=r, column=1).font = Font(name=FONT, size=10, bold=True)
    ws.cell(row=r, column=2).font = Font(name=FONT, size=10)
    ws.cell(row=r, column=1).border = BORDER
    ws.cell(row=r, column=2).border = BORDER
    r += 1

# ─────────────────────────── 10 评分台账 ───────────────────────────
ws = wb.create_sheet("10 评分台账")
headers = ["序号", "国家", "ISO3", "风险维度", "指标名称", "原始值", "单位", "数据年份",
           "抓取日期", "数据来源", "许可与使用边界", "更新频率", "本批最小值", "本批最大值",
           "归一化方向", "归一化(0-1)", "维度内权重", "得分(0-100)", "数据等级", "状态", "备注 / 分数由来",
           "极端值变换", "变换后数值", "变换后本批最小值", "变换后本批最大值"]
set_widths(ws, [6, 10, 8, 16, 44, 12, 14, 11, 12, 34, 32, 24, 12, 12, 12, 13, 16, 13, 10, 18, 66, 14, 14, 18, 18])
for c, h in enumerate(headers, start=1):
    ws.cell(row=1, column=c, value=h)
style_header(ws, 1, len(headers))

for i, d in enumerate(rows, start=2):
    vals = [d["seq"], d["name"], d["iso3"], d["dim"], d["metric"], d["value"], d["unit"], d["period"],
            d["date"], d["source"], d["license"], d["freq"], d["lo"], d["hi"], d["direction"], d["norm"],
            d["weight"], d["score"], d["grade"], d["state"], d["note"],
            d["transform"], d["tvalue"], d["tlo"], d["thi"]]
    for c, v in enumerate(vals, start=1):
        ws.cell(row=i, column=c, value=v)
    style_body(ws, i, len(headers), wrap_cols=(5, 10, 11, 12, 21))
    for c in (6, 13, 14):
        ws.cell(row=i, column=c).number_format = "#,##0.000"
        ws.cell(row=i, column=c).alignment = Alignment(horizontal="right", vertical="center")
    for c in (16, 17):
        ws.cell(row=i, column=c).number_format = "0.0000" if c == 16 else "0.00"
        ws.cell(row=i, column=c).alignment = Alignment(horizontal="right", vertical="center")
    ws.cell(row=i, column=18).number_format = "0.0"
    ws.cell(row=i, column=18).alignment = Alignment(horizontal="right", vertical="center")
    for c in (23, 24, 25):
        ws.cell(row=i, column=c).number_format = "0.0000"
        ws.cell(row=i, column=c).alignment = Alignment(horizontal="right", vertical="center")
        ws.cell(row=i, column=c).fill = PatternFill("solid", fgColor=XL_CALC)
    for c in (13, 14, 16, 17):
        ws.cell(row=i, column=c).fill = PatternFill("solid", fgColor=XL_CALC)
    ws.cell(row=i, column=15).fill = PatternFill("solid", fgColor=XL_WARN)
    ws.cell(row=i, column=18).fill = PatternFill("solid", fgColor=XL_LIGHT)
    ws.cell(row=i, column=18).font = Font(name=FONT, size=10, bold=True, color=XL_DEEP)
    if d["score"] == "NA":
        for c in (6, 13, 14, 16, 17, 18, 20, 23, 24, 25):
            ws.cell(row=i, column=c).fill = PatternFill("solid", fgColor=XL_WARN)
            ws.cell(row=i, column=c).font = Font(name=FONT, size=10, color=XL_WARN_TXT)
    ws.row_dimensions[i].height = 32

ws.freeze_panes = "E2"
ws.auto_filter.ref = f"A1:Y{len(rows) + 1}"
ws.conditional_formatting.add(
    f"R2:R{len(rows) + 1}",
    CellIsRule(operator="greaterThanOrEqual", formula=["70"], fill=PatternFill("solid", fgColor=XL_GREEN)),
)
r = len(rows) + 3
ws.cell(row=r, column=1, value=(
    "分数由来（v2.0）：① 贸易合规的原始值是公告结构化后的加权指数（措施类型 × 进展阶段 × 措施方向 × 时间衰减，按国求和）。"
    "② 计数类指标（贸易合规、地缘政治合规）先取 log(1+x) 压缩极端值，写入 W 列；X、Y 列是同维度 8 国变换后数值的最小值与最大值。"
    "③ 归一化 = clamp((变换后数值 − 变换后本批最小值) ÷ (变换后本批最大值 − 变换后本批最小值), 0, 1)；方向为负向则取 1 − 归一化；得分 = 归一化 × 100。"
    "不做变换的维度，W、X、Y 列与 F、M、N 列相同。单指标阶段维度内权重 = 1.00。"
    "NA = 该国无此指标数据，不得解释为 0 分。所有指标均为公开代理变量，非法律风险直接度量。"))
ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=25)
ws.cell(row=r, column=1).font = Font(name=FONT, size=10, bold=True, color=XL_WARN_TXT)
ws.cell(row=r, column=1).fill = PatternFill("solid", fgColor=XL_WARN)
ws.cell(row=r, column=1).alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
ws.row_dimensions[r].height = 62
# ─────────────────────────── 20 口径说明 ───────────────────────────
ws = wb.create_sheet("20 口径说明")
set_widths(ws, [16, 50, 12, 50, 14, 16, 12, 12, 52, 22])
section_title(ws, 1, "五个风险维度的口径说明（v2.0）", 10)
h2 = ["风险维度", "当前接入的数据源", "当前接入", "量化方式", "归一化方向",
      "维度内权重", "变换后本批 min", "变换后本批 max", "计算公式", "状态"]
for c, h in enumerate(h2, start=1):
    ws.cell(row=2, column=c, value=h)
style_header(ws, 2, len(h2))
for i, dim in enumerate(DIMENSIONS, start=3):
    sp = sm.SPEC[dim]
    d0 = next((r for r in rows if r["dim"] == dim and r["tlo"] is not None), None)
    if d0 is None:
        dim_state = "NA：本轮该维度无有效数值（上游缺失未填充推测值）"
        tlo_v, thi_v = "NA", "NA"
    else:
        dim_state = DIM_STATE[dim]
        tlo_v, thi_v = d0["tlo"], d0["thi"]
    vals = [dim, f"{sp['metric']}；{sp['source']}", "已接入" if d0 is not None else "本轮无数据",
            QUANT[dim], DIRECTION[dim],
            "1.00（单指标阶段）", tlo_v, thi_v,
            "得分 = clamp((t−min)/(max−min),0,1) × 100；t 为变换后数值；负向维度取 1 − 归一化",
            dim_state]
    for c, v in enumerate(vals, start=1):
        ws.cell(row=i, column=c, value=v)
    style_body(ws, i, len(h2), wrap_cols=(2, 4, 9))
    for c in (7, 8):
        ws.cell(row=i, column=c).number_format = "#,##0.0000"
    for c in (5, 6, 10):
        ws.cell(row=i, column=c).fill = PatternFill("solid", fgColor=XL_WARN)
    ws.row_dimensions[i].height = 60
ws.freeze_panes = "A3"


def kv_row(ws, r, label, value, last_col=10):
    ws.cell(row=r, column=1, value=label)
    ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=last_col)
    ws.cell(row=r, column=2, value=value)
    ws.cell(row=r, column=1).font = Font(name=FONT, size=10, bold=True, color=XL_DEEP)
    ws.cell(row=r, column=1).fill = PatternFill("solid", fgColor=XL_LIGHT)
    ws.cell(row=r, column=1).border = BORDER
    ws.cell(row=r, column=1).alignment = Alignment(vertical="center", wrap_text=True)
    ws.cell(row=r, column=2).font = Font(name=FONT, size=10)
    ws.cell(row=r, column=2).alignment = Alignment(wrap_text=True, vertical="center")
    ws.cell(row=r, column=2).border = BORDER
    ws.row_dimensions[r].height = 36
    return r + 1


r = 10
section_title(ws, r, "降维：多维信息 → 一个风险系数", 10)
r += 1
for label, value in [
    ("课堂要求", "风险系数要把文本的多维信息降成一个数字，做法类似构建指数：多个维度的统计数据，最终只报告一个数。"),
    ("第一层 · 文本 → 指数", f"一条公告的结构化字段：措施类型 × 进展阶段 × 措施方向 × 时间衰减 = 加权强度；一国全部相关公告（截至 {TRADE_ASOF or '无日期公告'}）的加权强度求和，得到该国的贸易合规指数。无日期的公告不推测日期，只进知识库、不计分。"),
    ("第二层 · 指标 → 0-100 分", "计数类指标（贸易合规、地缘政治合规）先取 log(1+x) 压缩极端值，再在同维度 8 国内做 min-max 归一化；方向为负向的维度取 1 − 归一化。"),
    ("第三层 · 5 维 → 综合分", "综合分 = Σ(维度得分 × 维度权重)。等权基线：每维 0.2；业务加权：按企业业务描述调整各维权重（见网页「综合分」）。"),
]:
    r = kv_row(ws, r, label, value)

r += 1
section_title(ws, r, "公告结构化权重表（执行层建议默认值，可调整）", 10)
for title, table, key in (
    ("措施类型", sm.TYPE_W, "mtype"),
    ("进展阶段", sm.STAGE_W, "stage"),
    ("措施方向", sm.DIR_W, "direction"),
):
    r += 1
    ws.cell(row=r, column=1, value=title)
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=10)
    ws.cell(row=r, column=1).font = Font(name=FONT, size=10, bold=True)
    r += 1
    for c, h in enumerate(["取值", "权重", "本批条数", "其中带日期（计入评分）"], start=1):
        ws.cell(row=r, column=c, value=h)
    style_header(ws, r, 4)
    for k, w in table.items():
        r += 1
        n = sum(1 for e in EVENTS if e[key] == k)
        nd = sum(1 for e in DATED_EVENTS if e[key] == k)
        for c, v in enumerate([k, w, n, nd], start=1):
            ws.cell(row=r, column=c, value=v)
        style_body(ws, r, 4)
    r += 1

r += 1
section_title(ws, r, "跨维度降维检查：主成分分析（国家 × 5 维得分）", 10)
r += 1
if PCA.get("available"):
    vr = PCA["explained_variance_ratio"]
    signs = {v > 0 for v in PCA["pc1_loadings"]}
    verdict = ("五个维度在第一主成分上载荷同号，说明同向变动，等权综合分与数据的主要差异方向一致。"
               if len(signs) == 1 else
               "五个维度在第一主成分上载荷不同号，说明维度间存在方向差异，等权综合分会抵消一部分差异，适合配合分维度得分一起看。")
    for label, value in [
        ("矩阵", f"{PCA['n_countries']} 国 × {PCA['n_dims']} 维；变量已中心化并标准化；" + "、".join(PCA["countries"])),
        ("第一主成分解释方差", f"{vr[0]:.1%}"),
        ("前两个主成分合计", f"{vr[0] + vr[1]:.1%}（{'共 ' + str(len(vr)) + ' 个主成分' if len(vr) > 2 else ''}）"),
        ("读法", verdict),
        ("局限", "只有 8 个国家，主成分分析只作降维有效性的参考，不作统计推断。"),
    ]:
        r = kv_row(ws, r, label, value)
    for c, h in enumerate(["维度"] + DIMENSIONS + [""], start=1):
        ws.cell(row=r, column=c, value=h)
    style_header(ws, r, 6)
    r += 1
    ws.cell(row=r, column=1, value="第一主成分载荷")
    for c, v in enumerate(PCA["pc1_loadings"], start=2):
        ws.cell(row=r, column=c, value=v)
    style_body(ws, r, 6)
    r += 1
    for c, h in enumerate(["相关系数"] + DIMENSIONS, start=1):
        ws.cell(row=r, column=c, value=h)
    style_header(ws, r, 6)
    for i, dim in enumerate(DIMENSIONS):
        r += 1
        for c, v in enumerate([dim] + PCA["corr"][i], start=1):
            ws.cell(row=r, column=c, value=v)
        style_body(ws, r, 6)
else:
    r = kv_row(ws, r, "主成分分析", PCA.get("note", ""))
r += 1
r = kv_row(ws, r, "知识库", "结构化后的公告与指标口径写入知识库（分类、版本、检索评测见 web/kb.html），每日抓取后按日累积更新。")
# ─────────────────────────── 30 数据源与许可 ───────────────────────────
ws = wb.create_sheet("30 数据源与许可")
set_widths(ws, [28, 20, 36, 40, 24, 26, 12, 48])
h3 = ["数据源", "对应维度", "获取方式", "许可与使用边界", "更新频率", f"已验证状态（{FETCH_DATE}）", "自动等级", "备注"]
for c, h in enumerate(h3, start=1):
    ws.cell(row=1, column=c, value=h)
style_header(ws, 1, len(h3))
sources = [
    ("World Bank Open Data API", "合同法务 / 物流航运（v2.0 口径）", "keyless JSON，无需注册", "开放数据，免费，须署名",
     f"lastupdated={SRC['worldbank'].get('lastupdated')}",
     f"HTTP 200，{len(SRC['worldbank']['indicators'])} 个指标 {len(SRC['worldbank']['latest'])} 条最新值 + "
     f"{sum(len(v) for x in SRC['worldbank']['series'].values() for v in x.values())} 条年度序列", "A",
     "v2.0 口径用 GOV_WGI_RL.EST（法治指数）与 LP.LPI.OVRL.XQ（LPI）；开办企业天数、FDI 两项保留作 v1.0 对照"),
    ("Chinn-Ito KAOPEN", "资本流动及结算（v2.0 口径）", "官网页面解析出 xls 链接后下载；下载失败回退本地缓存并标注",
     "学术公开数据集，注明引用 Chinn & Ito (2006)，非商业教学用途", "年度",
     f"{(SRC.get('kaopen') or {}).get('version_year', '')} 年版，{len((SRC.get('kaopen') or {}).get('latest', {}))} / 8 国有值"
     + ("（本地缓存）" if (SRC.get("kaopen") or {}).get("from_cache") else ""), "B+",
     (SRC.get("kaopen") or {}).get("note") or "资本账户开放度，取值呈阶梯状"),
    ("OpenSanctions statistics.json", "地缘政治合规", "index.json → statistics_url（约 2.1MB 索引，不落盘）",
     "CC BY-NC 4.0，限本课程非商业用途，须署名", f"run_time={OS_RUN}", "HTTP 200，3 个数据集，按国计数", "A",
     "无需下载几十 MB 全量实体；按国 targets.countries 为官方统计值"),
    ("OpenSanctions entities.delta.json", "自动更新证据", "delta_url → 最新版本（JSON Lines，约 2.4KB）",
     "同上；不落盘实体标识或姓名", "每日多次", "HTTP 200，ADD/DEL/MOD 各 1 条", "A",
     "官方逐条增量，是「上游数据确实在变」的直接证据"),
    ("商务部贸易救济局 trb", "贸易合规", "curl 回退 + 控频", "政府公开信息，注明来源，不二次分发全文",
     f"MakeTime={SRC['mofcom'].get('page_make_time', '')}",
     f"HTTP 200，{SRC['mofcom'].get('bytes')} bytes，抽出 {len(EVENTS)} 条公告并结构化", "B+",
     "Python 默认 OpenSSL 握手失败，脚本已内置 curl 回退"),
    ("商务部公告页", "贸易合规", "HTTP GET", "政府公开信息", "Last-Modified 2026-11-06", "HTTP 200（2026 第 57 号；2026-11-09 探测）", "A",
     "中文法规原文，正式版做全量正文抽取"),
    ("商务部海外综合服务平台", "合同法务 / 资本流动", "curl 回退", "政府公开信息", "不定期", "HTTP 200，含国别/指南", "B",
     "国别指南为非结构化文本，需抽取"),
    ("WTO Data Portal 数据集", "贸易合规", "XLSX / HTML / API / PDF", "WTO 公开数据集", "随门户更新", "HTTP 200，检出反倾销等", "A",
     "具体字段须注册 API key 后确认（待验证）"),
    ("WTO API Developer Portal", "贸易合规", "免费注册 API key", "免费但需一次性注册", "随 API 更新", "HTTP 200", "C",
     "一次性人工动作，不阻塞当前样表"),
    ("GDELT DOC 2.0 API", "事件 / 地缘政治（备用）", "免 key JSON", "全库免费开放，不提供全文再分发",
     "15 分钟", "首抓 200（5 篇），复跑/复测 429", "B", "必须服务端低频抓取 + 本地缓存，本轮未调用"),
    ("World Bank WGI 法治指数 GOV_WGI_RL.EST", "合同法务（v2.0 口径）", "keyless JSON，无需注册", "World Bank 开放数据，免费，须署名", "年度",
     f"HTTP 200，{sum(1 for x in SRC['worldbank']['latest'] if x['indicator'] == 'GOV_WGI_RL.EST')} / 8 国有值", "A−",
     "v1.0 用短代码查询未命中，记为已下架；v2.0 改用带 GOV_ 前缀的指标代码后可自动获取"),
    ("课程 code.html / 地图样例", "全部（技术栈）", "课程公开资源", "课程公开资源，须合规引用",
     "Last-Modified 2026-11-05", "HTTP 200", "—", "全部用 Python 实现；地图边界须先核对国家标准画法"),
]
for i, row in enumerate(sources, start=2):
    for c, v in enumerate(row, start=1):
        ws.cell(row=i, column=c, value=v)
    style_body(ws, i, len(h3), wrap_cols=(3, 4, 6, 8))
    ws.row_dimensions[i].height = 42
    if row[6] == "D":
        ws.cell(row=i, column=7).fill = PatternFill("solid", fgColor=XL_WARN)
ws.freeze_panes = "A2"
ws.auto_filter.ref = f"A1:H{len(sources) + 1}"

r = len(sources) + 3
section_title(ws, r, f"已实抓的 World Bank 指标池（{len(SRC['worldbank']['indicators'])} 个，含年度序列）", 8)
r += 1
h3b = ["指标代码", "中文名称", "单位", "用途", "8 国覆盖数", "API lastupdated", "状态", "备注"]
for c, h in enumerate(h3b, start=1):
    ws.cell(row=r, column=c, value=h)
style_header(ws, r, len(h3b))
for ind, meta in SRC["worldbank"]["indicators"].items():
    r += 1
    recs = [x for x in SRC["worldbank"]["latest"] if x["indicator"] == ind]
    vals = [ind, meta["name_zh"], meta["unit"], meta["usage"], len(recs),
            SRC["worldbank"].get("lastupdated"), "已实抓", "真实 HTTP 请求取得；无推测值"]
    for c, v in enumerate(vals, start=1):
        ws.cell(row=r, column=c, value=v)
    style_body(ws, r, len(h3b), wrap_cols=(2, 4, 8))
    ws.row_dimensions[r].height = 28

# ─────────────────────────── 40 样例企业 ───────────────────────────
ws = wb.create_sheet("40 样例企业")
set_widths(ws, [18, 22, 26, 48, 24, 42, 18, 40])
h4 = ["企业（公开知名）", "行业", "建议目标市场", "可公开核实的合规议题（方向）", "对应风险维度", "为什么适合做验证", "状态", "备注"]
for c, h in enumerate(h4, start=1):
    ws.cell(row=1, column=c, value=h)
style_header(ws, 1, len(h4))
firms = [
    ("比亚迪 BYD", "新能源汽车 / 动力电池", "德国、巴西、匈牙利", "欧盟电动汽车反补贴调查、本地化建厂与补贴合规、动力电池法规",
     "贸易合规 / 地缘政治合规", "出海议题公开报道密集，中英文语料充足，便于做「公告发布后分数跳变」验证", "已确认", "具体事实、日期与数字须自行核实并在报告中注明出处"),
    ("SHEIN", "跨境电商平台", "美国、德国、巴西", "小额包裹关税与免税额度调整、欧盟 DSA 平台责任、数据与消费者保护合规",
     "贸易合规 / 合同法务 / 资本流动", "平台型业务同时触发多个维度，适合检验 5 维口径是否可区分", "已确认", "涉及平台监管的公开议题，避免使用未经核实的量化断言"),
    ("海尔智家", "家电制造 / 海外并购", "美国、德国、越南", "能效与产品标准法规、海外并购反垄断审查、多国本地化用工与税务",
     "合同法务 / 物流航运 / 资本流动", "与前述两家行业跨度大，可检验平台是否对「通用行业」而非特定行业有效", "已确认", "3 家跨行业样例支撑「结果验证」；若改为单一企业深度案例亦可"),
]
for i, row in enumerate(firms, start=2):
    for c, v in enumerate(row, start=1):
        ws.cell(row=i, column=c, value=v)
    style_body(ws, i, len(h4), wrap_cols=(3, 4, 6, 8))
    ws.row_dimensions[i].height = 62
    ws.cell(row=i, column=7).fill = PatternFill("solid", fgColor=XL_WARN)
ws.freeze_panes = "A2"
r = 6
ws.cell(row=r, column=1, value="说明：按本人决定，样例企业不虚构脱敏，改用公开广泛知晓的企业。以上为执行层建议名单，最终选择、目标市场与论述由本人确认；企业相关事实须自行核实并注明来源。")
ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=8)
ws.cell(row=r, column=1).font = Font(name=FONT, size=10, bold=True, color=XL_WARN_TXT)
ws.cell(row=r, column=1).fill = PatternFill("solid", fgColor=XL_WARN)
ws.cell(row=r, column=1).alignment = Alignment(wrap_text=True, vertical="center")
ws.row_dimensions[r].height = 38

# ─────────────────────────── 50 人工核验表 ───────────────────────────
ws = wb.create_sheet("50 人工核验表")
set_widths(ws, [8, 12, 12, 18, 16, 16, 14, 14, 14, 12, 16])
section_title(ws, 1, "逐格复算对照（30 条）· 供本人人工核验", 10)
ws.cell(row=2, column=1, value="说明：本表列出脚本侧逐格复算过程（原始值 → 极端值变换 → 变换后本批 min/max → 归一化 → 得分），供本人手工核验与抽查时对照。")
ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=11)
ws.cell(row=2, column=1).font = Font(name=FONT, size=10, color=XL_TXT)
ws.cell(row=2, column=1).alignment = Alignment(wrap_text=True, vertical="center")
ws.row_dimensions[2].height = 28
sample = EX
ws.cell(row=3, column=1, value="手工复算示例")
ws.cell(row=3, column=1).font = Font(name=FONT, size=11, bold=True, color=XL_DEEP)
steps = calc_steps(sample)
for i, (k, v) in enumerate(steps, start=4):
    ws.cell(row=i, column=1, value=k)
    ws.merge_cells(start_row=i, start_column=2, end_row=i, end_column=11)
    ws.cell(row=i, column=2, value=v)
    ws.cell(row=i, column=1).font = Font(name=FONT, size=10, bold=True, color=XL_DEEP)
    ws.cell(row=i, column=1).fill = PatternFill("solid", fgColor=XL_LIGHT)
    ws.cell(row=i, column=1).border = BORDER
    ws.cell(row=i, column=2).font = Font(name=FONT, size=10)
    ws.cell(row=i, column=2).alignment = Alignment(wrap_text=True, vertical="center")
    ws.cell(row=i, column=2).border = BORDER

hr = 13
h5 = ["序号", "台账行号", "国家", "风险维度", "原始值 x", "变换后数值 t", "变换后 min", "变换后 max",
      "归一化 (0–1)", "方向", "脚本得分 / 100"]
for c, h in enumerate(h5, start=1):
    ws.cell(row=hr, column=c, value=h)
style_header(ws, hr, len(h5))
for i in range(1, 31):
    r = hr + i
    src = rows[i - 1]
    na = src["score"] == "NA"
    vals = [i, src["seq"], src["name"], src["dim"],
            "NA" if na else src["value"],
            "NA" if na else src["tvalue"],
            "NA" if na else src["tlo"],
            "NA" if na else src["thi"],
            "NA" if na else f"{src['norm']:.4f}",
            src["direction"],
            "NA" if na else f"{src['score']:.1f}"]
    for c, v in enumerate(vals, start=1):
        ws.cell(row=r, column=c, value=v)
    style_body(ws, r, len(h5))
    if na:
        ws.cell(row=r, column=10).fill = PatternFill("solid", fgColor=XL_WARN)
ws.freeze_panes = f"A{hr + 1}"
ws.auto_filter.ref = f"A{hr}:K{hr + 30}"

# ─────────────────────────── 60 自动更新证据 ───────────────────────────
ws = wb.create_sheet("60 自动更新证据")
set_widths(ws, [22, 18, 18, 18, 18, 18, 18, 18, 18, 52])
section_title(ws, 1, "自动更新证据链（全部来自真实抓取 / 官方增量，无模拟数据）", 10)

r = 3
diff = CHANGELOG.get("diff") or {}
for label, value in [
    ("本次快照", CHANGELOG.get("snapshot")),
    ("对比基线", CHANGELOG.get("baseline") or "无（首跑建立基线）"),
    ("快照键总数", CHANGELOG.get("key_count")),
    ("与上一份 diff", "新增 {} / 删除 {} / 变化 {}".format(len(diff.get("added", {})), len(diff.get("removed", {})), len(diff.get("changed", {}))) if diff else "无对比基线"),
    ("diff 为 0 的含义", "两次运行间上游数据未变化，属正常结果；不伪造变更"),
]:
    ws.cell(row=r, column=1, value=label)
    ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=10)
    ws.cell(row=r, column=2, value=value)
    ws.cell(row=r, column=1).font = Font(name=FONT, size=10, bold=True, color=XL_DEEP)
    ws.cell(row=r, column=1).fill = PatternFill("solid", fgColor=XL_LIGHT)
    ws.cell(row=r, column=1).border = BORDER
    ws.cell(row=r, column=2).font = Font(name=FONT, size=10)
    ws.cell(row=r, column=2).alignment = Alignment(wrap_text=True, vertical="center")
    ws.cell(row=r, column=2).border = BORDER
    r += 1

r += 1
section_title(ws, r, "① 官方增量文件（OpenSanctions entities.delta.json）", 10)
r += 1
delta = REPLAY.get("opensanctions_delta") or {}
for label, value in [
    ("数据集 / 版本", f"{delta.get('dataset')} / {delta.get('version')}"),
    ("逐条操作计数", str(delta.get("operation_counts") or {})),
    ("格式", delta.get("format")),
    ("合规处理", delta.get("note")),
]:
    ws.cell(row=r, column=1, value=label)
    ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=10)
    ws.cell(row=r, column=2, value=value)
    ws.cell(row=r, column=1).font = Font(name=FONT, size=10, bold=True)
    ws.cell(row=r, column=1).border = BORDER
    ws.cell(row=r, column=2).font = Font(name=FONT, size=10)
    ws.cell(row=r, column=2).border = BORDER
    r += 1

r += 1
section_title(ws, r, "② 真实分数跳变案例（公告按日累积重放）", 10)
r += 1
jump = REPLAY.get("score_jump_example") or {}
for label, value in [
    ("日期 / 新增公告", f"{jump.get('date')} / {jump.get('new_announcements')} 条"),
    ("最大分数变化", f"{jump.get('max_delta')} 分"),
    ("当日累计指数（结构化加权）", str(jump.get("index") or {})),
    ("各国分数变化", str(jump.get("score_delta") or {})),
    ("新增公告标题", "；".join(jump.get("new_titles") or [])[:200]),
    ("样本量说明", jump.get("note")),
]:
    ws.cell(row=r, column=1, value=label)
    ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=10)
    ws.cell(row=r, column=2, value=value)
    ws.cell(row=r, column=1).font = Font(name=FONT, size=10, bold=True, color=XL_DEEP)
    ws.cell(row=r, column=1).fill = PatternFill("solid", fgColor=XL_WARN)
    ws.cell(row=r, column=1).border = BORDER
    ws.cell(row=r, column=2).font = Font(name=FONT, size=10)
    ws.cell(row=r, column=2).alignment = Alignment(wrap_text=True, vertical="center")
    ws.cell(row=r, column=2).border = BORDER
    ws.row_dimensions[r].height = 30
    r += 1

r += 1
section_title(ws, r, "③ 变更检测（用真实公告的两个日期切片做 diff）", 10)
r += 1
demo = REPLAY.get("announcement_diff_demo") or {}
ws.cell(row=r, column=1, value=f"截至 {demo.get('from_date')} → 截至 {demo.get('to_date')}：检出新增 {demo.get('added_count')} 个公告键")
ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=10)
ws.cell(row=r, column=1).font = Font(name=FONT, size=10, bold=True, color=XL_WARN_TXT)
ws.cell(row=r, column=1).fill = PatternFill("solid", fgColor=XL_WARN)
r += 1
for k in (demo.get("added_keys") or [])[:10]:
    ws.cell(row=r, column=1, value=k)
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=10)
    ws.cell(row=r, column=1).font = Font(name=FONT, size=10)
    r += 1
ws.cell(row=r, column=1, value=f"说明：{demo.get('note')}")
ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=10)
ws.cell(row=r, column=1).font = Font(name=FONT, size=9, color=XL_WARN_TXT)
r += 2

section_title(ws, r, "④ 公告按日重放（最近 12 个有公告的日期）", 10)
r += 1
h6 = ["日期", "新增公告数", "8 国累计指数合计", "最大分数变化", "美国", "越南", "印度", "巴西", "墨西哥", "备注"]
for c, h in enumerate(h6, start=1):
    ws.cell(row=r, column=c, value=h)
style_header(ws, r, len(h6))
for d in REPLAY.get("announcement_replay", [])[-12:]:
    r += 1
    s = d["scores"]
    vals = [d["date"], d["new_announcements"], d.get("index_total"),
            max((abs(v) for v in (d.get("score_delta_vs_prev") or {}).values()), default=0),
            s.get("美国"), s.get("越南"), s.get("印度"), s.get("巴西"), s.get("墨西哥"),
            d.get("note")]
    for c, v in enumerate(vals, start=1):
        ws.cell(row=r, column=c, value=v)
    style_body(ws, r, len(h6), wrap_cols=(10,))
    ws.row_dimensions[r].height = 24
r += 2

section_title(ws, r, "⑤ World Bank 年度序列重放（同一指标 2015 / 2020 / 2025 → 分数随数据变化）", 10)
r += 1
h7 = ["年份", "ISO3", "指标", "原始值", "当年 min", "当年 max", "得分", "说明", "", ""]
for c, h in enumerate(h7, start=1):
    ws.cell(row=r, column=c, value=h)
style_header(ws, r, len(h7))
for item in REPLAY.get("worldbank_year_replay", []):
    r += 1
    vals = [item["year"], item["iso3"], item["indicator"], item["value"],
            item["min_in_year"], item["max_in_year"], item["score"],
            "按当年 8 国 min/max 归一化", "", ""]
    for c, v in enumerate(vals, start=1):
        ws.cell(row=r, column=c, value=v)
    style_body(ws, r, len(h7), wrap_cols=(8,))
    for c in (4, 5, 6):
        ws.cell(row=r, column=c).number_format = "#,##0.0000"
    ws.row_dimensions[r].height = 24
r += 2
ws.cell(row=r, column=1, value=REPLAY.get("method_note", ""))
ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=10)
ws.cell(row=r, column=1).font = Font(name=FONT, size=10, bold=True, color=XL_WARN_TXT)
ws.cell(row=r, column=1).fill = PatternFill("solid", fgColor=XL_WARN)
ws.cell(row=r, column=1).alignment = Alignment(wrap_text=True, vertical="center")
ws.row_dimensions[r].height = 34


# ─────────────────────────── 70 新闻结构化 ───────────────────────────
ws = wb.create_sheet("70 新闻结构化")
set_widths(ws, [6, 16, 12, 62, 14, 14, 14, 16, 16, 22, 10, 10, 10, 14, 20, 44])
h8 = ["序号", "公告编号", "发布日期", "标题", "性质", "事件类型", "进展阶段", "措施方向", "涉及市场",
      "产品标签", "类型权重", "阶段权重", "方向权重", "加权强度", "是否计入评分", "来源链接"]
for c, h in enumerate(h8, start=1):
    ws.cell(row=1, column=c, value=h)
style_header(ws, 1, len(h8))
NAME_OF = {i: n for n, i in COUNTRIES}
ev_sorted = sorted(EVENTS, key=lambda e: (e["date"] or "", e["key"]), reverse=True)
for i, e in enumerate(ev_sorted, start=2):
    if not e["date"]:
        counted = "否 · 无发布日期"
    elif e["w_type"] * e["w_stage"] * e["w_dir"] <= 0:
        counted = "否 · 权重为 0"
    elif not e["markets"]:
        counted = "否 · 不涉及本批市场"
    else:
        counted = "是 · " + "、".join(NAME_OF[m] for m in e["markets"])
    vals = [i - 1, e["no"], e["date"], e["title"], e["nature"], e["mtype"], e["stage"], e["direction"],
            "、".join(NAME_OF.get(m, m) for m in e["markets"]), "、".join(e["products"]),
            e["w_type"], e["w_stage"], e["w_dir"],
            round(sm.announcement_weight(e, TRADE_ASOF or FETCH_DATE), 4) if e["date"] else None,
            counted, e["url"]]
    for c, v in enumerate(vals, start=1):
        ws.cell(row=i, column=c, value=v)
    style_body(ws, i, len(h8), wrap_cols=(4, 16))
    ws.row_dimensions[i].height = 30
ws.freeze_panes = "E2"
ws.auto_filter.ref = f"A1:P{len(ev_sorted) + 1}"
r = len(ev_sorted) + 3
ws.cell(row=r, column=1, value=(
    "说明：字段由 code/scoring_model.py 的 structure_announcement() 按公告标题规则抽取，不含人工改写。"
    "性质区分「客观制度信息」（协定、会议、报告等背景资料）与「动态事件」（调查、裁定、措施等）；"
    "加权强度 = 类型权重 × 阶段权重 × 方向权重 × 时间衰减（半衰期 180 天，按抓取日计）。"
    "无发布日期的条目只进知识库，不推测日期、不计分。"))
ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=16)
ws.cell(row=r, column=1).font = Font(name=FONT, size=10, bold=True, color=XL_WARN_TXT)
ws.cell(row=r, column=1).fill = PatternFill("solid", fgColor=XL_WARN)
ws.cell(row=r, column=1).alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
ws.row_dimensions[r].height = 46
wb.properties.title = "项目四 · 风险评分台账（v2.0 · 文本结构化 + 两层降维）"
wb.properties.subject = "大数据分析课程项目四：国家×风险维度评分台账与自动更新证据"
wb.properties.creator = "课程项目执行层产物（AI 辅助，口径由本人确认）"
wb.save(OUTPUT)
print(f"生成 {OUTPUT}")
print(f"工作表：{[s.title for s in wb.worksheets]}")
print(f"台账 {len(rows)} 行，可算分 {n_scored} 行，NA {n_na} 行")
