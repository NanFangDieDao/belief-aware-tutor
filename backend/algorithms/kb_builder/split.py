"""章节与片段切分（DOC-04 3.8）。

- 章节：以二级标题切分；没有二级标题时用一级，再没有时用三级（幻灯片标题）；都没有时整份讲义为一个章节。
  章节标题含上级标题路径（“第 4 章 函数 › 4.3 默认参数”）。第一个章节之前的正文并入第一个章节。
- 章节正文超过 6000 字时按块切成多节，后续各节标题加“（续）”。
- 片段约 400 字，不在代码块中间断开，相邻片段重叠 1 句；每个片段记出处（首块的出处）。
"""
import re

SECTION_MAX = 6000
CHUNK_TARGET = 400
SEP = ' › '
_SENT = re.compile(r'(?<=[。！？；!?;])|(?<=[.])\s+')


def _block_text(b):
    if b['k'] == 'code':
        return f'```python\n{b["t"]}\n```'
    if b['k'] in ('h1', 'h2', 'h3'):
        return b['t']
    return b['t']


def sections(blocks: list[dict], fallback_title: str) -> list[dict]:
    levels = {b['k'] for b in blocks}
    cut = next((lv for lv in ('h2', 'h1', 'h3') if lv in levels), None)
    order = {'h1': 1, 'h2': 2, 'h3': 3}
    out, path, cur = [], {}, None
    lead = []                                          # 第一个章节之前的块

    def start(title):
        return {'title': title, 'blocks': []}

    for b in blocks:
        if b['k'] in order and cut and order[b['k']] < order[cut]:
            path = {k: v for k, v in path.items() if order[k] < order[b['k']]}
            path[b['k']] = b['t']
            continue
        if b['k'] == cut:
            parents = [path[k] for k in sorted(path, key=order.get) if order[k] < order[cut]]
            cur = start(SEP.join(parents + [b['t']]))
            cur['blocks'].append(b)
            out.append(cur)
            continue
        (cur['blocks'] if cur else lead).append(b)
    if not out:
        out = [start(fallback_title)]
    out[0]['blocks'][:0] = lead
    result = []
    for s in out:
        if not any(b['t'].strip() for b in s['blocks'] if b['k'] != cut):     # 只有标题、没有正文的章节跳过
            continue
        parts, buf, size = [], [], 0
        for b in s['blocks']:
            t = _block_text(b)
            if buf and size + len(t) > SECTION_MAX:
                parts.append(buf)
                buf, size = [], 0
            buf.append(b)
            size += len(t) + 2
        if buf:
            parts.append(buf)
        for i, bl in enumerate(parts):
            title = s['title'] if i == 0 else f'{s["title"]}（续{"" if i == 1 else i}）'
            text = '\n\n'.join(_block_text(b) for b in bl).strip()
            if not text:
                continue
            locs = [b.get('loc') for b in bl if b.get('loc')]
            result.append({'title': title, 'text': text, 'blocks': bl,
                           'loc_from': locs[0] if locs else None, 'loc_to': locs[-1] if locs else None})
    for n, s in enumerate(result, 1):
        s['n'] = n
    return result


def _units(blocks):
    """把块拆成切分单位：(文字, 出处, 是否代码)。普通段落按句拆开，代码块整体保留。"""
    for b in blocks:
        if b['k'] == 'code':
            yield _block_text(b), b.get('loc'), True
        elif b['k'] in ('h1', 'h2', 'h3'):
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
    for text, uloc, is_code in _units(section['blocks']):
        if buf and size + len(text) > CHUNK_TARGET and size >= CHUNK_TARGET * 0.4:
            out.append({'text': '\n'.join(t for t, _c in buf), 'loc': loc})
            last_t, last_code = buf[-1]
            # 重叠 1 句：上一片段最后一个单位不是代码时，把它的最后一句（不超过 160 字）带入下一片段
            tail = [x.strip() for x in _SENT.split(last_t) if x.strip()] if not last_code else []
            keep = tail[-1] if tail and len(tail[-1]) <= 160 else ''
            buf, size = ([(keep, False)], len(keep)) if keep else ([], 0)
            loc = uloc
        if not buf:
            loc = uloc
        buf.append((text, is_code))
        size += len(text)
    if buf and (not out or size > 0):
        text = '\n'.join(t for t, _c in buf)
        if not out or text != out[-1]['text']:
            out.append({'text': text, 'loc': loc})
    for n, c in enumerate(out, 1):
        c['n'] = n
        c['title'] = section['title']
    return out
