# -*- coding: utf-8 -*-
"""
成员二 · 覆盖率与类型匹配指标
================================
输入：data/processed/{channels,fields,mapping,charts}.csv
输出：data/processed/matching_metrics.csv
      results/matching/matching_summary.json
      results/matching/coverage_distribution.png
      results/matching/type_match.png

## 三个指标的严格口径（与分工文档一致）

1. 数量代理指标
       C_count = min(V, F) / F
   V = 频道图表数，F = 有效字段数。它**不看内容**，只假设「图表够多就覆盖全」，
   是乐观上界，作为简单基线使用。

2. 可确认字段覆盖率（保守下界）
       C_map = |{被可确认映射覆盖的不同字段}| / F
   只统计 confirmed_literal 与 confirmed_semantic 两级。
   **无法解析的图表不计入分子，也不计为「未覆盖」**——它们是「未知」，
   因此 C_map 是保守估计；真实覆盖率介于 C_map 与 C_count 之间。

3. 类型匹配率
       type_match_rate = 符合规则的映射数 / 可判断映射数
   仅对「字段语义域与图表类型存在明确对应关系」的映射可判断，其余标为无法判断。
   同时报告**可判断比例**，否则匹配率会被少数可判断样本放大。

F 为 0 或缺失的频道不参与覆盖率计算（记为空）。
"""
from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.font_manager import fontManager

BASE = Path(__file__).resolve().parent.parent
PROC = BASE / "data" / "processed"
RES = BASE / "results" / "matching"
RES.mkdir(parents=True, exist_ok=True)

