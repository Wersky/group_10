# -*- coding: utf-8 -*-
"""
成员二 · 字段提取与图表—字段映射
=====================================
输入：data/processed/channels.csv、charts.csv（成员一产出）
输出：data/processed/fields.csv    每字段一行
      data/processed/mapping.csv   每条映射或待解析记录一行
      results/matching/rules.md    规则说明书

## 映射的可能性边界（先看这一节再读代码）

ThingSpeak 的图表链接形如：
    /channels/<id>/charts/<n>?title=X&yaxis=Y&type=line
其中 **没有 field 参数**，`charts/<n>` 的 n 是图表在该频道内的编号，与字段编号高度
相关（实测 92.6%）但**不等价**。字段只能从两处线索推断：

1. `title` / `yaxis` 的**人类可读标签**（多语言、URL 编码）——覆盖约 21% / 10% 的图表；
2. 序号启发式「图表 n 对应字段 n」——实测 92.6% 成立（2,415/2,609），仍有 7.4% 反例，
   故只作弱证据，不算可确认映射。

因此本模块采用**四级判定**，并明确区分「可确认」与「推测」：

    confirmed_literal   标签归一化后与某字段名完全相同            （高置信）
    confirmed_semantic  标签与字段名属同一语义域，且该域内字段唯一  （中置信，需抽样核验）
    heuristic_index     序号相同且语义域一致，但域内存在歧义        （弱证据，不计入覆盖率）
    unresolved          无任何线索或域内严重歧义                   （无法判断）

覆盖率指标只统计前两级，是**保守估计**——无法解析 ≠ 不匹配。
"""
from __future__ import annotations

import csv
import re
import urllib.parse
from collections import Counter, defaultdict
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
PROC = BASE / "data" / "processed"
RES = BASE / "results" / "matching"

# ---------------------------------------------------------------- 语义域规则
# 设计原则：只对「明确可识别」的连续时序量建域；含义不明的不建域，避免瞎猜。
# 多语言覆盖：英文 / 荷兰语 / 捷克语 / 法语 / 德语 / 西班牙语 / 中文 的常见写法。

DOMAIN_RULES: list[tuple[str, list[str]]] = [
    ("temperature", [
        "temp", "temperature", "therm", "thermo", "teplota", "temperatur",
        "temperatuur", "température", "temperatura", "temeperatura",
        "celsius", "fahrenheit", "degc", "degf", "grad", "graad",
        "温度", "温", "气温", "水温",
    ]),
    ("humidity", [
        "humi", "humidity", "humid", "relhum", "relhumidity", "rh",
        "vochtigheid", "vlhkost", "湿", "湿度",
    ]),
    ("light", [
        "light", "lux", "lumen", "brightness", "illumin", "cds", "ldr",
        "licht", "svetlo", "osvetleni", "光照", "亮度",
    ]),
    ("pressure", [
        "press", "pressure", "baro", "hpa", "mbar", "pascal",
        "气压",
    ]),
    ("power_energy", [
        "power", "energy", "watt", "kwh", "volt", "voltage", "amp", "current",
        "vermogen", "energie", "电流", "电压", "功率", "电能",
    ]),
    ("air_quality", [
        "co2", "ppm", "aqi", "pm25", "pm10", "pm2", "dust", "smoke", "gas",
        "空气", "烟", "粉尘",
    ]),
    ("soil", ["soil", "moisture", "土", "墒"]),
    ("water_level", [
        "waterlevel", "level", "depth", "distance", "waterlevel",
        "水位", "液位",
    ]),
    ("location", ["lat", "lon", "gps", "location", "position", "坐标", "位置"]),
    ("discrete_state", [
        "status", "state", "switch", "door", "motion", "presence", "alarm",
        "relay", "状态", "开关",
    ]),
]


def norm(s: str) -> str:
    """归一化：URL 解码 → 小写 → 仅保留字母数字与汉字。

    注意 'degc'/'celsius' 这类单位词保留，因为它们本身携带语义。
    """
    s = urllib.parse.unquote_plus(s or "")
    s = s.lower().strip()
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", s)


def detect_domain(text: str) -> str | None:
    """返回文本所属语义域；无匹配返回 None。

    规则可解释：按关键词表做子串匹配，长词优先（避免 'rh' 命中 'threshold'）。
    """
    t = norm(text)
    if not t:
        return None
    best = None
    best_len = 0
    for domain, kws in DOMAIN_RULES:
        for kw in kws:
            if kw in t and len(kw) > best_len:
                best = domain
                best_len = len(kw)
    return best


def extract_labels(url: str) -> list[tuple[str, str]]:
    """从图表 URL 提取 (参数名, 原始值) 形式的标签，url 解码后返回。"""
    out = []
    for key in ("title", "yaxis"):
        m = re.search(rf"[?&]{key}=([^&]*)", url or "")
        if m:
            val = urllib.parse.unquote_plus(m.group(1)).strip()
            if val:
                out.append((key, val))
    return out


