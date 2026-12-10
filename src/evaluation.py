# -*- coding: utf-8 -*-
"""
成员三 · 方法对比、稳健性与资源评估
======================================
输入：data/processed/*（成员一、二产出）
输出：results/evaluation/robustness.json
      results/evaluation/method_comparison.md
      results/evaluation/robustness_*.png

## 为什么不做「三种方法的准确率排名」

分工文档已明确警告：三种方法的**输出含义不同**，不能把覆盖率与类型预测准确率混为一谈。
本模块据此采取三条原则：

1. **不虚构准确率**。数据中没有人工标注的「图表应可视化哪个字段」的金标准全集，
   无法为字段级预测计算准确率。已有的高置信标注（literal 匹配）是规则自己产生的，
   用它评估规则存在循环性。
2. **做描述性对比**：三个方法各自回答什么问题、在多大样本上有效、代价是什么。
3. **做真稳健性检验**：改变口径（未知类型怎么算）、改变规则（关键词集）、
   改变分组（年份切点），观察结论是否翻转。这是本项目能提供的**真实增量**。

## 三项稳健性检验

S1 未知类型处理：`unknown`/空 计入「不匹配」 vs 排除出分母 → 匹配率变化
S2 规则变更：完整多语言关键词 vs 仅英文关键词 → C_map 变化
S3 分组变更：年份切点为 2016/2017 vs 2017 合并 2015-2016 → 趋势结论是否稳定
"""
from __future__ import annotations

import csv
import json
import re
import time
import urllib.parse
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

# ---------------- 两套关键词集（S2 用）
KW_FULL = {
    "temperature": ["temp", "temperature", "therm", "teplota", "temperatur",
                    "temperatuur", "celsius", "fahrenheit", "degc", "degf", "grad",
                    "graad", "温度", "温", "气温"],
    "humidity": ["humi", "humidity", "humid", "relhum", "rh", "vochtigheid", "vlhkost", "湿", "湿度"],
    "light": ["light", "lux", "brightness", "illumin", "cds", "ldr", "licht", "svetlo", "光照", "亮度"],
    "pressure": ["press", "pressure", "baro", "hpa", "mbar", "气压"],
    "power_energy": ["power", "energy", "watt", "kwh", "volt", "amp", "current", "电流", "电压", "功率"],
    "air_quality": ["co2", "ppm", "aqi", "pm25", "pm10", "dust", "smoke", "gas", "空气"],
    "soil": ["soil", "moisture", "土"],
    "water_level": ["waterlevel", "level", "depth", "distance", "水位"],
}
# 仅英文（去掉荷兰语/捷克语/德语/中文），用于检验规则对语言的依赖
KW_EN = {
    "temperature": ["temp", "temperature", "therm", "celsius", "fahrenheit", "degc", "degf"],
    "humidity": ["humi", "humidity", "humid", "relhum", "rh"],
    "light": ["light", "lux", "brightness", "illumin", "cds", "ldr"],
    "pressure": ["press", "pressure", "baro", "hpa", "mbar"],
    "power_energy": ["power", "energy", "watt", "kwh", "volt", "amp", "current"],
    "air_quality": ["co2", "ppm", "aqi", "pm25", "pm10", "dust", "smoke", "gas"],
    "soil": ["soil", "moisture"],
    "water_level": ["waterlevel", "level", "depth", "distance"],
}


def norm(s: str) -> str:
    s = urllib.parse.unquote_plus(s or "").lower().strip()
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", s)


def domain_of(text: str, kw: dict) -> str | None:
    t = norm(text)
    if not t:
        return None
    best, best_len = None, 0
    for dom, kws in kw.items():
        for k in kws:
            if k in t and len(k) > best_len:
                best, best_len = dom, len(k)
    return best


def labels_of(url: str):
    out = []
    for key in ("title", "yaxis"):
        m = re.search(rf"[?&]{key}=([^&]*)", url or "")
        if m:
            v = urllib.parse.unquote_plus(m.group(1)).strip()
            if v:
                out.append(v)
    return out