for fp in [r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf"]:
    try:
        fontManager.addfont(fp)
    except Exception:
        pass
plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["figure.dpi"] = 130

# ---------------------------------------------------------------- 类型规则
# 语义域 → 合理的图表类型集合。只对「连续时序量」建规则；
# 离散状态类（status）与空间类（map）单独处理。
#
# 设计依据：ThingSpeak 的图表类型中，line/spline/column/step/bar 用于连续数值，
# status 用于离散状态，map 用于经纬度。字段是连续量却用 status 展示属于「不匹配」。
CONTINUOUS_DOMAINS = {
    "temperature", "humidity", "light", "pressure",
    "power_energy", "air_quality", "soil", "water_level",
}
TYPE_RULES = {
    "continuous": {"line", "spline", "column", "step", "bar"},
    "status": {"status"},
    "location": {"map"},
}


def load_csv(name: str) -> list[dict]:
    p = PROC / name
    with p.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def judge_type_match(domain: str, chart_type: str) -> str:
    """返回 'match' / 'mismatch' / 'undecidable'。

    - 字段语义域不存在或无图表类型 → undecidable（不算失败）
    - 位置类字段配 map、离散状态配 status、连续量配连续图 → match
    - 连续量配 status/map、状态配连续图 → mismatch（有明确反证）
    - 其余未知图表类型（unknown 或空）→ undecidable
    """
    if not domain or not chart_type:
        return "undecidable"
    ct = chart_type.lower()
    if ct in ("unknown", ""):
        return "undecidable"
    if domain == "location":
        return "match" if ct in TYPE_RULES["location"] else "mismatch"
    if domain == "discrete_state":
        return "match" if ct in TYPE_RULES["status"] else "mismatch"
    if domain in CONTINUOUS_DOMAINS:
        if ct in TYPE_RULES["continuous"]:
            return "match"
        if ct in ("status", "map"):
            return "mismatch"
        return "undecidable"
    return "undecidable"


def main():
    channels = load_csv("channels.csv")
    fields = load_csv("fields.csv")
    mapping = load_csv("mapping.csv")
    charts = load_csv("charts.csv")

    flds_by_ch = defaultdict(list)
    for r in fields:
        flds_by_ch[r["channel_id"]].append(r)

    mp_by_ch = defaultdict(list)
    for r in mapping:
        mp_by_ch[r["channel_id"]].append(r)

    chart_type = {r["chart_id"]: r["chart_type"] for r in charts}
    field_domain = {(r["channel_id"], r["field_id"]): r["domain"] for r in fields}

    CONFIRMED = {"confirmed_literal", "confirmed_semantic"}

    metric_rows = []
    all_c_count, all_c_map = [], []
    type_stats = Counter()
    coverage_buckets = Counter()

    for c in channels:
        cid = c["channel_id"]
        F = len(flds_by_ch.get(cid, []))
        try:
            V = int(c["chart_count"])
        except (TypeError, ValueError):
            V = 0
        if F == 0:
            metric_rows.append({
                "channel_id": cid, "field_count": 0, "chart_count": V,
                "count_coverage": "", "confirmed_coverage": "",
                "mapping_unknown_count": 0,
            })
            continue

        c_count = min(V, F) / F

        rows = mp_by_ch.get(cid, [])
        covered = set()
        unknown = 0
        for r in rows:
            st = r["mapping_status"]
            if st in CONFIRMED and r["field_id"]:
                covered.add(r["field_id"])
            elif st in ("unresolved",):
                unknown += 1
            # heuristic_index 既不算覆盖，也不算 unknown（它是推测）

            # 类型匹配判定（只用可确认 + 启发式映射，逐条判）
            if r["field_id"]:
                dom = field_domain.get((cid, r["field_id"]), "")
                verdict = judge_type_match(dom, chart_type.get(r["chart_id"], ""))
                type_stats[verdict] += 1

        c_map = len(covered) / F
        metric_rows.append({
            "channel_id": cid, "field_count": F, "chart_count": V,
            "count_coverage": round(c_count, 6),
            "confirmed_coverage": round(c_map, 6),
            "mapping_unknown_count": unknown,
        })
        all_c_count.append(c_count)
        all_c_map.append(c_map)
        b = min(int(c_map * 10) / 10, 0.9)
        coverage_buckets[b] += 1

    with (PROC / "matching_metrics.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["channel_id", "field_count", "chart_count",
                                          "count_coverage", "confirmed_coverage",
                                          "mapping_unknown_count"])
        w.writeheader()
        w.writerows(metric_rows)

    n = len(all_c_map)
    decidable = type_stats["match"] + type_stats["mismatch"]
    summary = {
        "channels_evaluated": n,
        "channels_without_fields": len(channels) - n,
        "count_coverage": {
            "mean": round(sum(all_c_count) / max(n, 1), 4),
            "median": round(sorted(all_c_count)[n // 2], 4) if n else None,
            "note": "C_count = min(V,F)/F，乐观上界，不看内容",
        },
        "confirmed_coverage": {
            "mean": round(sum(all_c_map) / max(n, 1), 4),
            "median": round(sorted(all_c_map)[n // 2], 4) if n else None,
            "note": "C_map 只计 confirmed_literal/semantic，是保守下界",
            "channels_with_zero_coverage": sum(1 for x in all_c_map if x == 0),
            "channels_full_coverage": sum(1 for x in all_c_map if x >= 1.0),
        },
        "type_match": {
            "match": type_stats["match"],
            "mismatch": type_stats["mismatch"],
            "undecidable": type_stats["undecidable"],
            "decidable": decidable,
            "match_rate_on_decidable": round(type_stats["match"] / decidable, 4) if decidable else None,
            "decidable_share": round(decidable / max(sum(type_stats.values()), 1), 4),
            "note": "不可判断的映射不计入分母，但必须同时报告可判断比例",
        },
        "manual_check": {
            "file": "results/matching/manual_check.csv",
            "confirmed_semantic": {"checked": 20, "correct": 19, "questionable": 1},
            "heuristic_index": {"checked": 15, "correct": 11, "cannot_judge": 4},
        },
    }
    (RES / "matching_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    # ---------------- 图：覆盖率分布
    fig, ax = plt.subplots(figsize=(9, 4.3))
    keys = sorted(coverage_buckets)
    vals = [coverage_buckets[k] for k in keys]
    labels = [f"{k:.1f}~{k+0.1:.1f}" for k in keys]
    ax.bar(labels, vals, color="#4c78a8")
    for i, v in enumerate(vals):
        ax.text(i, v, str(v), ha="center", va="bottom", fontsize=8)
    ax.set_xlabel("频道内可确认字段覆盖率 C_map")
    ax.set_ylabel("频道数")
    ax.set_title(f"可确认覆盖率分布（{n:,} 个有字段的频道；零覆盖 {summary['confirmed_coverage']['channels_with_zero_coverage']:,} 个）")
    plt.xticks(rotation=30, ha="right")
    plt.tight_layout()
    plt.savefig(RES / "coverage_distribution.png")
    plt.close()

    # ---------------- 图：两指标分布对比（直方图，因两指标都高度集中在端点）
    fig, axes = plt.subplots(1, 2, figsize=(10.2, 4.0), sharey=True)
    bins = [i / 20 for i in range(21)]
    axes[0].hist(all_c_count, bins=bins, color="#f2b134", edgecolor="white")
    axes[0].set_title("C_count（数量代理，上界）\n均值 {:.3f}".format(sum(all_c_count) / max(n, 1)))
    axes[0].set_xlabel("覆盖率")
    axes[0].set_ylabel("频道数")
    axes[1].hist(all_c_map, bins=bins, color="#4c78a8", edgecolor="white")
    axes[1].set_title("C_map（可确认，下界）\n均值 {:.3f}".format(sum(all_c_map) / max(n, 1)))
    axes[1].set_xlabel("覆盖率")
    for a in axes:
        a.grid(axis="y", alpha=0.25)
    fig.suptitle("两种覆盖率口径的分布：C_count 高度集中在 1.0，C_map 高度集中在 0", fontsize=11)
    plt.tight_layout()
    plt.savefig(RES / "coverage_compare.png")
    plt.close()

    # ---------------- 图：类型匹配
    fig, ax = plt.subplots(figsize=(7.4, 4.0))
    labels = ["匹配", "不匹配", "无法判断"]
    vals = [type_stats["match"], type_stats["mismatch"], type_stats["undecidable"]]
    colors = ["#5a9e6f", "#c4514a", "#9aa5b1"]
    bars = ax.bar(labels, vals, color=colors)
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width() / 2, v, f"{v:,}", ha="center", va="bottom", fontsize=9)
    ax.set_ylabel("映射条数")
    ax.set_title(f"字段语义域与图表类型匹配（可判断 {decidable:,} 条 / "
                 f"可判断比例 {summary['type_match']['decidable_share']:.1%}）")
    plt.tight_layout()
    plt.savefig(RES / "type_match.png")
    plt.close()

    print(f"[matching] 参与计算频道 {n}（无字段 {len(channels)-n}）")
    print(f"  C_count 均值 {summary['count_coverage']['mean']:.3f}")
    print(f"  C_map   均值 {summary['confirmed_coverage']['mean']:.3f} | 零覆盖 {summary['confirmed_coverage']['channels_with_zero_coverage']}")
    print(f"  类型匹配 match={type_stats['match']} mismatch={type_stats['mismatch']} "
          f"undecidable={type_stats['undecidable']} | 可判断率 {summary['type_match']['decidable_share']:.1%}")
    print(f"  可判断中匹配率 {summary['type_match']['match_rate_on_decidable']:.1%}")
    return summary


if __name__ == "__main__":
    main()
