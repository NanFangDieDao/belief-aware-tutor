"""讲义片段检索（DOC-04 3.9，FR-KB-02、03）：关键词（FTS5 三元组 + bm25）与可选的向量检索，按排名融合。

只取属于给定课程知识版本的讲义版本的片段（kb_version_lecture）。查询串去掉标点后取三字组走全文索引；两个字的词（“列表 可变”）
三字组索引查不到，另外逐词 LIKE，按命中的词数排序，再与全文索引的结果按排名融合（UX-03）。都没有时退化为整串 LIKE。
符号术语（==、+=、// 等）也按短词检索；短英文词（is、in）按词边界匹配，不算 list、this 里的子串；章节标题命中的词加倍计分（R5-07）。
向量矩阵按课程知识版本缓存在内存中。
"""
import json
import re
import threading

import numpy as np
from sqlalchemy import text

RRF_K = 60
TOP_EACH = 20
MAX_GRAMS = 48
_PUNCT = re.compile(r'[^\w一-鿿]+')

SQL_FTS = text("""
SELECT c.id, bm25(chunk_fts) AS r FROM chunk_fts JOIN chunk c ON c.id = chunk_fts.rowid
WHERE chunk_fts MATCH :q AND c.version_id IN (SELECT lecture_version_id FROM kb_version_lecture WHERE kb_version_id = :kv)
ORDER BY r LIMIT :n""")
SQL_LIKE = text("""
SELECT c.id FROM chunk c
WHERE (c.text LIKE :q ESCAPE '\\' OR c.title LIKE :q ESCAPE '\\')
  AND c.version_id IN (SELECT lecture_version_id FROM kb_version_lecture WHERE kb_version_id = :kv)
ORDER BY c.id LIMIT :n""")
MAX_SHORT = 8
SHORT_POOL = 400
# 短词候选池（R5-14）：英文词在 SQL 里就按词边界过滤（GLOB），标题命中的片段排在前面，再按编号
SQL_SHORT = """
SELECT c.id, c.text, c.title FROM chunk c
WHERE ({cond}) AND c.version_id IN (SELECT lecture_version_id FROM kb_version_lecture WHERE kb_version_id = :kv)
ORDER BY ({title_hits}) DESC, c.id LIMIT :n"""
SQL_ROWS = """
SELECT c.id, c.text, c.title, c.loc, c.section_id, s.n, s.topic_id, s.injection_ok_json, l.title AS lecture, l.id AS lecture_id
FROM chunk c JOIN section s ON s.id = c.section_id JOIN lecture_version v ON v.id = c.version_id JOIN lecture l ON l.id = v.lecture_id
WHERE c.id IN ({ids})"""
SQL_VEC = text("""
SELECT c.id, c.embedding FROM chunk c
WHERE c.embedding IS NOT NULL AND c.embedding_model_id = :mid
  AND c.version_id IN (SELECT lecture_version_id FROM kb_version_lecture WHERE kb_version_id = :kv)""")


# Python 里有含义的符号（R5-07）；单个字符的符号（=、<、%）太常见，不作检索词
SYMBOLS = ('==', '!=', '<=', '>=', '+=', '-=', '*=', '/=', '//', '**', ':=', '->')
STOP = {'python', 'py'}                                  # 几乎每段都有，不作检索依据（R5-07）
_SYM = re.compile('|'.join(re.escape(x) for x in SYMBOLS))
_SPLIT = re.compile(r'[A-Za-z0-9_]+|[^\W\d_A-Za-z]+')   # 英文数字串与中文等其他文字分开（“is和”→ is、和）


def terms(query: str) -> list[str]:
    out = []
    for t in _PUNCT.split(query or ''):
        out.extend(_SPLIT.findall(t))
    return [t for t in out if t and t.lower() not in STOP]


def symbols(query: str) -> list[str]:
    return list(dict.fromkeys(_SYM.findall(query or '')))


def _ascii(t: str) -> bool:
    return t.isascii() and t.replace('_', '').isalnum()


def has_term(t: str, body: str) -> bool:
    """body 已转小写。英文数字词按词边界匹配，其余按子串。"""
    if _ascii(t):
        return re.search(r'(?<![a-z0-9_])' + re.escape(t) + r'(?![a-z0-9_])', body) is not None
    return t in body


def fts_query(query: str) -> str | None:
    """三字组按“或”连接；每个三字组加引号，避免被当成 FTS 语法。没有三字组时返回 None。"""
    grams, seen = [], set()
    for t in terms(query):
        t = t.lower()
        for i in range(max(0, len(t) - 2)):
            g = t[i:i + 3]
            if g not in seen:
                seen.add(g)
                grams.append(g)
    if not grams:
        return None
    return ' OR '.join(f'"{g}"' for g in grams[:MAX_GRAMS])


def short_terms(query: str) -> list[str]:
    """三字组索引查不到的词：两个字的词（列表、is）与符号术语（==）。"""
    words = [t.lower() for t in terms(query) if len(t) == 2]
    return list(dict.fromkeys(symbols(query) + words))[:MAX_SHORT]


def _glob(t: str) -> str:
    """英文数字词的词边界匹配（两侧补空格后用 GLOB，词里只有字母数字下划线，不含 GLOB 特殊字符）。"""
    return '*[^a-z0-9_]' + t + '[^a-z0-9_]*'


def _match_sql(col: str, i: int, w: str) -> str:
    if _ascii(w):
        return f"(' ' || lower({col}) || ' ') GLOB :w{i}"
    return f"lower({col}) LIKE :w{i} ESCAPE '\\'"


