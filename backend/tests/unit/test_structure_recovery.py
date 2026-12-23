"""没有书签、标题样式、“目录”“前言”字样的讲义也能切好（第 8 轮补充要求 4.2；TC-136~141）。

六类样本：无书签 PDF（编号与留白）、只用加粗当标题的 Word、各页标题不统一的 PPT、纯文本讲稿、编号体例混用的讲义、
非编程课讲义（目录、前言、参考文献没有标题字样，只能按内容认）。另测模型整理层级与起节标题、模型输出不合规则时用规则结果。
"""
import json

from algorithms.kb_builder import split as SP
from algorithms.kb_builder import structure as ST
from app.core import doc_parser as D

NEWTON = ('牛顿第一定律指出，物体在不受外力时保持静止或匀速直线运动状态。惯性是物体保持原有运动状态的性质，质量越大惯性越大。'
          '汽车急刹车时乘客向前倾，就是惯性的表现。')
LIGHT = ('光从空气斜射入水中时，传播方向发生偏折，这叫光的折射。折射角小于入射角，筷子插入水中看起来向上弯折。'
         '海市蜃楼也是光在密度不均匀的空气中折射形成的。')
HISTORY = ('洋务运动以自强求富为口号，创办了江南制造总局、福州船政局等近代企业，培养了一批翻译和技术人才。'
           '洋务派主张中体西用，学习西方的军事和工业技术。')


def _titles(secs):
    return [(s['kind'], s['skip_reason'], s['title']) for s in secs]


# ---------------------------------------------------------------- ① 无书签 PDF：编号与留白，正文同字号
def make_plain_pdf(path):
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.cidfonts import UnicodeCIDFont
    from reportlab.pdfgen import canvas
    pdfmetrics.registerFont(UnicodeCIDFont('STSong-Light'))
    c = canvas.Canvas(str(path))
    body = ['物体在不受外力时保持静止或匀速直线运动状态，这就是惯性定律。'] * 8
    pages = [[('一、运动和力', True)] + [(t, False) for t in body],
             [(t, False) for t in body],
             [('二、光的折射', True)] + [(t, False) for t in ['光从空气斜射入水中时传播方向发生偏折，叫作光的折射。'] * 8]]
    for i, lines in enumerate(pages, 1):
        c.setFont('STSong-Light', 9)
        c.drawString(50, 815, '大学物理（上）讲义')
        y = 770
        for t, head in lines:
            y -= 18 if head else 0                       # 标题前多留一行空白
            c.setFont('STSong-Light', 11)
            c.drawString(50, y, t)
            y -= 19
        c.drawString(290, 30, f'- {i} -')
        c.showPage()
    c.save()


def test_pdf_without_outline_uses_numbering_and_spacing(tmp_path):
    """TC-136：没有书签、标题与正文同字号时，按编号与留白认出标题；页眉、页码去掉。"""
    make_plain_pdf(tmp_path / 'p.pdf')
    blocks = D.parse(str(tmp_path / 'p.pdf'), 'pdf')
    assert not any('大学物理（上）' in b['t'] or b['t'].strip('- ').isdigit() for b in blocks)
    assert [b['t'] for b in SP.structured(blocks) if SP.heading_level(b)] == ['一、运动和力', '二、光的折射']


# ---------------------------------------------------------------- ② 只用加粗当标题的 Word
def make_bold_docx(path):
    import docx
    d = docx.Document()
    def bold(t):
        d.add_paragraph().add_run(t).bold = True
    def para(t):
        d.add_paragraph(t)
    bold('力学基础')
    para('本章介绍运动学与动力学的基本概念。' * 3)
    bold('惯性')
    para(NEWTON)
    bold('加速度')
    para('加速度描述速度变化的快慢，等于速度的变化量除以所用时间。' * 2)
    para('注意：')                                      # 以冒号结尾，不是标题
    para('加速度方向与合外力方向相同。')
    bold('光学基础')
    para('本章介绍几何光学。' * 3)
    bold('光的折射')
    para(LIGHT)
    d.save(str(path))


