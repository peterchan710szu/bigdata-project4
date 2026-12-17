# -*- coding: utf-8 -*-
"""
知识库构建（v2.0）：分类知识库 + 新闻结构化入库 + 检索评测

课堂依据（2026-12-10 项目四二次说明）：
  「用 RAG 模型去构建知识库」「知识库还需要分类」「将新闻结构化，更新到知识库中」
课件《模块六 智能客服》：
  知识单元七字段（问题 / 答案 / 适用市场 / 适用品类 / 生效失效日期 / 负责人与复核日期 / 版本与来源链接）、
  知识过期处理（版本号、失效标记）、RAG 四阶段（索引 → 检索：稀疏 BM25 + 稠密向量 → 重排 → 生成）、
  拒答阈值、上线前用 20 个真实问题试检索。

做什么
1. 把每条商务部公告结构化（code/scoring_model.py）为「新闻事件类」知识条目，
   写入 data/kb_news_store.json 并按日累积：新条目入库，滚出首页的旧条目标记「已归档」，不删除。
2. 由台账口径与真实抓取结果生成「指标口径类」「国别常识类」「数据来源类」「制度信息类」条目。
3. 输出 data/knowledge_base.json 与 web/kb.html（检索问答页，零外链、不调用大模型）。
4. 用 20 个问题跑一遍检索评测（与网页同一份检索代码，在 node 中执行；无 node 时如实标注未评测）。

边界
- 答案全部由已抓取的真实数据拼装，不含法律判断，不编造法条、日期或数值。
- 网页只做 RAG 的「检索」：返回知识库原条目并标注引用编号，不做大模型「生成」。
- 向量检索用字符二元组 TF-IDF 余弦相似度，在本机计算，不依赖外部嵌入模型。

复现：python code/build_knowledge_base.py（需先运行 fetch_risk_sources.py、snapshot_pipeline.py、build_ledger.py）
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import scoring_model as sm  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
WEB = ROOT / "web"
STORE = DATA / "kb_news_store.json"
OUT = DATA / "knowledge_base.json"
PAGE = WEB / "kb.html"
OWNER = "执行层自动生成 · 本人复核"
REVIEW_DAYS = 30


def load_src():
    files = sorted(DATA.glob("risk_sources_*.json"))
    if not files:
        raise SystemExit("未找到 data/risk_sources_*.json，请先运行 fetch_risk_sources.py")
    return json.loads(files[-1].read_text(encoding="utf-8")), files[-1].name


SRC, SRC_NAME = load_src()
FETCH_DATE = SRC["fetched_at"][:10]
NAME = {c["iso3"]: c["name_zh"] for c in SRC["countries"]}
ISO = [c["iso3"] for c in SRC["countries"]]
rows, events = sm.build_rows(SRC)
CELL = {(r["iso3"], r["dim"]): r for r in rows}
today = dt.date.fromisoformat(FETCH_DATE)
review = (today + dt.timedelta(days=REVIEW_DAYS)).isoformat()


def zh_markets(markets):
    return "、".join(NAME[m] for m in markets) if markets else "不涉及本批 8 个目标市场"


# ── 1. 新闻结构化入库（按日累积） ────────────────────────────────────────
store = json.loads(STORE.read_text(encoding="utf-8")) if STORE.exists() else {}
for key, rec in store.items():
    rec["on_page"] = False
n_new = n_updated = 0
for e in events:
    rec = store.get(e["key"])
    if rec is None:
        n_new += 1
    else:
        n_updated += 1
    store[e["key"]] = dict(
        title=e["title"], no=e["no"], date=e["date"], url=e["url"], nature=e["nature"],
        mtype=e["mtype"], stage=e["stage"], direction=e["direction"], markets=e["markets"],
        products=e["products"], scored=bool(e["date"] and e["w_type"] * e["w_stage"] * e["w_dir"] > 0 and e["markets"]),
        first_seen=rec["first_seen"] if rec else FETCH_DATE, last_seen=FETCH_DATE,
        on_page=True, version=(rec["version"] + (rec["title"] != e["title"] or rec.get("date") != e["date"]))
        if rec else 1,
    )
STORE.write_text(json.dumps(store, ensure_ascii=False, indent=1), encoding="utf-8")

entries = []


def add(eid, cat, question, answer, markets, scope, valid_from, valid_to, status, source, url, tags):
    entries.append(dict(
        id=eid, category=cat, question=question, answer=answer, markets=markets, scope=scope,
        valid_from=valid_from, valid_to=valid_to, status=status, owner=OWNER, review_date=review,
        version=1, source=source, source_url=url, updated_at=FETCH_DATE, tags=tags,
    ))


for key, r in sorted(store.items(), key=lambda kv: (kv[1]["date"] or "", kv[0]), reverse=True):
    eid = "KB-N-" + hashlib.md5(key.encode("utf-8")).hexdigest()[:8]
    archived = not r["on_page"]
    detail = (f"【{r['mtype']}｜{r['stage']}｜{r['direction']}】{r['title']}。"
              f"涉及市场：{zh_markets(r['markets'])}；产品标签：{'、'.join(r['products']) or '未标注'}；"
              f"发布日期：{r['date'] or '未标注'}；性质：{r['nature']}。"
              + ("该条计入贸易合规指数（按措施类型 × 进展阶段 × 措施方向 × 时间衰减加权）。" if r["scored"]
                 else "该条不计入评分（制度性信息、无发布日期、权重为 0 或不涉及本批市场），仅作知识库检索。")
              + (f"状态：已归档（{r['last_seen']} 后滚出首页，保留供检索）。" if archived else "状态：有效（在首页样本内）。")
              + f"来源：商务部贸易救济局{('公告 ' + r['no']) if r['no'] else ''}。")
    add(eid, "news" if r["nature"] == "动态事件" else "institution", f"{r['mtype']}：{r['title']}", detail, r["markets"],
        f"{r['mtype']} / {'、'.join(r['products']) or '未标注品类'}",
        r["date"] or r["first_seen"], r["last_seen"] if archived else "",
        "已归档" if archived else "有效", "商务部贸易救济局首页公告", r["url"],
        f"{r['mtype']} {r['stage']} {r['direction']} {' '.join(r['products'])} {zh_markets(r['markets'])}")

# ── 2. 指标口径类 ───────────────────────────────────────────────────────
DIRECTION_WHY = {
    "贸易合规": "数值越大表示针对该国的措施公告越多、越接近落地、越新，越不利，按正向计分",
    "地缘政治合规": "数值越大表示涉制裁实体越密集，越不利，按正向计分",
    "合同法务": "法治水平越高，合同履行与争议解决越有保障，按负向计分（取 1 − 归一化）",
    "物流航运合规": "LPI 越高物流越顺畅，按负向计分（取 1 − 归一化）",
    "资本流动及结算": "资本账户越开放，收付与结算的制度摩擦越小，按负向计分（取 1 − 归一化）",
}
for i, dim in enumerate(sm.DIMENSIONS, start=1):
    sp = sm.SPEC[dim]
    tf = "先取 log(1+x) 压缩极端值，再做 min-max 归一化" if sp["transform"] == "log1p" else "直接做 min-max 归一化"
    add(f"KB-M-{i:02d}", "metric", f"什么是「{dim}」风险系数？用哪个指标、什么方向、怎么算？",
        f"{dim}的风险系数是 0–100 分，分数越高表示在本批 8 国中相对越不利。"
        f"指标：{sp['metric']}。{DIRECTION_WHY[dim]}。计算：{tf}，得分 = 归一化 × 100。"
        f"数据来源：{sp['source']}；更新频率：{sp['freq']}；许可：{sp['license']}。"
        f"局限：{sp['note']} 口径版本 {sm.MODEL_VERSION}。",
        ISO, dim, FETCH_DATE, "", "有效", sp["source"], "",
        f"{dim} {sp['metric']} 风险系数 指标 方向 归一化 {sp['freq']}")
for i, (title, table, key, label) in enumerate((
        ("措施类型", sm.TYPE_W, "mtype", "反倾销、反补贴、保障措施、反规避、337调查等"),
        ("进展阶段", sm.STAGE_W, "stage", "发起/立案、初裁、终裁、复审、延长等"),
        ("措施方向", sm.DIR_W, "direction", "他国对华、未明确针对中国、中国对该市场")), start=1):
    body = "；".join(f"{k} 为 {w}" for k, w in table.items())
    add(f"KB-W-{i:02d}", "metric", f"公告结构化时，「{title}」的权重分别是多少？",
        f"一条公告的加权强度 = 措施类型权重 × 进展阶段权重 × 措施方向权重 × 时间衰减。其中{title}权重：{body}。"
        f"适用范围：{label}。权重为执行层建议默认值，公开可查、可调整；「制度性信息」权重为 0，只进知识库、不计分。",
        [], f"{title}权重", FETCH_DATE, "", "有效", "code/scoring_model.py 权重表", "",
        f"权重 {title} {label} 公告结构化")
add("KB-D-01", "metric", "风险系数是怎么把多维信息「降维」成一个数字的？",
    "分三层。第一层（文本 → 指数）：每条公告先结构化为 措施类型 / 进展阶段 / 措施方向 / 涉及市场 / 发布日期，"
    "四个特征相乘得到加权强度，一国相关公告的加权强度求和得到贸易合规指数。"
    "第二层（指标 → 0–100 分）：计数类指标先取 log(1+x) 压缩极端值，再在同维度 8 国内做 min-max 归一化并处理方向。"
    "第三层（5 维 → 综合分）：等权综合分是五维得分平均；业务加权综合分对业务描述命中的维度取权重 1.5、其余为 1。",
    [], "降维 / 方法", FETCH_DATE, "", "有效", "code/scoring_model.py", "",
    "降维 指数 文本 系数 综合 加权 多维")
add("KB-D-02", "metric", f"公告的时间衰减是怎么算的？半衰期是多久？",
    f"公告的加权强度随时间衰减，半衰期为 {sm.HALF_LIFE_DAYS} 天：发布满 {sm.HALF_LIFE_DAYS} 天权重减半，"
    "计算式为 0.5 的（距今天数 ÷ 半衰期）次方。无发布日期的条目不推测日期，只进知识库、不计分。",
    [], "时间衰减", FETCH_DATE, "", "有效", "code/scoring_model.py", "",
    f"时间衰减 半衰期 {sm.HALF_LIFE_DAYS} 天 过期 日期")

# ── 3. 国别常识类 ───────────────────────────────────────────────────────
for iso in ISO:
    parts = []
    for dim in sm.DIMENSIONS:
        c = CELL[(iso, dim)]
        parts.append(f"{dim} {c['score']} 分（{c['value']:.3f} {c['unit']}）"
                     if isinstance(c["score"], float) and c["value"] is not None else f"{dim} NA")
    scored = [CELL[(iso, d)]["score"] for d in sm.DIMENSIONS if isinstance(CELL[(iso, d)]["score"], float)]
    if len(scored) == len(sm.DIMENSIONS):
        overall_text = f"等权综合分 {sum(scored) / len(scored):.1f} 分"
    elif scored:
        overall_text = (f"部分维度缺失，可得维度等权均值 {sum(scored) / len(scored):.1f} 分"
                        f"（{len(scored)}/{len(sm.DIMENSIONS)} 维，NA 未填充推测值）")
    else:
        overall_text = "本轮维度数据缺失，综合分 NA（未填充推测值）"
    add(f"KB-G-{iso}", "country", f"{NAME[iso]}当前的合规风险画像是什么？",
        f"{NAME[iso]}的五维风险系数（0–100 分，本批 8 国相对位置，抓取于 {FETCH_DATE}）：" + "；".join(parts) +
        f"。{overall_text}。分数是公开代理变量的相对排序，不是法律风险评级，不构成法律意见。",
        [iso], "五维风险系数", FETCH_DATE, "", "有效", "data/risk-score-ledger.xlsx", "",
        f"{NAME[iso]} {iso} 风险 画像 国别 " + " ".join(sm.DIMENSIONS))
for i, dim in enumerate(sm.DIMENSIONS, start=1):
    vals = sorted((CELL[(iso, dim)] for iso in ISO
                   if isinstance(CELL[(iso, dim)]["score"], float) and CELL[(iso, dim)]["value"] is not None),
                  key=lambda c: -c["score"])
    if len(vals) < 2:
        add(f"KB-R-{i:02d}", "country", f"本批 8 国中，「{dim}」最不利和最有利的市场分别是哪里？",
            f"按{dim}口径（{sm.SPEC[dim]['metric']}）：本轮该维度有效数据不足 2 国，无法给出排名，"
            f"如实标注 NA，不填充推测值。抓取于 {FETCH_DATE}。",
            ISO, dim, FETCH_DATE, "", "有效", "data/risk-score-ledger.xlsx", "",
            f"{dim} 排名 最高 最低 最不利 最有利 " + " ".join(NAME[k] for k in ISO))
        continue
    add(f"KB-R-{i:02d}", "country", f"本批 8 国中，「{dim}」最不利和最有利的市场分别是哪里？",
        f"按{dim}口径（{sm.SPEC[dim]['metric']}）：最不利的是{vals[0]['name']}（{vals[0]['score']} 分，"
        f"原始值 {vals[0]['value']:.3f} {vals[0]['unit']}）；最有利的是{vals[-1]['name']}（{vals[-1]['score']} 分，"
        f"原始值 {vals[-1]['value']:.3f} {vals[-1]['unit']}）。抓取于 {FETCH_DATE}。",
        ISO, dim, FETCH_DATE, "", "有效", "data/risk-score-ledger.xlsx", "",
        f"{dim} 排名 最高 最低 最不利 最有利 " + " ".join(NAME[i] for i in ISO))

# ── 4. 数据来源类 ───────────────────────────────────────────────────────
SOURCES_KB = [
    ("KB-S-01", "贸易合规的公告数据来自哪里？许可和使用边界是什么？", "商务部贸易救济局", sm.SPEC["贸易合规"],
     "https://trb.mofcom.gov.cn/", "公告仅取首页样本，按编号 / 标题 / 日期 / 链接结构化，不含正文；不二次分发全文。"),
    ("KB-S-02", "法治指数的数据来源和许可是什么？", "World Bank Open Data API（WGI Rule of Law）", sm.SPEC["合同法务"],
     "https://api.worldbank.org/v2/", "年度数据，更新频率低于公告与制裁清单。"),
    ("KB-S-03", "物流绩效指数 LPI 的数据来源和许可是什么？", "World Bank Open Data API（LPI）", sm.SPEC["物流航运合规"],
     "https://api.worldbank.org/v2/", "当前为 2022 年版，版本有滞后。"),
    ("KB-S-04", "资本账户开放度的数据来源和许可是什么？", "Chinn-Ito 官网数据集", sm.SPEC["资本流动及结算"],
     (SRC.get("kaopen") or {}).get("page_url") or "https://web.pdx.edu/~ito/Chinn-Ito_website.htm",
     f"当前为 {(SRC.get('kaopen') or {}).get('version_year', '')} 年版，年度数据。"),
    ("KB-S-05", "制裁清单的数据来自哪里？许可如何？", "OpenSanctions", sm.SPEC["地缘政治合规"],
     "https://data.opensanctions.org/datasets/latest/index.json",
     "使用官方 statistics.json 的按国目标数，不下载全量实体，不落盘实体标识或姓名。"),
]
for eid, q, src_name, sp, url, extra in SOURCES_KB:
    add(eid, "source", q,
        f"{sp['metric']}。来源：{sp['source']}；许可与使用边界：{sp['license']}；更新频率：{sp['freq']}。{extra}",
        ISO, "数据来源 / 许可", FETCH_DATE, "", "有效", src_name, url,
        f"数据来源 许可 {src_name} {sp['metric']}")

CATEGORIES = [
    dict(id="news", name="新闻事件类", nature="动态事件", granularity="段落",
         description="调查、裁定、措施等公告，结构化为 措施类型 / 进展阶段 / 措施方向 / 涉及市场 后入库；带日期的条目计入贸易合规指数"),
    dict(id="institution", name="制度信息类", nature="客观制度信息", granularity="段落",
         description="协定、会议、报告等背景资料公告；只供检索，不计入评分"),
    dict(id="metric", name="指标口径类", nature="方法 / 口径", granularity="问答对",
         description="五个维度的指标、方向、权重、降维步骤与时间衰减"),
    dict(id="country", name="国别常识类", nature="常识", granularity="表格行",
         description="8 个目标市场的五维得分与各维度排名"),
    dict(id="source", name="数据来源类", nature="方法 / 口径", granularity="问答对",
         description="各数据源的来源、许可与更新频率"),
]
for c in CATEGORIES:
    c["count"] = sum(1 for e in entries if e["category"] == c["id"])

# ── 6. 检索代码（网页与评测共用同一份） ──────────────────────────────────
RETRIEVAL_JS = r"""
function kbTokens(s){
  const t=String(s||'').toLowerCase(), out=[], re=/([a-z0-9]+)|([\u3400-\u9fff]+)/g; let m;
  while((m=re.exec(t))){
    if(m[1]) out.push(m[1]);
    else { const w=m[2]; if(w.length===1) out.push(w); else for(let i=0;i<w.length-1;i++) out.push(w.slice(i,i+2)); }
  }
  return out;
}
function kbIndex(KB){
  const ents=KB.entries, N=ents.length, df={}, docs=[];
  ents.forEach(e=>{
    const tk=kbTokens([e.question,e.answer,e.tags].join(' ')), tf={};
    tk.forEach(x=>tf[x]=(tf[x]||0)+1);
    docs.push({tf,len:tk.length||1});
    Object.keys(tf).forEach(x=>df[x]=(df[x]||0)+1);
  });
  const stop={}; Object.keys(df).forEach(x=>{ if(df[x]>N*0.5) stop[x]=1; });
  const idf=x=>Math.log(1+N/df[x]);
  function vec(tf){
    const v={}; let n=0;
    Object.keys(tf).forEach(x=>{ if(stop[x]||!df[x]) return; v[x]=tf[x]*idf(x); n+=v[x]*v[x]; });
    if(n>0) Object.keys(v).forEach(x=>v[x]/=Math.sqrt(n));
    return v;
  }
  const avg=docs.reduce((s,d)=>s+d.len,0)/N;
  return {ents:ents,N:N,df:df,docs:docs,stop:stop,idf:idf,vec:vec,avg:avg,
    bm25:function(qtf,d){
      let s=0; Object.keys(qtf).forEach(x=>{
        if(this.stop[x]||!d.tf[x]) return;
        const k1=1.5,b=0.75, w=Math.log(1+(this.N-this.df[x]+0.5)/(this.df[x]+0.5));
        s+=w*d.tf[x]*(k1+1)/(d.tf[x]+k1*(1-b+b*d.len/this.avg));
      });
      return s;
    },
    cos:function(a,b){
      let s=0; Object.keys(a).forEach(x=>{ if(b[x]) s+=a[x]*b[x]; });
      return s;
    }};
}
function kbSearch(KB, ix, query, filter, k){
  const cfg=KB.retrieval, flt=filter||{}, topK=k||5;
  const cands=ix.ents.map((e,i)=>i).filter(i=>{
    const e=ix.ents[i];
    if(flt.category && e.category!==flt.category) return false;
    if(flt.market && e.markets.indexOf(flt.market)<0) return false;
    return true;
  });
  const tk=kbTokens(query), qtf={}; tk.forEach(x=>qtf[x]=(qtf[x]||0)+1);
  const qv=ix.vec(qtf), qkeys=Object.keys(qtf).filter(k=>!ix.stop[k]&&ix.df[k]);
  const scored=cands.map(i=>{
    const bm=ix.bm25(qtf,ix.docs[i]), cs=ix.cos(qv,ix.vec(ix.docs[i].tf));
    let s=cfg.alpha*(bm/(bm+1))+(1-cfg.alpha)*cs;
    const title=String(ix.ents[i].question).toLowerCase();
    if(qkeys.some(k=>title.indexOf(k)>=0)) s*=1.2;   /* 重排：问题字段命中优先 */
    const cov=qkeys.length?qkeys.filter(k=>ix.docs[i].tf[k]).length/qkeys.length:0;
    return {i:i,score:s,bm25:bm,vec:cs,cov:cov};
  }).filter(x=>(x.bm25>0||x.vec>0)&&x.cov>=cfg.min_coverage)   /* 覆盖率不足的问题词视为不相关 */
      .sort((a,b)=>b.score-a.score);
  const top=scored[0];
  if(!top || top.score<cfg.threshold){
    return {answered:false, refusal:true, results:[], note:cfg.refusal_note};
  }
  return {answered:true, refusal:false, results:scored.slice(0,topK).map(x=>({
    id:ix.ents[x.i].id, score:Number(x.score.toFixed(4)), bm25:Number(x.bm25.toFixed(3)),
    vec:Number(x.vec.toFixed(4)), cov:Number(x.cov.toFixed(2))}))};
}
"""

QUESTIONS = [
    dict(q="贸易合规风险系数用的是什么指标？", category="metric", any=["公告", "加权指数"]),
    dict(q="合同法务为什么按负向计分？", category="metric", any=["法治"]),
    dict(q="资本流动及结算用哪个数据集？", any=["Chinn-Ito", "资本账户开放度"]),
    dict(q="制裁清单数据来自哪里？", any=["OpenSanctions"]),
    dict(q="公告里反倾销的措施类型权重是多少？", any=["措施类型权重"]),
    dict(q="公告的时间衰减半衰期是多久？", any=["半衰期"]),
    dict(q="风险系数是怎么降维的？", any=["降维"]),
    dict(q="业务加权综合分怎么计算？", any=["业务加权"]),
    dict(q="美国现在的合规风险画像如何？", category="country", market="USA"),
    dict(q="俄罗斯的法治水平和物流绩效怎么样？", category="country", market="RUS"),
    dict(q="哪个国家的贸易合规分数最高？", category="country", any=["贸易合规"]),
    dict(q="法治指数最高的是哪个国家？", any=["法治指数"]),
    dict(q="墨西哥对华有哪些反倾销公告？", category="news", market="MEX", any=["墨西哥"]),
    dict(q="欧盟对华发起了哪些反倾销调查？", category="news", any=["欧盟"]),
    dict(q="商务部贸易救济局公告的数据许可和使用边界是什么？", category="source", any=["商务部"]),
    dict(q="物流绩效指数 LPI 的数据来源是什么？", category="source", any=["LPI"]),
    dict(q="欧盟 GDPR 的罚款上限是多少？", refuse=True),
    dict(q="印度尼西亚的进口关税税率是多少？", refuse=True),
    dict(q="怎样在越南注册一家独资公司？", refuse=True),
    dict(q="美国出口管制 ECCN 5A992 的具体要求是什么？", refuse=True),
]


def run_eval(kb):
    import shutil
    node = shutil.which("node")
    if not node:
        return dict(total=len(QUESTIONS), hits=0, mean_score=None, ran=False,
                    note="本机无 node，未运行检索评测")
    program = ("const KB=" + json.dumps(kb, ensure_ascii=False) + ";const Q="
               + json.dumps(QUESTIONS, ensure_ascii=False) + ";\n" + RETRIEVAL_JS + r"""
