"""讲义解析（DOC-04 3.8，FR-LEC-02）：在子进程中把 PDF、Word、PowerPoint、Markdown、文本文件解析为有序的块。

块的形式：`{"k": "h1~h6|p|code|table", "t": 文字, "loc": 出处}`。出处为“第 n 页”“第 n 段”“第 n 张”“第 n 行”。

结构恢复（kb-2.0，第 8 轮 N8-04）：PDF 有书签目录时按书签的层级定标题，没有时按字号推断、再按“第 X 章 / X.Y”样式；
每页首尾重复出现的行（书名、章名、页码）判为页眉页脚去掉。Word 用标题样式（标题 1~6），Markdown 用 # 的层级。
表格整体作为一个 table 块（每行一行，单元格以“ | ”连接），切片时不拆开。
子进程限内存 512 MB、CPU 120 秒，超时或异常判为解析失败（E_LECTURE_PARSE）；PDF 平均每页可提取的文字少于
30 字时判为没有文字层（E_LECTURE_NO_TEXT）。本文件既是模块（`parse()`），也是子进程入口（`python -I doc_parser.py 路径 类型`），
入口部分只依赖标准库与三个解析库。
"""
import collections
import itertools
import json
import os
import re
import subprocess
import sys

MEM_BYTES = 512 << 20
CPU_S = 120
WALL_S = 150
MIN_CHARS_PER_PAGE = 30
EXIT_NO_TEXT = 3
MONO = ('courier', 'mono', 'consolas', 'menlo', 'monaco', 'code', 'source code', 'jetbrains', 'fira')


class ParseError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


# ---------------------------------------------------------------- 各格式
_NUMBERED = re.compile(r'^\s*(第[一二三四五六七八九十百零〇两\d]+\s*[章篇讲部分节课单元编]|[一二三四五六七八九十]{1,3}\s*[、.．]'
                       r'|[（(]\s*[一二三四五六七八九十\d]{1,3}\s*[）)]|\d{1,2}(\.\d{1,2}){0,3}[.、．]?\s*[\u4e00-\u9fffA-Za-z]'
                       r'|(chapter|section|part|lesson|lecture|unit|module)\s+\d+|[①-⑳])', re.IGNORECASE)


def _headish(t):
    """像标题的一行：不长、不以句中标点结尾、句中没有句号。是不是标题由 kb_builder.structure 决定。"""
    s = t.strip()
    return 0 < len(s) <= 60 and s[-1] not in '。，,；;、:：' and not re.search(r'[。；;]', s[:-1])


def _join(lines):
    """段内换行合并：两侧都是西文字符时补一个空格，中文之间不加空格。"""
    out = ''
    for x in (y.strip() for y in lines):
        if not x:
            continue
        out += (' ' if out and out[-1].isascii() and out[-1].isalnum() and x[0].isascii() and x[0].isalnum() else '') + x
    return out


def _flush_para(out, buf, loc, kind='p'):
    t = '\n'.join(buf).strip('\n') if kind == 'code' else _join(buf)
    if t:
        out.append({'k': kind, 't': t, 'loc': loc})
    buf.clear()


_UNDER = re.compile(r'\s*(={3,}|-{3,})\s*')