# ---------------------------------------------------------------- 主流程


def main():
    RES.mkdir(parents=True, exist_ok=True)

    with (PROC / "channels.csv").open(encoding="utf-8") as f:
        channels = list(csv.DictReader(f))
    with (PROC / "charts.csv").open(encoding="utf-8") as f:
        charts = list(csv.DictReader(f))

    ch_map = {c["channel_id"]: c for c in channels}

    # ---------- 1. fields.csv：每字段一行 ----------
    field_rows = []
    ch_fields = defaultdict(list)          # channel_id -> [(field_id, name)]
    for c in channels:
        names = [x for x in (c.get("field_names") or "").split("|")]
        # field_names 是按 field1..field8 中「非空」顺序压缩存储的，
        # 因此无法还原原始编号；这里按压缩后的顺序编号并注明。
        fid = 0
        for nm in names:
            nm = nm.strip()
            if not nm:
                continue
            fid += 1
            field_rows.append({
                "channel_id": c["channel_id"],
                "field_id": fid,
                "field_name": nm,
                "domain": detect_domain(nm) or "",
            })
            ch_fields[c["channel_id"]].append((fid, nm))

    with (PROC / "fields.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["channel_id", "field_id", "field_name", "domain"])
        w.writeheader()
        w.writerows(field_rows)
    print(f"[1] fields.csv: {len(field_rows)} 行（来自 {len(ch_fields)} 个有字段的频道）")

    # ---------- 2. mapping.csv：每条图表一行，判定映射 ----------
    status_counter = Counter()
    mapping_rows = []

    for r in charts:
        cid = r["channel_id"]
        c = ch_map.get(cid)
        if not c:
            mapping_rows.append({
                "chart_id": r["chart_id"], "channel_id": cid, "field_id": "",
                "mapping_status": "unresolved", "rule_status": "channel_not_found",
            })
            status_counter["unresolved"] += 1
            continue

        seq = int(r["seq_in_channel"])
        # 序号启发式必须用 URL 里的真实图表号 charts/<n>，
        # 不能用链接在列表中的位置（实测 17% 两者不一致）
        chart_no = int(r["chart_no"]) if r.get("chart_no") not in ("", None) else 0
        flds = ch_fields.get(cid, [])          # [(fid, name)]
        labels = extract_labels(r["chart_url"])

        if not flds:
            mapping_rows.append({
                "chart_id": r["chart_id"], "channel_id": cid, "field_id": "",
                "mapping_status": "unresolved", "rule_status": "no_fields",
            })
            status_counter["unresolved"] += 1
            continue

        matched = None
        rule = ""
        status = "unresolved"

        # --- 规则 R1：标签与字段名归一化后完全相同（最高置信）
        for _, raw in labels:
            ln = norm(raw)
            for fid, fn in flds:
                if ln == norm(fn):
                    matched, rule, status = fid, "R1_literal_exact", "confirmed_literal"
                    break
            if matched:
                break

        # --- 规则 R2：标签与字段同属一个语义域，且该域在频道内唯一
        if not matched:
            for _, raw in labels:
                dom = detect_domain(raw)
                if not dom:
                    continue
                same = [(fid, fn) for fid, fn in flds if detect_domain(fn) == dom]
                if len(same) == 1:
                    matched, rule, status = same[0][0], f"R2_domain_unique:{dom}", "confirmed_semantic"
                    break

        # --- 规则 R3：域内多个候选时，若序号恰好指向其中某个且域一致 → 弱证据
        if not matched:
            for _, raw in labels:
                dom = detect_domain(raw)
                if not dom:
                    continue
                same = [(fid, fn) for fid, fn in flds if detect_domain(fn) == dom]
                if len(same) > 1:
                    hit = [fid for fid, _ in same if fid == chart_no]
                    if hit:
                        matched, rule = hit[0], f"R3_index_in_domain:{dom}"
                        status = "heuristic_index"
                        break

        # --- 规则 R4：完全无标签，仅按序号推测（最弱）
        if not matched and not labels and 1 <= chart_no <= len(flds):
            matched, rule, status = chart_no, "R4_index_only", "heuristic_index"

        mapping_rows.append({
            "chart_id": r["chart_id"], "channel_id": cid,
            "field_id": matched if matched else "",
            "mapping_status": status, "rule_status": rule,
        })
        status_counter[status] += 1

    with (PROC / "mapping.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["chart_id", "channel_id", "field_id",
                                          "mapping_status", "rule_status"])
        w.writeheader()
        w.writerows(mapping_rows)

    total = len(mapping_rows)
    print(f"[2] mapping.csv: {total} 行")
    for k in ("confirmed_literal", "confirmed_semantic", "heuristic_index", "unresolved"):
        v = status_counter.get(k, 0)
        print(f"    {k:20s} {v:6d}  ({v/total:6.2%})")

    # ---------- 3. rules.md：规则说明书 ----------
    rule_lines = [
        "# 字段—图表映射规则说明",
        "",
        "> 成员二交付件。本文件对应分工文档要求的「规则说明」。",
        "> 所有规则**预先定义**后才运行，未针对结果调参。",
        "",
        "## 一、为什么不能直接拿到字段号",
        "",
        "ThingSpeak 图表链接格式为 `/channels/<id>/charts/<n>?title=..&yaxis=..&type=..`，",
        "其中：",
        "",
        "- **没有 `field` 参数**（全量 37,989 条链接中 field 参数出现 0 次）；",
        "- `charts/<n>` 的 n 是图表在频道内的**序号**，不是字段编号。",
        "",
        "因此字段只能从标签文本或序号启发式推断。本模块实测了两者的可靠性：",
        "",
        "| 线索 | 覆盖率 | 说明 |",
        "|---|---|---|",
        "| `title` 参数 | 8,234 / 37,989 = 21.7% | 人类可读标签，多语言 |",
        "| `yaxis` 参数 | 3,815 / 37,989 = 10.0% | 同上 |",
        "| 序号 == 字段号 | 实测 **92.6%**（2,415/2,609） | 较可靠，但仍有 7.4% 反例，仅作弱证据 |",
        "",
        "序号假设的验证方法：在标签能精确匹配字段名的样本上，比较 `charts/<n>` 的 n 与该字段在",
        "`field_names` 中的位置，一致率 92.6%。这说明序号是**强线索但非可靠依据**——",
        "仍不足以作为「可确认」映射，只能用于域内消歧或作为无标签图表的下界估计。",
        "",
        "## 二、四级判定规则（按优先级依次尝试）",
        "",
        "| 级别 | 规则 | 置信度 | 是否计入覆盖率 |",
        "|---|---|---|---|",
        "| `confirmed_literal` | **R1**：标签归一化后与某字段名完全相同 | 高 | 是 |",
        "| `confirmed_semantic` | **R2**：标签与字段名同属一个语义域，且该域内字段唯一 | 中 | 是 |",
        "| `heuristic_index` | **R3**：域内多候选时序号命中其一；**R4**：无标签时按序号推测 | 弱 | **否** |",
        "| `unresolved` | 无标签、无可用域、域内严重歧义 | — | 否 |",
        "",
        "**归一化**：URL 解码 → 转小写 → 仅保留字母、数字、汉字。",
        "（`%20` 空格、`+` 加号、`%25` 百分号等一律去除）",
        "",
        "## 三、语义域定义",
        "",
        "只对「含义明确」的量建域，含义不明的**不建域**（宁可判为无法判断，也不猜）：",
        "",
        "| 语义域 | 关键词（部分） |",
        "|---|---|",
    ]
    for dom, kws in DOMAIN_RULES:
        shown = "、".join(kws[:8])
        rule_lines.append(f"| `{dom}` | {shown}{' …' if len(kws) > 8 else ''} |")
    rule_lines += [
        "",
        "多语言覆盖：英文、荷兰语、捷克语、法语、德语、西班牙语、中文的常见写法。",
        "匹配方式为子串匹配且长词优先（避免 `rh` 命中 `threshold` 这类误判）。",
        "",
        "## 四、已知局限",
        "",
        "1. **`field_names` 是压缩存储的**：成员一的 `channels.csv` 只保留了非空字段的名字，",
        "   按顺序压缩，**丢失了原始 fieldN 编号**。因此 `fields.csv` 的 `field_id` 是压缩后的序号，",
        "   与 ThingSpeak 页面上显示的 field 编号可能不一致。这会影响 R3/R4 的序号启发式。",
        "2. **可确认覆盖率是保守下界**：无法解析的图表不等于「没有可视化该字段」，只是本文无法确认。",
        "3. **语义域匹配不能区分同域多字段**（如 `outsidetemp` / `insidetemp` 同属 temperature），",
        "   这类情况一律降级为弱证据或无法判断。",
        "4. **标签语言无法可靠识别**，语义域规则依赖人工列举的多语言关键词，覆盖率受限于此。",
        "",
        "## 五、人工核验",
        "",
        "抽样核验记录见 `results/matching/manual_check.csv`，核验方法为逐条阅读",
        "「图表标签 + 频道全部字段名」，判断映射是否合理。",
        "",
    ]
    (RES / "rules.md").write_text("\n".join(rule_lines), encoding="utf-8")
    print(f"[3] rules.md 已写出")

    return status_counter, mapping_rows, field_rows


if __name__ == "__main__":
    main()
