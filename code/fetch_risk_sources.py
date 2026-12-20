# -*- coding: utf-8 -*-
"""
阶段 2 · 五维风险数据统一抓取（只读、可复现）

相对阶段 1 的修正与扩展（均为真实请求验证，见 02-data-source-audit.md 勘误）：
- World Bank LPI 指标（LP.LPI.OVRL.XQ 等）在标准 API 中其实可用，8 国 2022 年齐全；
  阶段 0 只测了 LPI 门户站点（403），误判为「只能人工下载」，本脚本据此更正。
- OpenSanctions 无需下载几十 MB 全量实体：index.json（约 2.1MB）提供每个数据集的
  statistics_url / delta_url；statistics.json 内含 targets.countries 真实按国计数，
  entities.delta.json 是官方逐条增量（JSONL），两者足以支撑量化与自动更新证据。
- 商务部贸易救济局首页可结构化抽出公告编号 / 标题 / 日期 / 链接，用于快照 diff 与新闻结构化。
- v2.0（2026-12-10）：新增 WGI 法治指数（GOV_WGI_RL.EST）与 Chinn-Ito 资本账户开放度（KAOPEN），
  分别用于合同法务、资本流动及结算两个维度；v1.0 的两个旧指标继续抓取，仅作口径对照。
- WGI 治理指标（PV/RL/CC/GE/VA/RQ.EST）确认已从标准 API 下架，本轮不尝试。
- GDELT 阶段 0 已确认 429 限流，本轮不重复调用，如实标注。

依赖：Python 标准库 + 系统 curl（仅商务部站点需 TLS 回退）
输出：data/risk_sources_<YYYY-MM-DD>.json

诚信约束：不生成任何推测数值；抓不到就记 NA / errors。
维度口径、权重、方向、结论由团队本人确定，本脚本只提供事实层数据。
"""
from __future__ import annotations

import datetime as dt
import html as html_mod
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
TODAY = dt.datetime.now().astimezone().strftime("%Y-%m-%d")
STAMP = dt.datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %z")
UA = "Mozilla/5.0 (compatible; SZU-BigData-CourseProject/1.0; academic non-commercial)"

COUNTRIES = [
    ("美国", "USA", "US"), ("德国", "DEU", "DE"), ("越南", "VNM", "VN"), ("印度", "IND", "IN"),
    ("巴西", "BRA", "BR"), ("阿联酋", "ARE", "AE"), ("墨西哥", "MEX", "MX"), ("俄罗斯", "RUS", "RU"),
]
ISO_LIST = ";".join(c[1] for c in COUNTRIES)

# v2.0（2026-12-10 修订）：合同法务改用 WGI 法治指数；开办企业天数与 FDI 两个 v1.0 指标
# 仍继续抓取，仅用于与已提交报告版的口径对照，不再参与评分。
WB_INDICATORS = {
    "GOV_WGI_RL.EST": ("法治指数（WGI Rule of Law 估计值）", "−2.5~2.5", "合同法务（v2.0 口径）"),
    "NE.TRD.GNFS.ZS": ("货物与服务贸易占 GDP 比重", "%", "贸易合规（备用）"),
    "IC.FRM.DURS": ("开办企业所需天数", "天", "合同法务（v1.0 报告版口径，仅作对照）"),
    "LP.LPI.OVRL.XQ": ("物流绩效指数 LPI 总体得分", "1-5 分", "物流航运合规（代理）"),
    "LP.LPI.CUST.XQ": ("LPI 海关效率分项", "1-5 分", "物流航运合规（备用）"),
    "BX.KLT.DINV.WD.GD.ZS": ("FDI 净流入占 GDP 比重", "%", "资本流动及结算（v1.0 报告版口径，仅作对照）"),
}
WB_URL = "https://api.worldbank.org/v2/country/{iso}/indicator/{ind}?format=json&per_page=500&date=2010:2025"

OS_INDEX = "https://data.opensanctions.org/datasets/latest/index.json"
OS_DATASETS = ["un_sc_sanctions", "us_ofac_sdn", "eu_fsf"]
OS_LICENSE = "CC BY-NC 4.0（OpenSanctions），限本课程非商业用途，须署名；不含个人信息落盘"