def parse_text(text, markdown=True):
    """Markdown 与纯文本：`#` 标题（以及 === / --- 下划线标题）、``` 代码块；空行分段，纯文本行末是句号等时也分段。
    纯文本（以及 Markdown 里 # 之外的行）不在这里定标题：像标题的行单独成块并带上特征 f（单独成行 alone、前有空行 gap、
    下划线 under），由 kb_builder.structure 统一恢复层级。只有页码的行（“- 12 -”“第 3 页”）去掉；有换页符时，
    每页首尾重复出现的行（页眉页脚）也去掉。"""
    raw = text.replace('\r\n', '\n').replace('\r', '\n')
    pages = raw.split('\f')
    furn = set()
    if len(pages) >= 3:
        plines = [[(0.0, False, x) for x in pg.split('\n') if x.strip()] for pg in pages]
        furn = {_norm_line(plines[pi][i][2]) for pi, i in _page_furniture(plines)}
    lines = raw.replace('\f', '\n').split('\n')
    out, buf, loc, in_code, skip = [], [], None, False, -1

    def flush():
        n = len(out)
        _flush_para(out, buf, loc)
        if len(out) > n:
            out[-1]['f'] = {'para': True}

    blank = lambda j: j < 0 or j >= len(lines) or not lines[j].strip()
    for j, line in enumerate(lines):
        i = j + 1
        if j == skip:
            continue
        if line.lstrip().startswith('```'):
            if in_code:
                _flush_para(out, buf, loc, 'code')
                in_code = False
            else:
                flush()
                in_code, loc = True, f'第 {i} 行'
            continue
        if in_code:
            buf.append(line)
            continue
        st = line.strip()
        if not st:
            flush()
            continue
        if (_PAGE_NO.match(st) and len(st) <= 12) or (furn and _norm_line(st) in furn and len(st) <= 80):
            continue
        m = re.match(r'^(#{1,6})\s+(.+?)\s*#*\s*$', line) if markdown else None
        if m:
            flush()
            out.append({'k': f'h{len(m.group(1))}', 't': m.group(2).strip(), 'loc': f'第 {i} 行'})
            continue
        under = j + 1 < len(lines) and _UNDER.fullmatch(lines[j + 1]) is not None
        if not buf and _headish(st) and (under or (blank(j - 1) and blank(j + 1)) or (_NUMBERED.match(st) and len(st) <= 40)):
            flush()
            if under:
                skip = j + 1
            if under and markdown:
                out.append({'k': 'h1' if '=' in lines[j + 1] else 'h2', 't': st, 'loc': f'第 {i} 行'})
            else:
                f = {'alone': under or (blank(j - 1) and blank(j + 1)), 'gap': blank(j - 1)}
                if under:
                    f['under'] = True
                out.append({'k': 'p', 't': st, 'loc': f'第 {i} 行', 'f': f})
            continue
        if not buf:
            loc = f'第 {i} 行'
        buf.append(line)
        if not markdown and re.search(r'[。！？!?]$', st):     # 纯文本行末是句号：一段结束（每行一段、不空行的讲稿）
            flush()
    if in_code:
        _flush_para(out, buf, loc, 'code')
    else:
        flush()
    return out


def _is_mono(name):
    n = (name or '').lower()
    return any(x in n for x in MONO)


def _w_outline(p):
    """Word 段落的大纲级别（段落自身或其样式链上的 w:outlineLvl，0 起）；没有返回 None。"""
    from docx.oxml.ns import qn
    el, style = p._p.pPr, p.style
    while True:
        if el is not None:
            o = el.find(qn('w:outlineLvl'))
            if o is not None:
                try:
                    v = int(o.get(qn('w:val')))
                except (TypeError, ValueError):
                    v = 9
                return v if v < 9 else None
        if style is None:
            return None
        el = style.element.pPr
        style = style.base_style


def _w_bold(p, runs):
    """整段加粗：每个有字的 run 都是粗体（run 本身、字符样式或段落样式）。"""
    def b(r):
        if r.bold is not None:
            return r.bold
        if r.style is not None and r.style.font.bold is not None:
            return r.style.font.bold
        st = p.style
        while st is not None:
            if st.font.bold is not None:
                return st.font.bold
            st = st.base_style
        return False
    return bool(runs) and all(b(r) for r in runs)


def _w_size(p, runs):
    sizes = [r.font.size.pt for r in runs if r.font.size is not None]
    if sizes:
        return round(max(sizes), 1)
    st = p.style
    while st is not None:
        if st.font.size is not None:
            return round(st.font.size.pt, 1)
        st = st.base_style
    return 0.0


