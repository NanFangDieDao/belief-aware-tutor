"""章节与片段切分（kb-2.0，DOC-04 3.8；第 8 轮 N8-04）。

先按标题恢复文档结构（标题树），再按结构定学习章节：
- 非正文：标题是目录、前言、序、版权、致谢、参考文献、索引、简介、后记、习题答案等，或正文主要是“……页码”这类目录行，
  整棵子树标为“已略过”（kind=skipped，记原因），不进知识整理，教师可以恢复。
- 只有一个顶层标题且占了几乎全部内容时（书名、讲义名），它不算章节，也不进标题路径。
- 粒度：子树不超过 6000 字时整体作为一个章节；更长的按下一级标题拆开，本级标题下自己的正文够多时单独成节，
  不够时并入第一个下级章节；没有下级标题的超长章节按段落拆成“（一）（二）”。相邻的同级小章节（都不足 600 字）合并，
  合并了同一父标题下全部小节时用父标题，否则用“A、B”（超过三节时用父标题）。
- 章节标题只用本节标题；上级标题另记为路径（path），检索片段的标题用“路径 › 标题”。
- 片段约 400 字，不在代码块、表格中间断开，相邻片段重叠 1 句；每个片段记出处（首块的出处）。
"""
import itertools
import re

from algorithms.kb_builder import structure as ST

SECTION_MAX = 6000
SECTION_MIN = 600
CHUNK_TARGET = 400
PIECE = 600                         # 找主题断点时超长段落按句拆成的块的上限
TOPIC_TARGET = 3500                 # 没有标题的讲稿超过这个字数时按主题分节
SEP = ' › '
_SENT = re.compile(r'(?<=[。！？；!?;])|(?<=[.])\s+')
_HEAD = re.compile(r'^h([1-6])$')
_NUMBERING = re.compile(r'^\s*(第[一二三四五六七八九十百零〇\d]+[章篇讲部分节]|chapter\s+\d+|[\d.]+|[一二三四五六七八九十]+[、.．])\s*', re.IGNORECASE)
_FRONT = [
    ('目录', r'目\s*录|目\s*次|contents|table\s+of\s+contents'),
    ('前言', r'前\s*言|序\s*言|序|自\s*序|代\s*序|再版序|新版序|译者序|推荐序|preface|foreword|写在前面|编者的话|出版说明|致读者'),
    ('版权信息', r'版权(信息|声明|页)?|copyright'),
    ('致谢', r'致\s*谢|鸣\s*谢|acknowledge?ments?'),
    ('参考文献', r'参考文献|参考资料|references|bibliography'),
    ('索引', r'索\s*引|index'),
    ('简介', r'内容(简介|提要)|作者简介|关于作者|about\s+the\s+authors?'),
    ('后记', r'后\s*记|跋|afterword'),
    ('习题答案', r'(习题|练习|课后题)?(参考)?答案|附录.{0,8}答案|answers?(\s+to\s+exercises)?'),
]
_FRONT_RE = [(why, re.compile(rf'^({pat})\s*([（(]\s*续\s*\d*\s*[）)])?$', re.IGNORECASE)) for why, pat in _FRONT]
_CN_NUM = '一二三四五六七八九十'


def heading_level(b):
    m = _HEAD.match(b.get('k', ''))
    return int(m.group(1)) if m else None


def _block_text(b):
    if b['k'] == 'code':
        return f'```python\n{b["t"]}\n```'
    return b['t']


class _Node:
    __slots__ = ('body', 'children', 'idx', 'level', 'loc', 'title')

    def __init__(self, level, title, loc=None, idx=0):
        self.level, self.title, self.loc, self.idx, self.body, self.children = level, title, loc, idx, [], []

    def size(self):
        return sum(len(b['t']) for b in self.body) + sum(c.size() + len(c.title) for c in self.children)

    def blocks(self, with_title=False):
        out = ([{'k': f'h{min(self.level, 6) or 1}', 't': self.title, 'loc': self.loc}] if with_title else []) + list(self.body)
        for c in self.children:
            out += c.blocks(True)
        return out


def _tree(blocks, base=0, root=None):
    root = root or _Node(0, '')
    stack = [root]
    for b in blocks:
        lv = heading_level(b)
        if lv is None:
            stack[-1].body.append(b)
            continue
        lv += base
        while stack[-1].level >= lv:
            stack.pop()
        n = _Node(lv, b['t'].strip(), b.get('loc'), b.get('_i', 0))
        stack[-1].children.append(n)
        stack.append(n)
    return root