MOFCOM_URL = "https://trb.mofcom.gov.cn/index.html"

# v2.0：Chinn-Ito 资本账户开放度指数（KAOPEN）。学者维护的年度公开数据集，
# 官网页面给出 xls 下载链接；下载失败时回退到 data/ 下已落盘的上一版，并如实标注。
KAOPEN_PAGE = "https://web.pdx.edu/~ito/Chinn-Ito_website.htm"
KAOPEN_NOTE = ("Chinn, M. D. and H. Ito (2006), Journal of Development Economics 80(2) 所建指数；"
               "数据来自作者官网，学术公开数据集，教学非商业用途，须引用原文。")


def http_get(url: str, limit: int = 3_000_000, timeout: int = 50) -> tuple[bytes, str, str, str]:
    """urllib 优先，失败回退 curl；返回 (body, transport, urllib_error, headers_text)"""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read(limit), "urllib", "", str(dict(r.headers))[:500]
    except Exception as e:  # noqa: BLE001
        err = f"{type(e).__name__}: {e}"
    try:
        p = subprocess.run(
            ["curl", "-sS", "-L", "--max-time", "60", "-A", UA, url],
            capture_output=True, timeout=90,
        )
        if p.returncode == 0 and p.stdout:
            return p.stdout[:limit], "curl", err, ""
        return b"", "curl", f"{err} | curl rc={p.returncode} {p.stderr[:120]!r}", ""
    except Exception as e2:  # noqa: BLE001
        return b"", "none", f"{err} | curl {type(e2).__name__}: {e2}", ""


