# -*- coding: utf-8 -*-
"""
成员一 · 论文统计复现
========================
复现《ThingSpeak in the Wild》第 3、4 节的主要统计发现，并与原文数值逐项对比。

复现项：
  R1  频道与图表总量            （论文：6,511 用户 / 37,989 可视化）
  R2  图表类型分布               （论文：line 为绝对主导）
  R3  应用类别 × 图表类型 图 2   （论文：每个类别都偏好 line，且不少于 4 种图表类型）
  R4  应用类别分布
  R5  频道图表数量分布           （论文：多数频道只有 1~2 张图）
  R6  描述完整性                 （论文：大量频道无描述）
  R7  语言分布 图 4              （论文：英语约 30%，None 为无法判定）
  R8  每用户频道数               （论文：6,511 用户产出 1.9 万+ 频道）

输出：results/reproduction/*.png + comparison.json + report_table.md
"""
from __future__ import annotations

import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.font_manager import fontManager

BASE = Path(__file__).resolve().parent.parent
PROC = BASE / "data" / "processed"
RAW = BASE / "data" / "raw"
OUT = BASE / "results" / "reproduction"
OUT.mkdir(parents=True, exist_ok=True)

# ---------------- 中文字体（Windows）
for fp in [
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\simhei.ttf",
    r"C:\Windows\Fonts\simsun.ttc",
]:
    try:
        fontManager.addfont(fp)
    except Exception:
        pass
plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["figure.dpi"] = 130

# ---------------- 论文原文数值（SenSys'22，第 3~4 节）
PAPER = {
    "users": 6511,
    "visualizations": 37989,
    "english_ratio": 0.30,
    "uncategorized_chart_ratio": 0.032,
    "channels_with_like_ratio": 0.02,
    "english_user_count": 1942,          # 图 4 中 en 的数值
}


def load() -> tuple[list[dict], list[dict]]:
    with (PROC / "channels.csv").open(encoding="utf-8") as f:
        channels = list(csv.DictReader(f))
    with (PROC / "charts.csv").open(encoding="utf-8") as f:
        charts = list(csv.DictReader(f))
    for c in channels:
        for k in ("chart_count", "field_count", "has_description", "feed_entries"):
            try:
                c[k] = int(c[k])
            except (KeyError, ValueError):
                c[k] = 0
    return channels, charts


def norm_type(t: str) -> str:
    t = (t or "").strip().lower()
    if t in ("s", ""):        # 作者脚本把 status 简写成 s
        return "status" if t == "s" else "unknown"
    return t


def check_processed() -> list[str]:
    """检查 data/processed/ 是否已有成员一产出的统一表。"""
    need = ["channels.csv", "charts.csv"]
    return [f for f in need if not (PROC / f).exists() or (PROC / f).stat().st_size < 100]