class _Ctx:
    """切分时的全文信息：模型（可选）、块数、各标题的位置、第一个编号章节的位置。"""

    def __init__(self, blocks, ask):
        self.ask, self.n = ask, max(1, len(blocks))
        self.heads = [(b['_i'], b['t'].strip()) for b in blocks if heading_level(b)]
        self.first_main = next((i for i, t in self.heads if ST.numbering(t)[0]), self.n)

    def later(self, idx):
        return [t for i, t in self.heads if i > idx]


def _first_idx(blocks, default=0):
    return next((b['_i'] for b in blocks if '_i' in b), default)


def front_matter(title: str, text: str = '', later_titles=(), position=0.0, before_main=False) -> str | None:
    """非正文的原因（目录、前言……）；是正文时返回 None。先看内容（structure.content_kind），再看标题；
    带章节编号的“1.1 简介”“第一章 前言”这类是正文。"""
    why = ST.content_kind(text, later_titles, position, before_main)
    if why:
        return why
    raw = (title or '').strip()
    t = _NUMBERING.sub('', raw).strip(' :：')
    numbered = t != raw.strip(' :：')
    for why, rx in _FRONT_RE:
        if rx.match(t) or rx.match(raw):
            if numbered and why in ('前言', '简介', '后记'):
                return None
            return why
    return None


def _join_text(blocks):
    return '\n\n'.join(_block_text(b) for b in blocks if b['t'].strip()).strip()


def _locs(blocks):
    locs = [b.get('loc') for b in blocks if b.get('loc')]
    return (locs[0], locs[-1]) if locs else (None, None)


def _entry(title, path, blocks, kind='body', skip_reason=None, parent=None, siblings=None):
    lf, lt = _locs(blocks)
    return {'title': title, 'path': SEP.join(path), 'text': _join_text(blocks), 'blocks': blocks, 'loc_from': lf, 'loc_to': lt,
            'kind': kind, 'skip_reason': skip_reason, '_parent': parent, '_siblings': siblings}


def _pieces(blocks, size=PIECE):
    """超长的段落按句拆成不超过 size 字的几块（找主题断点的单位），代码与表格不拆。"""
    for b in blocks:
        if b['k'] != 'p' or len(b['t']) <= size:
            yield b
            continue
        buf = ''
        for x in (y for y in _SENT.split(b['t']) if y):
            if buf and len(buf) + len(x) > size:
                yield {**b, 't': buf.strip()}
                buf = ''
            buf += x
        if buf.strip():
            yield {**b, 't': buf.strip()}


def _parts(blocks, limit=SECTION_MAX):
    """把超过 limit 字的一组块分成几段：按主题变化找断点（每段不超过 SECTION_MAX 字、尽量不少于 SECTION_MIN 字），
    找不到时按字数贪心切。"""
    units = list(_pieces(blocks))
    total = sum(len(_block_text(b)) + 2 for b in units)              # 2：段落之间的空行
    if total <= limit:
        return [units]
    cuts = ST.topic_breaks([(_block_text(b), len(_block_text(b)) + 2) for b in units], SECTION_MIN, SECTION_MAX)
    if cuts or total <= SECTION_MAX:
        bounds = [0, *cuts, len(units)]
        return [units[x:y] for x, y in itertools.pairwise(bounds) if y > x]
    parts, buf, size = [], [], 0
    for b in units:
        t = _block_text(b)
        if buf and size + len(t) > SECTION_MAX:
            parts.append(buf)
            buf, size = [], 0
        buf.append(b)
        size += len(t) + 2
    if buf:
        if parts and size < SECTION_MIN:                # 最后一段太短：并回前一段
            parts[-1] += buf
        else:
            parts.append(buf)
    return parts


def _split_long(title, path, blocks, parent):
    parts = _parts(blocks)
    if len(parts) == 1:
        return [_entry(title, path, parts[0], parent=parent)]
    num = lambda i: _CN_NUM[i] if i < 10 else str(i + 1)
    return [_entry(f'{title}（{num(i)}）', path, bl, parent=parent) for i, bl in enumerate(parts)]


