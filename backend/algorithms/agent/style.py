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
    rules = {'opener': [], 'sentence': [], 'ending': []}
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


_CLAUSE = re.compile(r'[^，,；;…]+(?:[，,；;]|…+)?')


def _drop_clauses(sentence: str, pats) -> tuple[str, str]:
    """一句里只删命中的分句（以逗号、分号、省略号分开）；剩下的不到 6 个字就整句删。返回 (剩下的, 删掉的)。"""
    end = re.search(r'[。！？!?]*$', sentence).group(0)
    body = sentence[: len(sentence) - len(end)]
    keep, cut = [], []
    for c in _CLAUSE.findall(body):
        (cut if any(p.search(_bare(c)) for p in pats) else keep).append(c)
    rest = ''.join(keep).rstrip('，,；;…')
    if len(re.sub(r'\W', '', rest)) < 6:
        return '', sentence.strip()
    return rest + ('。' if end else ''), ''.join(cut).strip()


def strip_boilerplate(text: str) -> tuple[str, list[str]]:
    """删掉套话，返回 (清理后的文字, 删掉的片段)。清理后什么都不剩时原样返回。"""
    if not text or not text.strip():
        return text, []
    r = rules()
    removed: list[str] = []
    parts = _CODE.split(text)
    # 开头的客套词：只看第一段正文
    if parts and parts[0]:
        lead = parts[0]
        stripped = lead.lstrip()
        for pat in r['opener']:
            m = pat.match(stripped)
            if m:
                removed.append(m.group(0).strip())
                parts[0] = lead[:len(lead) - len(stripped)] + stripped[m.end():]
                break
    out = []
    for i, p in enumerate(parts):
        if i % 2:                                  # 代码
            out.append(p)
            continue
        keep = []
        for piece in _PIECE.findall(p):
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
        if not (tail and any(pat.search(_bare(tail[-1])) for pat in r['ending'])):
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


def tone_down(text: str) -> str:
    """感叹号多于一个时都换成句号；去掉句末的“～”和语气词“哦”（R16-21）。代码里的不动。"""
    if not text:
        return text
    parts = _CODE.split(text)
    many = text.count('！') + text.count('!') >= 2
    out = []
    for i, p in enumerate(parts):
        if i % 2 == 0:
            p = _TILDE.sub('', _OH.sub('', p))
            if many:
                p = p.replace('！', '。')
        out.append(p)
    return ''.join(out)


def clean(text: str) -> tuple[str, int]:
    """发给学生或教师前的统一清理：删套话、压感叹号。返回 (文字, 删掉的句数)。"""
    t, removed = strip_boilerplate(text)
    return tone_down(t), len(removed)
