# -*- coding: utf-8 -*-
"""
阶段 3 · 网页交付物校验（可复跑）

1) 数据一致性：把 web/index.html 内嵌的 40 行与 risk-score-ledger.xlsx 逐格比对。
2) JS 语法：node --check。
3) JS 运行时：用最小 DOM mock 真正执行页面脚本，检查
   矩阵行数、默认企业综合分、点击「越南 × 贸易合规」的复算结果。

无 node 时如实跳过运行时校验，不伪造通过。
复现：python code/verify_web.py
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML = ROOT / "web" / "index.html"
XLSX = ROOT / "data" / "risk-score-ledger.xlsx"

text = HTML.read_text(encoding="utf-8")
m = re.search(r"<script>\s*(.*?)\s*</script>", text, re.S)
assert m, "未找到内联 script"
script = m.group(1)

payload = json.loads(re.search(r"const D = (\{.*?\});\nconst CM", script, re.S).group(1))
print(f"[1] 内嵌数据：{len(payload['cells'])} 行 / {len(payload['countries'])} 国 / "
      f"{len(payload['dimensions'])} 维 / {len(payload['firms'])} 家企业")

# ── 1) 与台账逐格比对 ────────────────────────────────────────────────
import openpyxl
wb = openpyxl.load_workbook(XLSX, data_only=True)
ws = wb["10 评分台账"]
xlsx_rows = [r for r in ws.iter_rows(min_row=2, max_row=41, values_only=True)]
web_map = {(c["iso3"], c["dim"]): c for c in payload["cells"]}
diffs = []
for r in xlsx_rows:
    c = web_map.get((r[2], r[3]))
    if not c:
        diffs.append(f"缺行 {r[2]}/{r[3]}")
        continue
    if c["score"] != r[17] or c["value"] != r[5] or c["direction"] != r[14]:
        diffs.append(f"不一致 {r[2]}/{r[3]}: web={c['score']}/{c['value']}/{c['direction']} "
                     f"xlsx={r[17]}/{r[5]}/{r[14]}")
assert not diffs, "网页与台账不一致：\n" + "\n".join(diffs)
print(f"[1] 通过：40 行分数 / 原始值 / 方向 与 xlsx 完全一致")

# 企业画像与网页注入值互核（与页面 JS Math.round(x*10)/10 同口径，NA 维度按实际有效维处理）
import math


def _jr1(x):
    return math.floor(x * 10 + 0.5) / 10


for key, p in payload["firm_profiles"].items():
    isos = payload["firms"][[f["key"] for f in payload["firms"]].index(key)]["markets"]
    mk = []
    for iso in isos:
        vals = [web_map[(iso, d)]["score"] for d in payload["dimensions"]
                if isinstance(web_map[(iso, d)]["score"], (int, float))]
        if vals:
            mk.append(_jr1(sum(vals) / len(vals)))
    calc = _jr1(sum(mk) / len(mk)) if mk else None
    if calc is None:
        assert p["overall"] is None, f"{key} 全部维度 NA 时综合分应为 NA，注入值 {p['overall']}"
        print(f"    {key}: 全部维度 NA → 综合分 NA ✓")
    else:
        assert p["overall"] is not None and abs(calc - p["overall"]) < 0.11, \
            f"{key} 综合分不符: {calc} vs {p['overall']}"
        print(f"    {key}: 重算 {calc} = 注入 {p['overall']} ✓")

# ── 2/3) node 校验 ──────────────────────────────────────────────────
node = shutil.which("node")
if not node:
    print("[2][3] 跳过：本机无 node，未做 JS 语法与运行时校验（如实记录）")
    raise SystemExit(0)

with tempfile.TemporaryDirectory() as td:
    td = Path(td)
    syntax = td / "syntax.js"
    syntax.write_text(script, encoding="utf-8")
    r = subprocess.run([node, "--check", str(syntax)], capture_output=True, text=True)
    assert r.returncode == 0, "JS 语法错误：\n" + r.stderr
    print("[2] 通过：node --check 无语法错误")

    body = script.rstrip()
    assert body.endswith("init();"), "脚本末尾结构变化，请检查"
    body = body[: -len("init();")]

    # 动态基线：期望值从本次内嵌数据推导，每日实抓更新后仍可严格校验；NA 场景按页面 NA 文案校验
    f0 = payload["firms"][0]["key"]
    _ov = payload["firm_profiles"][f0]["overall"]
    if _ov is None:
        exp_overall = "NA"   # 页面 hero 对综合分为空时如实显示 NA
    else:
        # 页面综合分以 JS 数字渲染（Math.round(x*10)/10 后直接拼接，38.0 显示为 38），用 %g 对齐
        exp_overall = "%g" % float(_ov)
    cell = web_map[("VNM", "贸易合规")]
    _is_num = isinstance(cell["score"], (int, float)) and cell["tvalue"] is not None \
        and cell["tlo"] is not None and cell["thi"] is not None
    if _is_num:
        exp_calc = f"{float(cell['score']):.1f}"
        r4 = lambda v: "%g" % round(float(v), 4)  # noqa: E731  与页面 fnum() 的显示规则一致
        exp_formula = f"({r4(cell['tvalue'])} − {r4(cell['tlo'])}) / ({r4(cell['thi'])} − {r4(cell['tlo'])})"
        formula_check = ("if(!calcHtml.includes('__EXP_FORMULA__')) "
                         "throw new Error('复算过程未展示 min/max 公式');")
    else:
        exp_calc = "NA"   # showCalc：该国无此指标数据或无法归一化时如实显示 NA
        exp_formula = ""
        formula_check = "if(!calcHtml.includes('NA')) throw new Error('NA 行未如实显示 NA');"

    runtime = r"""
