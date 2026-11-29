# -*- coding: utf-8 -*-
"""
阶段 1 · 公开指标抓取（只读、可复现）

用途：为《大数据分析》项目四的「评分台账」提供真实底层数据。
依赖：仅 Python 标准库 + 系统 curl（商务部站点需 curl 回退）
输出：data/indicators_<YYYY-MM-DD>.json

诚信约束：
- 只记录真实请求得到的数值；抓不到就记错误，不填充任何推测值。
- 本脚本不定义风险维度、不设计权重、不计算风险系数（由团队本人完成）。
"""
from __future__ import annotations

import datetime as dt
import html
import json
import os
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
TODAY = dt.datetime.now().astimezone().strftime("%Y-%m-%d")
STAMP = dt.datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %z")

COUNTRIES = [
    ("美国", "USA"),
    ("德国", "DEU"),
    ("越南", "VNM"),
    ("印度", "IND"),
    ("巴西", "BRA"),
    ("阿联酋", "ARE"),
    ("墨西哥", "MEX"),
    ("俄罗斯", "RUS"),
]
ISO_LIST = ";".join(c[1] for c in COUNTRIES)

# 已实抓确认可用（2026-11-09）；IC.LGL.CRED.XQ / IC.BUS.EASE.XQ 已下架，不列入
INDICATORS = {
    "SP.POP.TOTL": ("总人口", "人"),
    "NY.GDP.MKTP.CD": ("GDP（现价美元）", "美元"),
    "BN.KLT.DINV.CD": ("外国直接投资净流入（BoP）", "美元"),
    "NE.TRD.GNFS.ZS": ("货物与服务贸易占 GDP 比重", "%"),
    "FP.CPI.TOTL.ZG": ("CPI 年通胀率", "%"),
    "SL.UEM.TOTL.ZS": ("失业率（ILO 估计）", "%"),
    "PA.NUS.FCRF": ("官方汇率（本币/美元）", "本币/美元"),
    "BX.KLT.DINV.WD.GD.ZS": ("FDI 净流入占 GDP 比重", "%"),
}

WB_BASE = "https://api.worldbank.org/v2/country/{iso}/indicator/{ind}?format=json&per_page=200&date=2015:2025"
MOFCOM_URL = "https://trb.mofcom.gov.cn/index.html"
UA = "Mozilla/5.0 (compatible; SZU-BigData-CourseProject/1.0; academic non-commercial)"


def fetch_bytes(url: str, head: bool = False) -> tuple[bytes, dict, str, str]:
    """先 urllib，失败自动回退系统 curl；返回 (body, headers, transport, error)"""
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            body = r.read(2_000_000) if not head else b""
            return body, dict(r.headers), "urllib", ""
    except Exception as e:  # noqa: BLE001
        err = f"{type(e).__name__}: {e}"
    cmd = ["curl", "-sS", "-L", "--max-time", "40", "-A", UA, "-D", "-"]
    if head:
        cmd += ["-I", "-o", os.devnull]
    cmd.append(url)
    try:
        p = subprocess.run(cmd, capture_output=True, timeout=60)
        raw = p.stdout
        # curl -D - 会把响应头写进 stdout，用最后一个空行分段
        marker = b"\r\n\r\n"
        if marker in raw:
            head_raw, body = raw.split(marker, 1) if not head else (raw, b"")
            headers = {}
            for line in head_raw.decode("latin-1").splitlines():
                if ":" in line:
                    k, v = line.split(":", 1)
                    headers[k.strip()] = v.strip()
            return body[:2_000_000], headers, "curl", err
        return (b"" if head else raw[:2_000_000]), {}, "curl", err
    except Exception as e2:  # noqa: BLE001
        return b"", {}, "none", f"{err} | curl {type(e2).__name__}: {e2}"