def parse_docx(path):
    """标题来源：标题样式（标题 1~6、Title）或大纲级别。没有时不在这里定标题：每段带上版面特征 f（字号、整段加粗、居中、
    前面有空段或段前距、是否自动编号），由 kb_builder.structure 统一恢复层级。页眉页脚在单独的部件里，不在正文中。"""
    import docx
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    d = docx.Document(path)
    META['title'] = _meta_title(getattr(d.core_properties, 'title', None))
    out, code, code_loc, prev_empty = [], [], None, True
    for i, item in enumerate(d.iter_inner_content(), 1):
        loc = f'第 {i} 段'
        if not hasattr(item, 'runs'):                     # 表格：每行一段，单元格以“ | ”连接
            if code:
                _flush_para(out, code, code_loc, 'code')
            rows = [' | '.join(c.text.strip() for c in row.cells) for row in item.rows]
            rows = [r for r in rows if r.strip(' |')]
            if rows:
                out.append({'k': 'table', 't': '\n'.join(rows), 'loc': loc})
            prev_empty = False
            continue
        text = item.text
        style = (item.style.name if item.style is not None else '') or ''
        sl = style.lower()
        lvl = None
        if sl == 'title':
            lvl = 'h1'
        else:
            m = re.match(r'^(heading|标题)\s*(\d)$', sl)
            if m:
                lvl = f'h{min(int(m.group(2)), 6)}'
            else:
                ol = _w_outline(item) if text.strip() else None
                if ol is not None:
                    lvl = f'h{min(ol + 1, 6)}'
        runs = [r for r in item.runs if r.text.strip()]
        mono = 'code' in sl or (runs and all(_is_mono(r.font.name or (r.style.font.name if r.style is not None else None)) for r in runs))
        if mono and not lvl:
            if not code:
                code_loc = loc
            code.append(text)
            continue
        if code:
            _flush_para(out, code, code_loc, 'code')
        if not text.strip():
            prev_empty = True
            continue
        b = {'k': lvl or 'p', 't': text.strip(), 'loc': loc}
        if not lvl:
            pf = item.paragraph_format
            f = {'sz': _w_size(item, runs)}
            if _w_bold(item, runs):
                f['bold'] = True
            if item.alignment == WD_ALIGN_PARAGRAPH.CENTER or (pf.alignment == WD_ALIGN_PARAGRAPH.CENTER):
                f['center'] = True
            if prev_empty or (pf.space_before is not None and pf.space_before.pt >= 12):
                f['gap'] = True
            if item._p.pPr is not None and item._p.pPr.numPr is not None:
                f['list'] = True
            b['f'] = f
        out.append(b)
        prev_empty = False
    if code:
        _flush_para(out, code, code_loc, 'code')
    return out


_SLIDE_CONT = re.compile(r'\s*([（(]\s*(续|cont\.?|continued|\d+|[一二三四五六七八九十]+)\s*[)）]|[-—:：]?\s*续\s*\d*|\s+\d+\s*/\s*\d+)\s*$', re.IGNORECASE)


def _slide_title(slide):
    """本页标题：标题占位符；没有时取页面上方最靠上、字最大的一段短文字（不超过 40 字、只有一段）。返回 (文字, 形状 id)。"""
    sh = slide.shapes.title
    if sh is not None and sh.has_text_frame and sh.text_frame.text.strip():
        return sh.text_frame.text.strip(), sh.shape_id
    best = None
    for s in slide.shapes:
        if not s.has_text_frame or s.top is None:
            continue
        paras = [p for p in s.text_frame.paragraphs if ''.join(r.text for r in p.runs).strip()]
        if len(paras) != 1:
            continue
        t = ''.join(r.text for r in paras[0].runs).strip()
        if not t or len(t) > 40 or t[-1] in '。，,；;：:':
            continue
        size = max((r.font.size.pt for r in paras[0].runs if r.font.size is not None), default=0)
        key = (s.top, -size)
        if best is None or key < best[0]:
            best = (key, t, s.shape_id)
    return (best[1], best[2]) if best else ('', None)


def _is_section_slide(slide, title_id):
    """节标题页：版式名是“节标题”，或页面上除标题外没有文字、表格。"""
    name = (slide.slide_layout.name or '').lower()
    if 'section' in name or '节标题' in name:
        return True
    others = [s for s in slide.shapes if s.shape_id != title_id and s.has_text_frame and s.text_frame.text.strip()]
    return bool(title_id) and not others and not any(getattr(s, 'has_table', False) and s.has_table for s in slide.shapes)


