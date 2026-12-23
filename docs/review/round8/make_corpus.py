"""生成第 8 轮切分实测讲义（审查线程）：带书签 PDF、无书签 PDF、只用加粗当标题的 Word、标题不统一的 PPT、
纯文本讲稿、编号体例混用的讲义、非编程 PDF（物理）、非编程 Word（近代史，标题样式）。
用法：python make_corpus.py OUT_DIR"""
import os
import sys

from docx import Document
from docx.shared import Pt
from pptx import Presentation
from pptx.util import Inches
from pptx.util import Pt as PPt
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

sys.path.insert(0, os.path.dirname(__file__))
from corpus_text import HIST, PHYS, PY, TRANSCRIPT_TOPICS  # noqa: E402

pdfmetrics.registerFont(TTFont('ZH', '/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc', subfontIndex=0))
W, H = A4
CN = '一二三四五六七八九十'


def wrap(text, width, size):
    lines, cur = [], ''
    for ch in text:
        if pdfmetrics.stringWidth(cur + ch, 'ZH', size) > width:
            lines.append(cur)
            cur = ch
        else:
            cur += ch
    return lines + ([cur] if cur else [])


class Book:
    def __init__(self, path, header, bookmarks):
        self.c = canvas.Canvas(path, pagesize=A4)
        self.header, self.bm, self.page, self.y = header, bookmarks, 0, 0
        self.toc = []

    def new_page(self, chrome=True):
        if self.page:
            self.c.showPage()
        self.page += 1
        self.y = H - 80
        if chrome:
            self.c.setFont('ZH', 9)
            self.c.drawString(60, H - 40, self.header)                       # 页眉：每页重复的书名
            self.c.drawCentredString(W / 2, 30, f'- {self.page} -')          # 页脚：页码

    def need(self, h):
        if self.y - h < 60:
            self.new_page()

    def heading(self, text, size, level, key):
        self.need(size * 3)
        self.y -= size
        self.c.setFont('ZH', size)
        self.c.drawString(60, self.y, text)
        if self.bm:
            self.c.bookmarkPage(key, fit='XYZ', top=self.y + size)
            self.c.addOutlineEntry(text, key, level=level)
        self.toc.append((level, text, self.page))
        self.y -= size

    def para(self, text, size=11):
        for ln in wrap(text, W - 120, size):
            self.need(size * 1.6)
            self.c.setFont('ZH', size)
            self.c.drawString(60, self.y, ln)
            self.y -= size * 1.6
        self.y -= size * 0.6

    def save(self):
        self.c.save()


def front(b, title, toc_title, preface_title, toc_entries):
    b.new_page(chrome=False)                                                # 封面
    b.c.setFont('ZH', 28)
    b.c.drawCentredString(W / 2, H / 2 + 40, title)
    b.c.setFont('ZH', 14)
    b.c.drawCentredString(W / 2, H / 2 - 10, '课程讲义 · 2026 年秋季')
    b.new_page()                                                            # 版权页
    for ln in ['图书在版编目（CIP）数据', f'{title} / 课程组编. —北京：示例出版社，2026.9', 'ISBN 978-7-000-00000-0',
               '版权所有 侵权必究', '印刷：示例印刷厂  开本：787×1092 1/16  字数：120 千字', '2026 年 9 月第 1 版第 1 次印刷']:
        b.para(ln, 10)
    b.new_page()                                                            # 前言
    if preface_title:
        b.heading(preface_title, 18, 0, 'pref')
    b.para('本讲义面向零基础的同学，配合课堂讲授使用。每章先讲概念，再给出示例和常见错误，最后安排练习。')
    b.para('讲义中的示例均在 Python 3.12 下运行通过。编写过程中得到了课程组各位老师的帮助，在此一并致谢。')
    b.para('由于编者水平有限，书中难免有疏漏之处，恳请读者批评指正。编者，2026 年 8 月。')
    b.new_page()                                                            # 目录页
    if toc_title:
        b.c.setFont('ZH', 18)
        b.c.drawString(60, b.y - 18, toc_title)
        b.y -= 40
    for lv, t, p in toc_entries:
        b.c.setFont('ZH', 11)
        x = 60 + 18 * lv
        dots = '.' * max(3, int((W - 120 - x - pdfmetrics.stringWidth(t, 'ZH', 11)) / 3.2))
        b.c.drawString(x, b.y, f'{t} {dots} {p}')
        b.y -= 18


def py_book(path, bookmarks, toc_title, preface_title):
    # 先排一遍拿页码，再正式排
    def layout(b, toc):
        front(b, 'Python 程序设计讲义', toc_title, preface_title, toc)
        for i, (ch, secs) in enumerate(PY):
            b.new_page()
            b.heading(ch, 20, 0, f'c{i}')
            b.para(f'本章介绍{ch.split(" ", 1)[1]}的基本概念和常见错误。')
            for j, (st, paras) in enumerate(secs):
                b.heading(st, 15, 1, f'c{i}s{j}')
                for p in paras:
                    b.para(p)
        b.new_page()
        b.heading('参考文献', 18, 0, 'ref')
        for r in ['[1] Mark Lutz. Python 学习手册（第 5 版）. 机械工业出版社，2018.',
                  '[2] Eric Matthes. Python 编程：从入门到实践（第 3 版）. 人民邮电出版社，2023.',
                  '[3] Python Software Foundation. The Python Tutorial. https://docs.python.org/3/tutorial/']:
            b.para(r, 10)
        return b
    probe = layout(Book('/dev/null', 'Python 程序设计讲义', False), [])
    toc = [(lv, t, p) for lv, t, p in probe.toc if t not in (preface_title,)]
    layout(Book(path, 'Python 程序设计讲义', bookmarks), toc).save()