def decode(raw: bytes) -> str:
    for enc in ("utf-8", "gb18030", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return ""


def as_json(raw: bytes):
    return json.loads(decode(raw))


def main() -> int:
    DATA.mkdir(parents=True, exist_ok=True)
    out = {
        "fetched_at": STAMP,
        "stage": 2,
        "purpose": "五维风险数据统一抓取；全部数值来自真实 HTTP 请求，无推测值",
        "countries": [{"name_zh": n, "iso3": i, "iso2": a} for n, i, a in COUNTRIES],
        "worldbank": {"base_url": WB_URL, "lastupdated": None, "indicators": {}, "latest": [], "series": {}, "errors": []},
        "opensanctions": {"index_url": OS_INDEX, "license": OS_LICENSE, "run_time": None,
                          "datasets": [], "country_targets": {}, "delta": {}, "errors": []},
        "mofcom": {"url": MOFCOM_URL, "license": "政府公开信息 · 注明来源 · 控频抓取", "errors": []},
        "kaopen": {"page_url": KAOPEN_PAGE, "note": KAOPEN_NOTE, "file": "", "version_year": None,
                   "from_cache": False, "countries": 0, "latest": {}, "series": {}, "errors": []},
        "notes": [
            "GDELT DOC 2.0：阶段 0 已确认 429 限流，本轮未调用；正式版须服务端低频抓取 + 本地缓存。",
            "World Bank WGI 治理指标已改用新代码（GOV_WGI_RL.EST 等），v2.0 起用于合同法务维度。",
            "所有指标均为公开代理变量，不是法律风险的直接度量；口径与权重由团队本人确定。",
        ],
    }

    # ── 1. World Bank：5 个指标，保存每国最新值 + 2010-2025 年度序列（供历史重放）──
    # 上游偶发返回空响应 / 超时（2026-12-17 实测一次 5 指标全空导致下游构建崩溃），
    # 每个指标最多重试 3 次，间隔递增；仍失败则如实记入 errors，不填充推测值。
    for ind, (name, unit, usage) in WB_INDICATORS.items():
        url = WB_URL.format(iso=ISO_LIST, ind=ind)
        body = transport = err = b""
        err_text = ""
        for attempt in range(1, 4):
            body, transport, err_text, _ = http_get(url)
            if body and decode(body).lstrip()[:1] in ("[", "{"):
                break
            if body:
                err_text = f"非 JSON 响应（首字节 {decode(body)[:40]!r}）"
            print(f"[WB] {ind:24s} attempt {attempt}/3 failed: {err_text[:70]}")
            time.sleep(5 * attempt)
        if not body:
            out["worldbank"]["errors"].append({"indicator": ind, "error": err_text})
            print(f"[WB] {ind:24s} FAILED {err_text[:70]}")
            continue
        try:
            payload = as_json(body)
        except Exception as e:  # noqa: BLE001
            out["worldbank"]["errors"].append({"indicator": ind, "error": f"JSON: {e}"})
            continue
        if not isinstance(payload, list) or len(payload) < 2 or not payload[1]:
            out["worldbank"]["errors"].append({"indicator": ind, "error": "无数据记录（指标可能已下架）"})
            print(f"[WB] {ind:24s} NO-DATA")
            continue
        meta = payload[0] or {}
        out["worldbank"]["lastupdated"] = meta.get("lastupdated") or out["worldbank"]["lastupdated"]
        out["worldbank"]["indicators"][ind] = {"name_zh": name, "unit": unit, "usage": usage, "url": url}
        latest, series = {}, {}
        for rec in payload[1] or []:
            iso, val, year = rec.get("countryiso3code"), rec.get("value"), str(rec.get("date"))
            if not iso or val is None:
                continue
            series.setdefault(iso, {})[year] = val
            if iso not in latest or year > latest[iso]["year"]:
                latest[iso] = {"year": year, "value": val}
        out["worldbank"]["series"][ind] = series
        for iso, item in latest.items():
            out["worldbank"]["latest"].append({
                "iso3": iso, "indicator": ind, "indicator_name": name, "unit": unit,
                "year": item["year"], "value": item["value"],
                "source": "World Bank Open Data API", "source_url": url,
                "api_lastupdated": meta.get("lastupdated"),
            })
        print(f"[WB] {ind:24s} {len(latest)} 国最新值, {sum(len(v) for v in series.values())} 条年度序列")

    # ── 2. OpenSanctions：索引 → 各数据集统计 → 按国聚合 → 官方增量 ──
    body, transport, err, _ = http_get(OS_INDEX, limit=3_000_000)
    osblock = out["opensanctions"]
    if not body:
        osblock["errors"].append({"url": OS_INDEX, "error": err})
    else:
        try:
            idx = as_json(body)
            osblock["run_time"] = idx.get("run_time")
            ds = {x["name"]: x for x in idx.get("datasets", [])}
            agg = {c[1]: {"by_dataset": {}, "total": 0} for c in COUNTRIES}
            for name in OS_DATASETS:
                x = ds.get(name)
                if not x:
                    osblock["errors"].append({"dataset": name, "error": "索引中不存在"})
                    continue
                st_url = x.get("statistics_url")
                sbody, serr = b"", ""
                for attempt in range(1, 4):
                    sbody, _, serr, _ = http_get(st_url, limit=2_000_000)
                    if sbody:
                        break
                    print(f"[OS] {name:20s} statistics attempt {attempt}/3 failed: {serr[:70]}")
                    time.sleep(4 * attempt)
                if not sbody:
                    osblock["errors"].append({"dataset": name, "url": st_url, "error": serr})
                    continue
                st = as_json(sbody)
                by_code = {c["code"].upper(): c["count"] for c in st.get("targets", {}).get("countries", [])}
                osblock["datasets"].append({
                    "name": name, "title": x.get("title"), "version": x.get("version"),
                    "last_export": x.get("last_export"), "last_change": st.get("last_change"),
                    "target_count": x.get("target_count"), "entity_count": st.get("entity_count"),
                    "countries_in_stats": len(by_code), "statistics_url": st_url,
                })
                for _n, iso3, iso2 in COUNTRIES:
                    v = int(by_code.get(iso2, 0))
                    agg[iso3]["by_dataset"][name] = v
                    agg[iso3]["total"] += v
                print(f"[OS] {name:20s} version={x.get('version')} 8国合计={sum(agg[c[1]]['by_dataset'][name] for c in COUNTRIES)}")
            osblock["country_targets"] = agg
            # 官方增量：只统计 op 数量与 schema，不落盘任何实体 ID / 姓名（合规红线）
            x0 = ds.get("un_sc_sanctions")
            if x0 and x0.get("delta_url"):
                dbody, _, derr, _ = http_get(x0["delta_url"], limit=200_000)
                if dbody:
                    djson = as_json(dbody)
                    versions = list((djson.get("versions") or {}).items())
                    if versions:
                        ver, durl = versions[0]
                        ebody, _, eerr, _ = http_get(durl, limit=500_000)
                        if ebody:
                            ops, schemas = {}, {}
                            for line in decode(ebody).splitlines():
                                line = line.strip()
                                if not line:
                                    continue
                                try:
                                    rec = json.loads(line)
                                except json.JSONDecodeError:
                                    continue
                                op = str(rec.get("op", "UNKNOWN")).upper()
                                ops[op] = ops.get(op, 0) + 1
                                sch = str((rec.get("entity") or {}).get("schema", "unknown"))
                                schemas[sch] = schemas.get(sch, 0) + 1
                            osblock["delta"] = {
                                "dataset": "un_sc_sanctions", "version": ver, "url": durl,
                                "format": "JSON Lines（每行一条 ADD/DEL/MOD 操作）",
                                "operation_counts": ops, "schema_counts": schemas,
                                "note": "仅保留聚合计数，未落盘任何实体标识或姓名",
                            }
                            print(f"[OS] delta {ver} ops={ops}")
                        else:
                            osblock["errors"].append({"url": durl, "error": eerr})
                else:
                    osblock["errors"].append({"url": x0["delta_url"], "error": derr})
        except Exception as e:  # noqa: BLE001
            osblock["errors"].append({"url": OS_INDEX, "error": f"{type(e).__name__}: {e}"})

    # ── 3. 商务部：文本计数 + 结构化公告列表 ──
    body, transport, err, _ = http_get(MOFCOM_URL, limit=500_000)
    m = out["mofcom"]
    m["transport"] = transport
    m["urllib_error"] = err
    if not body:
        m["errors"].append({"url": MOFCOM_URL, "error": err})
        print(f"[MOFCOM] FAILED {err[:80]}")
    else:
        text = decode(body)
        m["bytes"] = len(body)
        mt = re.search(r'<meta name="MakeTime" content="([^"]+)"', text)
        m["page_make_time"] = mt.group(1) if mt else ""
        plain = re.sub(r"<script[\s\S]*?</script>|<style[\s\S]*?</style>", " ", text, flags=re.I)
        plain = re.sub(r"\s+", " ", html_mod.unescape(re.sub(r"<[^>]+>", " ", plain)))
        m["keyword_hits"] = {k: len(re.findall(k, plain)) for k in ("反倾销", "反补贴", "保障措施", "2026", "公告", "调查")}
        m["country_hits"] = {n: len(re.findall(n, plain)) for n, _i, _a in COUNTRIES}
        # <li> 块内抽 href / title / 日期
        anns = []
        seen = set()
        for block in re.findall(r"<li\b[\s\S]*?</li>", text, flags=re.I):
            a = re.search(r'<a[^>]*href=["\']([^"\']+)["\'][^>]*title=["\']([^"\']+)["\']', block, flags=re.I)
            if not a:
                a = re.search(r'<a[^>]*title=["\']([^"\']+)["\'][^>]*href=["\']([^"\']+)["\']', block, flags=re.I)
                href, title = (a.group(2), a.group(1)) if a else ("", "")
            else:
                href, title = a.group(1), a.group(2)
            date_m = re.search(r"(20\d{2}-\d{2}-\d{2})", block)
            title = html_mod.unescape(re.sub(r"\s+", " ", title)).strip()
            if not title or not href:
                continue
            no_m = re.search(r"公告\s*(20\d{2})\s*年第\s*(\d+)\s*号", title)
            key = f"{no_m.group(1)}-{no_m.group(2)}" if no_m else href
            if key in seen:
                continue
            seen.add(key)
            anns.append({
                "key": key,
                "announcement_no": f"{no_m.group(1)}年第{no_m.group(2)}号" if no_m else "",
                "title": title,
                "date": date_m.group(1) if date_m else "",
                "url": ("https://trb.mofcom.gov.cn" + href) if href.startswith("/") else href,
            })
        m["announcements"] = anns
        m["announcement_count"] = len(anns)
        m["note"] = "仅首页样本，非全量公告库；用于快照 diff 与「文本 → 数值」链路演示"
        print(f"[MOFCOM] {len(body)} bytes, 结构化公告 {len(anns)} 条, 关键词={m['keyword_hits']}")

    # ── 4. Chinn-Ito 资本账户开放度指数（v2.0 资本流动维度）──
    k = out["kaopen"]
    try:
        import xlrd  # noqa: F401
    except ImportError:
        subprocess.check_call([sys.executable, "-m", "pip", "install", "--quiet", "xlrd>=2.0.1"])
        import xlrd  # noqa: F401
    xls = None
    body, _t, err, _h = http_get(KAOPEN_PAGE)
    if body:
        m = re.search(r'href="(kaopen_\d{4}\.xls)"', decode(body))
        if m:
            url = f"https://web.pdx.edu/~ito/{m.group(1)}"
            raw, _t, derr, _h = http_get(url, limit=5_000_000)
            if raw and raw[:4] == b"\xd0\xcf\x11\xe0":
                xls = DATA / m.group(1)
                xls.write_bytes(raw)
            else:
                k["errors"].append({"url": url, "error": derr or "下载内容不是 xls"})
        else:
            k["errors"].append({"url": KAOPEN_PAGE, "error": "页面未找到 kaopen_*.xls 链接"})
    else:
        k["errors"].append({"url": KAOPEN_PAGE, "error": err})
    if xls is None:
        cached = sorted(DATA.glob("kaopen_*.xls"))
        if cached:
            xls = cached[-1]
            k["from_cache"] = True
            k["errors"].append({"note": f"本次下载未成功，沿用已落盘的 {xls.name}"})
    if xls is not None:
        try:
            sh = xlrd.open_workbook(str(xls)).sheet_by_index(0)
            latest, series = {}, {}
            for r in range(1, sh.nrows):
                iso = str(sh.cell_value(r, 1)).strip()
                try:
                    y, v = int(sh.cell_value(r, 3)), float(sh.cell_value(r, 4))
                except ValueError:
                    continue
                series.setdefault(iso, {})[str(y)] = v
            for iso, d in series.items():
                y = max(d)
                latest[iso] = {"year": y, "value": d[y]}
            k["file"] = xls.name
            k["version_year"] = max(v["year"] for v in latest.values())
            k["countries"] = len(latest)
            k["latest"] = {c[1]: latest[c[1]] for _n, c in [(0, x) for x in COUNTRIES] if c[1] in latest}
            k["series"] = {c[1]: series.get(c[1], {}) for c in COUNTRIES}
            print(f"[KAOPEN] {xls.name} 版本 {k['version_year']} | {k['countries']} 国 | 8 国覆盖 {len(k['latest'])}"
                  + ("（沿用已落盘版本）" if k["from_cache"] else ""))
        except Exception as e:  # noqa: BLE001
            k["errors"].append({"file": xls.name, "error": f"{type(e).__name__}: {e}"})

    dest = DATA / f"risk_sources_{TODAY}.json"
    dest.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n写入 {dest}")
    print(f"WB latest {len(out['worldbank']['latest'])} 条 / 序列指标 {len(out['worldbank']['series'])} 个")
    print(f"OS 数据集 {len(out['opensanctions']['datasets'])} 个 / delta {bool(out['opensanctions']['delta'])}")
    print(f"商务部公告 {out['mofcom'].get('announcement_count', 0)} 条")
    print(f"KAOPEN 版本 {out['kaopen'].get('version_year')} | 8 国覆盖 {len(out['kaopen'].get('latest', {}))}")
    print(f"错误合计 {len(out['worldbank']['errors']) + len(out['opensanctions']['errors']) + len(out['mofcom']['errors'])}")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
