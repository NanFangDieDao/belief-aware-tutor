"""说话方式（第 16 轮 R16-04，style-1.0）：导师、出题、判分、复盘等提示词共用的一段规则，以及发出前删套话的轻量检查。

套话词表在同目录的 boilerplate.txt，一行一条正则；检查不调模型，只删命中的句子（代码块和行内代码不动）。
"""
import os
import re
from functools import lru_cache

HERE = os.path.dirname(os.path.abspath(__file__))
WORDS = os.path.join(HERE, 'boilerplate.txt')

# 放进提示词的说话方式规则。导师的课程上下文、出题、判分、复盘各自引用（见 context.RULES、practice.MAKE 等）。
RULE = ('说话像一位熟悉课程的老师当面讲：直接、简短、具体。不以“好的”“当然”“好问题”开头，不用“哦”“呢”“～”这类语气词；'
        '不说“这是检验你……的好机会”“帮你巩固”“随时问我”“加油”“别担心”“希望对你有帮助”这类话；'
        '不复述对方的问题或对方刚写的话，不预告自己要做什么（如“我先看讲义再回答”）；少用感叹号。'
        '讲完内容就结束，不用主动提议或追问收尾（如问要不要再举个例子、要不要帮忙、想不想试试、还想看哪方面）；'
        '只有需要对方给出东西时才提问，比如把自己写的贴出来、说出自己的答案。'
        '对方答对时不夸奖、不说“这说明你已经理解了”，有值得补充的就补一句。'
        '对方情绪低落时，先用一句贴合他眼下处境的话回应，不用现成的套话，再说下一步。')

_CODE = re.compile(r'(```.*?```|`[^`\n]+`)', re.DOTALL)
_PIECE = re.compile(r'[^。！？!?\n]*[。！？!?]+[”’」』"]*|[^。！？!?\n]+|\n')   # 以句号开头的一段（行内代码后的“。”）也要保留（R16-22）


@lru_cache(maxsize=1)
def _load(path: str = WORDS, mtime: float = 0.0):
    rules = {'opener': [], 'phrase': [], 'sentence': [], 'ending': []}
    with open(path, encoding='utf-8') as f:
        for ln in f:
            ln = ln.strip()
            if not ln or ln.startswith('#') or ':' not in ln:
                continue
            kind, pat = ln.split(':', 1)
            if kind.strip() in rules:
                rules[kind.strip()].append(re.compile(pat.strip()))
    return rules


def rules():
    try:
        mt = os.path.getmtime(WORDS)
    except OSError:
        mt = 0.0
    return _load(WORDS, mt)


def _bare(s: str) -> str:
    return s.strip().strip('，,；;：:')


_CLAUSE = re.compile(r'[^，,；;：:…]+(?:[，,；;：:]|…+)?')
# 只剩一个条件分句时（“如果后续遇到具体问题，”）话没说完，整句删（R16-25）
_COND = re.compile(r'^\s*(如果|要是|假如|若是?|万一|遇到|碰到|等你|之后|以后|后续|下次|有空)')


def _words(s: str) -> int:
    return len(re.sub(r'\W', '', s))


def _drop_clauses(sentence: str, pats) -> tuple[str, str]:
    """一句里只删命中的分句（以逗号、分号、冒号、省略号分开）；剩下的不到 6 个字、或只剩条件分句，就整句删。
    返回 (剩下的, 删掉的)。"""
    end = re.search(r'[。！？!?]*$', sentence).group(0)
    body = sentence[: len(sentence) - len(end)]
    keep, cut = [], []
    prev_cut = ''
    for c in _CLAUSE.findall(body):
        hit = any(p.search(_bare(c)) for p in pats)
        # “你写的理由是：“……”” 冒号后面是引的原话，跟着一起删
        if not hit and prev_cut.rstrip().endswith(('：', ':')) and c.lstrip()[:1] in ('“', '"', '「', '‘'):
            hit = True
        prev_cut = c if hit else ''
        (cut if hit else keep).append(c)
    rest = ''.join(keep).rstrip('，,；;：:…')
    if _words(rest) < 6 or all(_COND.match(c) for c in keep):
        return '', sentence.strip()
    return rest + ('。' if end else ''), ''.join(cut).strip()


def _drop_phrase(piece: str, pats) -> tuple[str, str]:
    """只删套话那几个字（“这说明你已经理解了”）。后面跟着“X：Y”这样的讲解时保留讲解；
    没有讲解、只是夸一句时按分句删（R16-25）。返回 (剩下的, 删掉的)。"""
    m = next((m for p in pats if (m := p.search(piece))), None)
    if not m:
        return piece, ''
    head, rest = piece[:m.start()], piece[m.end():]
    if re.search(r'[：:]', rest) and _words(rest.split('：')[-1].split(':')[-1]) >= 4:
        lead = head.rstrip('，,；; ')
        tail = rest.lstrip('，,；;：: ')
        if _words(lead):
            return lead + '，' + tail, m.group(0)
        return piece[:len(piece) - len(piece.lstrip())] + tail, m.group(0)
    return _drop_clauses(piece, pats)