def phys_pdf(path):
    b = Book(path, '高中物理 必修第一册', False)
    b.new_page()
    for ch, secs in PHYS:
        b.heading(ch, 18, 0, ch)
        for st, paras in secs:
            b.heading(st, 14, 1, st)
            for p in paras:
                b.para(p)
        b.new_page()
    b.para('课后习题答案：1. B  2. C  3. AD  4. 2 m/s²  5. 6 N', 10)
    b.save()


def word_bold(path):
    d = Document()
    d.sections[0].header.paragraphs[0].text = 'Python 程序设计 · 课堂讲义'
    for i, (ch, secs) in enumerate(PY):
        p = d.add_paragraph()
        r = p.add_run(f'第{CN[i]}讲  {ch.split(" ", 1)[1]}')
        r.bold, r.font.size = True, Pt(16)
        for j, (st, paras) in enumerate(secs):
            p = d.add_paragraph()
            r = p.add_run(f'{CN[j]}、{st.split(" ", 1)[1]}')
            r.bold = True
            for t in paras:
                d.add_paragraph(t)
    d.save(path)


def history_docx(path):
    d = Document()
    d.add_heading('中国近代史纲要 第一章 反对外国侵略的斗争', 0)
    for st, paras in HIST:
        d.add_heading(st, 1)
        for t in paras:
            d.add_paragraph(t)
    d.add_heading('参考文献', 1)
    d.add_paragraph('[1] 本书编写组. 中国近现代史纲要（2023 年版）. 高等教育出版社，2023.')
    d.add_paragraph('[2] 蒋廷黻. 中国近代史. 上海古籍出版社，1999.')
    d.save(path)


def slides(path):
    prs = Presentation()
    n = 0

    def footer(s):
        nonlocal n
        n += 1
        tb = s.shapes.add_textbox(Inches(7.5), Inches(7.0), Inches(2), Inches(0.4))
        tb.text_frame.text = f'Python 讲义  {n}'
        tb.text_frame.paragraphs[0].runs[0].font.size = PPt(10)

    s = prs.slides.add_slide(prs.slide_layouts[0])
    s.shapes.title.text = 'Python 程序设计'
    s.placeholders[1].text = '第 2 周 · 列表与函数'
    footer(s)
    s = prs.slides.add_slide(prs.slide_layouts[1])                         # 本周内容（目录页，无“目录”字样）
    s.shapes.title.text = '本周内容'
    s.placeholders[1].text = '\n'.join(['列表的基本操作', '列表的复制', '元组', '默认参数', '作用域'])
    footer(s)
    items = [(st.split(' ', 1)[1], paras) for _ch, secs in PY[1:] for st, paras in secs]
    for k, (st, paras) in enumerate(items):
        halves = [paras[:2], paras[2:]]
        for h, part in enumerate(halves):
            if k % 2 == 0:                                                  # 一半的页用标题占位符
                s = prs.slides.add_slide(prs.slide_layouts[1])
                s.shapes.title.text = st if h == 0 else f'{st}（续）'
                s.placeholders[1].text = '\n'.join(part)
            else:                                                           # 另一半用文本框，标题写法也不统一
                s = prs.slides.add_slide(prs.slide_layouts[6])
                tb = s.shapes.add_textbox(Inches(0.5), Inches(0.3), Inches(9), Inches(1))
                tb.text_frame.text = st if h == 0 else st                    # 续页标题与上一页完全相同
                tb.text_frame.paragraphs[0].runs[0].font.size = PPt(32)
                body = s.shapes.add_textbox(Inches(0.5), Inches(1.5), Inches(9), Inches(5))
                body.text_frame.word_wrap = True
                body.text_frame.text = '\n'.join(part)
            footer(s)
    s = prs.slides.add_slide(prs.slide_layouts[1])
    s.shapes.title.text = '谢谢！'
    s.placeholders[1].text = '有问题请在课程群里提问'
    footer(s)
    prs.save(path)


def transcript(path):
    with open(path, 'w', encoding='utf-8') as f:
        f.write('\n\n'.join(p for topic in TRANSCRIPT_TOPICS for p in topic) + '\n')


def mixed(path):
    out = []
    styles = [('第一章 ', lambda j: f'1.{j + 1} '), ('二、', lambda j: f'（{CN[j]}）'), ('Chapter 3 ', lambda j: f'({j + 1}) ')]
    for (ch, secs), (cs, ss) in zip(PY, styles):
        out.append(cs + ch.split(' ', 1)[1])
        out.append('')
        for j, (st, paras) in enumerate(secs):
            out.append(ss(j) + st.split(' ', 1)[1])
            out += paras
            out.append('')
    with open(path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(out))


if __name__ == '__main__':
    d = sys.argv[1]
    os.makedirs(d, exist_ok=True)
    py_book(os.path.join(d, 'A_带书签PDF_Python讲义.pdf'), True, '目  录', '前  言')
    py_book(os.path.join(d, 'B_无书签PDF_Python讲义.pdf'), False, None, '写在前面')
    word_bold(os.path.join(d, 'C_加粗标题Word_Python讲义.docx'))
    slides(os.path.join(d, 'D_标题不统一PPT_列表与函数.pptx'))
    transcript(os.path.join(d, 'E_无标题讲稿_循环字典异常.txt'))
    mixed(os.path.join(d, 'F_编号混用_Python讲义.txt'))
    phys_pdf(os.path.join(d, 'G_物理PDF_牛顿运动定律.pdf'))
    history_docx(os.path.join(d, 'H_近代史Word_反对外国侵略.docx'))
    print('ok', sorted(os.listdir(d)))
