"""讲义解析（DOC-04 3.8，FR-LEC-02）：在子进程中把 PDF、Word、PowerPoint、Markdown、文本文件解析为有序的块。

块的形式：`{"k": "h1|h2|h3|p|code", "t": 文字, "loc": 出处}`。出处为“第 n 页”“第 n 段”“第 n 张”“第 n 行”。
子进程限内存 512 MB、CPU 120 秒，超时或异常判为解析失败（E_LECTURE_PARSE）；PDF 平均每页可提取的文字少于
30 字时判为没有文字层（E_LECTURE_NO_TEXT）。本文件既是模块（`parse()`），也是子进程入口（`python -I doc_parser.py 路径 类型`），
入口部分只依赖标准库与三个解析库。
"""
import collections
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
CH_H1 = re.compile(r'^\s*(第[一二三四五六七八九十百零〇\d]+[章篇讲部分]|Chapter\s+\d+)\b')
CH_H2 = re.compile(r'^\s*\d+\.\d+(?!\.\d)\s*\S')
CH_H3 = re.compile(r'^\s*\d+\.\d+\.\d+\s*\S')


class ParseError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


# ---------------------------------------------------------------- 各格式
def _regex_level(line):
    s = line.strip()
    if len(s) > 60:
        return None
    if CH_H1.match(s):
        return 'h1'
    if CH_H3.match(s):
        return 'h3'
    if CH_H2.match(s):
        return 'h2'
    return None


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


def parse_text(text, markdown=True):
    """Markdown 与纯文本：`#` 标题、``` 代码块；纯文本另按“第 X 章 / X.Y”样式识别标题。空行分段。"""
    out, buf, loc, in_code = [], [], None, False
    for i, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith('```'):
            if in_code:
                _flush_para(out, buf, loc, 'code')
                in_code = False
            else:
                _flush_para(out, buf, loc)
                in_code, loc = True, f'第 {i} 行'
            continue
        if in_code:
            buf.append(line)
            continue
        m = re.match(r'^(#{1,6})\s+(.+?)\s*#*\s*$', line) if markdown else None
        lvl = f'h{min(len(m.group(1)), 3)}' if m else (None if markdown else _regex_level(line))
        if lvl:
            _flush_para(out, buf, loc)
            out.append({'k': lvl, 't': (m.group(2) if m else line).strip(), 'loc': f'第 {i} 行'})
            continue
        if not line.strip():
            _flush_para(out, buf, loc)
            continue
        if not buf:
            loc = f'第 {i} 行'
        buf.append(line)
    _flush_para(out, buf, loc, 'code' if in_code else 'p')
    return out


def _is_mono(name):
    n = (name or '').lower()
    return any(x in n for x in MONO)


def parse_docx(path):
    import docx
    d = docx.Document(path)
    out, code, code_loc = [], [], None
    for i, item in enumerate(d.iter_inner_content(), 1):
        loc = f'第 {i} 段'
        if not hasattr(item, 'runs'):                     # 表格：每行一段，单元格以“ | ”连接
            if code:
                _flush_para(out, code, code_loc, 'code')
            for row in item.rows:
                cells = [c.text.strip() for c in row.cells]
                if any(cells):
                    out.append({'k': 'p', 't': ' | '.join(cells), 'loc': loc})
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
                lvl = f'h{min(int(m.group(2)), 3)}'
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
            continue
        out.append({'k': lvl or 'p', 't': text.strip(), 'loc': loc})
    if code:
        _flush_para(out, code, code_loc, 'code')
    return out


def parse_pptx(path):
    import pptx
    prs = pptx.Presentation(path)
    out, last_title = [], None
    for i, slide in enumerate(prs.slides, 1):
        loc = f'第 {i} 张'
        title_shape = slide.shapes.title
        title = title_shape.text_frame.text.strip() if title_shape is not None and title_shape.has_text_frame else ''
        if title and title != last_title:
            out.append({'k': 'h3', 't': title, 'loc': loc})
        last_title = title or last_title
        for sh in slide.shapes:
            if title_shape is not None and sh.shape_id == title_shape.shape_id:
                continue
            if getattr(sh, 'has_table', False) and sh.has_table:
                for row in sh.table.rows:
                    cells = [c.text.strip() for c in row.cells]
                    if any(cells):
                        out.append({'k': 'p', 't': ' | '.join(cells), 'loc': loc})
                continue
            if not sh.has_text_frame:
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