def test_word_bold_paragraphs_become_headings(tmp_path):
    """TC-137：Word 没有标题样式、只用加粗当标题时，加粗的短段认作标题；正文不加粗；以冒号结尾的短段不是标题。"""
    make_bold_docx(tmp_path / 'w.docx')
    blocks = SP.structured(D.parse(str(tmp_path / 'w.docx'), 'docx'))
    heads = [b['t'] for b in blocks if SP.heading_level(b)]
    assert heads == ['力学基础', '惯性', '加速度', '光学基础', '光的折射']
    secs = SP.sections(D.parse(str(tmp_path / 'w.docx'), 'docx'), '讲义')
    assert all('注意' not in s['title'] for s in secs)


def test_word_outline_level_counts_as_heading_style(tmp_path):
    """Word 段落设了大纲级别（没有用标题样式）时按大纲级别定标题。"""
    import docx
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    d = docx.Document()
    for t, lv in [('第一讲 绪论', 0), ('研究对象', 1), ('研究方法', 1)]:
        p = d.add_paragraph(t)
        el = OxmlElement('w:outlineLvl')
        el.set(qn('w:val'), str(lv))
        p._p.get_or_add_pPr().append(el)
        d.add_paragraph(HISTORY)
    d.save(str(tmp_path / 'o.docx'))
    blocks = D.parse(str(tmp_path / 'o.docx'), 'docx')
    assert [(b['k'], b['t']) for b in blocks if b['k'].startswith('h')] == [('h1', '第一讲 绪论'), ('h2', '研究对象'), ('h2', '研究方法')]


# ---------------------------------------------------------------- ③ 各页标题不统一的 PPT
def make_messy_pptx(path):
    import pptx
    from pptx.util import Inches, Pt
    prs = pptx.Presentation()
    def footer(s):
        tb = s.shapes.add_textbox(Inches(0.3), Inches(7.0), Inches(4), Inches(0.4))
        tb.text_frame.text = '某某大学 物理学院'
    def titled(title, body):
        s = prs.slides.add_slide(prs.slide_layouts[1])
        s.shapes.title.text = title
        s.placeholders[1].text = body
        footer(s)
    def boxed(title, body):                             # 空白版式，标题是页面最上方的文本框
        s = prs.slides.add_slide(prs.slide_layouts[6])
        tb = s.shapes.add_textbox(Inches(0.5), Inches(0.3), Inches(8), Inches(0.8))
        tb.text_frame.text = title
        tb.text_frame.paragraphs[0].runs[0].font.size = Pt(32)
        bb = s.shapes.add_textbox(Inches(0.5), Inches(1.5), Inches(8), Inches(4))
        bb.text_frame.text = body
        footer(s)
    sec = prs.slides.add_slide(prs.slide_layouts[2])  # 节标题版式
    sec.shapes.title.text = '第一部分 力学'
    titled('惯性', NEWTON)
    titled('惯性（续）', '惯性大小只与质量有关，与速度无关。')
    boxed('加速度', '加速度等于速度变化量与时间之比。')
    boxed('加速度 2/2', '合外力越大，加速度越大。')
    titled('光的折射', LIGHT)
    prs.save(str(path))


def test_pptx_titles_inconsistent(tmp_path):
    """TC-138：没有标题占位符的页取最上方的大字为标题；“（续）”“2/2”页不另起标题；节标题页高一级；每页重复的落款去掉。"""
    make_messy_pptx(tmp_path / 's.pptx')
    blocks = D.parse(str(tmp_path / 's.pptx'), 'pptx')
    assert [(b['k'], b['t']) for b in blocks if b['k'].startswith('h')] == [
        ('h2', '第一部分 力学'), ('h3', '惯性'), ('h3', '加速度'), ('h3', '光的折射')]
    assert not any('某某大学' in b['t'] for b in blocks)


# ---------------------------------------------------------------- ④ 纯文本讲稿：没有任何标题
SCRIPT = '\n'.join([NEWTON] * 40 + [LIGHT] * 40)              # 各约 3000 字，合计超过 3500 字