const ix=kbIndex(KB), byId={}; KB.entries.forEach(e=>byId[e.id]=e);
let hits=0, top1=0, refuseOk=0, sum=0, n=0, rows=[];
Q.forEach(q=>{
  const r=kbSearch(KB,ix,q.q,{},3), ents=r.results.map(x=>byId[x.id]);
  let ok;
  if(q.refuse){ ok=r.refusal; if(ok) refuseOk++; }
  else {
    const hit=ents.find(e=>(!q.category||e.category===q.category)
      &&(!q.market||e.markets.indexOf(q.market)>=0)
      &&(!q.any||q.any.some(s=>(e.question+e.answer).indexOf(s)>=0)));
    ok=!!hit; if(hit){hits++; if(ents[0]===hit) top1++; sum+=r.results[0].score; n++;}
  }
  rows.push({q:q.q, ok:ok, refused:r.refusal, top:ents.map(e=>e.id), score:r.results.length?r.results[0].score:0});
});
console.log(JSON.stringify({hits:hits, total:Q.length, top1:top1, mean_score:n?(sum/n).toFixed(3):null,
  refuse_ok:refuseOk, refuse_total:Q.filter(x=>x.refuse).length, ran:true, rows:rows}));
""")
    with tempfile.TemporaryDirectory() as td:
        f = Path(td) / "kb_eval.js"
        f.write_text(program, encoding="utf-8")
        r = subprocess.run([node, str(f)], capture_output=True, text=True, encoding="utf-8")
        if r.returncode != 0:
            raise SystemExit("检索评测脚本执行失败：\n" + r.stderr)
        return json.loads(r.stdout.strip().splitlines()[-1])


kb = dict(
    meta=dict(version=f"kb-{FETCH_DATE}", built_at=dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
              source_file=SRC_NAME, fetch_date=FETCH_DATE, model_version=sm.MODEL_VERSION,
              fields=["问题", "答案", "适用市场", "适用品类 / 维度", "生效与失效日期", "负责人与复核日期", "版本与来源链接"],
              news_total=len(store), news_new=n_new, news_updated=n_updated,
              news_archived=sum(1 for r in store.values() if not r["on_page"]),
              owner=OWNER, review_days=REVIEW_DAYS),
    categories=CATEGORIES, entries=entries,
    retrieval=dict(alpha=0.5, k1=1.5, b=0.75, threshold=0.20, min_coverage=0.5, top_k=5,
                   formula="score = α × BM25/(BM25+1) + (1 − α) × 向量余弦；问题字段命中的条目 × 1.2 重排",
                   sparse="BM25（k1=1.5，b=0.75；字符二元组 + 英文 / 数字词，文档频率超过一半的词作停用词）",
                   vector="字符二元组 TF-IDF 向量的余弦相似度（本机计算，不依赖外部嵌入模型）",
                   refusal_note="知识库中没有找到足够相关的内容（问题里的有效词不足一半能在条目中找到，或相似度低于拒答阈值）。请换个说法，或到原始来源核实；本页面不编造答案。",
                   eval_questions=len(QUESTIONS)),
    eval=None,
)
kb["eval"] = run_eval(kb)
OUT.write_text(json.dumps(kb, ensure_ascii=False, indent=1), encoding="utf-8")

# ── 7. 检索问答页 ───────────────────────────────────────────────────────
data_js = json.dumps(dict(meta=kb["meta"], categories=CATEGORIES, entries=entries,
                          retrieval=kb["retrieval"]), ensure_ascii=False).replace("</", "<\\/")
q_js = json.dumps(QUESTIONS, ensure_ascii=False)
ev = kb["eval"] or {}
cat_names = {c["id"]: c["name"] for c in CATEGORIES}
sample = next((e for e in entries if e["category"] == "news"), entries[0])
page = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>知识库与检索问答 · 全球企业出海法律合规风险自动更新平台</title>
<style>
:root{--bg:#f4f6fa;--card:#fff;--ink:#1c2733;--muted:#637083;--line:#e2e8f0;--p:#1d3c6e;--p2:#2f5597;--red:#b91c1c}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font-family:"Microsoft YaHei","PingFang SC",-apple-system,Segoe UI,sans-serif;font-size:14px;line-height:1.7}
.wrap{max-width:1100px;margin:0 auto;padding:0 24px}
a{color:var(--p2)}
.hero{background:var(--p);color:#fff;padding:34px 0 28px}
.hero h1{font-size:25px;margin:6px 0 8px;font-weight:600}
.kicker{font-size:12px;opacity:.8;letter-spacing:1px}
.sub{font-size:14px;opacity:.9;max-width:860px;margin:0 0 16px}
.badges{display:flex;gap:10px;flex-wrap:wrap}
.badge{background:rgba(255,255,255,.13);border:1px solid rgba(255,255,255,.22);border-radius:20px;padding:4px 13px;font-size:12px}
section{margin:0 0 30px}
h2{font-size:19px;margin:0 0 6px;font-weight:600;color:var(--p)}
h2 .no{font-size:12px;color:var(--muted);font-weight:400;margin-right:10px}
.lead{color:var(--muted);font-size:13px;margin:0 0 14px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:20px}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:14px}
table{border-collapse:collapse;width:100%;font-size:13px}
th{background:var(--p2);color:#fff;font-weight:500;text-align:left;padding:8px 10px;font-size:12px}
td{border:1px solid var(--line);padding:7px 10px;vertical-align:top}
.small{font-size:12px}
.muted{color:var(--muted)}
.red{color:var(--red)}
.ok{color:#146c43;font-weight:600}
label.f{display:block;font-size:12px;color:var(--muted);margin:0 0 5px}
input[type=text],select{width:100%;border:1px solid #ccd6e3;border-radius:6px;padding:9px 10px;font-size:13px;font-family:inherit;background:#fff;color:var(--ink)}
.row{display:flex;gap:10px;flex-wrap:wrap;align-items:flex-end}
.row .fld{flex:1;min-width:150px}
.row .fld.q{flex:3;min-width:280px}
.btn{background:var(--p2);color:#fff;border:0;border-radius:6px;padding:10px 20px;font-size:14px;cursor:pointer;font-family:inherit}
.btn:hover{background:#244680}
.btn.ghost{background:#eef2f8;color:var(--p2)}
.hits{margin-top:16px}
.hit{border:1px solid var(--line);border-radius:8px;padding:12px 14px;margin:10px 0;background:#fff}
.hit.refuse{background:#fff8e6;border-color:#f0dca8;color:#7a5800}
.hit h3{margin:0 0 6px;font-size:14.5px;font-weight:600}
.hit h3 code{color:var(--p2);font-size:12px;margin-right:8px}
.score{display:inline-block;font-size:11.5px;background:#eef2f8;border-radius:4px;padding:1px 8px;margin-right:6px;color:var(--p2)}
.meta{font-size:12px;color:var(--muted);margin-top:8px;border-top:1px dashed var(--line);padding-top:6px}
.tag{display:inline-block;font-size:11px;padding:1px 7px;border-radius:4px;background:#eef2f8;color:var(--p2);margin-right:6px;white-space:nowrap}
.tag.warn{background:#fff6dd;color:#8a6100}
.tag.off{background:#f1f3f5;color:#5b6672}
.chips{margin:6px 0 10px}
.chip{display:inline-block;border:1px solid var(--line);border-radius:16px;padding:3px 12px;font-size:12px;background:#fafbfd;margin:0 6px 6px 0;cursor:pointer}
.chip.on{background:var(--p2);color:#fff;border-color:var(--p2)}
details{margin:10px 0}
details summary{cursor:pointer;color:var(--p);font-weight:600;font-size:13.5px}
.kv{display:grid;grid-template-columns:170px 1fr;gap:4px 14px;font-size:12.5px;margin-top:8px}
.kv b{color:var(--p)}
.formula{background:#f7f9fc;border:1px solid var(--line);border-radius:8px;padding:10px 14px;font-size:12.5px;margin:8px 0}
footer{border-top:1px solid var(--line);padding:20px 0 36px;color:var(--muted);font-size:12px}
@media(max-width:860px){.grid2{grid-template-columns:1fr}.kv{grid-template-columns:1fr}}
</style>
</head>
<body>
<header class="hero"><div class="wrap">
  <div class="kicker">深圳大学 · 大数据分析 2026 秋 · 课程项目四 · 教学演示原型</div>
  <h1>知识库与检索问答</h1>
  <p class="sub">新闻经结构化后写入分类知识库；检索在本机完成，命中则返回知识库原条目并标注引用编号，未命中则拒答。对应课堂二次说明：用 RAG 构建知识库、知识库要分类、把新闻结构化后更新到知识库。</p>
  <div class="badges">
    <span class="badge">知识库版本：__VERSION__</span>
    <span class="badge">条目：__COUNT__ 条 · __NCAT__ 类</span>
    <span class="badge">新闻：累计 __NNEWS__ 条（本次新增 __NNEW__ · 归档 __NARC__）</span>
    <span class="badge">数据抓取：__FETCH__</span>
  </div>
</div></header>
<div class="wrap">
  <nav style="margin:18px 0"><a href="index.html">← 返回平台首页</a></nav>

  <section id="search">
    <h2><span class="no">01</span>检索问答</h2>
    <p class="lead">输入问题，可按类别、适用市场过滤。相似度低于 __THRESHOLD__ 时拒答并提示核实原始来源，不生成知识库以外的内容。</p>
    <div class="card">
      <div class="row">
        <div class="fld q"><label class="f">问题</label><input type="text" id="q" placeholder="例：墨西哥对华有哪些反倾销公告？"></div>
        <div class="fld"><label class="f">类别</label><select id="cat"><option value="">全部类别</option>__CATOPTS__</select></div>
        <div class="fld"><label class="f">适用市场</label><select id="mkt"><option value="">全部市场</option>__MKTOPTS__</select></div>
        <button class="btn" id="go">检索</button>
      </div>
      <div class="small muted" style="margin:8px 0 0">试试：__SAMPLEQS__</div>
      <div class="hits" id="hits"></div>
    </div>
  </section>

  <section id="cats">
    <h2><span class="no">02</span>知识库分类</h2>
    <div class="card">
      <table><thead><tr><th>类别</th><th>性质</th><th>知识单元粒度</th><th>条数</th><th>内容</th></tr></thead><tbody>__CATTABLE__</tbody></table>
      <p class="small muted" style="margin:10px 0 0">知识库按用途分类，新闻经结构化后入库。分为：新闻事件类（动态事件）、制度信息类（客观制度信息）、指标口径类（方法口径）、国别常识类（常识）、数据来源类（方法口径）。</p>
    </div>
  </section>

  <section id="fields">
    <h2><span class="no">03</span>每条知识的七个字段与版本、失效标记</h2>
    <div class="grid2">
      <div class="card">
        <p class="small" style="margin:0 0 8px">按课件要求，每个知识单元带七个字段；新增「状态」用于处理知识过期。</p>
        <div class="kv">
          <b>1 问题</b><span>用于检索的提问或公告标题</span>
          <b>2 答案</b><span>由真实抓取数据拼装的事实，不含法律判断</span>
          <b>3 适用市场</b><span>涉及的 ISO3 代码，可作过滤条件</span>
          <b>4 适用品类 / 维度</b><span>措施类型与产品标签，或风险维度</span>
          <b>5 生效与失效日期</b><span>公告发布日期；归档时写入最后在首页的日期</span>
          <b>6 负责人与复核日期</b><span>__OWNER__；入库后 __RDAY__ 天复核</span>
          <b>7 版本与来源链接</b><span>版本号从 1 起，内容变化时加 1；来源链接以纯文本给出</span>
          <b>状态</b><span>有效 / 已归档。滚出首页的公告不删除，标记归档后仍可检索</span>
        </div>
      </div>
      <div class="card">
        <p class="small" style="margin:0 0 6px"><b>示例条目</b></p>
        __SAMPLE__
      </div>
    </div>
  </section>

  <section id="method">
    <h2><span class="no">04</span>检索怎么做</h2>
    <div class="grid2">
      <div class="card">
        <h3 style="margin:0 0 8px;font-size:15px;color:var(--p)">索引 → 检索 → 重排 → 作答</h3>
        <ol class="small" style="margin:0;padding-left:20px">
          <li><b>索引</b>：把每条知识的问题、答案、标签切成字符二元组与英文 / 数字词，统计词频与文档频率，在本机建好。</li>
          <li><b>检索</b>：稀疏检索用 BM25，向量检索用字符二元组 TF-IDF 向量的余弦相似度，二者混合。
            <div class="formula">score = __ALPHA__ × BM25 ÷ (BM25 + 1) + __ALPHA2__ × 向量余弦相似度</div></li>
          <li><b>重排</b>：先按类别、适用市场过滤；问题字段直接命中的条目乘以 1.2。</li>
          <li><b>作答</b>：返回得分最高的前 __TOPK__ 条原条目，并标注引用编号与来源；不调用大模型生成内容。</li>
        </ol>
      </div>
      <div class="card">
        <h3 style="margin:0 0 8px;font-size:15px;color:var(--p)">拒答与边界</h3>
        <ul class="small" style="margin:0;padding-left:20px">
          <li>两层拒答：问题中的有效词不足一半能在条目中找到的，不进入结果；最高分低于 __THRESHOLD__（课件示例值）的，不作答。拒答时提示换词或到原始来源核实，不编造答案。</li>
          <li>向量由本机字符切分计算，不是外部嵌入模型的结果；检索效果见下方 20 问评测，如实展示未命中的问题。</li>
          <li>知识库只覆盖 8 个目标市场与已抓取的公开数据，不含法条全文、判例或当地语言法规；答案不构成法律意见。</li>
          <li>全部计算在浏览器本地完成，零外链、零 API key，输入不出本机。</li>
        </ul>
      </div>
    </div>
  </section>

  <section id="update">
    <h2><span class="no">05</span>知识库怎么更新</h2>
    <div class="card">
      <ol class="small" style="margin:0;padding-left:20px">
        <li>每日抓取商务部贸易救济局首页公告，抽取编号、标题、日期、链接。</li>
        <li>按标题规则结构化：性质（客观制度信息 / 动态事件）、措施类型、进展阶段、措施方向、涉及市场、产品标签。</li>
        <li>写入知识库：新条目入库并记首次出现日期；已有条目更新「最近出现日期」，内容有变化时版本号加 1。</li>
        <li>滚出首页的条目标记「已归档」并写入失效日期，保留供检索；带日期的动态事件同时进入贸易合规指数的计算。</li>
        <li>知识库随每次抓取重建，版本号取抓取日期：当前为 __VERSION__。</li>
      </ol>
    </div>
  </section>

  <section id="eval">
    <h2><span class="no">06</span>20 个问题试检索（上线验证）</h2>
    <p class="lead">__EVSUM__　下表在打开页面时用同一份检索代码实时计算。</p>
    <div class="card">
      <table><thead><tr><th style="width:26px">#</th><th>问题</th><th style="width:96px">期望</th><th style="width:80px">结果</th><th>首位得分</th><th>前 3 条命中条目编号</th></tr></thead><tbody id="evbody"></tbody></table>
      <p class="small muted" style="margin:10px 0 0">「命中」指前 3 条结果中有符合期望类别 / 市场 / 关键词的条目；「拒答」类问题期望知识库不作答。评测问题与期望写在 <code>code/build_knowledge_base.py</code>，可复核、可增补。</p>
    </div>
  </section>
</div>
<footer><div class="wrap">
  深圳大学《大数据分析》2026 秋 · 项目四教学原型　｜　知识库版本 __VERSION__　｜　数据抓取 __FETCH__<br>
  数据来源与许可：商务部贸易救济局（政府公开信息·注明来源）、World Bank Open Data（免费·须署名）、OpenSanctions（CC BY-NC 4.0·限非商业·须署名）、Chinn-Ito（学术公开数据集·注明引用）。<br>
  本页所有内容由公开数据拼装，为相对排序与事实检索，不构成法律意见或可对外发布的风险评级。
</div></footer>
<script>
const KB = __DATA__;
const Q = __QUESTIONS__;
__RETRIEVAL__
const $ = id => document.getElementById(id);
function esc(s){return String(s===null||s===undefined?'':s).replace(/[&<>"']/g,function(c){
  return {'&':'&amp;','<':'&lt;','>':'&gt;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c];});}
const CATN = {}; KB.categories.forEach(c=>CATN[c.id]=c.name);
const ix = kbIndex(KB);
function entryHtml(id, sc, compact){
  const e = KB.entries.find(x=>x.id===id); if(!e) return '';
  return '<div class="hit"><h3><code>['+esc(e.id)+']</code>'+esc(e.question)+'</h3>'+
    (sc!==undefined?'<span class="score">综合 '+sc.score+'</span><span class="score">BM25 '+sc.bm25+'</span><span class="score">向量 '+sc.vec+'</span>':'')+
    '<span class="tag">'+esc(CATN[e.category])+'</span>'+
    '<span class="tag '+(e.status==='有效'?'':'warn')+'">'+esc(e.status)+'</span>'+
    '<span class="tag">版本 '+e.version+'</span>'+
    '<p style="margin:8px 0 0">'+esc(e.answer)+'</p>'+
    '<div class="meta">适用市场：'+esc(e.markets.length?e.markets.join('、'):'全部 / 不限')+
    '　｜　适用：'+esc(e.scope)+'　｜　生效：'+esc(e.valid_from||'未标注')+(e.valid_to?'　｜　失效：'+esc(e.valid_to):'')+
    '　｜　复核日期：'+esc(e.review_date)+'　｜　负责人：'+esc(e.owner)+
    '<br>来源：'+esc(e.source)+(e.source_url?'　｜　'+esc(e.source_url):'')+'　｜　更新：'+esc(e.updated_at)+'</div></div>';
}
function runSearch(){
  const q=$('q').value.trim(), f={category:$('cat').value, market:$('mkt').value};
  const r=kbSearch(KB, ix, q, f, KB.retrieval.top_k);
  $('hits').innerHTML = r.refusal
    ? '<div class="hit refuse"><h3>未能在知识库中找到足够相关的内容</h3><p style="margin:0">'+esc(r.note)+'</p></div>'
    : r.results.map(x=>entryHtml(x.id, x)).join('');
}
function runEval(){
  let hits=0, n=0, sum=0, rok=0, rt=0;
  const rows = Q.map(function(q,i){
    const r=kbSearch(KB, ix, q.q, {}, 3), ents=r.results.map(x=>KB.entries.find(e=>e.id===x.id));
    let ok, expect;
    if(q.refuse){ expect='拒答'; ok=r.refusal; rt++; if(ok) rok++; }
    else{
      expect=CATN[q.category]||'相关条目';
      const hit=ents.find(function(e){return (!q.category||e.category===q.category)
        &&(!q.market||e.markets.indexOf(q.market)>=0)
        &&(!q.any||q.any.some(function(s){return (e.question+e.answer).indexOf(s)>=0;}));});
      ok=!!hit; n++; if(ok){hits++; sum+=r.results[0].score;}
    }
    return '<tr><td>'+(i+1)+'</td><td>'+esc(q.q)+'</td><td>'+esc(expect)+'</td>'+
      '<td class="'+(ok?'ok':'red')+'">'+(ok?(q.refuse?'已拒答':'命中'):(q.refuse?'未拒答':'未命中'))+'</td>'+
      '<td>'+(r.results.length?r.results[0].score:'-')+'</td><td class="small">'+(ents.map(function(e){return e.id;}).join('、')||'-')+'</td></tr>';
  });
  $('evbody').innerHTML=rows.join('');
  const s=$('evsum'); if(s) s.innerHTML='<b>可回答的 '+n+' 问：前 3 条命中 '+hits+' 问（命中率 '+Math.round(hits/n*100)+'%），首位平均得分 '+(hits?(sum/hits).toFixed(3):'-')+
    '；应拒答的 '+rt+' 问：正确拒答 '+rok+' 问。</b>';
}
$('go').addEventListener('click', runSearch);
$('q').addEventListener('keydown', function(e){ if(e.key==='Enter') runSearch(); });
$('cat').addEventListener('change', runSearch);
$('mkt').addEventListener('change', runSearch);
runEval();
$('q').value='墨西哥对华有哪些反倾销公告？';
runSearch();
</script>
</body>
</html>
"""