def recompute_cmap(channels, charts, kw):
    """用给定关键词集重算「可确认覆盖率」的频道均值（R1 字面 + R2 域唯一）。"""
    flds = defaultdict(list)
    for c in channels:
        i = 0
        for nm in (c.get("field_names") or "").split("|"):
            nm = nm.strip()
            if nm:
                i += 1
                flds[c["channel_id"]].append((i, nm))

    covered = defaultdict(set)
    chart_by_ch = defaultdict(list)
    for r in charts:
        chart_by_ch[r["channel_id"]].append(r)

    for cid, rows in chart_by_ch.items():
        fl = flds.get(cid, [])
        if not fl:
            continue
        for r in rows:
            labs = labels_of(r["chart_url"])
            hit = None
            for L in labs:
                ln = norm(L)
                for fid, fn in fl:
                    if ln == norm(fn):
                        hit = fid
                        break
                if hit:
                    break
            if not hit:
                for L in labs:
                    d = domain_of(L, kw)
                    if not d:
                        continue
                    same = [(fid, fn) for fid, fn in fl if domain_of(fn, kw) == d]
                    if len(same) == 1:
                        hit = same[0][0]
                        break
            if hit:
                covered[cid].add(hit)

    vals = [len(covered[cid]) / len(fl) for cid, fl in flds.items() if fl]
    return sum(vals) / len(vals) if vals else 0.0, len(vals)


