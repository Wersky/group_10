# -*- coding: utf-8 -*-
"""答辩 PPT 配图（docs/ppt/figures/）。

数字全部读自 results/ 与 data/processed/，不在图里手填。
运行：python docs/ppt/make_charts.py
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
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from temporal import year_group  # noqa: E402  与分析代码用同一套年份分组

HERE = Path(__file__).resolve().parent
FIG = HERE / "figures"
RES = ROOT / "results"
PROC = ROOT / "data" / "processed"

BLUE = "#1A4480"
GRAY = "#A9A9A9"
INK = "#1F1F1F"

# 放在 import temporal 之后：它会改 figure.dpi
plt.rcParams.update({
    # 回落要写在 font.family 列表里才生效：西文/数字用 Times，中文缺字回落宋体
    "font.family": ["Times New Roman", "SimSun"],
    "axes.unicode_minus": False,
    "font.size": 14,
    "axes.edgecolor": "#555555",
    "axes.linewidth": 0.8,
    "axes.labelcolor": INK,
    "text.color": INK,
    "xtick.color": INK,
    "ytick.color": INK,
    "xtick.labelsize": 13,
    "ytick.labelsize": 14,
    "figure.dpi": 200,
    "savefig.dpi": 200,
})

TYPE_CN = {
    "line": "折线图 line", "unknown": "识别不出", "spline": "曲线图 spline",
    "status": "状态图 status", "map": "地图 map", "column": "柱状图 column",
}
CAT_CN = {
    "temperature": "温度", "weather": "天气", "energy": "能源", "water": "用水",
    "air-quality": "空气质量", "computer": "计算机", "agriculture": "农业",
    "climate-control": "暖通控制", "human-activity": "人体活动", "geiger": "辐射计数",
    "home-security": "家庭安防", "bees": "蜂箱", "misc": "其他", "unknown": "未分类",
}


def load(rel: str):
    with open(RES / rel, encoding="utf-8") as f:
        return json.load(f)


def strip(ax, keep_bottom=True):
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    if not keep_bottom:
        ax.spines["bottom"].set_visible(False)


def save(fig, name: str, tight=True):
    """tight=False 时保持 figsize 原尺寸，方便两图并排时等高。"""
    path = FIG / name
    fig.savefig(path, bbox_inches="tight" if tight else None, pad_inches=0.06, facecolor="white")
    plt.close(fig)
    print("  wrote", path.name)


# ---------------------------------------------------------------- 图 1：图表类型分布
def fig_types():
    dist = load("reproduction/comparison.json")["R2_type"]["distribution"]
    total = sum(dist.values())
    keys = ["line", "unknown", "spline", "status", "map", "column"]
    names = [TYPE_CN[k] for k in keys] + ["其他三类"]
    vals = [dist[k] for k in keys] + [sum(dist[k] for k in ("video", "step", "bar"))]

    fig, ax = plt.subplots(figsize=(5.5, 4.2))
    y = np.arange(len(vals))[::-1]
    ax.barh(y, vals, color=BLUE, height=0.62)
    ax.set_yticks(y, names)
    ax.set_xlim(0, max(vals) * 1.8)
    ax.set_xticks([])
    ax.tick_params(axis="y", length=0, pad=6, labelsize=14)
    strip(ax, keep_bottom=False)
    for yi, v in zip(y, vals):
        lab = f"{v:,}（{v / total:.1%}）" if yi == y[0] else f"{v:,}"
        ax.text(v + max(vals) * 0.012, yi, lab, va="center", fontsize=14)
    fig.subplots_adjust(left=0.26, right=0.995, top=0.985, bottom=0.02)
    save(fig, "f1_chart_types.png", tight=False)
    return total, dist


# ---------------------------------------------------------------- 图 2：各类别 line 占比
def fig_category_line():
    cats = load("reproduction/comparison.json")["R3_category_type"]["categories"]
    items = sorted(cats.items(), key=lambda kv: kv[1]["line_share"])
    shares = [v["line_share"] * 100 for _, v in items]
    labels = [f"{CAT_CN[k]}（{v['charts']:,}）" for k, v in items]

    fig, ax = plt.subplots(figsize=(5.5, 4.2))
    y = np.arange(len(items))
    ax.barh(y, shares, color=BLUE, height=0.66)
    ax.set_yticks(y, labels)
    ax.tick_params(axis="y", length=0, pad=4, labelsize=13)
    ax.set_xlim(0, 100)
    ax.set_xticks([0, 20, 40, 60, 80, 100], ["0%", "20%", "40%", "60%", "80%", "100%"])
    ax.set_xlabel("line 图占该类别图表的比例（括号内为图表数）", fontsize=12.5)
    strip(ax)
    for yi, s in zip(y, shares):
        ax.text(s + 1.5, yi, f"{s:.1f}%", va="center", fontsize=12.5)
    fig.subplots_adjust(left=0.31, right=0.94, top=0.985, bottom=0.15)
    save(fig, "f2_category_line.png", tight=False)
    return shares


# ---------------------------------------------------------------- 图 3：两种覆盖率的分布
def fig_coverage():
    with open(PROC / "matching_metrics.csv", encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r["count_coverage"] not in ("", None)]
    cc = np.array([float(r["count_coverage"]) for r in rows])
    cm = np.array([float(r["confirmed_coverage"]) for r in rows])
    edges = np.linspace(0, 1, 21)

    fig, axes = plt.subplots(2, 1, figsize=(5.0, 4.1), sharex=True)
    spec = (
        (axes[0], cc, GRAY, f"数量代理 C_count（均值 {cc.mean():.3f}）", int((cc > 0.999).sum())),
        (axes[1], cm, BLUE, f"可确认覆盖率 C_map（均值 {cm.mean():.3f}）", int((cm < 1e-9).sum())),
    )
    for ax, v, color, title, extreme in spec:
        cnt, _ = np.histogram(v, bins=edges)
        pct = cnt / len(v) * 100
        ax.bar(edges[:-1], pct, width=0.05, align="edge", color=color)
        ax.set_ylim(0, 112)
        ax.set_yticks([0, 50, 100], ["0%", "50%", "100%"])
        ax.set_title(title, loc="left", fontsize=14, pad=6)
        ax.tick_params(axis="y", labelsize=13)
        strip(ax)
        # 标出堆积的那一根：C_count 堆在 1.0（标签放左侧），C_map 堆在 0（标签放右侧）
        i = int(np.argmax(pct))
        right_edge = i == len(pct) - 1
        ax.text(edges[i] - 0.008 if right_edge else edges[i + 1] + 0.008,
                pct[i] - 4, f"{extreme / len(v):.1%}", va="top",
                ha="right" if right_edge else "left", fontsize=14, color=INK)
    axes[1].set_xticks([0, 0.25, 0.5, 0.75, 1], ["0", "0.25", "0.5", "0.75", "1"])
    axes[1].set_xlabel(f"每个频道的覆盖率（n = {len(cc):,} 个有字段的频道）", fontsize=12.5)
    fig.subplots_adjust(left=0.13, right=0.98, top=0.93, bottom=0.13, hspace=0.42)
    save(fig, "f3_coverage.png")
    return cc, cm


# ---------------------------------------------------------------- 图 4：line 占比随创建年份
def fig_time():
    with open(PROC / "channels.csv", encoding="utf-8") as f:
        ygroup = {r["channel_id"]: year_group(r.get("created_at", "")) for r in csv.DictReader(f)}
    cnt = defaultdict(Counter)
    with open(PROC / "charts.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            cnt[ygroup.get(r["channel_id"], "missing")][(r["chart_type"] or "unknown").lower()] += 1

    groups = ["2011-2015", "2016", "2017", "2018"]
    tot = [sum(cnt[g].values()) for g in groups]
    line = [cnt[g]["line"] for g in groups]
    unk = [cnt[g]["unknown"] for g in groups]
    raw = [a / b * 100 for a, b in zip(line, tot)]
    adj = [a / (b - c) * 100 for a, b, c in zip(line, tot, unk)]

    # 与 evaluation/temporal_category.json 对一下，防止分组口径漂移
    ref = {r["group"]: r for r in load("evaluation/temporal_category.json")["year_groups"]}
    for g, t, r in zip(groups, tot, raw):
        assert t == ref[g]["chart_count"], (g, t, ref[g]["chart_count"])
        assert abs(r / 100 - ref[g]["line_share"]) < 0.0006, (g, r, ref[g]["line_share"])

    fig, ax = plt.subplots(figsize=(6.2, 4.5))
    x = np.arange(len(groups))
    w = 0.46
    b1 = ax.bar(x - w / 2 - 0.03, raw, w, color=GRAY, label="直接计算")
    b2 = ax.bar(x + w / 2 + 0.03, adj, w, color=BLUE, label="剔除识别不出类型的图表后")
    # 数值写在柱子里：相邻两根柱子的数值很接近，写在柱顶会挤在一起
    ax.bar_label(b1, labels=[f"{v:.1f}%" for v in raw], padding=-15, color=INK, fontsize=12)
    ax.bar_label(b2, labels=[f"{v:.1f}%" for v in adj], padding=-15, color="white", fontsize=12)
    ax.set_xticks(x, [g.replace("-", "–") + f"\n{t:,} 张" for g, t in zip(groups, tot)])
    ax.set_ylim(0, 100)
    ax.set_yticks([0, 20, 40, 60, 80, 100], ["0%", "20%", "40%", "60%", "80%", "100%"])
    ax.set_ylabel("line 图占比", fontsize=13)
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1.0), ncol=2, frameon=False, fontsize=13,
              borderaxespad=0.2, handlelength=1.4, columnspacing=1.6)
    strip(ax)
    fig.subplots_adjust(left=0.11, right=0.99, top=0.87, bottom=0.12)
    save(fig, "f4_time.png")
    return dict(zip(groups, zip(raw, adj, unk, tot)))


# ---------------------------------------------------------------- 图 5：类别对比
def fig_category():
    items = sorted(load("evaluation/temporal_category.json")["category_groups"],
                   key=lambda r: -float(r["mean_confirmed_coverage"]))
    cov = [float(r["mean_confirmed_coverage"]) * 100 for r in items]
    ls = [r["line_share"] * 100 for r in items]
    labels = [f"{CAT_CN[r['group']]}（{r['channel_count']}）" for r in items]

    fig, axes = plt.subplots(1, 2, figsize=(6.3, 4.3), sharey=True)
    y = np.arange(len(items))[::-1]
    spec = ((axes[0], ls, GRAY, "line 图占比"), (axes[1], cov, BLUE, "可确认覆盖率 C_map"))
    for ax, v, color, title in spec:
        ax.barh(y, v, color=color, height=0.62)
        ax.set_xlim(0, 100)
        ax.set_xticks([0, 50, 100], ["0%", "50%", "100%"])
        ax.set_title(title, loc="left", fontsize=14.5, pad=6)
        ax.tick_params(axis="y", length=0, pad=4, labelsize=13.5)
        strip(ax)
        for yi, s in zip(y, v):
            ax.text(s + 1.5, yi, f"{s:.1f}%", va="center", fontsize=12.5)
    axes[0].set_yticks(y, labels)
    fig.subplots_adjust(wspace=0.22, left=0.29, right=0.985, top=0.92, bottom=0.08)
    save(fig, "f5_category.png")
    return dict(zip((r["group"] for r in items), zip(ls, cov)))


if __name__ == "__main__":
    FIG.mkdir(exist_ok=True)
    print("图1 图表类型:", fig_types()[0])
    ls = fig_category_line()
    print("图2 line 占比范围: %.1f%% ~ %.1f%%" % (min(ls), max(ls)))
    cc, cm = fig_coverage()
    print("图3 C_count 均值 %.4f / C_map 均值 %.4f / n=%d" % (cc.mean(), cm.mean(), len(cc)))
    print("图4 (直接, 剔除后, 识别不出数, 总数):", fig_time())
    print("图5 (line占比, C_map):", fig_category())
    from PIL import Image
    for p in sorted(FIG.glob("f*.png")):
        w, h = Image.open(p).size
        print(f"  {p.name}: {w}x{h}  {w / 200:.2f}in x {h / 200:.2f}in")