def parse_pptx(path):
    """每张幻灯片的标题作为标题（节标题页 h2，普通页 h3）；标题不统一时：没有标题占位符的页取最上方的短文字，
    “（续）”“（2）”“2/3”这类与上一页同名的页不另起标题。页脚、日期、页码占位符，以及在三成以上页面重复出现的文字
    （课程名、学校名）当页眉页脚去掉。"""
    import pptx
    from pptx.enum.shapes import PP_PLACEHOLDER
    furniture_types = {PP_PLACEHOLDER.FOOTER, PP_PLACEHOLDER.DATE, PP_PLACEHOLDER.SLIDE_NUMBER}
    prs = pptx.Presentation(path)
    META['title'] = _meta_title(getattr(prs.core_properties, 'title', None))
    slides = list(prs.slides)
    seen = collections.Counter()
    for slide in slides:
        seen.update({_norm_line(s.text_frame.text) for s in slide.shapes if s.has_text_frame and 0 < len(s.text_frame.text.strip()) <= 60})
    need = max(3, int(0.3 * len(slides) + 0.999))
    repeated = {k for k, c in seen.items() if c >= need}
    out, last_title = [], None
    for i, slide in enumerate(slides, 1):
        loc = f'第 {i} 张'
        title, title_id = _slide_title(slide)
        if title and _norm_line(title) in repeated and slide.shapes.title is None:
            title, title_id = '', None
        base = _SLIDE_CONT.sub('', title).strip() if title else ''
        if base and base != last_title:
            out.append({'k': 'h2' if _is_section_slide(slide, title_id) else 'h3', 't': base, 'loc': loc})
        last_title = base or last_title
        for sh in slide.shapes:
            if title_id is not None and sh.shape_id == title_id:
                continue
            if sh.is_placeholder and sh.placeholder_format.type in furniture_types:
                continue
            if getattr(sh, 'has_table', False) and sh.has_table:
                rows = [' | '.join(c.text.strip() for c in row.cells) for row in sh.table.rows]
                rows = [r for r in rows if r.strip(' |')]
                if rows:
                    out.append({'k': 'table', 't': '\n'.join(rows), 'loc': loc})
                continue
            if not sh.has_text_frame:
                continue
            if _norm_line(sh.text_frame.text) in repeated:
                continue
            paras = sh.text_frame.paragraphs
            mono = paras and all(_is_mono(r.font.name) for p in paras for r in p.runs if r.text.strip()) and any(p.runs for p in paras)
            if mono:
                t = '\n'.join(''.join(r.text for r in p.runs) for p in paras).strip('\n')
                if t.strip():
                    out.append({'k': 'code', 't': t, 'loc': loc})
                continue
            for p in paras:
                t = ''.join(r.text for r in p.runs).strip()
                if t:
                    out.append({'k': 'p', 't': t, 'loc': loc})
        if slide.has_notes_slide:
            t = slide.notes_slide.notes_text_frame.text.strip() if slide.notes_slide.notes_text_frame else ''
            if t:
                out.append({'k': 'p', 't': t, 'loc': loc})
    return out


_PAGE_NO = re.compile(r'^[-—–\s]*(\d{1,4}|[ivxlcdm]{1,6})[-—–\s]*$|^第\s*\d+\s*页|^\d+\s*/\s*\d+$|^page\s+\d+', re.IGNORECASE)


def _norm_line(s):
    return re.sub(r'\d+', '#', re.sub(r'\s+', '', s))


META = {}                                         # 子进程里解析时顺带记下的文档信息（标题、页眉书名），随结果输出（R8-06）


class Blocks(list):
    """解析结果：块的列表，另带 meta（title：文档属性里的标题；header：每页重复的页眉，常是书名或讲义名）。"""
    meta: dict | None = None


def _meta_title(t):
    t = re.sub(r'\s+', ' ', str(t or '')).strip()
    bad = r'untitled|无标题|演示文稿|presentation|幻灯片|slide\s*\d|microsoft|^document|^文档|\.(docx?|pptx?|pdf|md|txt)$|^[\d\s._\-]+$'
    return t if 2 <= len(t) <= 60 and not re.search(bad, t, re.IGNORECASE) else None


def _page_furniture(pages):
    """页眉页脚：每页前两行、后两行里，数字归一后在至少 30% 的页面（且不少于 3 页）出现的文字；以及只有页码的行。
    pages：[[(字号, 是否等宽, 文字), ...], ...]。返回 {(页序, 行序)}。"""
    n = len(pages)
    edge = lambda lines: [i for i in range(len(lines)) if i < 2 or i >= len(lines) - 2]
    seen = collections.Counter()
    for lines in pages:
        seen.update({_norm_line(lines[i][2]) for i in edge(lines)})
    need = max(3, int(0.3 * n + 0.999))
    rep = {k for k, c in seen.items() if c >= need and k and len(k) <= 80}
    drop = set()
    for pi, lines in enumerate(pages):
        for i in edge(lines):
            t = lines[i][2]
            if _norm_line(t) in rep or _PAGE_NO.match(t.strip()):
                drop.add((pi, i))
    return drop


