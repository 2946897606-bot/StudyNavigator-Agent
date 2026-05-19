#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Generate StudyNavigator DOCX documents."""

import os
from datetime import datetime
from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

def set_cell_shading(cell, color):
    shading = OxmlElement('w:shd')
    shading.set(qn('w:fill'), color)
    shading.set(qn('w:val'), 'clear')
    cell._tc.get_or_add_tcPr().append(shading)

def set_run_font(run, name_cn, size, bold=False, color=None):
    run.font.size = size
    run.bold = bold
    run.font.name = name_cn
    r = run._element
    rPr = r.get_or_add_rPr()
    rFonts = OxmlElement('w:rFonts')
    rFonts.set(qn('w:eastAsia'), name_cn)
    rFonts.set(qn('w:ascii'), name_cn)
    rFonts.set(qn('w:hAnsi'), name_cn)
    rPr.insert(0, rFonts)
    if color:
        run.font.color.rgb = color

def add_p(doc, text, font_name='宋体', size=Pt(12), bold=False, alignment=None, space_after=Pt(6), indent=Cm(0.74), color=None):
    p = doc.add_paragraph()
    if alignment is not None:
        p.alignment = alignment
    pf = p.paragraph_format
    pf.space_after = space_after
    pf.line_spacing = 1.5
    if indent:
        pf.first_line_indent = indent
    run = p.add_run(text)
    set_run_font(run, font_name, size, bold, color)
    return p

def add_h(doc, text, level=1):
    h = doc.add_heading(text, level=level)
    h.paragraph_format.line_spacing = 1.5
    for run in h.runs:
        run.font.name = '黑体'
        r = run._element
        rPr = r.get_or_add_rPr()
        rFonts = OxmlElement('w:rFonts')
        rFonts.set(qn('w:eastAsia'), '黑体')
        rFonts.set(qn('w:ascii'), '黑体')
        rFonts.set(qn('w:hAnsi'), '黑体')
        rPr.insert(0, rFonts)
    return h

def add_table(doc, headers, rows):
    table = doc.add_table(rows=1+len(rows), cols=len(headers))
    table.style = 'Table Grid'
    for i, h in enumerate(headers):
        cell = table.rows[0].cells[i]
        cell.text = ''
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run(h)
        set_run_font(run, '黑体', Pt(10), bold=True, color=RGBColor(0xFF,0xFF,0xFF))
        set_cell_shading(cell, '1a73e8')
    for r, row in enumerate(rows):
        for c, val in enumerate(row):
            cell = table.rows[r+1].cells[c]
            cell.text = ''
            p = cell.paragraphs[0]
            run = p.add_run(val)
            set_run_font(run, '宋体', Pt(10))
    doc.add_paragraph()
    return table

def set_margins(doc, top=2.54, bottom=2.54, left=3.17, right=3.17):
    for section in doc.sections:
        section.top_margin = Cm(top)
        section.bottom_margin = Cm(bottom)
        section.left_margin = Cm(left)
        section.right_margin = Cm(right)

print('Helper functions defined OK')
