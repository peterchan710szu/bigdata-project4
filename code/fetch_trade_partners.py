# -*- coding: utf-8 -*-
"""选国依据：中国对 8 个目标市场的出口额 / 份额（真实实抓，零编造）。

来源：UN Comtrade 公开预览端点（免费、无需 key）
  https://comtradeapi.un.org/public/v1/preview/C/A/HS
口径：reporterCode=156（中国）、flowCode=X（出口）、cmdCode=TOTAL、
      classificationCode=H6（HS）、partner2Code=0、customsCode=C00、motCode=0，
      freqCode=A（年度）；数值取 primaryValue（USD，FOB）。

海关总署 stats.customs.gov.cn 实测 HTTP 412（反爬），未取得数据；
按本人授权改用 UN Comtrade 作为替代来源，如实记录，不混用两套口径。

许可边界（UNSD Policy on use and re-dissemination / Re-dissemination of data）：
  - 数据版权归联合国，标注 "Source: UN Comtrade."；
  - 允许在少量表格 / 图表 / 可视化中发表有限量数据（教学、非商业，无需另行许可）；
  - 不得整体再分发原始数据集。
  因此本脚本只落盘 8 国 × 3 年的**汇总数值与请求元数据**，不落盘大批量原始记录。

复现：python code/fetch_trade_partners.py
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = DATA / "trade_scope_2026-11-09.json"

UA = ("Mozilla/5.0 (compatible; SZU-BigData-CourseProject/1.0; "
      "academic non-commercial course work)")
ENDPOINT = "https://comtradeapi.un.org/public/v1/preview/C/A/HS"

# 8 个评分目标市场 + World(0) 作分母
PARTNERS = {
    "0": ("世界（出口总额）", "WLD"),
    "842": ("美国", "USA"),
    "276": ("德国", "DEU"),
    "704": ("越南", "VNM"),
    "356": ("印度", "IND"),
    "076": ("巴西", "BRA"),
    "784": ("阿联酋", "ARE"),
    "484": ("墨西哥", "MEX"),
    "643": ("俄罗斯", "RUS"),
}
YEARS = ["2023", "2024", "2025"]
CODES = ",".join(PARTNERS.keys())


def http_get(url: str, tries: int = 4):
    """返回 (http_status, body)。429 限流按官方提示退避重试。"""
    for k in range(tries):
        r = subprocess.run(
            ["curl", "-sS", "-L", "--max-time", "35", "-A", UA,
             "-w", "\n__HTTP__%{http_code}", url],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        s = r.stdout or ""
        if "__HTTP__" in s:
            body, code = s.rsplit("__HTTP__", 1)
            body, code = body.strip(), code.strip()
        else:
            body, code = s.strip(), "000"
        if code == "200" and body:
            try:
                return code, json.loads(body)
            except json.JSONDecodeError:
                return code, {"_parse_error": body[:300]}
        if code == "429":
            time.sleep(2.0 + 1.5 * k)   # 官方提示 Rate limit, Try again in 1 seconds
            continue
        return code, {"_error": body[:300]}
    return "429", {"_error": "rate limit after retries"}


def query(year: str, partners: str) -> tuple[str, dict, str]:
    url = (f"{ENDPOINT}?reporterCode=156&period={year}&partnerCode={partners}"
           f"&cmdCode=TOTAL&flowCode=X&partner2Code=0&customsCode=C00"
           f"&motCode=0&maxRecords=50")
    code, body = http_get(url)
    return code, body, url


def main():
    fetch_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    raw_meta, years = [], {}

    for y in YEARS:
        code, body, url = query(y, CODES)
        rows = body.get("data") or []
        vals = {str(r["partnerCode"]).zfill(3): r.get("primaryValue")
                for r in rows if r.get("primaryValue") is not None}
        world = vals.get("000")
        partners = {}
        for c3, (zh, iso3) in PARTNERS.items():
            if c3 == "0":
                continue
            v = vals.get(c3)
            partners[iso3] = dict(
                name=zh, comtrade_code=c3,
                usd=(round(v, 0) if isinstance(v, (int, float)) else None),
                share_pct=(round(v / world * 100, 2)
                           if isinstance(v, (int, float)) and world else None),
            )
        years[y] = dict(world_usd=world, partners=partners)
        raw_meta.append(dict(year=y, http=code, url=url,
                             count=body.get("count"), error=body.get("error"),
                             returned_codes=sorted(vals.keys())))
        print(f"{y}: HTTP {code} · count={body.get('count')} · "
              f"world={world:,} · 返回伙伴 {sorted(vals.keys())}")
        time.sleep(2.0)

    # 印度单独逐年复查：preview 端点是否真的没有中国→印度 TOTAL 出口
    india_checks = []
    for y in YEARS:
        code, body, url = query(y, "356")
        india_checks.append(dict(year=y, http=code, count=body.get("count"),
                                 rows=len(body.get("data") or []), url=url))
        time.sleep(2.0)

    # 海关总署可达性留痕（不用于计算）
    customs_code, _, customs_url = None, None, "http://stats.customs.gov.cn/"
    r = subprocess.run(["curl", "-sS", "-L", "--max-time", "20", "-A", UA,
                        "-o", "/dev/null", "-w", "%{http_code}", customs_url],
                       capture_output=True, text=True)
    customs_code = (r.stdout or "").strip()

    latest = YEARS[-1]
    ly = years[latest]
    total8 = sum(p["usd"] or 0 for p in ly["partners"].values())
    covered = [i for i, p in ly["partners"].items() if p["usd"] is not None]
    missing = [i for i, p in ly["partners"].items() if p["usd"] is None]

    payload = dict(
        meta=dict(
            fetch_at=fetch_at,
            endpoint=ENDPOINT,
            source_citation="Source: UN Comtrade.",
            source_home="https://comtradeplus.un.org/",
            license_note=(
                "UN Comtrade 数据版权归联合国统计司（UNSD）。按其 Policy on use and "
                "re-dissemination 与 Re-dissemination of data：允许在少量表格 / 图表 / "
                "可视化中发表有限量数据（含教学、非商业用途，无需另行许可），须标注 "
                "'Source: UN Comtrade.'；不得整体再分发原始数据集。本文件只存 8 国 × 3 年"
                "汇总数值与请求元数据。"
            ),
            scope=("reporter=156 中国 / flow=X 出口 / cmd=TOTAL / HS(H6) / 年度 / "
                   "partner2=0 / customs=C00 / mot=0 / primaryValue=USD FOB"),
            caveats=[
                "海关总署 stats.customs.gov.cn 实测 HTTP " + customs_code +
                "（反爬），未取得数据；按本人授权改用 UN Comtrade 替代，不混用两套统计口径。",
                "UN Comtrade 公开预览端点单次只允许 1 个 period；多伙伴用逗号列表，逐年分开请求。",
                "API 返回 isReported=false / isAggregate=true，为 Comtrade 聚合口径，"
                "与中国海关直接上报口径可能不一致；仅用于选国的相对规模说明，"
                "不作为精确贸易统计对外引用。",
                "2025 年度值可能随各国报送继续修订；已同时保留 2023–2025 三年序列便于核对。",
                "中国→印度（partnerCode=356）在预览端点 2023/2024/2025 逐年返回 count=0，"
                "镜像口径（印度上报自中国进口）亦无数据；该国份额留空，不填造数字。",
            ],
            customs_probe=dict(url=customs_url, http=customs_code),
        ),
        years=years,
        india_checks=india_checks,
        raw_requests=raw_meta,
        summary=dict(
            latest_year=latest,
            world_usd=ly["world_usd"],
            covered=covered, missing=missing,
            covered_sum_usd=total8,
            covered_share_pct=(round(total8 / ly["world_usd"] * 100, 2)
                               if ly["world_usd"] else None),
        ),
    )
    DATA.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n写入 {OUT.relative_to(ROOT)}（{OUT.stat().st_size:,} bytes）")
    print(f"{latest} 中国出口总额 {ly['world_usd']:,.0f} USD；"
          f"可得 {len(covered)} 国合计 {total8:,.0f} USD，"
          f"占比 {payload['summary']['covered_share_pct']}%；缺失 {missing}")
    print("海关总署 HTTP:", customs_code)
    for ic in india_checks:
        print("印度复查", ic["year"], "HTTP", ic["http"], "count", ic["count"])


if __name__ == "__main__":
    sys.exit(main())
