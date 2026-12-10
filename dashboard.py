# -*- coding: utf-8 -*-
"""
ThingSpeak 项目 · 可选可视化看板（Streamlit）
===============================================
分工文档中的可选展示模块。**不安装 streamlit 也能完成全部分析**——
本文件只在需要演示时使用。

启动：
    pip install streamlit
    streamlit run dashboard.py

设计说明：
- 只读取 results/ 与 data/processed/ 中已生成的产物，不重新计算，
  因此看板启动是秒级的，且与命令行结果必然一致。
- 若某阶段尚未运行，对应页面会给出明确提示而不是报错。
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st

BASE = Path(__file__).resolve().parent
PROC = BASE / "data" / "processed"
RES = BASE / "results"

st.set_page_config(page_title="ThingSpeak 可视化分析", page_icon="📊", layout="wide")

st.title("ThingSpeak 公开数据可视化分析")
st.caption("第 38 题 · 复现《ThingSpeak in the Wild》并扩展字段—图表匹配分析")


def load_json(p: Path):
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


# ------------------------------------------------ 侧栏：数据状态
with st.sidebar:
    st.header("数据状态")
    items = {
        "统一频道表": PROC / "channels.csv",
        "统一图表表": PROC / "charts.csv",
        "字段表": PROC / "fields.csv",
        "映射表": PROC / "mapping.csv",
        "覆盖率指标": PROC / "matching_metrics.csv",
        "时间/类别切分": PROC / "temporal_category.csv",
    }
    for name, p in items.items():
        st.write(("✅ " if p.exists() else "⬜ ") + name)

    st.divider()
    st.caption("未生成的项请先运行 `python main.py`")

tab1, tab2, tab3, tab4 = st.tabs(["概览与复现", "字段—图表匹配", "时间与类别", "稳健性"])

# ------------------------------------------------ 概览
with tab1:
    dq = load_json(RES / "reproduction" / "data_quality.json")
    if not dq:
        st.info("请先运行 `python main.py --stage 1` 生成清洗结果。")
    else:
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("频道数", f"{dq['channels_total']:,}")
        c2.metric("图表数", f"{dq['charts_total_author']:,}")
        c3.metric("英语频道占比", f"{dq['english_ratio']:.1%}")
        c4.metric("json 解析成功率", f"{dq['json_parse_ok_rate']:.2%}")

        st.subheader("与论文的对照")
        comp = load_json(RES / "reproduction" / "comparison.json")
        if comp:
            r1 = comp["R1_total"]
            st.table(pd.DataFrame([
                {"指标": "可视化总量", "本项目": f"{r1['ours']['charts']:,}",
                 "论文": f"{r1['paper']['visualizations']:,}",
                 "偏差": r1["chart_deviation"]},
                {"指标": "去重作者数", "本项目": f"{r1['ours']['distinct_authors']:,}",
                 "论文": f"{r1['paper']['users']:,}",
                 "偏差": r1["author_deviation"]},
                {"指标": "英语频道占比", "本项目": f"{comp['R7_language']['english_ratio']:.1%}",
                 "论文": "约 30%", "偏差": "口径差异"},
            ]))

        st.subheader("复现图表")
        rep_dir = RES / "reproduction"
        for png in sorted(rep_dir.glob("r*.png")):
            st.image(str(png), caption=png.stem, use_container_width=True)

# ------------------------------------------------ 匹配
with tab2:
    ms = load_json(RES / "matching" / "matching_summary.json")
    if not ms:
        st.info("请先运行 `python main.py --stage 3`。")
    else:
        c1, c2, c3 = st.columns(3)
        c1.metric("C_count 均值（上界）", f"{ms['count_coverage']['mean']:.1%}")
        c2.metric("C_map 均值（下界）", f"{ms['confirmed_coverage']['mean']:.1%}")
        c3.metric("类型匹配率", f"{ms['type_match']['match_rate_on_decidable']:.1%}")

        st.warning(
            "真实覆盖率介于 C_map 与 C_count 之间。二者含义不同："
            "C_count 不看内容只看数量，C_map 只统计能确认的映射。"
        )

        m_dir = RES / "matching"
        for png in ["coverage_distribution.png", "coverage_compare.png",
                    "type_match.png", "field_chart_scatter.png", "chartcount_hist.png"]:
            p = m_dir / png
            if p.exists():
                st.image(str(p), caption=png.replace(".png", ""), use_container_width=True)

        rules = m_dir / "rules.md"
        if rules.exists():
            with st.expander("映射规则说明"):
                st.markdown(rules.read_text(encoding="utf-8"))

        mc = m_dir / "manual_check.csv"
        if mc.exists():
            with st.expander("人工抽样核验记录"):
                st.dataframe(pd.read_csv(mc), use_container_width=True)

# ------------------------------------------------ 时间与类别
with tab3:
    tc = PROC / "temporal_category.csv"
    if not tc.exists():
        st.info("请先运行 `python main.py --stage 4`。")
    else:
        df = pd.read_csv(tc)
        st.subheader("按创建年份（横截面对比，非同一频道演化）")
        st.dataframe(df[df.group_type == "year"], use_container_width=True)
        st.subheader("按应用类别")
        st.dataframe(df[df.group_type == "category"], use_container_width=True)

        e_dir = RES / "evaluation"
        for png in ["temporal_trend.png", "category_compare.png"]:
            p = e_dir / png
            if p.exists():
                st.image(str(p), caption=png.replace(".png", ""), use_container_width=True)

# ------------------------------------------------ 稳健性
with tab4:
    rob = load_json(RES / "evaluation" / "robustness.json")
    if not rob:
        st.info("请先运行 `python main.py --stage 5`。")
    else:
        s1 = rob["S1_unknown_type_handling"]
        s2 = rob["S2_rule_change_language"]
        s3 = rob["S3_grouping_change"]

        st.subheader("S1 未知图表类型的处理口径")
        st.table(pd.DataFrame([
            {"口径": "unknown 排除出分母",
             "匹配率": f"{s1['exclude_unknown']['match_rate_on_decidable']:.1%}",
             "可判断比例": f"{s1['exclude_unknown']['decidable_share']:.1%}"},
            {"口径": "unknown 计入不匹配",
             "匹配率": f"{s1['unknown_as_mismatch']['match_rate_on_decidable']:.1%}",
             "可判断比例": f"{s1['unknown_as_mismatch']['decidable_share']:.1%}"},
        ]))

        st.subheader("S2 关键词集变更")
        st.table(pd.DataFrame([
            {"规则": "完整多语言", "C_map 均值": f"{s2['full_multilingual']['mean_confirmed_coverage']:.4f}"},
            {"规则": "仅英文", "C_map 均值": f"{s2['english_only']['mean_confirmed_coverage']:.4f}"},
        ]))
        st.caption(f"多语言增量 {s2['delta']:+.4f}")

        st.subheader("S3 年份切点变更")
        st.table(pd.DataFrame([
            {"切点": "A（逐年）", "分组结果": str(s3["split_A_2011_2015_2016_2017_2018"])},
            {"切点": "B（2015-2016 合并）", "分组结果": str(s3["split_B_2015_2016_merged"])},
            {"切点": "C（二分为早期/后期）", "分组结果": str(s3["split_C_binary"])},
        ]))

        st.subheader("资源开销")
        st.json(rob["resource"])

        md = RES / "evaluation" / "method_comparison.md"
        if md.exists():
            with st.expander("三种方法的对比说明"):
                st.markdown(md.read_text(encoding="utf-8"))

st.divider()
st.caption("数据来源：github.com/lab11/thingspeak-scraper（commit b17aa71）｜仅使用公开静态快照")
