"""Read-only availability probe for Big Data Analytics project 4 data sources.

Checks each source once with a low-frequency request and records HTTP status,
content type, key fields and a short sample. Failures are recorded verbatim.
A curl fallback handles sites whose legacy TLS is rejected by Python OpenSSL.
This script does not scrape content in bulk and does not fabricate results.
"""

import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "probe_results.json"

UA = (
    "Mozilla/5.0 (compatible; SZU-BigData-CourseProject/1.0; "
    "academic non-commercial data availability check)"
)
TIMEOUT = 20
MAX_BYTES = 500_000

GDELT_QUERY = urllib.parse.urlencode(
    {
        "query": '"export control" sourcelang:english',
        "mode": "artlist",
        "maxrecords": "5",
        "format": "json",
        "timespan": "7d",
    }
)

TARGETS = [
    {
        "id": "gdelt_doc_api",
        "name": "GDELT DOC 2.0 API (keyless JSON)",
        "url": "https://api.gdeltproject.org/api/v2/doc/doc?" + GDELT_QUERY,
        "method": "GET",
        "keywords": ["articles", "seendate", "title", "url"],
        "note": "Events/news feed, 15-minute update, no key required",
    },
    {
        "id": "wto_data_portal",
        "name": "WTO Data Portal",
        "url": "https://data.wto.org/",
        "method": "GET",
        "keywords": ["Tariff", "Anti-Dumping", "API"],
        "note": "Anti-dumping, countervailing, safeguards, ePing, tariff tracker",
    },
    {
        "id": "wto_datasets",
        "name": "WTO Data Portal goods datasets listing",
        "url": "https://data.wto.org/dataset/?res_format=XLSX&groups=goods",
        "method": "GET",
        "keywords": ["Anti-Dumping", "Safeguard", "ePing", "XLSX"],
        "note": "Check downloadable formats and dataset names",
    },
    {
        "id": "wto_api_portal",
        "name": "WTO API Developer Portal",
        "url": "https://apiportal.wto.org/",
        "method": "GET",
        "keywords": ["Timeseries API", "API key", "free"],
        "note": "Free registration API key required for Timeseries API",
    },
    {
        "id": "mofcom_trb",
        "name": "MOFCOM Trade Remedy Investigation Bureau",
        "url": "https://trb.mofcom.gov.cn/index.html",
        "method": "GET",
        "keywords": ["反倾销", "公告", "贸易救济"],
        "note": "Chinese-language regulatory announcements for text-to-score corpus",
    },
    {
        "id": "mofcom_notice",
        "name": "MOFCOM anti-dumping notice 2026 No.57",
        "url": "https://www.mofcom.gov.cn/zcfb/blgg/art/2026/art_c48f93af6ec74f43add0d9768bcf19b3.html",
        "method": "GET",
        "keywords": ["反倾销", "立案调查", "税则号"],
        "note": "Single notice page; check parseable text and HS codes",
    },
    {
        "id": "mofcom_fec",
        "name": "MOFCOM going-global public service platform",
        "url": "https://fec.mofcom.gov.cn/",
        "method": "GET",
        "keywords": ["国别", "指南", "对外投资"],
        "note": "Country guides candidate for contract/capital dimensions",
    },
    {
        "id": "opensanctions_license",
        "name": "OpenSanctions non-commercial license page",
        "url": "https://www.opensanctions.org/docs/commercial/exemption/",
        "method": "GET",
        "keywords": ["BY-NC", "non-commercial", "student project", "bulk"],
        "note": "Verify license terms for coursework use",
    },
    {
        "id": "opensanctions_bulk_head",
        "name": "OpenSanctions bulk data endpoint (HEAD only)",
        "url": "https://data.opensanctions.org/datasets/latest/default/entities.ftm.json",
        "method": "HEAD",
        "keywords": [],
        "note": "Bulk download availability; no content downloaded",
    },
    {
        "id": "worldbank_api",
        "name": "World Bank indicator API (channel check)",
        "url": "https://api.worldbank.org/v2/country/CHN/indicator/SP.POP.TOTL?format=json&per_page=3",
        "method": "GET",
        "keywords": ["indicator", "country", "date", "value", "lastupdated"],
        "note": "Keyless JSON API; verifies the channel works",
    },
    {
        "id": "worldbank_wgi_api",
        "name": "World Bank WGI Rule of Law via standard API",
        "url": "https://api.worldbank.org/v2/country/CHN/indicator/RL.EST?format=json",
        "method": "GET",
        "keywords": ["not found", "RL.EST"],
        "note": "Check whether WGI governance indicators are served by the standard API",
    },
    {
        "id": "worldbank_wgi_portal",
        "name": "World Bank WGI portal",
        "url": "https://info.worldbank.org/governance/wgi/",
        "method": "GET",
        "keywords": ["WGI", "governance", "download"],
        "note": "Official WGI Excel download entry; network reachability check",
    },
    {
        "id": "worldbank_lpi",
        "name": "World Bank Logistics Performance Index",
        "url": "https://lpi.worldbank.org/",
        "method": "GET",
        "keywords": ["Logistics", "LPI", "country"],
        "note": "Logistics/shipping dimension baseline candidate",
    },
    {
        "id": "course_code",
        "name": "Course samples and code page",
        "url": "https://elysium4eva.github.io/bigdata/code.html",
        "method": "GET",
        "keywords": ["Python", "l10_02_tfidf_baseline", "l4_08_geo_maps"],
        "note": "Confirm reusable course sample scripts",
    },
    {
        "id": "course_world_map",
        "name": "Course world choropleth sample HTML",
        "url": "https://elysium4eva.github.io/bigdata/figures/lecture04/interactive/map_world_choropleth.html",
        "method": "GET",
        "keywords": ["plotly", "choropleth", "geojson"],
        "note": "Check whether the sample map file is directly accessible",
    },
]


