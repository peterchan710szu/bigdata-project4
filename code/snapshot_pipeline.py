# -*- coding: utf-8 -*-
"""
阶段 2 · 时间戳快照 + 变更 diff + 历史重放证据

做三件事，全部基于真实抓取结果，不制造任何伪变更：
1. 把最新 risk_sources_<date>.json 压平成可比对的 key→value 视图，
   带 UTC 时间戳落盘到 data/snapshots/。
2. 与上一份快照逐键比对，输出新增 / 删除 / 数值变化，写 change_log.json
   与人可读的 CHANGELOG.md。首跑只建立基线。
3. 历史重放（replay）：用同一批真实数据里已存在的时间维度，重建「数据变了 →
   分数变了」的证据：
   - 商务部公告按发布日期累积并结构化（v2.0），展示某日新增公告带来的贸易合规指数与分数变化；
   - World Bank 年度序列，展示同一指标不同年份的分数变化；
   - OpenSanctions 官方 delta 的 ADD/DEL/MOD 计数。
   输出 replay_evidence.json 供 build_ledger.py 生成「60 自动更新证据」工作表。

复现：先 python code/fetch_risk_sources.py，再 python code/snapshot_pipeline.py
依赖：仅 Python 标准库。
"""
from __future__ import annotations

import datetime as dt
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import scoring_model as sm  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
SNAP = DATA / "snapshots"
SNAP.mkdir(parents=True, exist_ok=True)


def latest_source() -> tuple[dict, Path]:
    files = sorted(DATA.glob("risk_sources_*.json"))
    if not files:
        raise SystemExit("未找到 data/risk_sources_*.json，请先运行 fetch_risk_sources.py")
    return json.loads(files[-1].read_text(encoding="utf-8")), files[-1]


def flatten(src: dict) -> dict:
    """压平成可逐键 diff 的字典；值统一为 str/float/int"""
    flat = {
        "meta/source_file": src.get("source_name", ""),
        "meta/fetched_at": src.get("fetched_at", ""),
        "meta/wb_lastupdated": src["worldbank"].get("lastupdated") or "",
        "meta/os_run_time": src["opensanctions"].get("run_time") or "",
        "meta/mofcom_page_make_time": src["mofcom"].get("page_make_time") or "",
        "meta/mofcom_bytes": src["mofcom"].get("bytes") or 0,
        "meta/mofcom_announcement_count": src["mofcom"].get("announcement_count") or 0,
    }
    for r in src["worldbank"].get("latest", []):
        flat[f"wb/{r['indicator']}/{r['iso3']}"] = r["value"]
    for iso3, agg in src["opensanctions"].get("country_targets", {}).items():
        flat[f"os/targets/{iso3}"] = agg.get("total", 0)
    for d in src["opensanctions"].get("datasets", []):
        flat[f"os/version/{d['name']}"] = d.get("version", "")
        flat[f"os/last_change/{d['name']}"] = d.get("last_change") or ""
    delta = src["opensanctions"].get("delta", {})
    if delta:
        flat["os/delta/version"] = delta.get("version", "")
        for k, v in (delta.get("operation_counts") or {}).items():
            flat[f"os/delta/op/{k}"] = v
    for k, v in (src["mofcom"].get("keyword_hits") or {}).items():
        flat[f"mofcom/keyword/{k}"] = v
    for k, v in (src["mofcom"].get("country_hits") or {}).items():
        flat[f"mofcom/hit/{k}"] = v
    # v2.0：Chinn-Ito 资本账户开放度（年度；数值变化才是业务数据变化）
    for iso3, rec in (src.get("kaopen") or {}).get("latest", {}).items():
        flat[f"kaopen/value/{iso3}"] = rec["value"]
    for a in src["mofcom"].get("announcements", []):
        # 只存编号/日期/标题，不含个人信息
        flat[f"mofcom/announcement/{a['key']}"] = f"{a.get('date','')}|{a.get('title','')}"
    return flat


def diff_flat(old: dict, new: dict) -> dict:
    added = {k: new[k] for k in new.keys() - old.keys()}
    removed = {k: old[k] for k in old.keys() - new.keys()}
    changed = {}
    for k in old.keys() & new.keys():
        if old[k] != new[k]:
            changed[k] = {"old": old[k], "new": new[k]}
    return {"added": added, "removed": removed, "changed": changed}


JUMP_MIN_INDEX = 5.0   # 跳变案例只在累计指数达到一定规模后选取，排除样本极少的早期日期