def esc(s):
    import html
    return html.escape(str(s if s is not None else ""))


def sample_html(e):
    return ("<h3 style='margin:0 0 6px;font-size:14.5px'><code style='color:var(--p2);font-size:12px'>[" + esc(e["id"]) + "]</code>"
            + esc(e["question"]) + "</h3><p class='small' style='margin:0 0 6px'>" + esc(e["answer"]) + "</p><div class='kv'>"
            + "".join(f"<b>{k}</b><span>{esc(v)}</span>" for k, v in (
                ("适用市场", "、".join(e["markets"]) or "全部 / 不限"), ("适用品类 / 维度", e["scope"]),
                ("生效日期", e["valid_from"] or "未标注"), ("失效日期", e["valid_to"] or "未失效"),
                ("负责人与复核日期", f"{e['owner']} · {e['review_date']}"),
                ("版本", str(e["version"])), ("来源与链接", e["source"] + (" · " + e["source_url"] if e["source_url"] else "")),
                ("状态", e["status"])))
            + "</div>")


sum_text = ("未运行（本机无 node）" if not ev.get("ran") else
            f"构建时评测：可回答的 {ev['total'] - ev.get('refuse_total', 0)} 问中命中 {ev['hits']} 问，首位命中 {ev['top1']} 问；"
            f"应拒答的 {ev.get('refuse_total', 0)} 问中正确拒答 {ev.get('refuse_ok', 0)} 问。") if ev else "未评测"