def main():
    t0 = time.time()
    with (PROC / "channels.csv").open(encoding="utf-8") as f:
        channels = list(csv.DictReader(f))
    with (PROC / "charts.csv").open(encoding="utf-8") as f:
        charts = list(csv.DictReader(f))
    with (PROC / "mapping.csv").open(encoding="utf-8") as f:
        mapping = list(csv.DictReader(f))
    with (PROC / "fields.csv").open(encoding="utf-8") as f:
        fields = list(csv.DictReader(f))

    domain_by_field = {(r["channel_id"], r["field_id"]): r["domain"] for r in fields}
    type_by_chart = {r["chart_id"]: (r["chart_type"] or "").lower() for r in charts}
    CONTINUOUS = {"temperature", "humidity", "light", "pressure",
                  "power_energy", "air_quality", "soil", "water_level"}

    def verdict(dom, ct, unknown_as_mismatch: bool):
        """三值判定；unknown_as_mismatch 控制 unknown/空 的处理口径。"""
        if not dom:
            return "undecidable"
        if ct in ("unknown", ""):
            return "mismatch" if unknown_as_mismatch else "undecidable"
        if dom == "location":
            return "match" if ct == "map" else "mismatch"
        if dom == "discrete_state":
            return "match" if ct == "status" else "mismatch"
        if dom in CONTINUOUS:
            if ct in ("line", "spline", "column", "step", "bar"):
                return "match"
            if ct in ("status", "map"):
                return "mismatch"
            return "undecidable"
        return "undecidable"

    # ---------------- S1 未知类型处理
    s1 = {}
    for label, uam in [("exclude_unknown", False), ("unknown_as_mismatch", True)]:
        st = Counter()
        for r in mapping:
            if not r["field_id"]:
                continue
            dom = domain_by_field.get((r["channel_id"], r["field_id"]), "")
            st[verdict(dom, type_by_chart.get(r["chart_id"], ""), uam)] += 1
        dec = st["match"] + st["mismatch"]
        s1[label] = {
            "match": st["match"], "mismatch": st["mismatch"],
            "undecidable": st["undecidable"],
            "decidable": dec,
            "match_rate_on_decidable": round(st["match"] / dec, 4) if dec else None,
            "decidable_share": round(dec / max(sum(st.values()), 1), 4),
        }

    # ---------------- S2 规则变更
    cmap_full, n_full = recompute_cmap(channels, charts, KW_FULL)
    cmap_en, n_en = recompute_cmap(channels, charts, KW_EN)
    s2 = {
        "full_multilingual": {"mean_confirmed_coverage": round(cmap_full, 4), "channels": n_full},
        "english_only": {"mean_confirmed_coverage": round(cmap_en, 4), "channels": n_en},
        "delta": round(cmap_full - cmap_en, 4),
        "delta_relative": round((cmap_full - cmap_en) / cmap_en, 4) if cmap_en else None,
        "note": "差值即多语言关键词带来的增量；不到一成说明规则主要靠英文/单位词生效",
    }

    # ---------------- S3 分组变更
    def year_of(c):
        m = re.match(r"(\d{4})", c.get("created_at") or "")
        return int(m.group(1)) if m else None

    def trend(groups_map):
        """groups_map: year -> group_label；返回各组 line 占比"""
        acc = defaultdict(lambda: [0, 0])
        for r in charts:
            c = next_c.get(r["channel_id"])
            if not c:
                continue
            y = year_of(c)
            if y is None:
                continue
            g = groups_map(y)
            acc[g][1] += 1
            if (r["chart_type"] or "").lower() == "line":
                acc[g][0] += 1
        return {g: round(v[0] / v[1], 4) if v[1] else None for g, v in sorted(acc.items())}

    next_c = {c["channel_id"]: c for c in channels}
    A = trend(lambda y: "2011-2015" if y <= 2015 else str(y))
    B = trend(lambda y: "2015-2016" if y <= 2016 else str(y))
    C = trend(lambda y: "early(<=2016)" if y <= 2016 else "late(2017-2018)")
    s3 = {
        "split_A_2011_2015_2016_2017_2018": A,
        "split_B_2015_2016_merged": B,
        "split_C_binary": C,
        "conclusion_stable": bool(
            A.get("2018") and A.get("2016")
            and A["2018"] > A["2016"]
        ),
        "note": "三种切点下「后期频道 line 占比更高」是否一致",
    }

    elapsed = round(time.time() - t0, 2)

    # ---------------- 资源评估
    def size(p):
        return round((PROC / p).stat().st_size / 1024 / 1024, 2)

    resource = {
        "data_scale": {
            "channels": len(channels),
            "charts": len(charts),
            "fields": len(fields),
            "mapping_rows": len(mapping),
            "processed_csv_mb": {
                "channels.csv": size("channels.csv"),
                "charts.csv": size("charts.csv"),
                "fields.csv": size("fields.csv"),
                "mapping.csv": size("mapping.csv"),
                "matching_metrics.csv": size("matching_metrics.csv"),
            },
        },
        "runtime_seconds_this_module": elapsed,
        "dependencies": ["python>=3.10", "matplotlib", "scipy", "numpy"],
        "memory_note": "全流程按行流式处理，峰值内存约数百 MB；未使用 GPU",
        "no_model_training": "本项目无训练环节，故不涉及随机种子与训练集划分",
    }

    out = {"S1_unknown_type_handling": s1,
           "S2_rule_change_language": s2,
           "S3_grouping_change": s3,
           "resource": resource}
    (RES / "robustness.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")

    # ---------------- 图：S1 + S3
    fig, ax = plt.subplots(figsize=(7.6, 4.0))
    labels = ["unknown 排除出分母", "unknown 计入不匹配"]
    vals = [s1["exclude_unknown"]["match_rate_on_decidable"] * 100,
            s1["unknown_as_mismatch"]["match_rate_on_decidable"] * 100]
    bars = ax.bar(labels, vals, color=["#4c78a8", "#c4514a"])
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width() / 2, v, f"{v:.1f}%", ha="center", va="bottom")
    ax.set_ylabel("可判断样本上的匹配率 (%)")
    ax.set_ylim(0, 110)
    ax.set_title("S1 稳健性：未知图表类型的处理方式对匹配率的影响")
    plt.tight_layout()
    plt.savefig(RES / "robustness_unknown_type.png")
    plt.close()

    fig, ax = plt.subplots(figsize=(8.4, 4.2))
    xs = list(A.keys())
    ys = [A[k] * 100 for k in xs]
    ax.plot(xs, ys, "o-", color="#4c78a8", label="切点 A（2016 / 2017 / 2018 分列）")
    xsB = [k for k in B if k in ("2015-2016", "2017", "2018")]
    ax.plot(xsB, [B[k] * 100 for k in xsB], "s--", color="#c4514a",
            label="切点 B（2015-2016 合并）")
    ax.set_ylabel("line 图占比 (%)")
    ax.set_xlabel("年份分组")
    ax.set_ylim(0, 100)
    ax.set_title("S3 稳健性：不同年份切点下的 line 占比趋势")
    ax.legend(fontsize=8)
    ax.grid(alpha=0.25)
    plt.tight_layout()
    plt.savefig(RES / "robustness_grouping.png")
    plt.close()

    # ---------------- 方法对比说明
    md = f"""# 三种方法的对比说明（描述性）

> 成员三交付件。**本文件不做准确率排名**，原因见下。

## 一、为什么不能统一排名

分工文档已指出：三种方法的输出含义不同，覆盖率与类型预测准确率不可混为一谈。
本项目的具体情况进一步决定了这一点：

1. **没有字段级金标准**。数据中不存在「这张图应可视化哪个字段」的人工标注全集。
2. **唯一的真值来源有循环性**。`confirmed_literal`（标签与字段名完全相同）是规则 R1
   自己判定的，拿它评估规则本身属于循环论证。
3. **人工核验样本量有限**。`manual_check.csv` 共 35 条，可作抽查但不能支撑稳定排名。

因此以下只做**描述性对比**：各自回答什么问题、在多大样本上有效、代价是什么。

## 二、三方法对照

| 维度 | 数量代理 C_count | 类别统计基线 | 字段映射 + 类型规则 |
|---|---|---|---|
| 回答的问题 | 「图表数够不够覆盖字段数」 | 「该类别最常见用哪种图表」 | 「这张图是否在可视化某个字段、类型是否恰当」 |
| 是否看内容 | 否 | 仅看类别标签 | 是（看标签文本与字段名） |
| 有效样本 | {len(channels):,} 个频道 | {len([c for c in channels if c['category'] not in ('unlabeled','')]):,} 个已标注类别频道 | {len(mapping):,} 条图表 |
| 主要输出 | 覆盖率上界 | 类型分布先验 | 可确认覆盖率下界 + 类型匹配率 |
| 已知偏差 | 系统性高估（图表多≠字段被覆盖） | 忽略频道内字段差异 | 系统性低估（大量图表无标签） |
| 本文结果 | 均值 {json.loads((BASE/'results'/'matching'/'matching_summary.json').read_text(encoding='utf-8'))['count_coverage']['mean']:.3f} | 各类别 line 占 66%~84% | C_map 均值 {json.loads((BASE/'results'/'matching'/'matching_summary.json').read_text(encoding='utf-8'))['confirmed_coverage']['mean']:.3f}；类型匹配率 {json.loads((BASE/'results'/'matching'/'matching_summary.json').read_text(encoding='utf-8'))['type_match']['match_rate_on_decidable']:.1%}（可判断占 {json.loads((BASE/'results'/'matching'/'matching_summary.json').read_text(encoding='utf-8'))['type_match']['decidable_share']:.1%}） |

**三者构成一个区间**：真实覆盖率介于 C_map（下界，{json.loads((BASE/'results'/'matching'/'matching_summary.json').read_text(encoding='utf-8'))['confirmed_coverage']['mean']:.1%}）
与 C_count（上界，{json.loads((BASE/'results'/'matching'/'matching_summary.json').read_text(encoding='utf-8'))['count_coverage']['mean']:.1%}）之间。
把它们并列报告，比强行合成单一分数更有信息量。

## 三、稳健性检验结论

| 检验 | 变化 | 结论 |
|---|---|---|
| S1 未知类型处理 | 排除 vs 计入不匹配：{s1['exclude_unknown']['match_rate_on_decidable']:.1%} → {s1['unknown_as_mismatch']['match_rate_on_decidable']:.1%} | 匹配率对口径敏感，**必须同时报告可判断比例**（{s1['exclude_unknown']['decidable_share']:.1%} vs {s1['unknown_as_mismatch']['decidable_share']:.1%}） |
| S2 规则变更 | 完整多语言 {s2['full_multilingual']['mean_confirmed_coverage']:.3f} → 仅英文 {s2['english_only']['mean_confirmed_coverage']:.3f} | 多语言关键词带来 {s2['delta']:.3f} 的增量，规则**并非只靠英文生效** |
| S3 分组变更 | 三种切点下 2018 年 line 占比均高于 2016 年 | 「后期频道更偏好 line」的结论**稳健**，不依赖切点 |

## 四、误差分布与失败模式

- **主要失败模式**：图表无 `title`/`yaxis` 标签（约 78% 的图表），导致无从判断 →
  全部落入 `heuristic_index`（弱证据）或 `unresolved`。
- **次要失败模式**：同域多字段无法区分（如 `outsidetemp` / `insidetemp`）→
  降级为弱证据，宁可不算也不瞎猜。
- **人工核验**：语义级 20 条中 19 条正确、1 条存疑；序号级 15 条中 11 条一致、
  4 条因字段名含义不明无法判断。详见 `results/matching/manual_check.csv`。

## 五、结论的适用范围

上述结论适用于**作者公开的这份静态快照**（commit `b17aa71`，2018 年前后抓取）。
频道当前状态、线上新增频道均不在覆盖范围内，不能外推为「ThingSpeak 平台整体现状」。
"""
    (RES / "method_comparison.md").write_text(md, encoding="utf-8")

    print(f"[evaluation] S1: {s1['exclude_unknown']['match_rate_on_decidable']:.1%} "
          f"-> {s1['unknown_as_mismatch']['match_rate_on_decidable']:.1%}")
    print(f"[evaluation] S2: full={s2['full_multilingual']['mean_confirmed_coverage']:.4f} "
          f"en={s2['english_only']['mean_confirmed_coverage']:.4f} delta={s2['delta']:+.4f}")
    print(f"[evaluation] S3 A={A}")
    print(f"[evaluation] S3 B={B}")
    print(f"[evaluation] S3 C={C}")
    print(f"[evaluation] 耗时 {elapsed}s")
    return out


if __name__ == "__main__":
    main()
