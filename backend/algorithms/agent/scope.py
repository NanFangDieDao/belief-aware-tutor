"""检索结果的整理与知识点激活（DOC-04 3.9，act-1.0 草稿值）。

检索分数是排名融合分，只能比较先后；是否“真的相关”另用字面重合度 `match` 判断：学生消息的三字组中出现在片段
（正文与章节标题）里的比例。激活、参考讲义与“讲义未覆盖”的阈值都用重合度。
"""
import re

K = 6                    # 每轮检索条数
ACT_TOP = 3              # 只看排名前 3 的片段
ACT_MIN_MATCH = 0.2      # 重合度不低于此值才激活
ACT_MAX_NEW = 2          # 每轮最多新并入的知识点
ACT_MAX_ACTIVE = 4       # 检查范围内最多的知识点
REF_MIN_MATCH = 0.3      # 没有正文引用时附“参考讲义”的阈值
COVER_MIN_MATCH = 0.15   # 最高重合度低于此值视为讲义可能未覆盖
PARAMS = {'k': K, 'top': ACT_TOP, 'min_match': ACT_MIN_MATCH, 'max_new': ACT_MAX_NEW, 'max_active': ACT_MAX_ACTIVE,
          'ref_min_match': REF_MIN_MATCH, 'cover_min_match': COVER_MIN_MATCH}

_PUNCT = re.compile(r'[^\w一-鿿]+')


def grams(text: str) -> set[str]:
    out = set()
    for t in _PUNCT.split((text or '').lower()):
        out.update(t[i:i + 3] for i in range(max(0, len(t) - 2)))
        if 0 < len(t) < 3:
            out.add(t)
    return out


def match(query: str, hit: dict) -> float:
    q = grams(query)
    if not q:
        return 0.0
    body = (hit.get('section') or '') + ' ' + (hit.get('text') or '')
    low = body.lower()
    return round(sum(g in low for g in q) / len(q), 3)


def annotate(query: str, hits: list[dict], code_of: dict) -> list[dict]:
    """给检索结果加上编号 n、重合度与知识点编码（code_of：知识点编号 → 编码，只含已生效的知识点）。"""
    out = []
    for i, h in enumerate(hits, 1):
        out.append({**h, 'n': i, 'match': match(query, h), 'topic': code_of.get(h.get('topic_id'))})
    return out


def activate(scope: dict, hits: list[dict], turn: int, extra=()) -> tuple[list[str], list[str]]:
    """按 act-1.0 决定本轮并入与移出的知识点，更新 scope 的 active、last_hit；返回 (并入, 移出)。

    extra：必须并入的知识点（如本轮提交的练习所属的知识点），不受重合度限制。
    """
    active = list(scope.get('active') or [])
    last = scope.setdefault('last_hit', {})
    want = list(dict.fromkeys(x for x in extra if x))
    for h in hits[:ACT_TOP]:
        if h.get('topic') and h['match'] >= ACT_MIN_MATCH and h['topic'] not in want:
            want.append(h['topic'])
    add = []
    for t in want:
        last[t] = turn
        if t not in active and len(add) < ACT_MAX_NEW + len([x for x in extra if x]):
            add.append(t)
    drop = []
    pool = active + add
    while len(pool) > ACT_MAX_ACTIVE:
        old = min((t for t in pool if t not in add), key=lambda t: (last.get(t, 0), pool.index(t)), default=None)
        if old is None:
            break
        pool.remove(old)
        drop.append(old)
    scope['active'] = pool
    return add, drop


def best_match(hits: list[dict]) -> float:
    return max((h['match'] for h in hits), default=0.0)