def test_plain_script_split_by_topic_with_model_titles():
    """TC-139：没有标题的讲稿按主题变化分节（断点落在话题切换处），节标题由模型起；模型不可用时用该节第一句话。"""
    blocks = D.parse_text(SCRIPT, markdown=False)
    asked = []

    def ask(prompt):
        asked.append(prompt)
        return json.dumps({'titles': ['惯性与牛顿第一定律', '光的折射现象']}, ensure_ascii=False)

    secs = SP.sections(blocks, '物理讲稿', ask=ask)
    assert [s['title'] for s in secs] == ['惯性与牛顿第一定律', '光的折射现象']
    assert '牛顿' in secs[0]['text'] and '牛顿' not in secs[1]['text'] and '折射' in secs[1]['text']
    assert all(SP.SECTION_MIN <= len(s['text']) <= SP.SECTION_MAX for s in secs)
    assert '起一个标题' in asked[-1]
    plain = SP.sections(blocks, '物理讲稿')
    assert [s['title'] for s in plain] == [ST.first_sentence(NEWTON), ST.first_sentence(LIGHT)] == [
        '牛顿第一定律指出，物体在不受外力…', '光从空气斜射入水中时，传播方向发…']
    bad = SP.sections(blocks, '物理讲稿', ask=lambda _p: '{"titles": ["只有一个"]}')      # 个数不对：不用
    assert [s['title'] for s in bad] == [s['title'] for s in plain]


# ---------------------------------------------------------------- ⑤ 编号体例混用
MIXED = f"""第一章 力学

一、运动

（一）速度

{NEWTON}

（二）加速度

{NEWTON}

二、力

{NEWTON}

第二章 光学

1 几何光学

1.1 反射

{LIGHT}

1.2 折射

{LIGHT}

2 波动光学

{LIGHT}
"""


def test_mixed_numbering_levels():
    """TC-140：“第X章 / 一、/（一）”与“第X章 / 1 / 1.1”混用时层级一致。"""
    blocks = SP.structured(D.parse_text(MIXED, markdown=False))
    got = [(SP.heading_level(b), b['t']) for b in blocks if SP.heading_level(b)]
    assert got == [(1, '第一章 力学'), (2, '一、运动'), (3, '（一）速度'), (3, '（二）加速度'), (2, '二、力'),
                   (1, '第二章 光学'), (2, '1 几何光学'), (3, '1.1 反射'), (3, '1.2 折射'), (2, '2 波动光学')]


def test_model_levels_checked_by_rules():
    """模型整理候选行层级，规则核对：采用通过核对的结果（这里模型认为“二、力”不是标题）；
    带编号的行层级仍按编号；模型给的标题有四分之一以上过不了核对、输出不是 JSON 时用规则结果。"""
    blocks = D.parse_text(MIXED, markdown=False)
    cands = ST.candidates(blocks)
    rule = ST.rule_levels(cands)
    good = {str(k): (0 if c['text'] == '二、力' else rule[i]) for k, (i, c) in enumerate(cands, 1)}
    out, src = ST.recover(blocks, ask=lambda _p: json.dumps({'levels': good}))
    assert src == 'model' and '二、力' not in [b['t'] for b in out if SP.heading_level(b)]
    flat = {str(k): 1 for k in range(1, len(cands) + 1)}
    out, _src = ST.recover(blocks, ask=lambda _p: json.dumps({'levels': flat}))
    assert SP.heading_level(next(b for b in out if b['t'] == '（一）速度')) == 3          # 带编号的层级按编号
    loose = D.parse_text(f'背景\n\n动机\n\n目标\n\n{HISTORY}\n', markdown=False)    # 三行连在一起，前两行没有正文
    out, src = ST.recover(loose, ask=lambda _p: json.dumps({'levels': {'1': 1, '2': 1, '3': 1}}))
    assert src == 'rules'
    out, src = ST.recover(blocks, ask=lambda _p: '好的')
    assert src == 'rules'