def _unstructured(fallback_title, blocks, ask):
    """完全没有标题的讲稿：按主题分节，节标题请模型起（不可用时用每节第一句话）。"""
    parts = _parts(blocks, TOPIC_TARGET)
    if len(parts) == 1:
        return [_entry(fallback_title, [], parts[0])]
    heads = [_join_text(p)[:300] for p in parts]
    titles = ST.model_titles(ask, heads) or [ST.first_sentence(h) for h in heads]
    return [_entry(t, [], p) for t, p in zip(titles, parts, strict=False)]


def _deepen(node, ctx):
    """有标题但没有下级标题的超长章节：在它的正文里再找一次标题（版面、编号），找到两个以上时作为下级标题。"""
    sub, _src = ST.recover(node.body, ctx.ask)
    if sum(1 for b in sub if heading_level(b)) < 2:
        return False
    node.body, node.children = [], []
    _tree(sub, base=node.level, root=node)
    return bool(node.children)


def _front(node, ctx):
    return front_matter(node.title, _join_text(node.body), ctx.later(node.idx), node.idx / ctx.n, node.idx < ctx.first_main)


def _select(node, path, out, parent_id, ctx):
    """把一个标题节点（及其子树）变成章节；parent_id 标出同一父标题，供合并时判断。"""
    why = _front(node, ctx)
    if why:
        out.append(_entry(node.title, path, node.blocks(), 'skipped', why, parent=parent_id))
        return
    if not node.children:
        if not any(b['t'].strip() for b in node.body):
            out.append(_entry(node.title, path, [], 'skipped', '只有标题，没有正文', parent=parent_id))
            return
        if node.size() <= SECTION_MAX or not _deepen(node, ctx):
            out += _split_long(node.title, path, node.body, parent_id)
            return
    if node.size() <= SECTION_MAX:
        out.append(_entry(node.title, path, node.blocks(), parent=parent_id))
        return
    own = [b for b in node.body if b['t'].strip()]
    kids = list(node.children)
    if own and sum(len(b['t']) for b in own) >= SECTION_MIN:
        out += _split_long(node.title, path, own, parent_id)
    elif own:                                          # 本级标题下的少量引言并入第一个下级章节
        kids[0] = _Node(kids[0].level, kids[0].title, kids[0].loc, kids[0].idx)
        kids[0].body, kids[0].children = own + node.children[0].body, node.children[0].children
    me = id(node)
    sub = path + [node.title]
    for c in kids:
        _select(c, sub, out, (me, node.title, len(kids)), ctx)


def _merge_small(entries):
    """相邻的同级小章节（都不足 SECTION_MIN 字）向后合并，直到够长、遇到别的父标题、较长的章节或会超过 SECTION_MAX。"""
    out, i = [], 0
    while i < len(entries):
        e = entries[i]
        group, size, j = [e], len(e['text']), i + 1
        while e['kind'] == 'body' and size < SECTION_MIN and j < len(entries):
            f = entries[j]
            if f['kind'] != 'body' or f['_parent'] != e['_parent'] or f['path'] != e['path'] or len(f['text']) >= SECTION_MIN \
                    or size + len(f['text']) > SECTION_MAX:
                break
            group.append(f)
            size += len(f['text'])
            j += 1
        if len(group) == 1:
            out.append(e)
            i += 1
            continue
        parent = e['_parent']
        titles = [g['title'] for g in group]
        path = e['path'].split(SEP) if e['path'] else []
        if parent and parent[2] == len(group) and parent[1]:          # 父标题下的小节全部并入：用父标题
            title, path = parent[1], path[:-1] if path and path[-1] == parent[1] else path
        elif len(titles) <= 3:
            title = '、'.join(titles)
        else:
            title = f'{titles[0]}～{titles[-1]}'
        blocks = []
        for g in group:
            blocks += [{'k': 'h6', 't': g['title'], 'loc': g['loc_from']}] + g['blocks']
        out.append(_entry(title, path, blocks, parent=parent))
        i = j
    return out


def structured(blocks: list[dict], ask=None) -> list[dict]:
    """有书签、标题样式、# 标题（至少两个）时照用；没有时从版面和编号恢复标题（structure.recover）。"""
    if sum(1 for b in blocks if heading_level(b)) >= 2:
        return blocks
    return ST.recover(blocks, ask)[0]