def strip_boilerplate(text: str) -> tuple[str, list[str]]:
    """删掉套话，返回 (清理后的文字, 删掉的片段)。清理后什么都不剩时原样返回。"""
    if not text or not text.strip():
        return text, []
    r = rules()
    removed: list[str] = []
    parts = _CODE.split(text)
    # 开头的客套词：每一段、每一句的开头都看（R16-28：“很好，”跟在更正那段后面就没删掉）
    for i in range(0, len(parts), 2):
        lines = parts[i].split('\n')
        for j, line in enumerate(lines):
            if j == 0 and i > 0:
                continue                           # 紧跟在代码后面的半行不是段首
            stripped = line.lstrip()
            for pat in r['opener']:
                m = pat.match(stripped)
                if m and _words(stripped[m.end():]) >= 2:
                    removed.append(m.group(0).strip())
                    line = line[:len(line) - len(stripped)] + stripped[m.end():]
                    break
            pieces = _PIECE.findall(line) or [line]
            for k, piece in enumerate(pieces):            # 后面每一句的开头也看（“……。很好，你这次选对了 A。”）
                if k == 0:
                    continue
                stripped = piece.lstrip()
                for pat in r['opener']:
                    m = pat.match(stripped)
                    if m and _words(stripped[m.end():]) >= 2:
                        removed.append(m.group(0).strip())
                        pieces[k] = piece[:len(piece) - len(stripped)] + stripped[m.end():]
                        break
            lines[j] = ''.join(pieces)
        parts[i] = '\n'.join(lines)
    out = []
    for i, p in enumerate(parts):
        if i % 2:                                  # 代码
            out.append(p)
            continue
        keep = []
        for piece in _PIECE.findall(p):
            if piece != '\n' and any(pat.search(piece) for pat in r['phrase']):
                piece, cut = _drop_phrase(piece, r['phrase'])
                removed.append(cut)
                if not piece:
                    continue
            if piece != '\n' and any(pat.search(_bare(piece)) for pat in r['sentence']):
                rest, cut = _drop_clauses(piece, r['sentence'])
                removed.append(cut)
                if rest:
                    keep.append(rest)
                continue
            keep.append(piece)
        out.append(''.join(keep))
    res = ''.join(out)
    # 结尾的追问：只看最后一句
    tail = _PIECE.findall(res.rstrip())
    while tail and tail[-1] == '\n':
        tail.pop()
    for _ in range(3):                             # 结尾连着几句提议（“需要吗？或者告诉我卡在哪……”）都去掉（R16-21）
        hit = next((m for pat in r['ending'] if tail and (m := pat.search(_bare(tail[-1])))), None)
        if not hit:
            break
        last = _bare(tail[-1])
        before = last[:hit.start()].rstrip('，,；;：:～~… ')
        if hit.start() > 0 and _words(before) >= 6:
            # 提议前面还有内容（“你可以查一下手机天气App～ 想试试吗？”）：只删提议那一截（R16-25）
            removed.append(last[hit.start():].strip())
            res = res.rstrip()[: len(res.rstrip()) - len(tail[-1])] + tail[-1][:len(tail[-1]) - len(tail[-1].lstrip())] + before + '。'
            break
        if len(tail) < 2 or not ''.join(tail[:-1]).strip():
            break                                  # 只剩这一句时保留
        removed.append(tail[-1].strip())
        res = res.rstrip()[: len(res.rstrip()) - len(tail[-1])]
        tail = _PIECE.findall(res.rstrip())
        while tail and tail[-1] == '\n':
            tail.pop()
    res = re.sub(r'\n{3,}', '\n\n', res).strip()
    if not res:
        return text, []
    return res, removed


_TILDE = re.compile(r'[～~]+(?=[，,。！？!?\s]|$)|(?<=[一-龥])[～~]+')
_OH = re.compile(r'(?<=[一-龥])[哦呦](?=[。！？!?，,～~]|$)')


_DUP_STOP = re.compile(r'([。！？])[。.]+')
_CJK_LATIN = re.compile(r'(?<=[一-龥])(?=[A-Za-z0-9])|(?<=[A-Za-z0-9])(?=[一-龥])')


def spaced(name: str) -> str:
    """拼进句子的题目名、知识点名：中文和英文、数字之间加一个空格（“Python条件语句” → “Python 条件语句”，R16-30）。"""
    return _CJK_LATIN.sub(' ', (name or '').strip())


def tone_down(text: str) -> str:
    """感叹号多于一个时都换成句号；去掉句末的“～”和语气词“哦”（R16-21）；连着的句号只留一个（“……。。”，R16-28）。代码里的不动。"""
    if not text:
        return text
    parts = _CODE.split(text)
    many = text.count('！') + text.count('!') >= 2
    out = []
    for i, p in enumerate(parts):
        if i % 2 == 0:
            p = _DUP_STOP.sub(r'\1', _TILDE.sub('', _OH.sub('', p)))
            if many:
                p = p.replace('！', '。')
        out.append(p)
    return ''.join(out)


def clean(text: str) -> tuple[str, int]:
    """发给学生或教师前的统一清理：删套话、压感叹号。返回 (文字, 删掉的句数)。"""
    t, removed = strip_boilerplate(text)
    return tone_down(t), len(removed)