_FILE_EXT = re.compile(r'\.(?:pdf|docx?|pptx?|txt|md|html?|epub|caj)\s*$', re.IGNORECASE)


def _outline(reader):
    """PDF 书签目录：[(层级 1~6, 标题, 页序 0 起)]，按出现顺序。读不到时返回空列表。"""
    out = []

    def walk(items, depth):
        for it in items:
            if isinstance(it, list):
                walk(it, depth + 1)
                continue
            try:
                title = (it.title or '').strip()
                page = reader.get_destination_page_number(it)
            except Exception:  # noqa: BLE001, S112  个别书签指向不存在的页面：跳过
                continue
            title = _FILE_EXT.sub('', title).strip()           # 合订本的书签常带原文件名后缀，如“版权页.pdf”（R10-10）
            if title and page is not None and page >= 0:
                out.append((min(depth, 6), re.sub(r'\s+', ' ', title), page))
    try:
        walk(reader.outline or [], 1)
    except Exception:  # noqa: BLE001  书签结构损坏时按没有书签处理
        return []
    return out


def _same_title(line, title):
    a, b = re.sub(r'\s+', '', line), re.sub(r'\s+', '', title)
    return bool(a) and len(a) <= len(b) + 12 and (a == b or a.startswith(b) or (len(a) >= 4 and b.startswith(a)))


_BOLD = ('bold', 'black', 'heavy', 'semibold', 'demi', 'hei', '黑', 'medium')


def _line_feat(sz, bold, center, gap, para=False):
    f = {'sz': sz}
    if bold:
        f['bold'] = True
    if center:
        f['center'] = True
    if gap:
        f['gap'] = True
    if para:
        f['para'] = True
    return f