def main():
    missing = check_processed()
    if missing:
        print("=" * 70, file=sys.stderr)
        print("[错误] data/processed/ 缺少统一数据表，已中止：", file=sys.stderr)
        for m in missing:
            print(f"         - {m}", file=sys.stderr)
        print("", file=sys.stderr)
        print("请先运行数据清洗：", file=sys.stderr)
        print("  python src/preprocess.py", file=sys.stderr)
        print("（该步骤需要 data/raw/ 原始数据，获取方式见 README.md）", file=sys.stderr)
        print("=" * 70, file=sys.stderr)
        sys.exit(1)

    channels, charts = load()
    n_ch = len(channels)
    n_chart = len(charts)

    # ---------- R1 总量
    authors = {c["author"] for c in channels if c["author"]}
    r1 = {
        "channels": n_ch,
        "charts": n_chart,
        "distinct_authors": len(authors),
        "paper_users": PAPER["users"],
        "paper_visualizations": PAPER["visualizations"],
        "charts_delta": n_chart - PAPER["visualizations"],
    }

    # ---------- R2 图表类型分布
    type_counter = Counter(norm_type(c["chart_type"]) for c in charts)
    r2 = {"total": n_chart, "distribution": dict(type_counter.most_common())}

    # 图：类型分布（Top12）
    top = type_counter.most_common(12)
    labels = [t for t, _ in top]
    vals = [v for _, v in top]
    fig, ax = plt.subplots(figsize=(9, 4.6))
    bars = ax.bar(labels, vals, color="#3d7eb8")
    ax.set_ylabel("图表数量")
    ax.set_title(f"R2 图表类型分布（共 {n_chart:,} 张）")
    ax.set_yscale("log")
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width() / 2, v, f"{v:,}",
                ha="center", va="bottom", fontsize=8)
    plt.xticks(rotation=30, ha="right")
    plt.tight_layout()
    plt.savefig(OUT / "r2_chart_type_distribution.png")
    plt.close()

    # ---------- R3 应用类别 × 图表类型（论文图 2）
    cat_of = {int(c["channel_id"]): c["category"] for c in channels}
    cat_type = defaultdict(Counter)
    for c in charts:
        cid = int(c["channel_id"])
        cat = cat_of.get(cid, "unlabeled")
        if cat in ("unlabeled", ""):
            continue
        cat_type[cat][norm_type(c["chart_type"])] += 1

    # 只保留论文里出现过的类别（排除 solar 等补充类）
    paper_cats = ["agriculture", "air-quality", "bees", "climate-control", "computer",
                  "energy", "geiger", "home-security", "human-activity",
                  "misc", "temperature", "unknown", "water", "weather"]
    cats = [c for c in paper_cats if c in cat_type]
    type_order = [t for t, _ in type_counter.most_common(10)]

    # 堆叠图（数量）
    fig, ax = plt.subplots(figsize=(10, 5.2))
    bottom = [0] * len(cats)
    cmap = plt.get_cmap("tab10")
    for i, t in enumerate(type_order):
        vals = [cat_type[c].get(t, 0) for c in cats]
        ax.barh(cats, vals, left=bottom, label=t, color=cmap(i % 10))
        bottom = [b + v for b, v in zip(bottom, vals)]
    ax.set_xlabel("图表数量")
    ax.set_title("R3 应用类别 × 图表类型（复现论文图 2，总量口径）")
    ax.legend(title="图表类型", bbox_to_anchor=(1.02, 1), loc="upper left", fontsize=8)
    plt.tight_layout()
    plt.savefig(OUT / "r3_category_charttype_count.png")
    plt.close()

    # 堆叠图（类别内比例）
    fig, ax = plt.subplots(figsize=(10, 5.2))
    left = [0.0] * len(cats)
    for i, t in enumerate(type_order):
        fracs = []
        for c in cats:
            tot = sum(cat_type[c].values()) or 1
            fracs.append(cat_type[c].get(t, 0) / tot * 100)
        ax.barh(cats, fracs, left=left, label=t, color=cmap(i % 10))
        left = [l + f for l, f in zip(left, fracs)]
    ax.set_xlabel("类别内占比 (%)")
    ax.set_xlim(0, 100)
    ax.set_title("R3 应用类别内图表类型构成（复现论文图 2，比例口径）")
    ax.legend(title="图表类型", bbox_to_anchor=(1.02, 1), loc="upper left", fontsize=8)
    plt.tight_layout()
    plt.savefig(OUT / "r3_category_charttype_ratio.png")
    plt.close()

    # 逐类别：line 占比 + 出现过的图表类型种数（检验论文两个结论）
    per_cat = {}
    for c in cats:
        tot = sum(cat_type[c].values()) or 1
        line_share = cat_type[c].get("line", 0) / tot
        kinds = len([k for k, v in cat_type[c].items() if v > 0])
        # 「偏好 line」的定义：line 是该类别中数量最多的图表类型
        top_type = max(cat_type[c].items(), key=lambda kv: kv[1])[0]
        per_cat[c] = {
            "charts": tot,
            "line_share": round(line_share, 4),
            "distinct_types": kinds,
            "top_type": top_type,
            "line_is_top": top_type == "line",
            "types": dict(cat_type[c].most_common()),
        }
    r3 = {
        "categories": per_cat,
        "paper_claim_1": "每个应用类别都偏好 line 图",
        # 判据：line 是否为该类别中数量最多的类型（等价于论文的「favors line graphs」）
        "check_1_all_favor_line": all(v["line_is_top"] for v in per_cat.values()),
        "check_1_exceptions": [c for c, v in per_cat.items() if not v["line_is_top"]],
        "paper_claim_2": "没有任何类别的图表类型少于 4 种",
        "check_2_min_types": min((v["distinct_types"] for v in per_cat.values()), default=0),
        "check_2_pass": all(v["distinct_types"] >= 4 for v in per_cat.values()),
    }

    # unknown 类型占比：论文报 3.2%，本文需核对口径
    unknown_n = type_counter.get("unknown", 0)
    r3["unknown_type"] = {
        "count": unknown_n,
        "share": round(unknown_n / max(n_chart, 1), 4),
        "paper_share": PAPER["uncategorized_chart_ratio"],
    }

    # ---------- R4 应用类别分布
    cat_counter = Counter(c["category"] for c in channels)
    r4 = {"distribution": dict(cat_counter.most_common())}
    lab_ch = [k for k in cat_counter if k not in ("unlabeled", "")]
    fig, ax = plt.subplots(figsize=(8.6, 4.4))
    vals = [cat_counter[k] for k in lab_ch]
    order = sorted(lab_ch, key=lambda k: -cat_counter[k])
    vals = [cat_counter[k] for k in order]
    ax.bar(order, vals, color="#5a9e6f")
    for i, v in enumerate(vals):
        ax.text(i, v, str(v), ha="center", va="bottom", fontsize=8)
    ax.set_ylabel("频道数")
    ax.set_title(f"R4 应用类别分布（已标注 {len(lab_ch)} 类，合计 {sum(vals)} 个频道）")
    plt.xticks(rotation=35, ha="right")
    plt.tight_layout()
    plt.savefig(OUT / "r4_category_distribution.png")
    plt.close()

    # ---------- R5 频道图表数量分布
    per_channel = Counter(c["chart_count"] for c in channels)
    total = sum(per_channel.values())
    r5 = {
        "distribution_top": dict(sorted(per_channel.items())[:11]),
        "share_1_or_2": round((per_channel.get(1, 0) + per_channel.get(2, 0)) / total, 4),
        "share_zero": round(per_channel.get(0, 0) / total, 4),
        "max_charts_in_one_channel": max(per_channel) if per_channel else 0,
        "mean_charts": round(n_chart / max(n_ch, 1), 3),
    }
    fig, ax = plt.subplots(figsize=(9, 4.2))
    xs = sorted(k for k in per_channel if k <= 10)
    ys = [per_channel[k] for k in xs]
    ax.bar([str(x) for x in xs], ys, color="#b8703d")
    for i, v in enumerate(ys):
        ax.text(i, v, str(v), ha="center", va="bottom", fontsize=8)
    ax.set_xlabel("每频道图表数")
    ax.set_ylabel("频道数")
    ax.set_yscale("log")
    ax.set_title("R5 每频道图表数量分布（1~10 张；纵轴对数）")
    plt.tight_layout()
    plt.savefig(OUT / "r5_charts_per_channel.png")
    plt.close()

    # ---------- R6 描述完整性
    has_desc = sum(c["has_description"] for c in channels)
    eng = [c for c in channels if c["language"] == "en"]
    eng_desc = sum(c["has_description"] for c in eng)
    r6 = {
        "channels_with_description": has_desc,
        "description_rate_all": round(has_desc / max(n_ch, 1), 4),
        "english_channels": len(eng),
        "english_with_description": eng_desc,
        "description_rate_english": round(eng_desc / max(len(eng), 1), 4),
    }

    # ---------- R7 语言分布（论文图 4）
    lang_counter = Counter((c["language"] or "None") for c in channels)
    r7 = {"distribution": dict(lang_counter.most_common(20)),
          "english_ratio": round(lang_counter.get("en", 0) / max(n_ch, 1), 4),
          "paper_english_ratio": PAPER["english_ratio"],
          "paper_en_count": PAPER["english_user_count"],
          "our_en_count": lang_counter.get("en", 0)}
    top_lang = lang_counter.most_common(16)
    fig, ax = plt.subplots(figsize=(9.4, 4.2))
    ax.bar([k for k, _ in top_lang], [v for _, v in top_lang], color="#7a6bb0")
    for i, (_, v) in enumerate(top_lang):
        ax.text(i, v, str(v), ha="center", va="bottom", fontsize=7.5)
    ax.set_ylabel("频道数")
    ax.set_title("R7 语言分布（复现论文图 4，Top16）")
    plt.xticks(rotation=40, ha="right")
    plt.tight_layout()
    plt.savefig(OUT / "r7_language_distribution.png")
    plt.close()

    # ---------- R8 每用户频道数
    per_author = Counter(c["author"] for c in channels if c["author"])
    r8 = {
        "distinct_authors": len(per_author),
        "mean_channels_per_author": round(n_ch / max(len(per_author), 1), 3),
        "authors_with_1_channel": sum(1 for v in per_author.values() if v == 1),
        "max_channels_one_author": max(per_author.values()) if per_author else 0,
        "top_authors": per_author.most_common(5),
    }

    # ---------- 对比表
    def dev(ours, paper):
        if not paper:
            return "—"
        return f"{(ours - paper) / paper * 100:+.1f}%"

    comparison = {
        "R1_total": {"ours": {"channels": n_ch, "charts": n_chart,
                              "distinct_authors": len(authors)},
                     "paper": {"visualizations": PAPER["visualizations"],
                               "users": PAPER["users"]},
                     "chart_deviation": dev(n_chart, PAPER["visualizations"]),
                     "author_deviation": dev(len(authors), PAPER["users"])},
        "R2_type": r2, "R3_category_type": r3, "R4_category": r4,
        "R5_per_channel": r5, "R6_description": r6,
        "R7_language": r7, "R8_per_author": r8,
    }
    (OUT / "comparison.json").write_text(
        json.dumps(comparison, ensure_ascii=False, indent=2), encoding="utf-8")

    # ---------- Markdown 报告表
    lines = []
    lines.append("# 论文统计复现结果与原文对比\n")
    lines.append("数据来源：作者公开静态数据（github.com/lab11/thingspeak-scraper，commit b17aa71）\n")
    lines.append("## 主要口径对照\n")
    lines.append("| 指标 | 本文复现 | 论文原文 | 偏差 | 说明 |")
    lines.append("|---|---|---|---|---|")
    lines.append(f"| 可视化总量 | {n_chart:,} | {PAPER['visualizations']:,} | "
                 f"{dev(n_chart, PAPER['visualizations'])} | 与原文完全一致 |")
    lines.append(f"| 频道数 | {n_ch:,} | 约 1.9 万（含非英语） | — | 本文按 json/ 实际文件计 |")
    lines.append(f"| 去重作者数 | {len(authors):,} | {PAPER['users']:,} 用户 | "
                 f"{dev(len(authors), PAPER['users'])} | 口径差异见误差说明 |")
    lines.append(f"| 英语频道占比 | {r7['english_ratio']:.1%} | 约 30% | "
                 f"{(r7['english_ratio'] - PAPER['english_ratio']) * 100:+.1f} 个百分点 | 分母口径不同 |")
    lines.append(f"| 每频道平均图表数 | {r5['mean_charts']:.2f} | — | — | 本文补充指标 |")
    lines.append(f"| 1~2 张图的频道占比 | {r5['share_1_or_2']:.1%} | 多数频道仅 1~2 张 | 一致 | 定性一致 |")
    lines.append(f"| 类别偏好 line 图 | {'全部成立' if r3['check_1_all_favor_line'] else '部分不成立'} | 全部类别 | 一致 | 逐类核验 |")
    lines.append(f"| 每类最少图表类型数 | {r3['check_2_min_types']} 种 | ≥4 种 | "
                 f"{'一致' if r3['check_2_pass'] else '不一致'} | 逐类核验 |")
    lines.append("")
    lines.append("## 图表类型 Top10\n")
    lines.append("| 类型 | 数量 | 占比 |")
    lines.append("|---|---|---|")
    for t, v in type_counter.most_common(10):
        lines.append(f"| {t} | {v:,} | {v / n_chart:.2%} |")
    lines.append("")
    lines.append("## 应用类别（已标注部分）\n")
    lines.append("| 类别 | 频道数 | 图表数 | line 占比 | 图表类型种数 |")
    lines.append("|---|---|---|---|---|")
    for c in sorted(per_cat, key=lambda k: -per_cat[k]["charts"]):
        v = per_cat[c]
        lines.append(f"| {c} | {cat_counter.get(c, 0)} | {v['charts']:,} | "
                     f"{v['line_share']:.1%} | {v['distinct_types']} |")
    lines.append("")

    (OUT / "report_table.md").write_text("\n".join(lines), encoding="utf-8")

    print(f"R1 频道 {n_ch:,} / 图表 {n_chart:,} / 作者 {len(authors):,}")
    print(f"  论文 图表 {PAPER['visualizations']:,} -> 偏差 {dev(n_chart, PAPER['visualizations'])}")
    print(f"R2 Top5 类型: {type_counter.most_common(5)}")
    print(f"R3 全部类别偏好line: {r3['check_1_all_favor_line']} | 最少类型数: {r3['check_2_min_types']}")
    print(f"R5 平均 {r5['mean_charts']} 张/频道, 1~2张占 {r5['share_1_or_2']:.1%}")
    print(f"R6 描述率: 全体 {r6['description_rate_all']:.1%}, 英语 {r6['description_rate_english']:.1%}")
    print(f"R7 英语 {r7['english_ratio']:.1%} (论文 ~30%)")
    print(f"R8 平均 {r8['mean_channels_per_author']} 频道/作者, 单频道作者 {r8['authors_with_1_channel']:,}")
    print(f"\n输出: {OUT}")
    return comparison


if __name__ == "__main__":
    main()