def decode(raw, content_type):
    match = re.search(r"charset=([\w-]+)", content_type or "", re.I)
    encodings = [match.group(1)] if match else []
    encodings += ["utf-8", "gb18030"]
    for enc in encodings:
        try:
            return raw.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return raw.decode("utf-8", errors="replace")


def curl_fetch(url):
    fd, tmp = tempfile.mkstemp(prefix="wbprobe_", suffix=".bin")
    os.close(fd)
    try:
        cmd = [
            "curl", "-sS", "-L", "--max-time", "25",
            "-A", UA, "-o", tmp,
            "-w", "%{http_code}|%{content_type}|%{size_download}",
            url,
        ]
        done = subprocess.run(cmd, capture_output=True, text=True, timeout=35)
        meta = (done.stdout or "").strip().split("|")
        status = int(meta[0]) if meta and meta[0].isdigit() else None
        ctype = meta[1] if len(meta) > 1 else ""
        raw = Path(tmp).read_bytes()[:MAX_BYTES]
        return status, ctype, raw, (done.stderr or "").strip()[:200]
    except Exception as exc:
        return None, "", b"", type(exc).__name__ + ": " + str(exc)
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass


def analyze(rec, raw, content_type, target):
    if not raw:
        rec["head_only"] = True
        return
    text = decode(raw, content_type)
    flat = re.sub(r"\s+", " ", text)
    rec["text_sample"] = flat[:400]
    rec["bytes_read"] = len(raw)
    title = re.search(r"<title[^>]*>(.*?)</title>", text, re.I | re.S)
    if title:
        rec["page_title"] = re.sub(r"\s+", " ", title.group(1)).strip()[:200]
    rec["keyword_hits"] = [kw for kw in target["keywords"] if kw.lower() in flat.lower()]

    try:
        parsed = json.loads(text)
        rec["json_type"] = type(parsed).__name__
        if isinstance(parsed, dict):
            rec["json_top_keys"] = list(parsed.keys())[:20]
            arts = parsed.get("articles")
            if isinstance(arts, list):
                rec["article_count"] = len(arts)
                if arts and isinstance(arts[0], dict):
                    rec["first_article_keys"] = list(arts[0].keys())
                    rec["first_article_title"] = str(arts[0].get("title", ""))[:200]
                    rec["first_article_seendate"] = str(arts[0].get("seendate", ""))
        elif isinstance(parsed, list):
            rec["json_length"] = len(parsed)
            if parsed and isinstance(parsed[0], dict):
                rec["json_first_keys"] = list(parsed[0].keys())[:20]
                if "lastupdated" in parsed[0]:
                    rec["api_lastupdated"] = parsed[0].get("lastupdated")
            if len(parsed) > 1 and isinstance(parsed[1], list) and parsed[1]:
                rec["json_record_keys"] = list(parsed[1][0].keys())
                rec["json_record_sample"] = {
                    k: parsed[1][0].get(k)
                    for k in ("date", "value", "indicator", "country")
                }
    except (ValueError, TypeError):
        rec["json_type"] = "not_json_or_truncated"