page = (page
        .replace("__DATA__", data_js)
        .replace("__QUESTIONS__", q_js)
        .replace("__RETRIEVAL__", RETRIEVAL_JS)
        .replace("__VERSION__", esc(kb["meta"]["version"]))
        .replace("__COUNT__", str(len(entries)))
        .replace("__NCAT__", str(len(CATEGORIES)))
        .replace("__NNEWS__", str(kb["meta"]["news_total"]))
        .replace("__NNEW__", str(n_new))
        .replace("__NARC__", str(kb["meta"]["news_archived"]))
        .replace("__FETCH__", esc(FETCH_DATE))
        .replace("__THRESHOLD__", esc(kb["retrieval"]["threshold"]))
        .replace("__CATOPTS__", "".join(f"<option value='{c['id']}'>{esc(c['name'])}（{c['count']}）</option>" for c in CATEGORIES))
        .replace("__MKTOPTS__", "".join(f"<option value='{i}'>{esc(NAME[i])}</option>" for i in ISO))
        .replace("__SAMPLEQS__", esc("；".join(q["q"] for q in QUESTIONS[:16][::5])))
        .replace("__CATTABLE__", "".join(
            f"<tr><td><b>{esc(c['name'])}</b></td><td>{esc(c['nature'])}</td><td>{esc(c['granularity'])}</td>"
            f"<td>{c['count']}</td><td class='small'>{esc(c['description'])}</td></tr>" for c in CATEGORIES))
        .replace("__OWNER__", esc(OWNER))
        .replace("__RDAY__", str(REVIEW_DAYS))
        .replace("__SAMPLE__", sample_html(sample))
        .replace("__ALPHA__", str(kb["retrieval"]["alpha"]))
        .replace("__ALPHA2__", str(round(1 - kb["retrieval"]["alpha"], 2)))
        .replace("__TOPK__", str(kb["retrieval"]["top_k"]))
        .replace("__EVSUM__", esc(sum_text)))
page = page.replace('<p class="lead">__EVSUM__', '<p class="lead"><span id="evsum">' + esc(sum_text) + "</span>")
PAGE.write_text(page, encoding="utf-8")

print(f"生成 {OUT.name}（{len(entries)} 条 · {len(CATEGORIES)} 类）与 {PAGE.name}（{PAGE.stat().st_size:,} bytes）")
for c in CATEGORIES:
    print(f"  {c['name']}: {c['count']} 条")
print(f"新闻累积 {len(store)} 条：本次新增 {n_new} · 已有 {n_updated} · 归档 {kb['meta']['news_archived']}")
if ev and ev.get("ran"):
    print(f"检索评测：命中 {ev['hits']} / {ev['total'] - ev['refuse_total']}（首位 {ev['top1']}），"
          f"平均首位得分 {ev['mean_score']}，正确拒答 {ev['refuse_ok']} / {ev['refuse_total']}")
    for r in ev["rows"]:
        if not r["ok"]:
            print(f"  未达标：{r['q']} → {r['top']}")
else:
    print("检索评测：未运行（本机无 node）")
