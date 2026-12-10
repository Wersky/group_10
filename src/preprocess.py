# -*- coding: utf-8 -*-
"""
成员一 · 数据清洗与统一数据集构建
=====================================
输入：data/raw/  （作者静态数据：json/、feeds/、chart_type.json、categories.json 等）
输出：data/processed/channels.csv、charts.csv
      results/reproduction/data_quality.json  （清洗质量记录，供报告引用）

设计要点：
1. 原始文件只读，所有清洗结果另存（按分工文档要求）
2. 解析失败、缺失、重复三类问题全部计数并落盘，不静默丢弃
3. 频道编号统一为整数并作为关联键；图表编号按「序号+频道」生成，稳定可追溯
4. 语言判定：优先用 json 里的 language 字段（作者已用 langdetect 标注）
"""
from __future__ import annotations

import csv
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
RAW = BASE / "data" / "raw"
OUT = BASE / "data" / "processed"
RES = BASE / "results" / "reproduction"

# ---------------------------------------------------------------- 工具


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def parse_json_tolerant(text: str):
    """作者抓取的 json 有系统性截断："tags": ],   —— 修复后 99.7% 可解析。

    返回 (obj, status)，status ∈ {ok, repaired, failed}
    """
    try:
        return json.loads(text), "ok"
    except Exception:
        pass
    # 已知损坏模式：空数组被截成 "],"
    fixed = re.sub(r'"tags"\s*:\s*\]', '"tags": []', text)
    fixed = re.sub(r'"(statuses|gauges|gauges2|maps|comments|matlabs)"\s*:\s*\]',
                   r'"\1": []', fixed)
    try:
        return json.loads(fixed, strict=False), "repaired"
    except Exception:
        return None, "failed"


def to_int(x):
    try:
        return int(str(x).strip())
    except (TypeError, ValueError):
        return None


def parse_chart_url(url: str) -> dict:
    """从图表链接提取类型、字段线索与**真实图表号**。

    ThingSpeak 图表链接形如 /channels/<id>/charts/<n>?type=line&...
    注意 charts/<n> 的 n 是图表在频道内的编号，**不等于**该链接在 charts 列表中的位置
    （实测 17% 的链接两者不一致），因此单独存为 chart_no。
    """
    info = {"chart_type": None, "field_hint": None, "chart_no": None}
    if not isinstance(url, str):
        return info

    m = re.search(r"/charts/(\d+)", url)
    if m:
        info["chart_no"] = int(m.group(1))

    m = re.search(r"[?&]type=([a-zA-Z_]+)", url)
    if m:
        info["chart_type"] = m.group(1).lower()

    # 部分链接带 yaxis/title，可作字段名的弱线索（成员二会用到）
    m = re.search(r"[?&]yaxis=([^&]+)", url)
    if m:
        info["field_hint"] = m.group(1).replace("+", " ").strip()
    return info


# ---------------------------------------------------------------- 主流程


def load_chart_types() -> tuple[Counter, dict]:
    """chart_type.json 是全量图表的权威分类结果（作者已解析）。"""
    path = RAW / "chart_type.json"
    counter = Counter()
    per_channel = {}
    if not path.exists():
        return counter, per_channel
    obj = json.loads(read_text(path))
    for row in obj:
        cid = to_int(row.get("channel_num"))
        t = (row.get("plot") or "unknown").strip().lower()
        if cid is None:
            continue
        counter[t] += 1
        per_channel.setdefault(cid, []).append(t)
    return counter, per_channel


def load_categories() -> dict:
    """categories.json 是作者人工标注的应用类别（仅英语描述频道）。"""
    path = RAW / "categories.json"
    out = {}
    if not path.exists():
        return out
    obj = json.loads(read_text(path))
    for row in obj:
        cid = to_int(row.get("channel_num"))
        t = (row.get("type") or "unknown").strip().lower()
        if cid is not None:
            out[cid] = t
    return out


def check_raw_data() -> list[str]:
    """检查 data/raw/ 关键输入是否齐全，返回缺失项列表。

    原始数据约 144MB，不入版本库；缺少时必须在写任何输出前中止，
    否则会静默产出空表并覆盖仓库里已提交的 CSV。
    """
    required_files = ["chart_type.json", "categories.json", "all_charts.txt"]
    required_dirs = ["json", "feeds"]
    missing = [f for f in required_files if not (RAW / f).exists()]
    missing += [d + "/" for d in required_dirs if not (RAW / d).is_dir() or
                not any((RAW / d).iterdir())]
    return missing


