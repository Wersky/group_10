# -*- coding: utf-8 -*-
"""
ThingSpeak 项目 · 统一运行入口
================================
一键复现全流程，或按阶段单独运行。

用法：
    python main.py                  # 跑全部三个阶段
    python main.py --stage 1        # 只跑数据清洗（成员一）
    python main.py --stage 2        # 只跑复现（成员一）
    python main.py --stage 3        # 只跑映射与指标（成员二）
    python main.py --stage 4        # 只跑时间/类别切分（成员三）
    python main.py --stage 5        # 只跑评估与稳健性（成员三）
    python main.py --check          # 只检查环境与数据，不跑
    python main.py --summary        # 只汇总已有结果

阶段依赖：1 → 2/3 → 4 → 5。跳阶段运行会在数据缺失时明确报错。
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent
SRC = BASE / "src"
PROC = BASE / "data" / "processed"
RAW = BASE / "data" / "raw"
RESULTS = BASE / "results"

STAGES = {
    1: ("数据清洗（成员一）", "preprocess.py",
        [PROC / "channels.csv", PROC / "charts.csv"]),
    2: ("论文统计复现（成员一）", "reproduction.py",
        [RESULTS / "reproduction" / "comparison.json"]),
    3: ("字段映射与指标（成员二）", "mapping.py",
        [PROC / "mapping.csv"]),
    4: ("时间与类别切分（成员三）", "temporal.py",
        [PROC / "temporal_category.csv"]),
    5: ("评估与稳健性（成员三）", "evaluation.py",
        [RESULTS / "evaluation" / "robustness.json"]),
}

# 成员二的另外两个模块与阶段 3 同批
STAGE3_EXTRA = ["matching.py", "correlation.py"]


def check_env() -> list[str]:
    problems = []
    if not (RAW / "json").is_dir() or not any((RAW / "json").iterdir()):
        problems.append("data/raw/json/ 缺失或为空（原始数据未拉取）")
    if not (RAW / "chart_type.json").exists():
        problems.append("data/raw/chart_type.json 缺失")
    try:
        import matplotlib  # noqa: F401
    except ImportError:
        problems.append("缺少 matplotlib（pip install -r requirements.txt）")
    try:
        import scipy  # noqa: F401
    except ImportError:
        problems.append("缺少 scipy（成员二相关性分析需要）")
    return problems


def run(script: str) -> tuple[bool, float]:
    path = SRC / script
    if not path.exists():
        print(f"  ✗ 脚本不存在: {path}")
        return False, 0.0
    t0 = time.time()
    r = subprocess.run([sys.executable, str(path)], cwd=str(BASE))
    return r.returncode == 0, time.time() - t0


def summary():
    print("\n" + "=" * 68)
    print("结果汇总")
    print("=" * 68)

    def show(path: Path, keys: list[tuple[str, str]]):
        if not path.exists():
            print(f"  {path.name}: 未生成")
            return
        d = json.loads(path.read_text(encoding="utf-8"))
        print(f"  {path.name}:")
        for k, label in keys:
            cur = d
            for part in k.split("."):
                cur = cur.get(part, {}) if isinstance(cur, dict) else {}
            if cur != {}:
                print(f"    {label}: {cur}")

    show(RESULTS / "reproduction" / "data_quality.json", [
        ("channels_total", "频道数"),
        ("charts_total_from_links", "图表链接数（= 论文 37,989 口径）"),
        ("charts_total_author", "作者可分类图表数（chart_type.json 条数）"),
        ("english_ratio", "英语频道占比"),
        ("json_parse_ok_rate", "json 解析成功率"),
    ])
    show(RESULTS / "matching" / "matching_summary.json", [
        ("count_coverage.mean", "C_count 均值（上界）"),
        ("confirmed_coverage.mean", "C_map 均值（下界）"),
        ("type_match.match_rate_on_decidable", "类型匹配率"),
        ("type_match.decidable_share", "可判断比例"),
    ])
    show(RESULTS / "evaluation" / "robustness.json", [
        ("S1_unknown_type_handling.exclude_unknown.match_rate_on_decidable", "S1 匹配率（排除 unknown）"),
        ("S2_rule_change_language.delta", "S2 多语言增量"),
        ("resource.runtime_seconds_this_module", "评估耗时（秒）"),
    ])

    print("\n产物一览：")
    for p in sorted(RESULTS.rglob("*")):
        if p.is_file():
            print(f"  {p.relative_to(BASE)}  ({p.stat().st_size // 1024} KB)")


def main() -> int:
    ap = argparse.ArgumentParser(description="ThingSpeak 项目统一入口")
    ap.add_argument("--stage", type=int, choices=[1, 2, 3, 4, 5],
                    help="只运行指定阶段")
    ap.add_argument("--check", action="store_true", help="只检查环境")
    ap.add_argument("--summary", action="store_true", help="只汇总已有结果")
    args = ap.parse_args()

    if args.check:
        probs = check_env()
        if probs:
            print("环境检查发现问题：")
            for p in probs:
                print("  ✗", p)
            print("\n原始数据获取方式见 README.md「数据获取」一节。")
            return 1
        print("环境检查通过：原始数据与依赖均就绪。")
        return 0

    if args.summary:
        summary()
        return 0

    probs = check_env()
    if probs:
        print("环境检查未通过，已中止：")
        for p in probs:
            print("  ✗", p)
        print("\n原始数据获取方式见 README.md「数据获取」一节。")
        return 1

    todo = [args.stage] if args.stage else [1, 2, 3, 4, 5]
    failed = []
    for st in todo:
        name, script, _ = STAGES[st]
        print(f"\n{'=' * 68}\n[阶段 {st}] {name}\n{'=' * 68}")
        ok, dt = run(script)
        print(f"  {'✓ 完成' if ok else '✗ 失败'}  ({dt:.1f}s)")
        if not ok:
            failed.append((st, name))
            break
        if st == 3:
            for extra in STAGE3_EXTRA:
                print(f"  → 附加模块 {extra}")
                ok2, dt2 = run(extra)
                print(f"    {'✓ 完成' if ok2 else '✗ 失败'}  ({dt2:.1f}s)")
                if not ok2:
                    failed.append((st, extra))
                    break

    if failed:
        print("\n运行失败：")
        for st, nm in failed:
            print(f"  阶段 {st} / {nm}")
        return 1

    summary()
    print("\n全流程完成。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