def parse_pdf(path):
    """书签目录可用（至少两条）时按书签的层级定标题。没有书签时不在这里定标题：像标题的行（不长、不以句中标点结尾，
    且字号偏大、加粗、居中、前面有空白或带编号）单独成块并带上版面特征 f，由 kb_builder.structure 统一恢复层级。
    页眉页脚先去掉。等宽字体的行视为代码。"""
    import pypdf
    reader = pypdf.PdfReader(path)
    pages = []                                    # 每页的行：(字号, 是否等宽, 文字, 是否加粗, 是否居中, 前面是否有空白)
    total_chars = 0
    for page in reader.pages:
        frags = []
        try:
            width = float(page.mediabox.width)
        except Exception:  # noqa: BLE001  页面尺寸读不到时不判断居中
            width = 0.0

        def visit(text, cm, tm, font, size, frags=frags):
            if not text:
                return
            sy = (tm[3] if tm else 1) * (cm[3] if cm else 1)
            eff = round(abs((size or 0) * (sy or 1)), 1)
            name = str((font or {}).get('/BaseFont', '') if hasattr(font, 'get') else '')
            x = (tm[4] * (cm[0] if cm else 1) + (cm[4] if cm else 0)) if tm else None
            y = (tm[5] * (cm[3] if cm else 1) + (cm[5] if cm else 0)) if tm else None
            frags.append((text, eff, _is_mono(name), any(k in name.lower() for k in _BOLD), x, y))

        try:
            page.extract_text(visitor_text=visit)
        except Exception:  # noqa: BLE001  个别页面无法按片段遍历时退回整页文字
            frags[:] = [(page.extract_text() or '', 0.0, False, False, None, None)]
        raw, cur = [], None                        # raw：(文字, 字号, 等宽, 加粗, 左, 下, 估计宽度)
        for text, size, mono, bold, x, y in frags + [('\n', 0.0, False, False, None, None)]:
            parts = text.split('\n')
            for j, part in enumerate(parts):
                if part:
                    if cur is None:
                        cur = {'t': [], 'sz': collections.Counter(), 'mono': collections.Counter(), 'bold': collections.Counter(),
                               'x': x, 'y': y, 'w': 0.0}
                    cur['t'].append(part)
                    n = len(part.strip())
                    cur['sz'][size] += n
                    cur['mono'][mono] += n
                    cur['bold'][bold] += n
                    cur['w'] += sum((size or 10) * (1.0 if ord(ch) > 0x2E80 else 0.5) for ch in part)
                    if cur['y'] is None:
                        cur['x'], cur['y'] = x, y
                if j < len(parts) - 1 and cur is not None:
                    t = ''.join(cur['t']).strip()
                    if t:
                        raw.append((t, cur['sz'].most_common(1)[0][0], cur['mono'][True] > cur['mono'][False],
                                    cur['bold'][True] > cur['bold'][False], cur['x'], cur['y'], cur['w']))
                        total_chars += len(t)
                    cur = None
        steps = sorted(abs(a[5] - b[5]) for a, b in itertools.pairwise(raw) if a[5] is not None and b[5] is not None
                       and 0 < abs(a[5] - b[5]) < 200)
        step = steps[len(steps) // 2] if steps else 0
        widths = sorted(r[6] for r in raw)
        full = widths[int(0.8 * (len(widths) - 1))] if widths else 0       # 满行宽度（各行宽度的 80 分位）
        lines = []
        for k, (t, size, mono, bold, x, y, w) in enumerate(raw):
            center = bool(width and x is not None and x > 0.12 * width and abs(x - (width - x - w)) < 0.08 * width)
            py = raw[k - 1][5] if k else None
            gap = bool(step and y is not None and py is not None and abs(py - y) > 1.6 * step)
            lines.append((size, mono, t, bold, center, gap, bool(full) and w < 0.75 * full))
        pages.append(lines)
    n_pages = max(1, len(reader.pages))
    if total_chars / n_pages < MIN_CHARS_PER_PAGE:
        raise ParseError('E_LECTURE_NO_TEXT', 'no text layer')
    drop = _page_furniture(pages)
    heads = collections.Counter(pages[pi][i][2].strip() for pi, i in drop if i < 2 and i < len(pages[pi])
                                and not _PAGE_NO.match(pages[pi][i][2].strip()))
    META['header'] = next((t for t, _c in heads.most_common(3) if _meta_title(t) and not re.search(r'第\s*\d+\s*页', t)), None)
    try:
        META['title'] = _meta_title((reader.metadata or {}).get('/Title'))
    except Exception:  # noqa: BLE001  元数据损坏时不用
        META['title'] = None
    lines = [(pi + 1, *ln) for pi, ls in enumerate(pages) for i, ln in enumerate(ls) if (pi, i) not in drop]
    marks = {}                                    # 行序 -> 标题级别
    inserts = collections.defaultdict(list)       # 行序 -> 书签标题在该页找不到对应行时，插在该页第一行之前
    outline = _outline(reader)
    use_outline = len(outline) >= 2
    if use_outline:
        by_page = collections.defaultdict(list)
        for li, ln in enumerate(lines):
            by_page[ln[0] - 1].append(li)
        first_of = {}
        for pi in range(len(pages)):
            nxt = next((p for p in range(pi, len(pages)) if by_page.get(p)), None)
            first_of[pi] = by_page[nxt][0] if nxt is not None else len(lines)
        for lvl, title, pi in outline:
            hit = next((li for p in (pi, pi + 1) for li in by_page.get(p, []) if li not in marks and _same_title(lines[li][3], title)), None)
            if hit is not None:
                marks[hit] = (lvl, title)
            else:
                inserts[first_of.get(pi, len(lines))].append((lvl, title, pi + 1))
    by_size = collections.Counter()
    for ln in lines:
        by_size[ln[1]] += len(ln[3])
    body = by_size.most_common(1)[0][0] if by_size else 0
    bold_chars = sum(len(ln[3]) for ln in lines if ln[4])
    bold_rare = bold_chars < 0.35 * max(1, sum(by_size.values()))
    out, buf, code, loc, code_loc = [], [], [], None, None
    para_sz = collections.Counter()

    def flush():
        if buf:
            sz = para_sz.most_common(1)[0][0] if para_sz else 0
            t = _join(buf)
            if t:
                out.append({'k': 'p', 't': t, 'loc': loc, 'f': _line_feat(sz, False, False, False, para=len(buf) > 1)})
            buf.clear()
            para_sz.clear()

    for li, ln in enumerate(lines + [(0, 0.0, False, '', False, False, False, False)]):
        pno, size, mono, t, bold, center, gap, short = ln
        for lvl, title, page in inserts.get(li, []):
            flush()
            _flush_para(out, code, code_loc, 'code')
            out.append({'k': f'h{lvl}', 't': title, 'loc': f'第 {page} 页'})
        if li == len(lines):
            break
        if use_outline and li in marks:
            flush()
            _flush_para(out, code, code_loc, 'code')
            out.append({'k': f'h{marks[li][0]}', 't': marks[li][1], 'loc': f'第 {pno} 页'})
            continue
        if mono:
            flush()
            if not code:
                code_loc = f'第 {pno} 页'
            code.append(t)
            continue
        _flush_para(out, code, code_loc, 'code')
        big = body and size >= body * 1.12
        if _headish(t) and (big or (bold and bold_rare) or (short and (center or gap or _NUMBERED.match(t)))):
            flush()
            out.append({'k': 'p', 't': t.strip(), 'loc': f'第 {pno} 页', 'f': _line_feat(size, bold and bold_rare, center, gap)})
            continue
        if not buf:
            loc = f'第 {pno} 页'
        buf.append(t)
        para_sz[size] += len(t)
        if re.search(r'[。！？!?:：]$', t):          # 中文排版里句末换行通常是段落结束
            flush()
    flush()
    _flush_para(out, code, code_loc, 'code')
    return out


def _parse_local(path, file_type):
    if file_type == 'pdf':
        return parse_pdf(path)
    if file_type == 'docx':
        return parse_docx(path)
    if file_type == 'pptx':
        return parse_pptx(path)
    with open(path, 'rb') as f:
        raw = f.read()
    for enc in ('utf-8-sig', 'gb18030'):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ParseError('E_LECTURE_PARSE', 'cannot decode text')
    return parse_text(text, markdown=file_type == 'md')


# ---------------------------------------------------------------- 子进程
def _limits():
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (MEM_BYTES, MEM_BYTES))
        resource.setrlimit(resource.RLIMIT_CPU, (CPU_S, CPU_S + 5))
    except (ImportError, ValueError, OSError):    # 非 POSIX 或受限环境：不设限制，仍有超时兜底
        return