def main():
    missing = check_raw_data()
    if missing:
        print("=" * 70, file=sys.stderr)
        print("[错误] data/raw/ 缺少必要输入，已中止，未写入任何文件：", file=sys.stderr)
        for m in missing:
            print(f"         - {m}", file=sys.stderr)
        print("", file=sys.stderr)
        print("原始数据体积约 144MB，未纳入版本库。请先按 README.md「数据获取」一节拉取：", file=sys.stderr)
        print("  git clone --depth 1 https://github.com/lab11/thingspeak-scraper.git _repo", file=sys.stderr)
        print("  cd _repo && git config core.longpaths true && git checkout -f HEAD -- .", file=sys.stderr)
        print("  然后把 json/ feeds/ applications/ categories/ 等复制到 data/raw/", file=sys.stderr)
        print("=" * 70, file=sys.stderr)
        sys.exit(1)

    OUT.mkdir(parents=True, exist_ok=True)
    RES.mkdir(parents=True, exist_ok=True)

    chart_counter, charts_per_channel = load_chart_types()
    categories = load_categories()

    # ---------- 1. 解析 json/ 频道元数据 ----------
    json_dir = RAW / "json"
    files = sorted(json_dir.glob("*.json"))
    print(f"[1] json/ 共 {len(files)} 个文件")

    status_counter = Counter()
    channels = {}          # cid -> dict
    dup_counter = Counter()

    for f in files:
        cid = to_int(f.stem)
        if cid is None:
            status_counter["bad_filename"] += 1
            continue
        obj, status = parse_json_tolerant(read_text(f))
        status_counter[status] += 1
        if obj is None:
            continue
        if cid in channels:
            dup_counter[cid] += 1
            continue

        charts = obj.get("charts") or []
        if not isinstance(charts, list):
            charts = []

        channels[cid] = {
            "channel_id": cid,
            "name": (obj.get("name") or "").strip(),
            "author": (obj.get("author") or "").strip(),
            "language": (obj.get("language") or "").strip().lower(),
            "description": (obj.get("disc") or "").strip(),
            "has_description": int(bool((obj.get("disc") or "").strip())),
            "category": categories.get(cid, "unlabeled"),
            "chart_count_json": len(charts),
            "chart_count_author": len(charts_per_channel.get(cid, [])),
            "charts_raw": charts,
            "url": obj.get("url") or "",
        }

    print(f"    解析状态: {dict(status_counter)}")
    print(f"    频道数(去重后): {len(channels)} | 重复编号: {len(dup_counter)}")

    # ---------- 2. 用 feeds/ 补齐时间与字段信息 ----------
    feeds_dir = RAW / "feeds"
    feed_files = sorted(feeds_dir.glob("*.json"))
    print(f"[2] feeds/ 共 {len(feed_files)} 个文件")

    feed_status = Counter()
    enriched = 0
    for f in feed_files:
        cid = to_int(f.stem)
        if cid is None:
            feed_status["bad_filename"] += 1
            continue
        try:
            obj = json.loads(read_text(f))
        except Exception:
            feed_status["failed"] += 1
            continue
        feed_status["ok"] += 1

        ch = obj.get("channel") or {}
        row = channels.get(cid)
        if row is None:
            # json/ 缺失但有 feeds/，仍纳入数据集（信息更少）
            row = {
                "channel_id": cid, "name": (ch.get("name") or "").strip(),
                "author": "", "language": "", "description": (ch.get("description") or "").strip(),
                "has_description": int(bool((ch.get("description") or "").strip())),
                "category": categories.get(cid, "unlabeled"),
                "chart_count_json": 0, "chart_count_author": len(charts_per_channel.get(cid, [])),
                "charts_raw": [], "url": "",
            }
            channels[cid] = row
        row["created_at"] = ch.get("created_at") or ""
        row["updated_at"] = ch.get("updated_at") or ""
        row["latitude"] = ch.get("latitude") or ""
        row["longitude"] = ch.get("longitude") or ""
        # 有效字段数：field1..field8 中非空的数量
        nfield = 0
        field_names = []
        for i in range(1, 9):
            v = (ch.get(f"field{i}") or "").strip()
            if v:
                nfield += 1
                field_names.append(v)
        row["field_count"] = nfield
        row["field_names"] = "|".join(field_names)
        row["feed_entries"] = len(obj.get("feeds") or [])
        enriched += 1

    print(f"    feeds 解析: {dict(feed_status)} | 补齐 {enriched} 条")

    # ---------- 3. 生成 channels.csv ----------
    ch_fields = ["channel_id", "name", "author", "language", "category",
                 "has_description", "description", "field_count", "field_names",
                 "chart_count", "created_at", "updated_at",
                 "latitude", "longitude", "feed_entries", "url"]
    rows = []
    for cid, r in channels.items():
        # 图表数优先用作者解析结果（与论文口径一致），缺失时退回 json 内链接数
        n_chart = r.get("chart_count_author") or r.get("chart_count_json") or 0
        rows.append({**r, "chart_count": n_chart})
    rows.sort(key=lambda x: x["channel_id"])

    with (OUT / "channels.csv").open("w", newline="", encoding="utf-8") as fp:
        w = csv.DictWriter(fp, fieldnames=ch_fields, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in ch_fields})
    print(f"[3] channels.csv: {len(rows)} 行")

    # ---------- 4. 生成 charts.csv ----------
    rows_with_charts = [r for r in rows if r.get("charts_raw")]
    chart_rows = []
    seq = 0
    for r in rows_with_charts:
        for i, url in enumerate(r["charts_raw"], 1):
            seq += 1
            info = parse_chart_url(url)
            chart_rows.append({
                "chart_id": f"{r['channel_id']}-{i}",
                "channel_id": r["channel_id"],
                "seq_in_channel": i,
                "chart_no": info["chart_no"] if info["chart_no"] is not None else "",
                "chart_type": info["chart_type"] or "",
                "field_hint": info["field_hint"] or "",
                "chart_url": url,
            })

    # 作者解析出的图表类型作为权威补全（按频道内序号对齐）
    for cr in chart_rows:
        types = charts_per_channel.get(cr["channel_id"], [])
        if cr["seq_in_channel"] <= len(types) and not cr["chart_type"]:
            cr["chart_type"] = types[cr["seq_in_channel"] - 1]

    with (OUT / "charts.csv").open("w", newline="", encoding="utf-8") as fp:
        w = csv.DictWriter(fp, fieldnames=["chart_id", "channel_id", "seq_in_channel",
                                           "chart_no", "chart_type", "field_hint",
                                           "chart_url"])
        w.writeheader()
        w.writerows(chart_rows)
    print(f"[4] charts.csv: {len(chart_rows)} 行")

    # ---------- 5. 数据质量记录 ----------
    lang_counter = Counter(r.get("language") or "None" for r in rows)
    cat_counter = Counter(r.get("category") or "unlabeled" for r in rows)
    quality = {
        "generated_from": str(RAW),
        "json_files": len(files),
        "json_parse_status": dict(status_counter),
        "json_parse_ok_rate": round(
            (status_counter["ok"] + status_counter["repaired"]) / max(len(files), 1), 4),
        "feeds_files": len(feed_files),
        "feeds_parse_status": dict(feed_status),
        "channels_total": len(rows),
        "channels_with_feeds": enriched,
        "duplicate_channel_ids": len(dup_counter),
        "channels_missing_created_at": sum(1 for r in rows if not r.get("created_at")),
        "channels_missing_description": sum(1 for r in rows if not r.get("has_description")),
        "channels_zero_field": sum(1 for r in rows if not r.get("field_count")),
        "charts_total_author": sum(chart_counter.values()),
        "charts_total_from_links": len(chart_rows),
        "chart_type_distribution_author": dict(
            chart_counter.most_common()),
        "language_distribution": dict(lang_counter.most_common()),
        "language_none_rate": round(lang_counter.get("None", 0) / max(len(rows), 1), 4),
        "category_distribution": dict(cat_counter.most_common()),
        "english_channels": lang_counter.get("en", 0),
        "english_ratio": round(lang_counter.get("en", 0) / max(len(rows), 1), 4),
    }
    (RES / "data_quality.json").write_text(
        json.dumps(quality, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[5] data_quality.json 已写出")
    print(f"    英语频道 {quality['english_channels']} / {len(rows)} = {quality['english_ratio']:.1%}")
    print(f"    图表类型分布(top5): {chart_counter.most_common(5)}")
    return quality


if __name__ == "__main__":
    main()