# ---------------------------------------------------------------- ⑥ 非编程课：目录、前言、参考文献按内容认
HIST = f"""致同学们

本讲义是为历史系一年级编写的教材，适用于中国近代史纲要课程。全书共分两讲，各章安排如下。编写过程中参考了多部教材，感谢教研室同事的帮助。
读者如发现错误，请告诉编者。本讲义第二版作了修订。

课程内容

第一讲 鸦片战争 3
第二讲 洋务运动 9

第一讲 鸦片战争

{HISTORY * 10}

第二讲 洋务运动

{HISTORY * 10}

延伸阅读

[1] 蒋廷黻. 中国近代史[M]. 上海: 上海古籍出版社, 1999.
[2] 费正清. 剑桥中国晚清史[M]. 北京: 中国社会科学出版社, 1985.
[3] 徐中约. 中国近代史[M]. 香港: 香港中文大学出版社, 2002.
[4] 茅海建. 天朝的崩溃[M]. 北京: 三联书店, 1995.
[5] 李剑农. 中国近百年政治史[M]. 武汉: 武汉大学出版社, 2006.
[6] 陈旭麓. 近代中国社会的新陈代谢[M]. 上海: 上海人民出版社, 1992.
"""


def test_front_matter_by_content_not_title():
    """TC-141：标题不叫“前言”“目录”“参考文献”时，按内容认出前言、目录、参考文献并略过；正文两讲保留。"""
    secs = SP.sections(D.parse_text(HIST, markdown=False), '中国近代史讲义')
    got = _titles(secs)
    assert ('skipped', '前言', '致同学们') in got
    assert ('skipped', '目录', '课程内容') in got
    assert ('skipped', '参考文献', '延伸阅读') in got
    assert [t for k, _w, t in got if k == 'body'] == ['第一讲 鸦片战争', '第二讲 洋务运动']


def test_numbered_intro_is_body():
    """“1.1 简介”“第一章 前言”这类带编号的是正文。"""
    assert SP.front_matter('1.1 简介') is None and SP.front_matter('第一章 前言', HISTORY) is None
    assert SP.front_matter('前言') == '前言'


_PARA = '这一段是正文，用来让这一节有足够的字数，讲清楚一个概念并给出一个例子。'