def replay(src: dict) -> dict:
    """用真实数据里已有的时间维度重建「更新 → 分数变化」证据"""
    countries = [(c["name_zh"], c["iso3"]) for c in src["countries"]]
    anns = [a for a in src["mofcom"].get("announcements", []) if a.get("date")]
    anns.sort(key=lambda a: (a["date"], a["key"]))

    # ① 公告按日累积（v2.0：先结构化，再按「类型 × 阶段 × 方向 × 时间衰减」加权求和）
    countries = [(c["name_zh"], c["iso3"]) for c in src["countries"]]
    iso_list = [i for _n, i in countries]
    anns = [a for a in src["mofcom"].get("announcements", []) if a.get("date")]
    daily, jump_example = [], None
    dates = sorted({a["date"] for a in anns})
    prev_scores, prev_comparable = None, False
    for d in dates:
        todays = [a for a in anns if a["date"] == d]
        upto = [a for a in anns if a["date"] <= d]
        idx, _evs = sm.trade_index(upto, iso_list, asof=d)
        tv = {n: sm.transform(idx[i], "log1p") for n, i in countries}
        lo, hi = min(tv.values()), max(tv.values())
        # 各国指数完全相同（如早期都为 0）时 0-100 相对分无法比较，记 0 分参与逐日比较，并如实标注
        scores = ({n: (sm.normalize(tv[n], lo, hi, "正向")[1] if hi > lo else 0.0) for n in tv}
                  if tv else {})
        flat_day = bool(tv) and hi == lo
        deltas = ({n: round(scores[n] - prev_scores[n], 1) for n, _ in countries}
                  if prev_scores else {})
        magnitude = max((abs(v) for v in deltas.values()), default=0.0)
        index_total = sum(idx.values())
        # 只在「当日与上一日都可比较」且累计指数达到一定规模后，才把当日作为「分数跳变案例」
        if (magnitude > 0 and index_total >= JUMP_MIN_INDEX and prev_comparable and not flat_day
                and (jump_example is None or magnitude > jump_example["max_delta"])):
            jump_example = {
                "date": d, "new_announcements": len(todays),
                "announcements_so_far": len(upto),
                "index_so_far": round(index_total, 3),
                "new_titles": [a["title"][:60] for a in todays[:4]],
                "new_keys": [a["key"] for a in todays[:4]],
                "score_delta": deltas, "scores": scores,
                "index": {k: round(v, 3) for k, v in idx.items()},
                "max_delta": round(magnitude, 1),
                "note": "真实公告按日累积并结构化加权后该日分数发生变化，非模拟数据；已排除各国指数相同的不可比较日期与累计指数不足 5 的样本较少日期",
            }
        daily.append({
            "date": d, "new_announcements": len(todays),
            "new_titles": [a["title"][:60] for a in todays[:4]],
            "cumulative_index": {k: round(v, 3) for k, v in idx.items()},
            "scores": scores,
            "score_delta_vs_prev": deltas,
            "index_total": round(index_total, 3),
            "comparable": not flat_day,
            "note": ("当日各国累计指数相同，0-100 相对分无法比较，记 0 分；" if flat_day else "")
                    + "公告结构化后按类型 × 阶段 × 方向 × 时间衰减加权求和，再取对数归一化；仅演示数据更新 → 分数跳变，非业务结论",
        })
        prev_scores = scores
        prev_comparable = not flat_day

    # ② World Bank 年度序列重放：选合同法务的法治指数（v2.0），取 3 个有代表性的年份
    wb_ind, wb_dir = "GOV_WGI_RL.EST", "负向"
    series = src["worldbank"]["series"].get(wb_ind, {})
    years = ["2015", "2020", "2025"]
    wb_replay = []
    for y in years:
        vals = {i: series.get(i, {}).get(y) for _n, i in countries}
        present = [v for v in vals.values() if v is not None]
        lo, hi = (min(present), max(present)) if present else (None, None)
        for _n, i in countries:
            v = vals.get(i)
            if v is None:
                continue
            wb_replay.append({
                "year": y, "iso3": i, "indicator": wb_ind,
                "value": v, "min_in_year": lo, "max_in_year": hi,
                "score": sm.normalize(v, lo, hi, wb_dir)[1],
            })

    # 用真实公告的两个相邻日期切片做一次 diff，验证变更检测能捕获新增公告
    diff_demo = {}
    if len(daily) >= 2:
        prev_day, last_day = daily[-2], daily[-1]
        keys_prev = {f"mofcom/announcement/{a['key']}" for a in anns if a["date"] <= prev_day["date"]}
        keys_last = {f"mofcom/announcement/{a['key']}" for a in anns if a["date"] <= last_day["date"]}
        diff_demo = {
            "from_date": prev_day["date"], "to_date": last_day["date"],
            "added_keys": sorted(keys_last - keys_prev),
            "added_count": len(keys_last - keys_prev),
            "note": "用同一批真实公告的两个日期切片构造，属历史重放验证；不是实时抓到的新变更。",
        }

    return {
        "generated_at": src.get("fetched_at"),
        "announcement_replay": daily[-12:],  # 最近 12 个有公告的日期
        "announcement_replay_total_days": len(daily),
        "announcement_diff_demo": diff_demo,
        "score_jump_example": jump_example,
        "worldbank_year_replay": wb_replay,
        "opensanctions_delta": src["opensanctions"].get("delta", {}),
        "method_note": "重放使用同一批真实抓取数据里已存在的日期/年份，不模拟、不伪造新数据；分数按台账 v2.0 同一口径计算（公告结构化加权 + 取对数归一化）。",
    }