const els = {}, inputs = [];
function mk(id){return {id, innerHTML:'', value:'', checked:false,
  addEventListener:()=>{}, scrollIntoView:()=>{}, querySelectorAll:()=>[]};}
global.localStorage = {getItem:()=>null, setItem:()=>{}};
global.document = {
  getElementById:(id)=> els[id] || (els[id]=mk(id)),
  querySelectorAll:(sel)=>{
    if(sel==='#mkbox input') return inputs;
    if(sel==='#mkbox input:checked') return inputs.filter(x=>x.checked);
    if(sel==='.ck') return [];
    return [];
  }
};
""" + body + r"""
D.countries.forEach(c=>inputs.push({value:c.iso3, checked:false}));
document.getElementById('firmSel').value = D.firms[0].key;
init();
const heatHtml = els['heat'].innerHTML;
const trs = (heatHtml.match(/<tr>/g) || []).length;
if(trs !== 9) throw new Error('矩阵应为 1 表头 + 8 行，实际 ' + trs);
const res = els['result'].innerHTML;
if(!res.includes('__EXP_OVERALL__')) throw new Error('默认企业综合分应为 __EXP_OVERALL__，实际未出现');
showCalc('VNM', '贸易合规');
const calcHtml = els['calc'].innerHTML;
if(!calcHtml.includes('__EXP_CALC__')) throw new Error('越南×贸易合规复算应为 __EXP_CALC__，实际未出现');
__FORMULA_CHECK__
if(!els['firmcards'].innerHTML.includes('比亚迪')) throw new Error('企业卡片未渲染');
console.log(JSON.stringify({matrix_rows:trs-1, overall_ok:true, calc_ok:true,
  firmcards_ok:true, result_len:res.length, heat_len:heatHtml.length}));
"""
    runtime = (runtime.replace("__EXP_OVERALL__", exp_overall)
                      .replace("__EXP_CALC__", exp_calc)
                      .replace("__FORMULA_CHECK__", formula_check)
                      .replace("__EXP_FORMULA__", exp_formula))
    rt = td / "runtime.js"
    rt.write_text(runtime, encoding="utf-8")
    r = subprocess.run([node, str(rt)], capture_output=True, text=True)
    assert r.returncode == 0, "JS 运行时错误：\n" + r.stdout + "\n" + r.stderr
    print("[3] 通过：DOM mock 执行 init() 成功 →", r.stdout.strip())

print("\n全部校验通过。")
