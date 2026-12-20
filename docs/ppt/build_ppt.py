# -*- coding: utf-8 -*-
"""答辩 PPT（12 页，白底、无装饰）。

运行：python docs/ppt/make_charts.py && python docs/ppt/build_ppt.py
页面上的关键数字读自 results/ 与 data/processed/，与三份个人报告同源。
成员二、三的姓名未知，封面与分工页用「成员二」「成员三」占位，由本人替换。
正文里的换行是手动控制的（\\n），不依赖 PowerPoint 自动折行，避免一行只剩一两个字。
"""
from __future__ import annotations

import csv
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from lxml import etree
from PIL import Image, ImageFont
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.lang import MSO_LANGUAGE_ID
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_AUTO_SIZE, MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FIG = HERE / "figures"
RES = ROOT / "results"
PROC = ROOT / "data" / "processed"
OUT = HERE / "第10组_ThingSpeak_答辩PPT.pptx"
sys.path.insert(0, str(ROOT / "src"))

# ---------------------------------------------------------------- 版式
W, H = 13.333, 7.5
ML, MR = 0.85, 0.85
CW = W - ML - MR
HEI, SONG, TNR, ARIAL = "SimHei", "SimSun", "Times New Roman", "Arial"
INK = RGBColor(0x1F, 0x1F, 0x1F)
DIM = RGBColor(0x59, 0x59, 0x59)
BLUE = RGBColor(0x1A, 0x44, 0x80)
RULE = "3A3A3A"
NO_STYLE = "{2D5ABB26-0587-4C30-8999-92F81FD0307C}"  # No Style, No Grid
B = {"color": BLUE}  # 关键数字的强调色
L, C, R = PP_ALIGN.LEFT, PP_ALIGN.CENTER, PP_ALIGN.RIGHT


def load(rel: str):
    with open(RES / rel, encoding="utf-8") as f:
        return json.load(f)


# ---------------------------------------------------------------- 数字（全部读自结果文件）
DQ = load("reproduction/data_quality.json")
CMP = load("reproduction/comparison.json")
MS = load("matching/matching_summary.json")
COR = load("matching/correlation.json")
RB = load("evaluation/robustness.json")
TC = load("evaluation/temporal_category.json")


