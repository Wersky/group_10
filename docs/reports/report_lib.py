# -*- coding: utf-8 -*-
"""
三份个人报告生成器
====================
基于「深圳大学考试答题纸（以论文、报告等形式考核专用）」模板，
生成成员一、二、三各自的个人报告（每份约 6000 字）。

用法：
    python build_reports.py            # 生成全部三份
    python build_reports.py --one 1    # 只生成成员一

说明：
- 成员二、三的姓名/学号未知，模板中留空并在控制台提示，由本人填写。
- 正文接在答题纸表格之后，自动分页。
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from docx import Document
from docx.enum.table import WD_ALIGN_VERTICAL
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

BASE = Path(__file__).resolve().parent
TEMPLATE = BASE / "答题纸模板.docx"

COURSE = "智能网络与计算"
TEACHER = "邹永攀"


# ---------------------------------------------------------------- 排版工具

def set_run(run, name="宋体", size=Pt(12), bold=False):
    run.font.name = name
    run.font.size = size
    run.bold = bold
    rpr = run._element.get_or_add_rPr()
    rf = rpr.find(qn("w:rFonts"))
    if rf is None:
        from docx.oxml import OxmlElement
        rf = OxmlElement("w:rFonts")
        rpr.append(rf)
    rf.set(qn("w:eastAsia"), name)
    rf.set(qn("w:ascii"), "Times New Roman" if name == "宋体" else name)
    rf.set(qn("w:hAnsi"), "Times New Roman" if name == "宋体" else name)


def para(doc, text, size=Pt(12), bold=False, indent=True, align=None,
         space_before=Pt(0), space_after=Pt(4), line=1.5, font="宋体"):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.line_spacing = line
    pf.space_before = space_before
    pf.space_after = space_after
    if indent:
        pf.first_line_indent = Pt(size.pt * 2)
    if align:
        p.alignment = align
    r = p.add_run(text)
    set_run(r, font, size, bold)
    return p


def h1(doc, text):
    return para(doc, text, size=Pt(14), bold=True, indent=False,
                space_before=Pt(14), space_after=Pt(6), font="黑体")


def h2(doc, text):
    return para(doc, text, size=Pt(12), bold=True, indent=False,
                space_before=Pt(10), space_after=Pt(4), font="黑体")


def bullet(doc, text, size=Pt(12)):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.line_spacing = 1.5
    pf.space_after = Pt(3)
    pf.left_indent = Pt(size.pt * 2)
    pf.first_line_indent = Pt(-size.pt)
    r = p.add_run(text)
    set_run(r, "宋体", size)
    return p


def table(doc, header, rows, widths=None, font_size=Pt(10)):
    t = doc.add_table(rows=len(rows) + 1, cols=len(header))
    for style in ("Table Grid", "网格型"):
        try:
            t.style = style
            break
        except KeyError:
            continue
    t.alignment = 1  # center
    for i, h in enumerate(header):
        c = t.rows[0].cells[i]
        c.text = ""
        p = c.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(h)
        set_run(r, "黑体", font_size, True)
    for ri, row in enumerate(rows, 1):
        for ci, val in enumerate(row):
            c = t.rows[ri].cells[ci]
            c.text = ""
            p = c.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if ci else WD_ALIGN_PARAGRAPH.LEFT
            r = p.add_run(str(val))
            set_run(r, "宋体", font_size)
    # 表后留白
    para(doc, "", indent=False, space_after=Pt(2))
    return t


def caption(doc, text):
    return para(doc, text, size=Pt(10), indent=False,
                align=WD_ALIGN_PARAGRAPH.CENTER, space_after=Pt(8))


def figure(doc, path: Path, cap: str, width_in: float = 5.4):
    if not path.exists():
        return
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(6)
    p.add_run().add_picture(str(path), width=Cm(width_in * 2.54))
    caption(doc, cap)


def _clear_cell(cell):
    """清空单元格内所有段落文本（保留段落对象）。"""
    for p in cell.paragraphs:
        for r in list(p.runs):
            r._element.getparent().remove(r._element)


def _put(cell, text, size=Pt(10.5), bold=False):
    _clear_cell(cell)
    p = cell.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(text)
    set_run(r, "宋体", size, bold)


def fill_sheet(doc, student_id: str, name: str, major: str, title: str):
    """填写答题纸封面表。

    模板的合并结构（gridSpan）为：
      row0: 1,2,2,2,2,2,1,2,1,1 —— 标签/值交替，值在 span 位置
            课程编号(0) 值(1-2) 课序号(3-4) 值(5-6) 课程名称(7-8) 值(9-10)
            主讲教师(11) 值(12-13) 评分(14) 值(15)
      row1: 1,3,2,2,2,6 —— 学号(0) 值(1-3) 姓名(4-5) 值(6-7) 专业年级(8-9) 值(10-15)
      row4: 2,11,3 —— 题目(0-1) 值(2-12) 空(13-15)

    学号格仅约 2.0cm，10 位学号需用小字号，否则会折行。
    """
    t = doc.tables[0]
    _put(t.rows[0].cells[9], COURSE, Pt(10))        # 课程名称（值格）
    _put(t.rows[0].cells[12], TEACHER, Pt(9.5))     # 主讲教师（值格，1.5cm 窄）
    _put(t.rows[1].cells[1], student_id, Pt(9))     # 学号（2.0cm 窄，必须小字号）
    _put(t.rows[1].cells[6], name, Pt(10.5))        # 姓名
    _put(t.rows[1].cells[10], major, Pt(10))        # 专业年级（6.1cm）
    _put(t.rows[4].cells[2], title, Pt(10.5))       # 题目（12.2cm）


def new_page(doc):
    p = doc.add_paragraph()
    p.add_run().add_break(WD_BREAK.PAGE)


def refs(doc, items):
    h1(doc, "参考文献")
    for i, s in enumerate(items, 1):
        p = doc.add_paragraph()
        pf = p.paragraph_format
        pf.line_spacing = 1.4
        pf.space_after = Pt(3)
        pf.left_indent = Pt(21)
        pf.first_line_indent = Pt(-21)
        r = p.add_run(f"[{i}] {s}")
        set_run(r, "宋体", Pt(10.5))