def render_changelog(snap_file: Path, prev_file: Path | None, d: dict, rep: dict) -> str:
    lines = [
        "# 数据变更日志 CHANGELOG",
        "",
        f"- 本次快照：`{snap_file.name}`",
        f"- 对比基线：`{prev_file.name}`" if prev_file else "- 对比基线：**无（本次为首次基线）**",
        f"- 快照键总数：{d['key_count']}",
        "",
        "## 1. 与上一份快照的差异",
        "",
    ]
    if prev_file is None:
        lines.append("首跑只建立基线，尚无可对比的历史快照；再次运行本脚本即可产出逐键 diff。")
    else:
        ch = d["diff"]
        # 区分「版本号 / 抓取时间」类元数据变化与真正的业务数据变化，
        # 避免每日都变的时间戳被读成「风险数据每天都在变」。
        def is_meta(k: str) -> bool:
            return k.startswith("meta/") or k.startswith("os/version/")

        changed = ch["changed"]
        n_meta = sum(1 for k in changed if is_meta(k))
        n_real = len(changed) - n_meta
        n_real += len(ch["added"]) + len(ch["removed"])
        lines += [
            f"新增键 **{len(ch['added'])}** 个 / 删除键 **{len(ch['removed'])}** 个 / "
            f"数值变化 **{len(changed)}** 个（其中版本号、抓取时间等元数据 **{n_meta}** 个，"
            f"业务数据 **{n_real}** 个）。",
            "",
        ]
        if n_real == 0:
            lines += [
                "本次上游业务数据无实质变化；每日快照用于留存管道持续运行的记录，不代表风险分数发生变动。",
                "",
            ]
        for label, key in (("新增", "added"), ("删除", "removed"), ("变化", "changed")):
            items = ch[key]
            if not items:
                continue
            lines += [f"### {label}（{len(items)}）", "", "| 键 | 旧值 | 新值 |", "|---|---|---|"]
            for k, v in list(items.items())[:20]:
                if key == "changed":
                    lines.append(f"| `{k}` | {str(v['old'])[:60]} | {str(v['new'])[:60]} |")
                else:
                    lines.append(f"| `{k}` | — | {str(v)[:60]} |")
            if len(items) > 20:
                lines.append(f"| … 另有 {len(items) - 20} 项 | | |")
            lines.append("")
        if not any(ch[k] for k in ("added", "removed", "changed")):
            lines.append("两次快照完全一致（上游数据在此期间未变化）。这是正常结果，不伪造变更。")

    lines += ["", "## 2. 上游数据确实在更新的证据（真实，非模拟）", ""]
    delta = rep.get("opensanctions_delta") or {}
    if delta:
        ops = delta.get("operation_counts") or {}
        lines += [
            f"- **OpenSanctions 官方增量文件**：数据集 `{delta.get('dataset')}` 版本 `{delta.get('version')}`，"
            f"逐条操作 {ops}（ADD/DEL/MOD），格式为 {delta.get('format')}。"
            "仅保留聚合计数，未落盘实体标识或姓名。",
        ]
    ann = rep.get("announcement_replay") or []
    if ann:
        newest = ann[-1]
        lines += [
            f"- **商务部公告按日重放**：共 {rep.get('announcement_replay_total_days')} 个有公告的日期；"
            f"最近一日 {newest['date']} 新增 {newest['new_announcements']} 条公告。",
        ]
        # 分数为何变 / 不变：按当日重放结果如实生成，不写死某一日的公告编号
        deltas = newest.get("score_delta_vs_prev") or {}
        if not deltas:
            lines.append("- 公告日期仅 1 天，暂无相邻日期可比的分数变化。")
        elif any(v for v in deltas.values()):
            lines.append(f"- 最近一日新增公告后分数变化：{deltas}。")
        else:
            if newest.get("comparable") is False:
                reason = "当日各国累计指数相同，相对分无法比较"
            else:
                reason = "当日公告不涉及 8 个目标市场，或加权后各国相对排序未变"
            lines.append(
                f"- 如实记录：{newest['date']} 新增 {newest['new_announcements']} 条公告后 8 国分数未变化，"
                f"原因是{reason}。这说明并非每次上游更新都会触发分数变动，是稳健性观察而非缺陷。"
            )
        lines.append(
            "- 已知局限：公告只来自商务部贸易救济局首页样本，早期日期样本少；新增公告会改变本批 8 国的相对位置；分数是 8 国之间的相对分，因时间衰减，没有新增公告的日期各国分数也会小幅变化。",
        )
    jump = rep.get("score_jump_example") or {}
    if jump:
        lines += [
            "",
            "### 真实的分数跳变案例（公告按日累积重放）",
            "",
            f"{jump['date']} 新增 {jump['new_announcements']} 条公告后，最大分数变化 **{jump['max_delta']} 分**；"
            f"各国变化 {jump['score_delta']}。",
            "",
            f"当日新增公告标题（截取）：{jump['new_titles'][:2]}",
            "",
            f"> {jump['note']}；分数按台账同一归一化口径计算。",
        ]
    demo = rep.get("announcement_diff_demo") or {}
    if demo:
        lines += [
            "",
            "### 变更检测（历史重放）",
            "",
            f"把真实公告切成「截至 {demo['from_date']}」与「截至 {demo['to_date']}」两份视图做 diff，"
            f"检出 **新增 {demo['added_count']} 个公告键**：",
            "",
        ]
        lines += [f"- `{k}`" for k in demo["added_keys"][:10]] or ["- （无新增）"]
        lines += ["", f"> {demo['note']}", ""]
    lines += [
        "- **World Bank 年度序列**：法治指数 `GOV_WGI_RL.EST` 在 2015 / 2020 / 2025 三个年份的 8 国数值与对应分数见 `replay_evidence.json`，同一国家分数随年份变化，证明「数据更新 → 分数更新」链路可跑通。",
        "",
        "> 说明：以上重放使用同一批真实抓取数据中已存在的日期与年份，不模拟、不伪造新数据；归一化口径与台账一致。",
        "",
        "## 3. 复现",
        "",
        "```bash",
        "python code/fetch_risk_sources.py",
        "python code/snapshot_pipeline.py",
        "```",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    src, src_path = latest_source()
    src["source_name"] = src_path.name
    flat = flatten(src)
    now = dt.datetime.now(dt.timezone.utc)
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    snap_file = SNAP / f"{stamp}.json"

    previous = sorted(SNAP.glob("*.json"))
    prev_file = previous[-1] if previous else None
    prev = json.loads(prev_file.read_text(encoding="utf-8")) if prev_file else None
    prev_flat = prev.get("flat", {}) if prev else None

    snapshot = {
        "created_at": now.isoformat(),
        "source_file": src_path.name,
        "source_fetched_at": src.get("fetched_at"),
        "key_count": len(flat),
        "flat": flat,
    }
    snap_file.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")

    d = {"key_count": len(flat), "diff": diff_flat(prev_flat, flat) if prev_flat is not None else None}
    rep = replay(src)
    (DATA / "replay_evidence.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")

    change_log = {
        "created_at": now.isoformat(), "snapshot": snap_file.name,
        "baseline": prev_file.name if prev_file else None,
        "key_count": len(flat), "diff": d["diff"],
        "replay_summary": {
            "announcement_days": rep["announcement_replay_total_days"],
            "opensanctions_delta": rep["opensanctions_delta"].get("operation_counts", {}),
        },
    }
    (DATA / "change_log.json").write_text(json.dumps(change_log, ensure_ascii=False, indent=2), encoding="utf-8")
    (DATA / "CHANGELOG.md").write_text(render_changelog(snap_file, prev_file, d, rep), encoding="utf-8")

    if prev_file:
        ch = d["diff"]
        print(f"快照 {snap_file.name}；对比 {prev_file.name}："
              f"新增 {len(ch['added'])} / 删除 {len(ch['removed'])} / 变化 {len(ch['changed'])}")
    else:
        print(f"首跑建立基线快照 {snap_file.name}（{len(flat)} 个键）")
    print(f"公告重放 {rep['announcement_replay_total_days']} 个日期；"
          f"World Bank 年度重放 {len(rep['worldbank_year_replay'])} 行；"
          f"OpenSanctions delta {rep['opensanctions_delta'].get('operation_counts', {})}")
    print("输出：data/change_log.json、data/CHANGELOG.md、data/replay_evidence.json")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