def sections(blocks: list[dict], fallback_title: str, ask=None) -> list[dict]:
    """返回 [{n, title, path, text, blocks, loc_from, loc_to, kind: body|skipped, skip_reason}]，按原文顺序。
    ask(提示) -> 模型回复：可选；没有可靠结构时用来整理候选标题的层级、给按主题分出的节起标题。"""
    blocks = [{**b, '_i': i} for i, b in enumerate(structured(blocks, ask))]
    ctx = _Ctx(blocks, ask)
    root = _tree(blocks)
    # 书名、讲义名这类唯一的顶层标题（全部内容都在它下面）不算章节，也不进路径
    while not [b for b in root.body if b['t'].strip()] and len(root.children) == 1 and root.children[0].children:
        root = root.children[0]
    out = []
    lead = [b for b in root.body if b['t'].strip()]
    if lead and not root.children:                      # 全文没有标题：按主题分节
        why = ST.content_kind(_join_text(lead))
        return _finish([_entry(fallback_title, [], lead, 'skipped', why)] if why else _unstructured(fallback_title, lead, ask))
    if lead:                                            # 第一个标题之前的正文
        why = front_matter('', _join_text(lead), ctx.later(-1), 0.0, True)
        if why or len(_join_text(lead)) < 200:
            out.append(_entry(fallback_title, [], lead, 'skipped', why or '开头的零散文字'))
        else:
            out += _split_long(fallback_title, [], lead, None)
    for c in root.children:
        _select(c, [], out, (0, root.title, len(root.children)), ctx)
    return _finish(out)


def _finish(entries):
    entries = _merge_small([e for e in entries if e['text'] or e['kind'] == 'skipped'])
    for n, e in enumerate(entries, 1):
        e['n'] = n
        e.pop('_parent', None)
        e.pop('_siblings', None)
    return entries


def blocks_from_text(text: str, loc=None) -> list[dict]:
    """章节原文（存库的 text）还原成块：``` 围起来的是代码，其余按空行分段。讲义页调整切分时用。"""
    out = []
    for part in re.split(r'(```[^\n]*\n.*?\n```)', text or '', flags=re.DOTALL):
        if part.startswith('```'):
            body = part.split('\n', 1)[1].rsplit('\n```', 1)[0]
            out.append({'k': 'code', 't': body, 'loc': loc})
            continue
        for para in re.split(r'\n\s*\n', part):
            if para.strip():
                out.append({'k': 'p', 't': para.strip(), 'loc': loc})
    return out


def paragraphs(text: str) -> list[str]:
    """章节原文按空行分成段落（代码块整体一段），知识点依据按这里的编号（从 1 起）引用。"""
    return [_block_text(b) for b in blocks_from_text(text)]


def _units(blocks):
    """把块拆成切分单位：(文字, 出处, 是否整体)。普通段落按句拆开，代码块与表格整体保留。"""
    for b in blocks:
        if b['k'] in ('code', 'table'):
            yield _block_text(b), b.get('loc'), True
        elif heading_level(b):
            yield b['t'], b.get('loc'), False
        else:
            t = b['t']
            if len(t) <= CHUNK_TARGET:
                yield t, b.get('loc'), False
                continue
            for s in (x.strip() for x in _SENT.split(t)):
                if s:
                    yield s, b.get('loc'), False


def chunks(section: dict) -> list[dict]:
    out, buf, size, loc = [], [], 0, None
    for text, uloc, whole in _units(section['blocks']):
        if buf and size + len(text) > CHUNK_TARGET and size >= CHUNK_TARGET * 0.4:
            out.append({'text': '\n'.join(t for t, _c in buf), 'loc': loc})
            last_t, last_whole = buf[-1]
            # 重叠 1 句：上一片段最后一个单位不是代码或表格时，把它的最后一句（不超过 160 字）带入下一片段
            tail = [x.strip() for x in _SENT.split(last_t) if x.strip()] if not last_whole else []
            keep = tail[-1] if tail and len(tail[-1]) <= 160 else ''
            buf, size = ([(keep, False)], len(keep)) if keep else ([], 0)
            loc = uloc
        if not buf:
            loc = uloc
        buf.append((text, whole))
        size += len(text)
    if buf and (not out or size > 0):
        text = '\n'.join(t for t, _c in buf)
        if not out or text != out[-1]['text']:
            out.append({'text': text, 'loc': loc})
    title = SEP.join([x for x in (section.get('path') or '', section['title']) if x])
    for n, c in enumerate(out, 1):
        c['n'] = n
        c['title'] = title
    return out