def test_round8_review_split_fixes():
    """TC-156（对抗式审查 R8-01～04、R8-08）：编号体例混用时序号接着数的新体例是顶层；几百字的独立主题不合并，
    同一父标题下的碎片才合并且标题至多两项；章节末尾的参考文献与课后习题答案单独略过；封面与结束页略过；前言与目录同节时原因都写上。"""
    mixed = ('第一章 变量\n\n1.1 赋值\n' + _PARA * 4 + '\n\n1.2 数字\n' + _PARA * 4 + '\n\n二、列表与元组\n\n（一）列表\n' + _PARA * 4
             + '\n\n（二）元组\n' + _PARA * 4 + '\n\nChapter 3 函数\n\n(1) 定义\n' + _PARA * 4 + '\n\n(2) 参数\n' + _PARA * 4 + '\n')
    secs = SP.sections(D.parse_text(mixed, markdown=False), '讲义')
    assert [s['title'] for s in secs if s['kind'] == 'body'] == ['第一章 变量', '二、列表与元组', 'Chapter 3 函数']
    assert ST.ordinal('第十二章') == 12 and ST.ordinal('二、') == 2 and ST.ordinal('Chapter 3') == 3 and ST.ordinal('（四）') == 4

    topics = [{'k': 'h1', 't': t, 'loc': f'第 {i} 段'} for i, t in enumerate(['鸦片战争', '第二次鸦片战争', '洋务运动'])]
    blocks = []
    for h in topics:
        blocks += [h, {'k': 'p', 't': _PARA * 5, 'loc': h['loc']}]
    assert [s['title'] for s in SP.sections(blocks, '讲义')] == ['鸦片战争', '第二次鸦片战争', '洋务运动']
    frag = [{'k': 'h1', 't': '第2章 容器'}] + [x for t in ['2.1 列表', '2.2 元组', '2.3 字典'] for x in ({'k': 'h2', 't': t}, {'k': 'p', 't': '一句话。'})] \
        + [{'k': 'h2', 't': '2.4 集合'}, {'k': 'p', 't': _PARA * 100}, {'k': 'h2', 't': '2.5 映射'}, {'k': 'p', 't': _PARA * 100}] \
        + [{'k': 'h1', 't': '第3章 函数'}, {'k': 'p', 't': _PARA * 10}]
    got = [s['title'] for s in SP.sections(frag, '讲义')]
    assert got == ['第2章 容器', '2.4 集合', '2.5 映射', '第3章 函数'], got                     # 三个碎片超过两项：用父标题

    tail = [{'k': 'h1', 't': '第一章 牛顿运动定律'}, {'k': 'p', 't': _PARA * 8}, {'k': 'h1', 't': '第二章 应用'}, {'k': 'p', 't': _PARA * 8},
            {'k': 'p', 't': _PARA * 2}, {'k': 'p', 't': '课后习题答案：1. B  2. C  3. AD  4. 2 m/s²'}]
    secs = SP.sections(tail, '讲义')
    assert [(s['title'], s['kind'], s['skip_reason']) for s in secs][-2:] == [('第二章 应用', 'body', None), ('课后习题答案', 'skipped', '习题答案')]
    assert '课后习题答案' not in secs[-2]['text']
    refs = [{'k': 'h1', 't': '第3章 函数'}, {'k': 'p', 't': _PARA * 8}, {'k': 'h2', 't': '参考文献'}, {'k': 'p', 't': '[1] 某某. 某书. 某出版社，2018.'}]
    secs = SP.sections([{'k': 'h1', 't': '第2章 列表'}, {'k': 'p', 't': _PARA * 8}] + refs, '讲义')
    assert [(s['title'], s['kind'], s['skip_reason']) for s in secs][-1] == ('参考文献', 'skipped', '参考文献') and '[1]' not in secs[-2]['text']

    slides = [{'k': 'h1', 't': 'Python 程序设计', 'loc': '第 1 张'}, {'k': 'p', 't': '第 2 周 · 列表与函数', 'loc': '第 1 张'}]
    for i, t in enumerate(['列表', '元组', '作用域'], 2):
        slides += [{'k': 'h1', 't': t, 'loc': f'第 {i} 张'}, {'k': 'p', 't': _PARA * 5, 'loc': f'第 {i} 张'}]
    slides += [{'k': 'h1', 't': '谢谢！', 'loc': '第 5 张'}, {'k': 'p', 't': '有问题请在课程群里提问', 'loc': '第 5 张'}]
    got = [(s['title'], s['kind'], s['skip_reason']) for s in SP.sections(slides, '讲义')]
    assert got == [('Python 程序设计', 'skipped', '封面'), ('列表', 'body', None), ('元组', 'body', None), ('作用域', 'body', None),
                   ('谢谢！', 'skipped', '结束页')], got

    toc = '第1章 基础 ........ 1 1.1 变量 ........ 2 1.2 类型 ........ 5 第2章 函数 ........ 9 2.1 定义 ........ 10 2.2 参数 ........ 12'
    assert SP.front_matter('前 言', '这本书写给初学者。' + toc) == '前言、目录'
    blocks = D.Blocks([{'k': 'p', 't': _PARA * 4, 'loc': '第 1 页'}])
    blocks.meta = {'header': 'Python 程序设计讲义'}
    assert SP.sections_and_title(blocks, '第3周讲义-终版(2)')[1] == 'Python 程序设计讲义'            # 讲义名取文档自己的（R8-06）
    assert SP.sections_and_title(slides, 'x')[1] == 'Python 程序设计 · 第 2 周 · 列表与函数'
    assert D._meta_title('Microsoft Word - 第3周.docx') is None and D._meta_title('PowerPoint 演示文稿') is None