def _like(t: str) -> str:
    return '%' + t.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '%'


def to_blob(vec) -> bytes:
    return np.asarray(vec, dtype=np.float32).tobytes()


def rrf(*rankings: list[int]) -> list[tuple[int, float, str]]:
    """排名融合：score = Σ 1/(60 + rank)，rank 从 1 起。返回 [(片段编号, 分数, 来源)]，来源为 fts / vec / both。"""
    score, src = {}, {}
    names = ('fts', 'vec')
    for i, ids in enumerate(rankings):
        for r, cid in enumerate(ids, 1):
            score[cid] = score.get(cid, 0.0) + 1.0 / (RRF_K + r)
            src[cid] = 'both' if cid in src and src[cid] != names[i] else names[i]
    return sorted(((c, s, src[c]) for c, s in score.items()), key=lambda x: (-x[1], x[0]))


class RetrievalIndex:
    def __init__(self, db):
        self.db = db
        self._vec: dict[tuple[int, int], tuple[list[int], np.ndarray]] = {}
        self._lock = threading.Lock()

    def keyword(self, s, kv: int, query: str, n: int = TOP_EACH) -> list[int]:
        q = fts_query(query)
        fts = [r[0] for r in s.execute(SQL_FTS, {'q': q, 'kv': kv, 'n': n})] if q is not None else []
        short = short_terms(query)
        if short:
            params = {'kv': kv, 'n': SHORT_POOL}
            conds, titles = [], []
            for i, w in enumerate(short):
                params[f'w{i}'] = _glob(w) if _ascii(w) else _like(w)
                body_c, title_c = _match_sql('c.text', i, w), _match_sql('c.title', i, w)
                conds.append(f'({body_c} OR {title_c})')
                titles.append(f'({title_c})')
            scored = []
            sql = SQL_SHORT.format(cond=' OR '.join(conds), title_hits=' + '.join(titles))
            for r in s.execute(text(sql), params):
                body, title = (r.text or '').lower(), (r.title or '').lower()
                m = sum(2 * has_term(w, title) + has_term(w, body) for w in short)
                if m:
                    scored.append((-m, r.id))
            words = [cid for _m, cid in sorted(scored)][:n]
            if not fts:
                return words
            return [c for c, _s, _src in rrf(fts, words)][:n]
        if q is not None:
            return fts
        t = ''.join(terms(query))
        if not t:
            return []
        return [r[0] for r in s.execute(SQL_LIKE, {'q': _like(t), 'kv': kv, 'n': n})]

    def _matrix(self, s, kv: int, model_id: int):
        key = (kv, model_id)
        with self._lock:
            hit = self._vec.get(key)
        if hit is None:
            rows = s.execute(SQL_VEC, {'kv': kv, 'mid': model_id}).all()
            ids = [r[0] for r in rows]
            m = np.stack([np.frombuffer(r[1], dtype=np.float32) for r in rows]) if rows else np.zeros((0, 1), np.float32)
            if len(m):
                m = m / np.maximum(np.linalg.norm(m, axis=1, keepdims=True), 1e-9)
            hit = (ids, m)
            with self._lock:
                self._vec[key] = hit
        return hit

    def vector(self, s, kv: int, model_id: int, qvec, n: int = TOP_EACH) -> list[int]:
        ids, m = self._matrix(s, kv, model_id)
        if not ids:
            return []
        q = np.asarray(qvec, dtype=np.float32)
        if q.shape[0] != m.shape[1]:
            return []
        q = q / max(float(np.linalg.norm(q)), 1e-9)
        sims = m @ q
        order = np.argsort(-sims)[:n]
        return [ids[i] for i in order]

    def invalidate(self, kv: int | None = None):
        with self._lock:
            if kv is None:
                self._vec.clear()
            else:
                for k in [k for k in self._vec if k[0] == kv]:
                    self._vec.pop(k, None)

    def search(self, s, kv: int, query: str, k: int = 5, model_id: int | None = None, qvec=None,
               lectures: set[int] | None = None) -> list[dict]:
        """返回 [{chunk_id, text, lecture, lecture_id, section, section_n, page, topic_id, score, source, allow}]，按分数从高到低。
        lectures 不为空时只返回这些讲义里的片段（学生的学习范围，N8-05），候选放宽到每路 100 条再筛。"""
        n = TOP_EACH if lectures is None else TOP_EACH * 5
        kw = self.keyword(s, kv, query, n)
        vec = self.vector(s, kv, model_id, qvec, n) if model_id and qvec is not None else []
        fused = rrf(kw, vec) if vec else [(c, 1.0 / (RRF_K + r), 'fts') for r, c in enumerate(kw, 1)]
        if lectures is None:
            fused = fused[:k]
        if not fused:
            return []
        ids = ','.join(str(int(c)) for c, _s, _src in fused)
        rows = {r.id: r for r in s.execute(text(SQL_ROWS.format(ids=ids)))}
        out = []
        for c, sc, src in fused:
            r = rows.get(c)
            if r is None or (lectures is not None and r.lecture_id not in lectures):
                continue
            if len(out) >= k:
                break
            out.append({'chunk_id': c, 'text': r.text, 'lecture': r.lecture, 'lecture_id': r.lecture_id, 'section': r.title,
                        'section_n': r.n, 'page': r.loc, 'topic_id': r.topic_id, 'score': round(sc, 6), 'source': src,
                        'allow': json.loads(r.injection_ok_json) if r.injection_ok_json else []})
        return out