def probe(target):
    rec = {
        "id": target["id"],
        "name": target["name"],
        "url": target["url"],
        "method": target["method"],
        "note": target["note"],
        "checked_at": datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    req = urllib.request.Request(
        target["url"],
        method=target["method"],
        headers={
            "User-Agent": UA,
            "Accept": "application/json, text/html, */*",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        },
    )
    started = time.perf_counter()
    raw = b""
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            raw = resp.read(MAX_BYTES) if target["method"] == "GET" else b""
            rec["http_status"] = resp.status
            rec["content_type"] = resp.headers.get("Content-Type", "")
            rec["content_length"] = resp.headers.get("Content-Length", "")
            rec["last_modified"] = resp.headers.get("Last-Modified", "")
            rec["final_url"] = resp.geturl()
            rec["transport"] = "urllib"
    except urllib.error.HTTPError as exc:
        rec["http_status"] = exc.code
        rec["primary_transport_error"] = "HTTPError: " + str(exc.reason)
        rec["transport"] = "curl-fallback"
    except Exception as exc:
        rec["http_status"] = None
        rec["primary_transport_error"] = type(exc).__name__ + ": " + str(exc)
        rec["transport"] = "curl-fallback"

    if rec["transport"] == "curl-fallback" and target["method"] == "GET":
        status, ctype, raw, err = curl_fetch(target["url"])
        rec["http_status"] = status
        rec["content_type"] = ctype
        rec["curl_stderr"] = err
        if status != 200:
            rec["error"] = rec["primary_transport_error"] or "curl fallback did not return 200"

    rec["elapsed_ms"] = round((time.perf_counter() - started) * 1000)
    if target["method"] == "GET":
        analyze(rec, raw, rec.get("content_type", ""), target)
    else:
        rec["head_only"] = True
    return rec


def main():
    results = []
    with ThreadPoolExecutor(max_workers=5) as pool:
        futures = {pool.submit(probe, t): t for t in TARGETS}
        for future in as_completed(futures):
            results.append(future.result())
    results.sort(key=lambda r: r["id"])
    payload = {
        "probe_run_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "purpose": "Read-only data availability check for course project 4",
        "total": len(results),
        "ok_count": sum(1 for r in results if r.get("http_status") == 200),
        "results": results,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    print("id | status | transport | ms | keywords | note")
    for r in results:
        kws = next(t["keywords"] for t in TARGETS if t["id"] == r["id"])
        print(
            f"{r['id']} | {r.get('http_status')} | {r.get('transport')} | "
            f"{r.get('elapsed_ms')} | {len(r.get('keyword_hits', []))}/{len(kws)} | "
            f"{r.get('error', '')[:50]}"
        )
    print(f"\nOK {payload['ok_count']}/{payload['total']} -> {OUT}")


if __name__ == "__main__":
    main()