def mapping_counts() -> dict:
    c = Counter()
    with open(PROC / "mapping.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            c[r["mapping_status"]] += 1
    return dict(c)


def unlabeled_share() -> tuple[int, int]:
    n = k = 0
    with open(PROC / "charts.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            n += 1
            u = r["chart_url"] or ""
            k += "title=" not in u and "yaxis=" not in u
    return k, n


def year_groups() -> list[dict]:
    """与 src/temporal.py 同一套分组：各组 line 占比、识别不出类型的占比、剔除后的占比。"""
    from temporal import year_group

    with open(PROC / "channels.csv", encoding="utf-8") as f:
        yg = {r["channel_id"]: year_group(r.get("created_at", "")) for r in csv.DictReader(f)}
    cnt = defaultdict(Counter)
    with open(PROC / "charts.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            cnt[yg.get(r["channel_id"], "missing")][(r["chart_type"] or "unknown").lower()] += 1
    ref = {r["group"]: r for r in TC["year_groups"]}
    out = []
    for g in ("2011-2015", "2016", "2017", "2018"):
        tot = sum(cnt[g].values())
        line, unk = cnt[g]["line"], cnt[g]["unknown"]
        assert tot == ref[g]["chart_count"] and abs(line / tot - ref[g]["line_share"]) < 0.0006, g
        out.append({"group": g, "total": tot, "line": line, "unknown": unk,
                    "raw": line / tot, "adj": line / (tot - unk), "miss": unk / tot})
    return out


# ---------------------------------------------------------------- 文字工具
_BOXES: list[tuple] = []  # 页, 首句, x, y, w, h, 估算高度, 最满一行的占比


def _run(p, text, size, ea=SONG, color=INK, bold=False, latin=TNR):
    r = p.add_run()
    r.text = text
    f = r.font
    f.size, f.bold, f.name = Pt(size), bold, latin
    f.color.rgb = color
    f.language_id = MSO_LANGUAGE_ID.SIMPLIFIED_CHINESE
    rPr = r._r.get_or_add_rPr()
    for tag, face in (("a:ea", ea), ("a:cs", latin)):
        el = rPr.find(qn(tag))
        if el is None:
            el = etree.SubElement(rPr, qn(tag))
        el.set("typeface", face)
    return r


def _add_text(p, text, size, ea=SONG, color=INK, bold=False, latin=TNR):
    """写入一段文字；\\n 处插入手动换行。"""
    for i, part in enumerate(text.split("\n")):
        if i:
            p.add_line_break()
        _run(p, part, size, ea, color, bold, latin)


def _norm(segs):
    return [(s, {}) if isinstance(s, str) else s for s in (segs if not isinstance(segs, str) else [segs])]


_CJK = r"\u2E80-\u9FFF\uFF00-\uFFEF\u3000-\u303F\u2018\u2019\u201C\u201D\u2014\u2026\u00B7\u2192\u03C1"
_FONTS: dict = {}


def _width_pt(text: str, size: float) -> float:
    """按「西文 Times、中文宋体」量宽，用来估算折行。"""
    total = 0.0
    for chunk in re.findall(f"[{_CJK}]+|[^{_CJK}]+", text):
        path = "C:/Windows/Fonts/simsun.ttc" if re.match(f"[{_CJK}]", chunk) else "C:/Windows/Fonts/times.ttf"
        key = (path, int(size * 10))
        if key not in _FONTS:
            _FONTS[key] = ImageFont.truetype(path, int(size * 10))
        total += _FONTS[key].getlength(chunk) / 10
    return total


def _wrap(segs, avail: float, size: float) -> list[float]:
    """模拟折行，返回每一行的估算宽度（pt）。"""
    widths, cur = [], 0.0
    for text, opt in _norm(segs):
        s = opt.get("size", size)
        for pi, part in enumerate(text.split("\n")):
            if pi:
                widths.append(cur)
                cur = 0.0
            for tok in re.findall(r"[A-Za-z0-9_\.%,:;\-/=\[\]'\"()+\s]+|.", part):
                tw = _width_pt(tok, s)
                if cur + tw > avail + 0.5 and cur > 0:
                    widths.append(cur)
                    cur = 0.0
                    if not tok.strip():
                        continue
                cur += tw
    widths.append(cur)
    return widths


class Box:
    """一个文本框。para() 往里追加段落，并估算高度、记录最满的一行供预检。"""

    def __init__(self, slide, page, x, y, w, h, anchor=MSO_ANCHOR.TOP):
        tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        tf = tb.text_frame
        tf.word_wrap = True
        tf.auto_size = MSO_AUTO_SIZE.NONE
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
        tf.vertical_anchor = anchor
        self.tf, self.page, self.x, self.y, self.w, self.h = tf, page, x, y, w, h
        self.used, self.first_text, self.fill = 0.0, "", 0.0

    def para(self, segs, size=20, ea=SONG, color=INK, bullet=False, line=1.25,
             space_after=12, align=L, latin=TNR, indent=0.0):
        first = not self.tf.paragraphs[0].runs and len(self.tf.paragraphs) == 1
        p = self.tf.paragraphs[0] if first else self.tf.add_paragraph()
        p.alignment, p.line_spacing = align, line
        p.space_before, p.space_after = Pt(0), Pt(space_after)
        for text, opt in _norm(segs):
            _add_text(p, text, opt.get("size", size), opt.get("ea", ea),
                      opt.get("color", color), opt.get("bold", False), opt.get("latin", latin))
        hang = 0.3 if bullet else 0.0
        if bullet or indent:
            pPr = p._p.get_or_add_pPr()
            pPr.set("marL", str(int(Inches(hang or indent))))
            pPr.set("indent", str(-int(Inches(hang))))
            if bullet:
                etree.SubElement(pPr, qn("a:buFont")).set("typeface", "Arial")
                etree.SubElement(pPr, qn("a:buChar")).set("char", "•")
        avail = (self.w - max(hang, indent)) * 72
        widths = _wrap(segs, avail, size)
        self.used += (len(widths) * size * 1.2 * line + space_after) / 72
        self.fill = max(self.fill, max(widths) / avail)
        if not self.first_text:
            self.first_text = _norm(segs)[0][0][:18]
        _BOXES.append((self.page, self.first_text, self.x, self.y, self.w, self.h, self.used, self.fill))
        return p


def title(slide, page, text, who=None):
    Box(slide, page, ML, 0.45, CW - 1.6, 0.7).para([text], size=28, ea=HEI, latin=ARIAL, line=1.0, space_after=0)
    if who:
        Box(slide, page, ML, 0.6, CW, 0.35).para([who], size=14, color=DIM, line=1.0, space_after=0, align=R)


def page_no(slide, page, total):
    Box(slide, page, W - MR - 1.5, 6.85, 1.5, 0.3).para([f"{page} / {total}"], size=11, color=DIM, line=1.0,
                                                          space_after=0, align=R)


def notes(slide, text):
    slide.notes_slide.notes_text_frame.text = text


# ---------------------------------------------------------------- 三线表
def _border(cell, side, pt):
    tcPr = cell._tc.get_or_add_tcPr()
    tag = {"L": "a:lnL", "R": "a:lnR", "T": "a:lnT", "B": "a:lnB"}[side]
    for el in tcPr.findall(qn(tag)):
        tcPr.remove(el)
    ln = etree.Element(qn(tag))
    if pt:
        ln.set("w", str(int(Pt(pt))))
        ln.set("cap", "flat")
        ln.set("cmpd", "sng")
        ln.set("algn", "ctr")
        etree.SubElement(etree.SubElement(ln, qn("a:solidFill")), qn("a:srgbClr")).set("val", RULE)
        etree.SubElement(ln, qn("a:prstDash")).set("val", "solid")
    else:
        etree.SubElement(ln, qn("a:noFill"))
    tcPr.insert({"L": 0, "R": 1, "T": 2, "B": 3}[side], ln)


def table(slide, page, x, y, col_w, rows, row_h=0.5, size=18, aligns=None, head_h=None):
    """三线表：顶线、表头线、底线。表头线画在两侧（上一行的下边 + 下一行的上边），
    因为 PowerPoint 对相邻单元格的冲突边框不一定取哪一侧。"""
    t = slide.shapes.add_table(len(rows), len(col_w), Inches(x), Inches(y),
                               Inches(sum(col_w)), Inches((head_h or row_h) + row_h * (len(rows) - 1))).table
    for el in t._tbl.tblPr.findall(qn("a:tableStyleId")):
        el.text = NO_STYLE
    t.first_row, t.horz_banding = False, False
    for i, w in enumerate(col_w):
        t.columns[i].width = Inches(w)
    last = len(rows) - 1
    fill = 0.0
    for r, row in enumerate(rows):
        t.rows[r].height = Inches(head_h if (r == 0 and head_h) else row_h)
        for c, val in enumerate(row):
            cell = t.cell(r, c)
            cell.fill.background()
            cell.margin_left = cell.margin_right = Inches(0.1)
            cell.margin_top = cell.margin_bottom = Inches(0.03)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.text_frame.word_wrap = True
            p = cell.text_frame.paragraphs[0]
            p.alignment = aligns[c] if aligns else (L if c == 0 else C)
            p.line_spacing = 1.0
            for text, opt in _norm(val):
                _add_text(p, text, opt.get("size", size), opt.get("ea", SONG),
                          opt.get("color", INK), opt.get("bold", r == 0))
                fill = max(fill, max(_wrap([(text, opt)], (col_w[c] - 0.2) * 72, size)) / ((col_w[c] - 0.2) * 72))
            for side, pt in (("L", 0), ("R", 0), ("T", 1.5 if r == 0 else (1.0 if r == 1 else 0)),
                             ("B", 1.5 if r == last else (1.0 if r == 0 else 0))):
                _border(cell, side, pt)
    height = (head_h or row_h) + row_h * (len(rows) - 1)
    _BOXES.append((page, f"表格「{rows[0][0]}」", x, y, sum(col_w), height, height, fill))
    return y + height


def picture(slide, name, x, y, w):
    path = FIG / name
    iw, ih = Image.open(path).size
    h = w * ih / iw
    slide.shapes.add_picture(str(path), Inches(x), Inches(y), Inches(w), Inches(h))
    return y + h


def box(slide, x, y, w, h, lines):
    """流程图里的方框：细边线、无填充。lines = [(文本, 字号, 颜色), ...]"""
    sh = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    sh.fill.background()
    sh.line.color.rgb = RGBColor(0x3A, 0x3A, 0x3A)
    sh.line.width = Pt(0.75)
    sh.shadow.inherit = False
    tf = sh.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = Inches(0.1)
    tf.margin_top = tf.margin_bottom = Inches(0.04)
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    for i, (text, size, color) in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment, p.line_spacing = C, 1.15
        p.space_after = Pt(3 if i < len(lines) - 1 else 0)
        _run(p, text, size, SONG, color)
    return sh


def arrow(slide, x1, x2, y):
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y), Inches(x2), Inches(y))
    c.line.color.rgb = RGBColor(0x3A, 0x3A, 0x3A)
    c.line.width = Pt(1.5)
    c.shadow.inherit = False
    etree.SubElement(c.line._get_or_add_ln(), qn("a:tailEnd")).set("type", "triangle")


# ---------------------------------------------------------------- 各页
def s01_cover(s, n):
    Box(s, n, 1.1, 1.5, 10.8, 0.4).para(["智能网络与计算　课程大作业（第 38 题）"], size=18, color=DIM, line=1.0,
                                         space_after=0)
    Box(s, n, 1.1, 1.95, 11.0, 1.1).para(["公开 IoT 云平台数据的应用与可视化分析"], size=40, ea=HEI, latin=ARIAL,
                                          line=1.1, space_after=0)
    Box(s, n, 1.1, 3.1, 11.0, 0.5).para(["对 ThingSpeak 38K 可视化数据的复现与扩展"], size=22, color=DIM, line=1.0,
                                         space_after=0)
    b = Box(s, n, 1.1, 4.9, 10.8, 1.6)
    for line in ("小组成员　刘政　　成员二　　成员三", "指导教师　邹永攀", "2026 年 12 月"):
        b.para([line], size=18, line=1.3, space_after=6)


def s02_background(s, n):
    title(s, n, "一、研究背景与我们的工作", "成员一")
    b = Box(s, n, ML, 1.45, CW, 2.9)
    b.para(["ThingSpeak 是一个公开的 IoT 云平台，传感器数据传上去就能用自带图表做可视化"], bullet=True)
    b.para(["SenSys'22 的论文《ThingSpeak in the Wild》统计了平台上 37,989 张图表，\n"
            "看大家用哪些应用类别、哪些图表类型"], bullet=True)
    b.para(["我们用论文作者公开的静态数据复现这些统计，\n并从字段匹配、时间、类别三个角度做了扩展"], bullet=True)

    w = 3.5
    x0 = (W - (3 * w + 1.1)) / 2
    xs = [x0 + i * (w + 0.55) for i in range(3)]
    specs = (
        [("作者公开的静态数据", 18, INK), ("json / feeds / chart_type", 13, DIM), ("9,078 个频道", 13, DIM)],
        [("统一数据表", 18, INK), ("6 张 CSV", 13, DIM), ("python main.py 一条命令生成", 13, DIM)],
        [("复现与扩展", 18, INK), ("论文统计复现 · 字段匹配", 13, DIM), ("时间与类别差异 · 稳健性检验", 13, DIM)],
    )
    for x, lines in zip(xs, specs):
        box(s, x, 4.55, w, 1.3, lines)
    arrow(s, xs[0] + w + 0.08, xs[1] - 0.08, 5.2)
    arrow(s, xs[1] + w + 0.08, xs[2] - 0.08, 5.2)


def s03_cleaning(s, n):
    title(s, n, "二、数据清洗", "成员一")
    st = DQ["json_parse_status"]
    b = Box(s, n, ML, 1.6, 6.1, 4.6)
    b.para([f"原始 JSON 有 {st['repaired'] / DQ['json_files']:.1%} 不能直接解析，\n"
            "损坏方式完全相同：\n空数组被截断成了 \"tags\": ],"], bullet=True)
    b.para([f"补回空数组后重新解析，修复率 {DQ['json_parse_ok_rate']:.2%}；\n"
            "仍然失败的文件单独记录，不做猜测"], bullet=True)
    b.para(["原始数据只读，\n一条命令就能重跑：python main.py"], bullet=True)
    table(s, n, 7.38, 1.65, [3.2, 1.9], [
        ["项目", "数量"],
        ["频道 JSON 文件", f"{DQ['json_files']:,}"],
        ["　可直接解析", f"{st['ok']:,}"],
        ["　修复后可解析", f"{st['repaired']:,}"],
        ["　解析失败", f"{st['failed']:,}"],
        ["频道（去重后）", f"{DQ['channels_total']:,}"],
        ["图表", f"{DQ['charts_total_from_links']:,}"],
        ["字段", f"{RB['resource']['data_scale']['fields']:,}"],
    ], row_h=0.5)


def s04_reproduce(s, n):
    title(s, n, "三、论文统计的复现", "成员一")
    r1, r3, r7 = CMP["R1_total"], CMP["R3_category_type"], CMP["R7_language"]
    x = ML + (CW - 10.6) / 2
    table(s, n, x, 1.45, [5.0, 2.8, 2.8], [
        ["指标", "论文", "本文复现"],
        ["可视化总量", f"{r1['paper']['visualizations']:,}", f"{r1['ours']['charts']:,}"],
        ["去重作者数", f"{r1['paper']['users']:,}", f"{r1['ours']['distinct_authors']:,}"],
        ["英语频道占比", "约 30%", f"{r7['english_ratio']:.1%}"],
        ["识别不出类型的图表占比", f"{r3['unknown_type']['paper_share']:.1%}", f"{r3['unknown_type']['share']:.1%}"],
        ["每个类别都偏好 line 图", "成立", "成立"],
        ["每类的图表类型数", "不少于 4 种", f"最少 {r3['check_2_min_types']} 种"],
    ], row_h=0.47)
    gap = r1["paper"]["users"] - r1["ours"]["distinct_authors"]
    b = Box(s, n, x, 4.95, 10.6, 1.6)
    b.para(["原作者脚本 applications_parser.js 也跑了一遍，"
            f"{len(DQ['category_distribution']) - 1} 个类别的计数与作者留下的文件一致"],
           size=16, color=DIM, line=1.2, space_after=8)
    b.para(["三处数值偏差都来自统计口径，不是数据错误：\n"
            f"作者数只差 {gap} 人；英语占比的分母不同（论文约 1.9 万个频道，作者公开 {DQ['channels_total']:,} 个）；\n"
            "识别不出的比例还包含本文没能解析出类型的部分"],
           size=16, color=DIM, line=1.2, space_after=0)


def s05_dist(s, n):
    title(s, n, "四、图表类型与类别偏好", "成员一")
    dist = CMP["R2_type"]["distribution"]
    cats = CMP["R3_category_type"]["categories"]
    shares = sorted(v["line_share"] for v in cats.values())
    picture(s, "f1_chart_types.png", 0.85, 1.5, 5.5)
    picture(s, "f2_category_line.png", 6.95, 1.5, 5.5)
    Box(s, n, 0.85, 5.9, 5.5, 0.5).para(
        [f"line 图 {dist['line']:,} 张，占 {dist['line'] / CMP['R2_type']['total']:.1%}；其余类型都不足 5%"],
        size=16, line=1.25, space_after=0)
    Box(s, n, 6.95, 5.9, 5.5, 0.5).para(
        [f"{len(cats)} 个类别里 line 都是最多的类型，占比 {shares[0]:.0%}–{shares[-1]:.0%}"],
        size=16, line=1.25, space_after=0)


def s06_mapping(s, n):
    title(s, n, "五、图表和字段怎么对应", "成员二")
    k, total = unlabeled_share()
    b = Box(s, n, ML, 1.65, 4.6, 4.5)
    b.para(["问题：一张图画的是哪个字段？"], bullet=True)
    b.para(["图表链接里没有字段编号，\n只能靠标签文字或序号去推断"], bullet=True)
    b.para([f"约 {k / total:.0%} 的图表连标签都没有，\n大部分对应关系只能靠猜"], bullet=True)
    m = mapping_counts()
    rows = [["判断依据", "置信度", "图表数", "占比"]]
    for key, rule, conf in (("confirmed_literal", "标签与字段名完全相同", "可确认"),
                            ("confirmed_semantic", "标签与字段同属一个语义域，\n且域内唯一", "可确认"),
                            ("heuristic_index", "只能按序号推测", "弱证据"),
                            ("unresolved", "无法判断", "—")):
        rows.append([rule, conf, f"{m[key]:,}", f"{m[key] / total:.1%}"])
    table(s, n, 5.95, 1.75, [3.6, 1.0, 1.05, 0.88], rows, row_h=0.8, size=17, head_h=0.6)
    sure = m["confirmed_literal"] + m["confirmed_semantic"]
    Box(s, n, 5.95, 5.9, 6.53, 0.5).para(
        [f"共 {total:,} 张图表，能确认的只有 {sure / total:.1%}"], size=14, color=DIM, line=1.2, space_after=0)


def s07_coverage(s, n):
    title(s, n, "六、图多不等于覆盖准", "成员二")
    picture(s, "f3_coverage.png", 0.85, 1.55, 5.1)
    cc, cm = MS["count_coverage"], MS["confirmed_coverage"]
    sc = COR["correlation_field_vs_chart"]["full_sample"]["spearman_rho"]
    sc2 = COR["correlation_chart_vs_coverage"]["full_sample"]["spearman_rho"]
    b = Box(s, n, 6.25, 1.6, 6.23, 4.5)
    b.para(["数量代理 C_count = min(图表数, 字段数) / 字段数\n",
            ("只比数量，均值 ", {}), (f"{cc['mean']:.3f}", B)], bullet=True, size=18)
    b.para(["可确认覆盖率 C_map 只算确认被画出来的字段\n", ("均值 ", {}), (f"{cm['mean']:.3f}", B),
            "，八成以上的频道是 0"], bullet=True, size=18)
    b.para(["真实覆盖率在两者之间，所以两个数要一起报"], bullet=True, size=18)
    b.para([f"字段数和图表数几乎同步（ρ = {sc:.2f}）\n图表数和 C_map 却几乎无关（ρ = {sc2:.2f}）"], bullet=True, size=18)


def s08_time(s, n):
    title(s, n, "七、时间差异", "成员三")
    g = year_groups()
    e, l8 = g[0], g[-1]
    picture(s, "f4_time.png", 0.85, 1.5, 6.0)
    b = Box(s, n, 7.2, 1.6, 5.28, 4.4)
    b.para(["按频道创建年份分成四组，\n比较各组 line 图的占比"], bullet=True, size=18)
    b.para([f"直接算：2011–2015 组 {e['raw']:.1%}，\n2018 组 {l8['raw']:.1%}"], bullet=True, size=18)
    b.para([f"但早期组有 {e['miss']:.1%} 的图表识别不出类型\n"
            f"（2018 组只有 {l8['miss']:.1%}），占比被压低了"], bullet=True, size=18)
    b.para([f"剔除后是 {e['adj']:.1%} 对 {l8['adj']:.1%}，\n"
            f"差距从 {(l8['raw'] - e['raw']) * 100:.0f} 个百分点缩到 {(l8['adj'] - e['adj']) * 100:.0f} 个"],
           bullet=True, size=18)
    Box(s, n, ML, 6.3, CW, 0.5).para(["注：这是不同创建年份频道的横截面对比，不是同一个频道随时间的变化。"],
                                       size=14, color=DIM, line=1.2, space_after=0)


def s09_category(s, n):
    title(s, n, "八、类别差异", "成员三")
    cats = TC["category_groups"]
    ls = [c["line_share"] for c in cats]
    cv = [c["mean_confirmed_coverage"] for c in cats]
    picture(s, "f5_category.png", 0.85, 1.5, 6.0)
    Box(s, n, 0.85, 5.75, 6.0, 0.4).para(["括号内为该类别的频道数"], size=14, color=DIM, line=1.0, space_after=0)
    b = Box(s, n, 7.2, 1.6, 5.28, 4.8)
    b.para([f"图表类型：{len(cats)} 个主要类别的 line 占比\n都在 {min(ls):.0%}–{max(ls):.0%} 之间，差别不大"],
           bullet=True, size=18)
    b.para([f"可确认覆盖率：{min(cv):.0%}–{max(cv):.0%}\n最高和最低差了约 {max(cv) / min(cv):.1f} 倍"],
           bullet=True, size=18)
    b.para(["更可能反映的是字段命名习惯：\n农业、空气质量类的字段名规范，\n计算机类多是缩写或自造词"],
           bullet=True, size=18)
    b.para(["“无描述率 0%”是标注前提造成的，\n不能当作结论"],
           size=16, color=DIM, line=1.25, space_after=0, indent=0.3)


def s10_robust(s, n):
    title(s, n, "九、稳健性检验", "成员三")
    s1, s2, tm = RB["S1_unknown_type_handling"], RB["S2_rule_change_language"], MS["type_match"]
    Box(s, n, ML, 1.45, CW, 0.9).para(
        ["类型匹配率：在能判断的映射里，温度、湿度这类连续时序字段\n"
         f"确实用了折线类图表的比例，为 {tm['match_rate_on_decidable']:.1%}（能判断的占 {tm['decidable_share']:.1%}）。"],
        size=18, line=1.25, space_after=0)
    table(s, n, ML, 2.4, [2.6, 2.6, 3.5, 2.93], [
        ["检验", "改了什么", "结果", "结论"],
        ["S1 未识别类型图表", "排除 → 计为不匹配",
         f"类型匹配率 {s1['exclude_unknown']['match_rate_on_decidable']:.1%} → "
         f"{s1['unknown_as_mismatch']['match_rate_on_decidable']:.1%}",
         "对口径敏感；\n须同时报出可判断比例"],
        ["S2 关键词表", "多语言改为只用英文",
         f"C_map {s2['full_multilingual']['mean_confirmed_coverage']:.3f} → "
         f"{s2['english_only']['mean_confirmed_coverage']:.3f}",
         "基本不变"],
        ["S3 年份切点", "换了三种切法", "后期组的 line 占比都更高", "结论稳定"],
    ], row_h=0.82, size=17, head_h=0.55)
    Box(s, n, ML, 6.05, CW, 0.6).para(
        ["三种方法的输出含义不同，也没有人工标注的标准答案，所以只做描述性对比，不排名。"],
        size=18, line=1.25, space_after=0)


def s11_summary(s, n):
    title(s, n, "十、总结", "成员一")
    sc = COR["correlation_field_vs_chart"]["full_sample"]["spearman_rho"]
    g = year_groups()
    shrink = 1 - (g[-1]["adj"] - g[0]["adj"]) / (g[-1]["raw"] - g[0]["raw"])
    b = Box(s, n, ML, 1.5, CW, 5.3)
    b.para([f"复现：可视化总量 {DQ['charts_total_from_links']:,} 与论文完全一致；\n"
            "每个类别都偏好 line 图等结论也都成立，偏差都能追溯到统计口径"], bullet=True, size=22)
    b.para([f"扩展：图表数和字段数高度同步（ρ = {sc:.2f}），\n但能确认被画出来的字段平均不到一成"], bullet=True, size=22)
    b.para([f"时间：后期创建的频道更偏好 line 图，\n"
            f"不过差距有 {shrink:.0%} 左右来自早期图表识别不出类型"], bullet=True, size=22)
    b.para(["局限：只有一份 2018 年前后的静态快照，也没有字段级的人工标注，\n"
            "结论不能外推到平台现状"], bullet=True, size=22)


def s12_roles(s, n):
    title(s, n, "十一、成员分工", "成员一")
    table(s, n, ML, 1.6, [2.6, 6.4, 2.63], [
        ["成员", "主要工作", "讲解"],
        ["成员一　刘政", "数据清洗、论文统计复现、误差归因", "第 2–5、11–12 页"],
        ["成员二", "字段提取与图表映射、覆盖率与相关性分析", "第 6–7 页"],
        ["成员三", "时间与类别切分、稳健性检验、工程整合", "第 8–10 页"],
    ], row_h=0.8, head_h=0.55)
    Box(s, n, ML, 5.0, CW, 0.5).para(["以上是我们的汇报，谢谢。"], size=20, line=1.2, space_after=0)


NOTES = {
    1: "【成员一】各位老师好，我们是第 10 组，题目是「公开 IoT 云平台数据的应用与可视化分析」。"
       "我先讲背景、数据和复现部分，之后成员二讲字段匹配，成员三讲时间、类别差异和稳健性。",
    2: "【成员一】ThingSpeak 是一个公开的物联网云平台，数据传上去就能用它自带的图表来看。"
       "SenSys 2022 有一篇论文统计了平台上近三万八千张图表。我们的任务是用作者公开的静态数据把论文的主要统计复现出来，"
       "再往前做三步扩展。没有重新爬数据。整个流程是：原始文件先整理成六张表，后面的分析都从这几张表出发。",
    3: "【成员一】拿到数据遇到的第一个问题是：近九成的频道 JSON 读不了。查下来是同一种损坏，空数组被截断了。"
       "修复是确定性的，只是把缺的半个括号补回去，不改任何内容。修完还有 23 个文件读不出来，如实记录，不做猜测。",
    4: "【成员一】最关键的总量 37,989 和论文完全一致。作者数差 15 个人，属于正常波动。"
       "英语占比和识别不出的比例有偏差：论文的分母和我们的不一样，论文大约一万九千个频道，作者实际公开的是 9,077 个；"
       "识别不出的 7.0% 里面，3.0% 是作者原本就标成未知的，另外 4.0% 是我们没能从链接里解析出类型，这两部分报告里是分开写的。"
       "原作者的脚本我们也跑了一遍，结果和他留下的统计文件一致。",
    5: "【成员一】左边是图表类型，line 占了近八成。右边对应论文的图 2：十四个类别里，line 都是占比最高的类型，"
       "而且每个类别都至少有四种图表类型，这两条和论文的结论一致。",
    6: "【成员二】我负责看每张图到底画的是哪个字段。难点是链接里没有字段编号，只能看图表上的标签文字，或者按序号猜。"
       "按把握程度分了四级：前两级是有文字依据的，算可确认；后两级只靠序号或者完全判断不了，不算进覆盖率。",
    7: "【成员二】如果只比数量，图表数基本都不少于字段数，所以数量代理是 0.976；但能确认被画出来的字段只有 0.096。"
       "这么低不是因为规则太保守，而是将近八成的图表根本没写标签。真实覆盖率在这两个数之间，所以两个要一起报。"
       "另外，图表多的频道并不代表字段被画得更全。",
    8: "【成员三】按创建年份分组，line 占比从 28% 涨到 85%，看起来是很明显的趋势。"
       "但不能直接下结论：早期那组有一半的图表识别不出类型，它们不进分子却占着分母。"
       "把这部分剔除以后，差距从 57 个百分点缩到 33 个，趋势还在，但没有原始数字那么剧烈。",
    9: "【成员三】类别之间，图表类型用得差不多，都在七成左右；但能确认的覆盖率差得比较多，最高和最低差两倍多。"
       "更可能的解释是字段命名的规范程度：农业、空气质量这类项目的字段名很规范，比如 temperature、pm25；"
       "计算机类的项目很多是缩写或者自造词，文本匹配很难命中。"
       "所以这一差异反映的是命名习惯，不能直接当成覆盖质量的好坏。另外表里的「无描述率 0%」是标注前提造成的，不是结论。",
    10: "【成员三】做了三项检验：改未知类型的处理方式，匹配率会变，所以要同时报可判断的比例；"
        "关键词只保留英文，覆盖率基本不变；年份换了三种切法，「后期更偏好 line」都成立。"
        "三种方法没有共同的标准答案，所以我们只做描述性对比，不排准确率。",
    11: "【成员一】总结一下：论文的主要统计都复现出来了，偏差能解释清楚；扩展部分最核心的发现是图多不等于覆盖准；"
        "时间上的趋势成立，但幅度要打折。局限是只有一份静态快照，也没有人工标注。",
    12: "【成员一】这是我们的分工，三份个人报告和代码都已提交。我们的汇报到这里，谢谢各位老师，请老师提问。",
}

PAGES = [s01_cover, s02_background, s03_cleaning, s04_reproduce, s05_dist, s06_mapping,
         s07_coverage, s08_time, s09_category, s10_robust, s11_summary, s12_roles]


def main():
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(W), Inches(H)
    total = len(PAGES)
    for i, build in enumerate(PAGES, 1):
        s = prs.slides.add_slide(prs.slide_layouts[6])
        build(s, i)
        if i > 1:
            page_no(s, i, total)
        notes(s, NOTES[i])
    prs.core_properties.title = "公开 IoT 云平台数据的应用与可视化分析"
    prs.core_properties.author = "第 10 组"
    prs.save(OUT)

    # ---- 预检：估算文字高度、最满的一行、右边界和下边界
    bad = risk = 0
    for page, head, x, y, w, h, used, fill in _BOXES:
        if used > h + 0.05 or x + w > W - 0.5 or y + used > H - 0.3:
            bad += 1
            print(f"  [预检] 第 {page} 页「{head}」估算高 {used:.2f}in > 框高 {h:.2f}in "
                  f"(x+w={x + w:.2f}, 底={y + used:.2f})")
        if fill > 0.93:
            risk += 1
            print(f"  [贴边] 第 {page} 页「{head}」最满一行占 {fill:.0%}，可能被自动折行")
    print(f"{total} 页 -> {OUT.name}；预检问题 {bad} 处，贴边预警 {risk} 处")


if __name__ == "__main__":
    main()
