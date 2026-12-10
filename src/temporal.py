# -*- coding: utf-8 -*-
"""
成员三 · 时间与类别切分
========================
输入：data/processed/{channels,charts,mapping_metrics}.csv
输出：data/processed/temporal_category.csv  每组的指标汇总
      results/evaluation/temporal_trend.png
      results/evaluation/category_compare.png

## ⚠️ 口径声明（必须随结果一起读）

**创建年份切分是「不同创建时期频道的横截面对比」，不是「同一频道随时间的变化」。**
数据是 2022 年的静态快照，每个频道只有一条创建时间，无法追踪其演化。
因此本模块只能回答「2016 年建的频道与 2018 年建的频道，在设计上有何差异」，
不能回答「频道越用越多样」这类纵向问题。

分组策略：按样本量分组，避免单年样本过少导致比例失真。
    2011–2015（合并，早期样本稀少） / 2016 / 2017 / 2018
"""
from __future__ import annotations

import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.font_manager import fontManager

BASE = Path(__file__).resolve().parent.parent
PROC = BASE / "data" / "processed"
RES = BASE / "results" / "evaluation"
RES.mkdir(parents=True, exist_ok=True)

for fp in [r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf"]:
    try:
        fontManager.addfont(fp)
    except Exception:
        pass
plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["figure.dpi"] = 130


def year_group(created_at: str) -> str:
    m = re.match(r"(\d{4})", created_at or "")
    if not m:
        return "missing"
    y = int(m.group(1))
    if y <= 2015:
        return "2011-2015"
    return str(y)


def main():
    with (PROC / "channels.csv").open(encoding="utf-8") as f:
        channels = list(csv.DictReader(f))
    with (PROC / "charts.csv").open(encoding="utf-8") as f:
        charts = list(csv.DictReader(f))
    with (PROC / "matching_metrics.csv").open(encoding="utf-8") as f:
        metrics = {r["channel_id"]: r for r in csv.DictReader(f)}

    charts_by_ch = defaultdict(list)
    for c in charts:
        charts_by_ch[c["channel_id"]].append(c)

    # ---------------- 1. 按年份分组
    groups = defaultdict(lambda: {"channels": [], "charts": []})
    for c in channels:
        g = year_group(c.get("created_at", ""))
        groups[g]["channels"].append(c)
        groups[g]["charts"].extend(charts_by_ch.get(c["channel_id"], []))

    rows = []
    for g in ["2011-2015", "2016", "2017", "2018", "missing"]:
        if g not in groups:
            continue
        ch = groups[g]["channels"]
        cts = groups[g]["charts"]
        if not ch:
            continue
        nch = len(ch)
        type_counter = Counter((x["chart_type"] or "unknown").lower() for x in cts)
        tot = sum(type_counter.values()) or 1

        cmaps, ccnts = [], []
        for c in ch:
            m = metrics.get(c["channel_id"])
            if not m:
                continue
            if m.get("confirmed_coverage"):
                cmaps.append(float(m["confirmed_coverage"]))
            if m.get("count_coverage"):
                ccnts.append(float(m["count_coverage"]))

        rows.append({
            "group_type": "year",
            "group": g,
            "channel_count": nch,
            "chart_count": len(cts),
            "charts_per_channel": round(len(cts) / nch, 3),
            "line_share": round(type_counter.get("line", 0) / tot, 4),
            "distinct_chart_types": len([k for k, v in type_counter.items() if v > 0]),
            "mean_count_coverage": round(sum(ccnts) / len(ccnts), 4) if ccnts else "",
            "mean_confirmed_coverage": round(sum(cmaps) / len(cmaps), 4) if cmaps else "",
            "missing_chart_type_share": round(type_counter.get("unknown", 0) / tot, 4),
        })

    # ---------------- 2. 按应用类别分组
    CATS = ["temperature", "weather", "energy", "water", "air-quality",
            "climate-control", "computer", "agriculture", "misc"]
    cat_rows = []
    for cat in CATS:
        ch = [c for c in channels if c["category"] == cat]
        if not ch:
            continue
        cts = [x for c in ch for x in charts_by_ch.get(c["channel_id"], [])]
        type_counter = Counter((x["chart_type"] or "unknown").lower() for x in cts)
        tot = sum(type_counter.values()) or 1
        cmaps = [float(metrics[c["channel_id"]]["confirmed_coverage"])
                 for c in ch
                 if c["channel_id"] in metrics and metrics[c["channel_id"]]["confirmed_coverage"]]
        ccnts = [float(metrics[c["channel_id"]]["count_coverage"])
                 for c in ch
                 if c["channel_id"] in metrics and metrics[c["channel_id"]]["count_coverage"]]
        nod = sum(1 for c in ch if not int(c.get("has_description") or 0))
        nofield = sum(1 for c in ch if not int(c.get("field_count") or 0))
        cat_rows.append({
            "group_type": "category",
            "group": cat,
            "channel_count": len(ch),
            "chart_count": len(cts),
            "charts_per_channel": round(len(cts) / len(ch), 3),
            "line_share": round(type_counter.get("line", 0) / tot, 4),
            "distinct_chart_types": len([k for k, v in type_counter.items() if v > 0]),
            "mean_count_coverage": round(sum(ccnts) / len(ccnts), 4) if ccnts else "",
            "mean_confirmed_coverage": round(sum(cmaps) / len(cmaps), 4) if cmaps else "",
            "missing_chart_type_share": round(type_counter.get("unknown", 0) / tot, 4),
            "no_description_share": round(nod / len(ch), 4),
            "no_field_share": round(nofield / len(ch), 4),
        })

    all_rows = rows + cat_rows
    # 年份行没有描述/字段缺失两列，统一补齐为空，保证 CSV 列一致
    FIELDS = ["group_type", "group", "channel_count", "chart_count",
              "charts_per_channel", "line_share", "distinct_chart_types",
              "mean_count_coverage", "mean_confirmed_coverage",
              "missing_chart_type_share", "no_description_share", "no_field_share"]
    with (PROC / "temporal_category.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        for r in all_rows:
            w.writerow({k: r.get(k, "") for k in FIELDS})

    # ---------------- 3. 图：年份趋势
    if rows:
        fig, ax1 = plt.subplots(figsize=(8.6, 4.4))
        xs = [r["group"] for r in rows]
        line_share = [r["line_share"] * 100 for r in rows]
        types = [r["distinct_chart_types"] for r in rows]
        b1 = ax1.bar(xs, line_share, color="#4c78a8", alpha=0.85, label="line 图占比 (%)")
        ax1.set_ylabel("line 图占比 (%)", color="#4c78a8")
        ax1.set_ylim(0, 100)
        for b, v in zip(b1, line_share):
            ax1.text(b.get_x() + b.get_width() / 2, v, f"{v:.1f}%",
                     ha="center", va="bottom", fontsize=8)
        ax2 = ax1.twinx()
        ax2.plot(xs, types, "o-", color="#c4514a", label="出现的图表类型数")
        ax2.set_ylabel("图表类型种数", color="#c4514a")
        for x, v in zip(xs, types):
            ax2.text(x, v, str(v), ha="center", va="bottom", color="#c4514a", fontsize=8)
        ax1.set_xlabel("频道创建年份（横截面分组）")
        ax1.set_title("不同创建时期频道的图表设计差异（横截面对比，非同一频道的演化）")
        plt.tight_layout()
        plt.savefig(RES / "temporal_trend.png")
        plt.close()

    # ---------------- 4. 图：类别对比
    if cat_rows:
        fig, ax = plt.subplots(figsize=(9.2, 4.6))
        xs = [r["group"] for r in cat_rows]
        cmap_vals = [(r["mean_confirmed_coverage"] or 0) * 100 for r in cat_rows]
        ccnt_vals = [(r["mean_count_coverage"] or 0) * 100 for r in cat_rows]
        import numpy as np
        idx = np.arange(len(xs))
        wdt = 0.38
        ax.bar(idx - wdt / 2, ccnt_vals, wdt, label="C_count（数量代理，上界）", color="#f2b134")
        ax.bar(idx + wdt / 2, cmap_vals, wdt, label="C_map（可确认，下界）", color="#4c78a8")
        ax.set_xticks(idx)
        ax.set_xticklabels(xs, rotation=30, ha="right")
        ax.set_ylabel("覆盖率 (%)")
        ax.set_ylim(0, 110)
        ax.set_title("各应用类别的覆盖率：数量代理 vs 可确认映射")
        ax.legend(fontsize=8)
        ax.grid(axis="y", alpha=0.25)
        plt.tight_layout()
        plt.savefig(RES / "category_compare.png")
        plt.close()

    summary = {
        "year_groups": rows,
        "category_groups": cat_rows,
        "caveat": "创建年份切分为横截面对比，不代表同一频道随时间的变化",
    }
    (RES / "temporal_category.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    print("[temporal] 年份分组:")
    for r in rows:
        print(f"  {r['group']:10s} 频道{r['channel_count']:5d} 图表{r['chart_count']:6d} "
              f"line {r['line_share']:5.1%} 类型{r['distinct_chart_types']:2d} "
              f"C_map {r['mean_confirmed_coverage']}")
    print("[temporal] 类别分组:")
    for r in cat_rows:
        print(f"  {r['group']:16s} 频道{r['channel_count']:5d} line {r['line_share']:5.1%} "
              f"C_map {r['mean_confirmed_coverage']} 无描述 {r['no_description_share']:5.1%}")
    return summary


if __name__ == "__main__":
    main()