def parse(path: str, file_type: str, timeout_s: float = WALL_S) -> list[dict]:
    """在子进程中解析；失败抛出 ParseError（code 为 E_LECTURE_NO_TEXT 或 E_LECTURE_PARSE）。"""
    try:
        p = subprocess.run([sys.executable, '-I', os.path.abspath(__file__), path, file_type], capture_output=True, check=False,
                           stdin=subprocess.DEVNULL, timeout=timeout_s, preexec_fn=_limits if os.name == 'posix' else None,
                           env={'PATH': os.environ.get('PATH', ''), 'LANG': 'C.UTF-8', 'PYTHONIOENCODING': 'utf-8'})
    except subprocess.TimeoutExpired as e:
        raise ParseError('E_LECTURE_PARSE', 'timeout') from e
    if p.returncode == EXIT_NO_TEXT:
        raise ParseError('E_LECTURE_NO_TEXT', 'no text layer')
    if p.returncode != 0:
        raise ParseError('E_LECTURE_PARSE', p.stderr.decode('utf-8', 'replace')[-300:])
    try:
        out = json.loads(p.stdout.decode('utf-8'))
    except ValueError as e:
        raise ParseError('E_LECTURE_PARSE', 'bad output') from e
    blocks = Blocks(out['blocks'] if isinstance(out, dict) else out)
    blocks.meta = (out.get('meta') or {}) if isinstance(out, dict) else {}
    if not any(b['t'].strip() for b in blocks):
        raise ParseError('E_LECTURE_NO_TEXT', 'empty')
    return blocks


def _main(argv):
    path, file_type = argv[1], argv[2]
    try:
        blocks = _parse_local(path, file_type)
    except ParseError as e:
        if e.code == 'E_LECTURE_NO_TEXT':
            return EXIT_NO_TEXT
        print(str(e), file=sys.stderr)
        return 2
    sys.stdout.write(json.dumps({'blocks': blocks, 'meta': {k: v for k, v in META.items() if v}}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(_main(sys.argv))
