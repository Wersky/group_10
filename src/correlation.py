# -*- coding: utf-8 -*-
"""
成员二 · 字段数与图表数的相关性分析
======================================
输入：data/processed/matching_metrics.csv（成员二产出）、channels.csv
输出：results/matching/correlation.json
      results/matching/field_chart_scatter.png
      results/matching/chartcount_hist.png

## 分析设计与注意点

分工文档要求计算字段数与图表数的 Pearson、Spearman 相关系数。必须注意：

1. **Pearson 假设线性关系且对异常值敏感**。本数据中图表数呈重尾分布
   （多数频道 1~2 张，极少数上百张），Pearson 会被长尾主导。因此**以 Spearman 为主**，
   Pearson 仅作对照。
2. **相关不等于因果，也不等于覆盖**。字段多、图表多只能说明「数量同步增长」，
   不能说明「每个字段都被单独可视化」——后者由 C_map 衡量。
3. 计算前需**明确排除 F=0 的频道**（无字段无从谈覆盖），并单独报告排除数量。
4. 除全样本外，额外给出**去掉极端值（图表数 ≤ 99 分位）**后的结果，
   用于检验结论是否被少数异常频道绑架。
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.font_manager import fontManager
from scipy import stats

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


def main():
    with (PROC / "matching_metrics.csv").open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    F, V, Cmap = [], [], []
    for r in rows:
        try:
            fi = int(r["field_count"])
            vi = int(r["chart_count"])
        except (TypeError, ValueError):
            continue
        if fi <= 0:
            continue
        F.append(fi)
        V.append(vi)
        Cmap.append(float(r["confirmed_coverage"]) if r["confirmed_coverage"] else 0.0)

    F = np.array(F, dtype=float)
    V = np.array(V, dtype=float)
    Cmap = np.array(Cmap, dtype=float)
    n = len(F)

    def corr(x, y):
        pr = stats.pearsonr(x, y)
        sr = stats.spearmanr(x, y)
        return {
            "pearson_r": round(float(pr.statistic), 4),
            "pearson_p": float(f"{pr.pvalue:.3g}"),
            "spearman_rho": round(float(sr.statistic), 4),
            "spearman_p": float(f"{sr.pvalue:.3g}"),
        }

    full = corr(F, V)

    # 去掉图表数极端值（>99 分位）
    q99 = float(np.percentile(V, 99))
    mask = V <= q99
    trimmed = corr(F[mask], V[mask])

    # 附加：C_map 与图表数的关系（即使图表多，也未必覆盖字段）
    cm_vs_v = corr(V, Cmap)

    out = {
        "n_channels": n,
        "excluded_no_field": len(rows) - n,
        "field_count": {
            "mean": round(float(F.mean()), 3),
            "median": float(np.median(F)),
            "max": int(F.max()),
            "distribution": {str(k): int(v) for k, v in
                             zip(*np.unique(F, return_counts=True))},
        },
        "chart_count": {
            "mean": round(float(V.mean()), 3),
            "median": float(np.median(V)),
            "max": int(V.max()),
            "p99": q99,
        },
        "correlation_field_vs_chart": {
            "full_sample": full,
            "trimmed_le_p99": trimmed,
            "trimmed_threshold": q99,
            "trimmed_n": int(mask.sum()),
        },
        "correlation_chart_vs_coverage": {
            "full_sample": cm_vs_v,
            "note": "图表数与被可确认覆盖率的秩相关；若不显著，说明「图多」不代表「覆盖准」",
        },
        "interpretation": {
            "primary": "以 Spearman 为主，因图表数呈重尾分布，Pearson 易被长尾主导",
            "caveat": "相关仅表示数量同步增减，不能推出「每个字段都被单独可视化」",
        },
    }
    (RES / "correlation.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")

    # ---------------- 散点图（对数轴，加抖动避免重叠）
    fig, ax = plt.subplots(figsize=(8.4, 4.8))
    rng = np.random.default_rng(0)
    jit_f = F + rng.uniform(-0.18, 0.18, n)
    jit_v = np.maximum(V + rng.uniform(-0.25, 0.25, n), 0.4)
    ax.scatter(jit_f, jit_v, s=5, alpha=0.18, color="#4c78a8", edgecolors="none")
    ax.set_yscale("log")
    ax.set_xlabel("有效字段数 F")
    ax.set_ylabel("图表数 V（对数轴）")
    ax.set_title(f"字段数 vs 图表数（n={n:,}；Spearman ρ={full['spearman_rho']:.3f}，"
                 f"Pearson r={full['pearson_r']:.3f}）")
    ax.grid(alpha=0.25)
    plt.tight_layout()
    plt.savefig(RES / "field_chart_scatter.png")
    plt.close()

    # ---------------- 图表数分布（重尾示意）
    fig, ax = plt.subplots(figsize=(8.4, 4.0))
    ax.hist(V, bins=50, color="#b8703d")
    ax.set_xlabel("图表数 V")
    ax.set_ylabel("频道数")
    ax.set_title(f"图表数分布（中位数 {np.median(V):.0f}，均值 {V.mean():.1f}，最大 {int(V.max())}）"
                 f"——重尾分布是必须用 Spearman 的原因")
    ax.grid(axis="y", alpha=0.25)
    plt.tight_layout()
    plt.savefig(RES / "chartcount_hist.png")
    plt.close()

    print(f"[correlation] n={n}（排除无字段 {len(rows)-n}）")
    print(f"  全样本:  Pearson r={full['pearson_r']:.3f}  Spearman ρ={full['spearman_rho']:.3f}")
    print(f"  去极端(≤{q99:.0f}): Pearson r={trimmed['pearson_r']:.3f}  Spearman ρ={trimmed['spearman_rho']:.3f}")
    print(f"  图表数 vs 覆盖率: Spearman ρ={cm_vs_v['spearman_rho']:.3f} (p={cm_vs_v['spearman_p']:.2g})")
    return out


if __name__ == "__main__":
    main()