def decode(raw: bytes) -> str:
    for enc in ("utf-8", "gb18030", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return ""


def main() -> int:
    DATA.mkdir(parents=True, exist_ok=True)
    out = {
        "fetched_at": STAMP,
        "purpose": "评分台账底层数据；数值来自真实 HTTP 请求，无推测值",
        "countries": [{"name_zh": n, "iso3": i} for n, i in COUNTRIES],
        "worldbank": {"base_url": WB_BASE, "lastupdated": None, "indicators": {}, "records": [], "errors": []},
        "mofcom": {"url": MOFCOM_URL, "errors": []},
    }

    # ---- World Bank：每个指标一次多国请求，取每国最新非空年份 ----
    for ind, (name, unit) in INDICATORS.items():
        url = WB_BASE.format(iso=ISO_LIST, ind=ind)
        body, _headers, transport, err = fetch_bytes(url)
        if not body:
            out["worldbank"]["errors"].append({"indicator": ind, "url": url, "error": err})
            continue
        try:
            payload = json.loads(decode(body))
        except Exception as e:  # noqa: BLE001
            out["worldbank"]["errors"].append({"indicator": ind, "url": url, "error": f"JSON: {e}"})
            continue
        if not isinstance(payload, list) or len(payload) < 2 or not payload[1]:
            out["worldbank"]["errors"].append({"indicator": ind, "url": url, "error": "响应无数据记录（指标可能已下架）"})
            continue
        meta = payload[0] or {}
        out["worldbank"]["lastupdated"] = meta.get("lastupdated") or out["worldbank"]["lastupdated"]
        out["worldbank"]["indicators"][ind] = {"name_zh": name, "unit": unit, "url": url, "transport": transport}
        latest: dict[str, dict] = {}
        for rec in payload[1] or []:
            iso = rec.get("countryiso3code")
            val = rec.get("value")
            year = rec.get("date")
            if not iso or val is None:
                continue
            if iso not in latest or str(year) > str(latest[iso]["year"]):
                latest[iso] = {"year": year, "value": val}
        for iso, item in latest.items():
            out["worldbank"]["records"].append({
                "iso3": iso,
                "indicator": ind,
                "indicator_name": name,
                "unit": unit,
                "year": item["year"],
                "value": item["value"],
                "source": "World Bank Open Data API",
                "source_url": url,
                "api_lastupdated": meta.get("lastupdated"),
            })
        print(f"[WB] {ind:24s} {len(latest):2d} 国最新值, lastupdated={meta.get('lastupdated')}")

    # ---- 商务部贸易救济局：中文文本 → 关键词计数的链路演示 ----
    body, headers, transport, err = fetch_bytes(MOFCOM_URL)
    m = out["mofcom"]
    m["transport"] = transport
    m["urllib_error"] = err
    m["bytes"] = len(body)
    m["last_modified"] = headers.get("Last-Modified", "")
    if body:
        text = decode(body)
        plain = re.sub(r"<script[\s\S]*?</script>|<style[\s\S]*?</style>", " ", text, flags=re.I)
        plain = html.unescape(re.sub(r"<[^>]+>", " ", plain))
        plain = re.sub(r"\s+", " ", plain)
        m["keyword_hits"] = {
            k: len(re.findall(k, plain))
            for k in ("反倾销", "反补贴", "保障措施", "2026", "公告", "调查")
        }
        m["country_hits"] = {n: len(re.findall(n, plain)) for n, _ in COUNTRIES}
        m["note"] = "仅首页样本，不代表全量公告库；用于演示「文本 → 数值」链路，不作风险结论"
        print(f"[MOFCOM] {len(body)} bytes via {transport}, keywords={m['keyword_hits']}")
    else:
        m["errors"].append({"url": MOFCOM_URL, "error": err})
        print(f"[MOFCOM] FAILED: {err}")

    dest = DATA / f"indicators_{TODAY}.json"
    dest.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n写入 {dest}")
    print(f"World Bank 记录 {len(out['worldbank']['records'])} 条；错误 {len(out['worldbank']['errors'])} 个")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