def parse_pdf(path):
    """按字号推断标题：正文字号取字数最多的字号，比正文大 15% 以上的字号中取最大的两级作为一、二级标题；
    没有这样的字号时按“第 X 章 / X.Y”样式识别。等宽字体的行视为代码。"""
    import pypdf
    reader = pypdf.PdfReader(path)
    lines = []                                    # (页码, 字号, 是否等宽, 文字)
    total_chars = 0
    for pno, page in enumerate(reader.pages, 1):
        frags = []

        def visit(text, cm, tm, font, size, frags=frags):
            if not text:
                return
            sy = (tm[3] if tm else 1) * (cm[3] if cm else 1)
            eff = round(abs((size or 0) * (sy or 1)), 1)
            name = (font or {}).get('/BaseFont', '') if hasattr(font, 'get') else ''
            frags.append((text, eff, _is_mono(str(name))))

        try:
            page.extract_text(visitor_text=visit)
        except Exception:  # noqa: BLE001  个别页面无法按片段遍历时退回整页文字
            frags = [(page.extract_text() or '', 0.0, False)]
        cur, cur_size, cur_mono = [], collections.Counter(), collections.Counter()
        for text, size, mono in frags:
            parts = text.split('\n')
            for j, part in enumerate(parts):
                if part:
                    cur.append(part)
                    cur_size[size] += len(part.strip())
                    cur_mono[mono] += len(part.strip())
                if j < len(parts) - 1:
                    s = ''.join(cur).strip()
                    if s:
                        lines.append((pno, cur_size.most_common(1)[0][0] if cur_size else 0.0, cur_mono[True] > cur_mono[False], s))
                        total_chars += len(s)
                    cur, cur_size, cur_mono = [], collections.Counter(), collections.Counter()
        s = ''.join(cur).strip()
        if s:
            lines.append((pno, cur_size.most_common(1)[0][0] if cur_size else 0.0, cur_mono[True] > cur_mono[False], s))
            total_chars += len(s)
    n_pages = max(1, len(reader.pages))
    if total_chars / n_pages < MIN_CHARS_PER_PAGE:
        raise ParseError('E_LECTURE_NO_TEXT', 'no text layer')
    by_size = collections.Counter()
    for _p, size, _m, s in lines:
        by_size[size] += len(s)
    body = by_size.most_common(1)[0][0] if by_size else 0
    big = sorted({sz for sz in by_size if body and sz >= body * 1.15}, reverse=True)
    # 只当作标题的字号：该字号的行都比较短（标题行），且总字数不超过正文的 15%
    big = [sz for sz in big if all(len(s) <= 60 for _p, z, _m, s in lines if z == sz) and by_size[sz] <= 0.15 * by_size[body]][:2]
    levels = {sz: f'h{i + 1}' for i, sz in enumerate(big)}
    out, buf, code, loc, code_loc = [], [], [], None, None
    for pno, size, mono, s in lines:
        lvl = levels.get(size) if levels else _regex_level(s)
        if lvl:
            _flush_para(out, buf, loc)
            _flush_para(out, code, code_loc, 'code')
            out.append({'k': lvl, 't': s, 'loc': f'第 {pno} 页'})
            continue
        if mono:
            _flush_para(out, buf, loc)
            if not code:
                code_loc = f'第 {pno} 页'
            code.append(s)
            continue
        _flush_para(out, code, code_loc, 'code')
        if not buf:
            loc = f'第 {pno} 页'
        buf.append(s)
        if re.search(r'[。！？!?:：]$', s):          # 中文排版里句末换行通常是段落结束
            _flush_para(out, buf, loc)
    _flush_para(out, buf, loc)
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
        blocks = json.loads(p.stdout.decode('utf-8'))
    except ValueError as e:
        raise ParseError('E_LECTURE_PARSE', 'bad output') from e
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
    sys.stdout.write(json.dumps(blocks, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(_main(sys.argv))
