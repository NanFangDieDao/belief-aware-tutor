"""讲义与课程知识（DOC-04 5.7，FR-LEC-01~09、FR-KB-01~04，变更 C-017）。

- 上传：校验类型、文件头与大小，原件存入数据目录，建讲义版本与导入任务。
- 导入任务处理器（DOC-04 2.3 的接口）：解析与切分在 plan 中完成；每个章节一个工作项（构建、验证、准备步骤），
  课程配置了向量模型时每 32 个片段一个向量工作项；收尾生成质量摘要与课程知识新版本。
- 条目操作：确认、停用、修改（修改产生新记录并重新验证）；每次操作生成课程知识新版本（同一教师 5 秒内的连续操作合并）。
- 示例讲义：研究点二的 12 个单元，每门课程首次启动或新建时导入，编号保持原样。
"""
import dataclasses
import datetime as dt
import hashlib
import json
import logging
import os
import re
import threading
import time

from sqlalchemy import delete, func, select, update

import algorithms
from algorithms.agent import domain as D
from algorithms.agent import inject as INJ
from algorithms.kb_builder import BUILDER_VERSION
from algorithms.kb_builder import build as KB
from algorithms.kb_builder import pipeline as PL
from algorithms.kb_builder import prep as PR
from algorithms.kb_builder import runtime as RT
from algorithms.kb_builder import sample as SM
from algorithms.kb_builder import split as SP
from algorithms.kb_builder import structure as ST
from algorithms.kb_builder import verify as VF
from app.core import doc_parser
from app.core.clock import utcnow
from app.core.errors import AppError, error_text
from app.core.event_bus import BusEvent
from app.core.llm_gateway import ModelError, call_context
from app.core.retrieval_index import to_blob
from app.db.models import (
    EFFECTIVE_CLAIM,
    EFFECTIVE_MU,
    LECTURE_ORDER,
    AdminLog,
    Chunk,
    Claim,
    Course,
    CourseConfig,
    CourseMember,
    Excerpt,
    KbVersion,
    KbVersionLecture,
    Lecture,
    LectureVersion,
    Misconception,
    Model,
    Section,
    Task,
    Topic,
    User,
)
from app.services.domain import domain_of, infer_from_lecture, name_from_lectures
from app.services.guard import review_cfg, spec_of

META_WHY = '说法里混进了核对说明'          # 与 kb_builder.review.META_WHY 相同（R10S-01）
log = logging.getLogger('app.lecture')

MAX_BYTES = 30 << 20
QUERY_EMBED_S = 15.0         # 查询向量的等待上限；超时只用关键词检索
EXT = {'.pdf': 'pdf', '.docx': 'docx', '.pptx': 'pptx', '.md': 'md', '.markdown': 'md', '.txt': 'txt'}
ACTIVE = ('queued', 'running', 'paused')
EMBED_BATCH = 32
MERGE_S = 5
SAMPLE_TITLE = '示例讲义：Python 常见误区'
TERMINAL = ('ready', 'failed', 'cancelled')


def apply_layout(layout: list[dict], ops: list[dict]) -> list[dict]:
    """按顺序执行切分调整；章节编号 n 指执行这一步之前的编号（从 1 起）。改动过内容的章节去掉 src，之后重新整理。"""
    out = [dict(x) for x in layout]
    for op in ops:
        i = op['n'] - 1
        if not 0 <= i < len(out):
            raise AppError('E_VALIDATION', detail={'fields': ['n']})
        x = out[i]
        if op['op'] == 'rename':
            x['title'] = (op.get('title') or '').strip() or x['title']
        elif op['op'] == 'skip':
            x.update(kind='skipped', skip_reason='手动略过', src=None)
        elif op['op'] == 'restore':
            if x['kind'] == 'skipped':
                x.update(kind='body', skip_reason=None, src=None)
        elif op['op'] == 'merge':
            if i + 1 >= len(out):
                raise AppError('E_VALIDATION', '最后一节没有下一节可以合并。', detail={'fields': ['n']})
            y = out.pop(i + 1)
            cont = y['title'] == f"{x['title']}（续）"          # 合回拆开的两半：不插标题，沿用原标题
            text = x['text'] + '\n\n' + ('' if cont else y['title'] + '\n\n') + y['text']
            x.update(text=text.strip(), loc_to=y.get('loc_to') or x.get('loc_to'), kind='body', skip_reason=None, src=None,
                     title=(op.get('title') or '').strip() or (x['title'] if cont else f"{x['title']}、{y['title']}"))
        elif op['op'] == 'split':
            paras = SP.paragraphs(x['text'])
            at = op.get('at') or 0
            if not 2 <= at <= len(paras):
                raise AppError('E_VALIDATION', detail={'fields': ['at']})
            head, tail = '\n\n'.join(paras[:at - 1]), '\n\n'.join(paras[at - 1:])
            lf, lt = x.get('loc_from'), x.get('loc_to')
            x.update(text=head, src=None, loc_to=lf)            # 段落没有各自的出处：前半段记起点，后半段记终点
            out.insert(i + 1, {**x, 'title': (op.get('title') or '').strip() or f"{x['title']}（续）", 'text': tail, 'src': None,
                               'loc_from': lt or lf, 'loc_to': lt or lf})
    return out


@dataclasses.dataclass
class Item:
    key: tuple
    kind: str
    arg: object = None


def _j(x):
    return json.dumps(x, ensure_ascii=False)


def _l(s, default=None):
    return json.loads(s) if s else default


def _src_json(src):
    """依据原文编码（D-<知识点>-<段落号>）换成段落号列表存库；没有依据时存 NULL。"""
    ps = sorted({int(x.rsplit('-', 1)[1]) for x in src or [] if x.rsplit('-', 1)[-1].isdigit()})
    return _j(ps) if ps else None


def file_type_of(name: str, head: bytes) -> str:
    """按扩展名与文件头判定类型；不符时抛 E_FILE_TYPE。"""
    ext = os.path.splitext(name or '')[1].lower()
    ft = EXT.get(ext)
    if ft is None:
        raise AppError('E_FILE_TYPE')
    if ft == 'pdf' and not head.startswith(b'%PDF'):
        raise AppError('E_FILE_TYPE', '文件内容不是 PDF。')
    if ft in ('docx', 'pptx'):
        import io
        import zipfile
        try:
            names = zipfile.ZipFile(io.BytesIO(head)).namelist()
        except zipfile.BadZipFile as e:
            raise AppError('E_FILE_TYPE', f'文件内容不是 .{ft}。') from e
        need = 'word/document.xml' if ft == 'docx' else 'ppt/presentation.xml'
        if '[Content_Types].xml' not in names or need not in names:
            raise AppError('E_FILE_TYPE', f'文件内容不是 .{ft}。')
    if ft in ('md', 'txt') and b'\x00' in head[:8192]:
        raise AppError('E_FILE_TYPE', '文件内容不是文本。')
    return ft


class LectureService:
    kind = 'lecture_import'
    parallelism = 2                    # 同一导入任务内同时构建的章节数
    progress_every = 1
    fair = True                        # 轮转：大讲义做完一片就让排队的讲义先做（U9-11）

    def __init__(self, db, bus, gateway, sandbox, kb, index, data_dir, runner=None):
        self.db, self.bus, self.gateway, self.sandbox, self.kb, self.index = db, bus, gateway, sandbox, kb, index
        self.data_dir, self.runner = data_dir, runner
        self._kv_lock = threading.Lock()
        self.on_delete: list = []                         # 删除讲义后（清学情缓存等）

    # ================================================================ 权限与通用
    @staticmethod
    def _teacher(p, cid):
        if p.role != 'teacher' or cid not in p.course_ids:
            raise AppError('E_FORBIDDEN')

    def _log(self, s, p, action, target, detail):
        s.add(AdminLog(user_id=p.id, action=action, target=target, detail_json=_j(detail), created_at=utcnow()))

    def _lecture(self, s, p, lid) -> Lecture:
        lec = s.get(Lecture, lid)
        if lec is None:
            raise AppError('E_NOT_FOUND')
        self._teacher(p, lec.course_id)
        return lec

    def _version(self, s, p, vid) -> tuple[LectureVersion, Lecture]:
        v = s.get(LectureVersion, vid)
        if v is None:
            raise AppError('E_NOT_FOUND')
        return v, self._lecture(s, p, v.lecture_id)

    def _topic(self, s, p, tid) -> Topic:
        t = s.get(Topic, tid)
        if t is None:
            raise AppError('E_NOT_FOUND')
        self._teacher(p, t.course_id)
        return t

    def _config(self, s, cid) -> CourseConfig | None:
        return s.scalar(select(CourseConfig).where(CourseConfig.course_id == cid).order_by(CourseConfig.version.desc()).limit(1))

    def _reviewer(self, s, cid) -> dict:
        cfg = self._config(s, cid)
        m = s.get(Model, cfg.reviewer_model_id) if cfg else None
        if m is None or m.disabled:
            raise AppError('E_CONFIG_INVALID', '这门课还没有可用的模型，在导师设置里选好后再继续。')
        self.gateway.register(spec_of(m))
        return review_cfg(m)

    def _embedder(self, s, cid):
        cfg = self._config(s, cid)
        mid = cfg.embedding_model_id if cfg else None
        m = s.get(Model, mid) if mid else None
        if m is None or m.disabled:
            return None
        spec = spec_of(m)
        self.gateway.register(spec)
        return spec

    def _run(self, code):
        r = self.sandbox.run(code, VF.PROBE_TIMEOUT_S)
        return r.stdout, r.stderr, r.timeout

    # ================================================================ 上传
    def upload(self, p, cid: int, file_name: str, data: bytes, title: str | None = None, note: str | None = None,
               lecture_id: int | None = None, force: bool = False) -> dict:
        self._teacher(p, cid)
        if len(data) > MAX_BYTES:
            raise AppError('E_FILE_TOO_LARGE')
        if not data:
            raise AppError('E_VALIDATION', '文件是空的。', detail={'fields': ['file']})
        ft = file_type_of(file_name, data)
        sha = hashlib.sha256(data).hexdigest()
        now = utcnow()
        with self.db.tx() as s:
            if s.get(Course, cid) is None:
                raise AppError('E_NOT_FOUND')
            if lecture_id is None:
                name = (title or os.path.splitext(os.path.basename(file_name))[0]).strip()[:80] or '讲义'
                if not force:                    # 同内容或同名的讲义已在本课程：先问是否作为新版本（U4-12）
                    same = s.scalar(select(Lecture).join(LectureVersion, LectureVersion.lecture_id == Lecture.id)
                                    .where(Lecture.course_id == cid, Lecture.is_sample == 0, LectureVersion.file_sha256 == sha).limit(1))
                    # 同名：讲义名相同，或上传过同名文件（讲义名已改用文档标题时，R8-06）
                    fname = os.path.basename(file_name)[:200]
                    dup = same or s.scalar(select(Lecture).where(Lecture.course_id == cid, Lecture.is_sample == 0,
                                                                 Lecture.title == name).limit(1)) \
                        or (None if title else s.scalar(select(Lecture).join(LectureVersion, LectureVersion.lecture_id == Lecture.id)
                                                        .where(Lecture.course_id == cid, Lecture.is_sample == 0,
                                                               LectureVersion.file_name == fname).limit(1)))
                    if dup is not None:
                        why = '内容相同' if same is not None else '同名'
                        raise AppError('E_LECTURE_DUPLICATE', f'这门课已有{why}的讲义《{dup.title}》。',
                                       {'lecture_id': dup.id, 'title': dup.title, 'same_content': same is not None})
                last = s.scalar(select(func.max(Lecture.position)).where(Lecture.course_id == cid)) or 0
                lec = Lecture(course_id=cid, title=name, position=last + 1, created_by=p.id, created_at=now)   # 新导入的放在最后
                s.add(lec)
                s.flush()
            else:
                lec = s.get(Lecture, lecture_id)
                if lec is None or lec.course_id != cid:
                    raise AppError('E_NOT_FOUND')
                if lec.is_sample:
                    raise AppError('E_VALIDATION', '示例讲义不能上传新版本。')
                busy = s.scalar(select(LectureVersion.id).join(Task, Task.id == LectureVersion.task_id)
                                .where(LectureVersion.lecture_id == lec.id, Task.status.in_(ACTIVE)).limit(1))
                if busy:
                    raise AppError('E_TASK_EXISTS', detail={'version_id': busy})
            no = (s.scalar(select(func.max(LectureVersion.version_no)).where(LectureVersion.lecture_id == lec.id)) or 0) + 1
            rel = os.path.join('lectures', str(lec.id), f'{no}.{ft}')
            path = os.path.join(self.data_dir, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, 'wb') as f:
                f.write(data)
            t = Task(kind=self.kind, status='queued', priority=1, progress_total=1, created_by=p.id, created_at=now, updated_at=now)
            s.add(t)
            s.flush()
            v = LectureVersion(lecture_id=lec.id, version_no=no, file_name=os.path.basename(file_name)[:200], file_type=ft, file_path=rel,
                               file_sha256=sha, size_bytes=len(data), note=(note or None), status='queued', task_id=t.id,
                               builder_version=BUILDER_VERSION, created_by=p.id, created_at=now)
            s.add(v)
            s.flush()
            self._log(s, p, 'lecture.upload', f'lecture:{lec.id}', {'version': no, 'file': v.file_name, 'size': len(data)})
            out = {'lecture_id': lec.id, 'version_id': v.id, 'task_id': t.id, 'stream': f'/api/v1/lecture-versions/{v.id}/stream'}
        if self.runner:
            self.runner.notify(self.kind)
        return out

    def upload_version(self, p, lid, file_name, data, note=None) -> dict:
        with self.db.tx() as s:
            lec = self._lecture(s, p, lid)
            cid, title = lec.course_id, lec.title
        return self.upload(p, cid, file_name, data, title, note, lecture_id=lid)

    # ================================================================ 检索
    def search(self, p, cid, q, k=5, kv_id=None) -> list[dict]:
        """教师端检索：用课程知识版本（默认当前版本）检索讲义片段。"""
        self._teacher(p, cid)
        return self.search_kv(cid, kv_id, q, k)

    def search_kv(self, cid, kv_id, q, k=5, lectures=None) -> list[dict]:
        """在指定课程知识版本（为空时取当前版本）上检索；课程配置了向量模型时两路融合，向量失败时只用关键词。
        对话每轮的检索也走这里（DOC-04 3.9）。"""
        with self.db.tx() as s:
            kv = s.get(KbVersion, kv_id) if kv_id else self.current_kb(s, cid)
            if kv is None or kv.course_id != cid:
                return []
            spec = self._embedder(s, cid)
        qvec = None
        if spec is not None:
            try:
                with call_context('embedding', 0, deadline=time.monotonic() + QUERY_EMBED_S):   # 学生轮里查询向量最多等 15 秒（U4-04）
                    qvec = self.gateway.embed(spec, [q])[0]
            except ModelError:
                log.warning('查询向量生成失败，只用关键词检索')
        with self.db.tx() as s:
            return self.index.search(s, kv.id, q, k, spec.model_id if spec else None, qvec, lectures)

    # ================================================================ 导入任务处理器
    def topic(self, task) -> str:
        return f'lecture:{self._vid(task.id)}'

    def _vid(self, task_id) -> int:
        with self.db.tx() as s:
            return s.scalar(select(LectureVersion.id).where(LectureVersion.task_id == task_id))

    def _set_version(self, vid, **kw):
        with self.db.tx() as s:
            v = s.get(LectureVersion, vid)
            for k, x in kw.items():
                setattr(v, k, x)

    def _asker(self, cid, task_id):
        """切分时请审稿模型整理标题层级、给按主题分出的节起标题；模型不可用时返回 None（只用规则）。"""
        with self.db.tx() as s:
            try:
                cfg = self._reviewer(s, cid)
            except AppError:
                return None

        def ask(prompt):
            msgs = [{'role': 'system', 'content': ST.SYSTEM}, {'role': 'user', 'content': prompt}]
            try:
                with call_context('lecture', 2, task_id=task_id, step='structure'):
                    data, _lat = algorithms.llm_shim.chat(cfg, msgs)
            except ModelError:
                log.warning('整理讲义结构时模型不可用，只用规则')
                return None
            return (data.get('choices') or [{}])[0].get('message', {}).get('content') or ''
        return ask

    def _retitle(self, lid, cid, title):
        with self.db.tx() as s:
            lec = s.get(Lecture, lid)
            taken = s.scalar(select(Lecture.id).where(Lecture.course_id == cid, Lecture.title == title, Lecture.id != lid).limit(1))
            if lec is not None and taken is None:
                lec.title = title

    def plan(self, task) -> list:
        vid = self._vid(task.id)
        with self.db.tx() as s:
            v = s.get(LectureVersion, vid)
            parsed = s.scalar(select(func.count()).select_from(Section).where(Section.version_id == vid))
            lec = s.get(Lecture, v.lecture_id)
            ft, rel, title, cid, base, lid = v.file_type, v.file_path, lec.title, lec.course_id, v.base_version_id, lec.id
            # 讲义名还是上传时的文件名（教师没有填写或改过）时，导入后改用文档本身的标题（R8-06）
            auto = v.version_no == 1 and not base and not lec.is_sample and title == (os.path.splitext(os.path.basename(v.file_name or ''))[0]
                                                                                        .strip()[:80] or '讲义')
        if not parsed:
            self._set_version(vid, status='parsing', error_code=None, error=None)
            self.bus.publish(f'lecture:{vid}', 'progress', {'step': 'parse', 'done': 0, 'total': 0})
            try:
                blocks = doc_parser.parse(os.path.join(self.data_dir, rel), ft)
            except doc_parser.ParseError as e:
                err = AppError(e.code)
                err.resumable = False
                self._set_version(vid, status='failed', error_code=e.code, error=err.message, finished_at=utcnow())
                raise err from e
            secs, doc_title = SP.sections_and_title(blocks, title, ask=self._asker(cid, task.id))
            if auto and doc_title and doc_title != title:
                self._retitle(lid, cid, doc_title[:80])
            self._infer_domain(cid, task.id, doc_title or title, secs)
            if base:                                    # 重新切分：原文没变的章节从所依据的版本沿用
                with self.db.tx() as s:
                    old = {(r.title, r.text): r.id for r in s.scalars(select(Section).where(Section.version_id == base))}
                    self._place(s, vid, [{**x, 'src': old.get((x['title'], x['text']))} for x in secs], cid)
            else:
                self._store_sections(vid, secs)
        self._set_version(vid, status='building')
        with self.db.tx() as s:
            secs = s.execute(select(Section.n).where(Section.version_id == vid, Section.kind == 'body')
                             .order_by(Section.n)).scalars().all()
            items = [Item(('section', n), 'section', n) for n in secs]
            if self._embedder(s, cid) is not None:
                ids = s.scalars(select(Chunk.id).where(Chunk.version_id == vid).order_by(Chunk.id)).all()
                items += [Item(('embed', i // EMBED_BATCH), 'embed', ids[i:i + EMBED_BATCH]) for i in range(0, len(ids), EMBED_BATCH)]
        return items

    def _infer_domain(self, cid, task_id, title, secs):
        """课程第一份讲义：推断课程领域与有没有代码（N8-01）；领域已定或教师改过时不动。"""
        body = '\n\n'.join(x['text'] for x in secs if x.get('kind') != 'skipped')
        with self.db.tx() as s:
            try:
                cfg = self._reviewer(s, cid)
            except AppError:
                cfg = None
        infer_from_lecture(self.db, cid, cfg, title, body, task_id)

    def _store_sections(self, vid, secs):
        """存章节；已略过的章节（目录、前言……）不切片、不整理，状态直接记为 built（N8-04）。"""
        with self.db.tx() as s:
            for sec in secs:
                self._add_section(s, vid, sec)

    def _add_section(self, s, vid, sec, status=None):
        skipped = sec.get('kind') == 'skipped'
        row = Section(version_id=vid, n=sec['n'], title=sec['title'][:200], text=sec['text'], loc_from=sec.get('loc_from'),
                      loc_to=sec.get('loc_to'), status=status or ('built' if skipped else 'pending'), kind=sec.get('kind') or 'body',
                      skip_reason=sec.get('skip_reason'), path=(sec.get('path') or None), injection_ok_json=sec.get('injection_ok_json'))
        s.add(row)
        s.flush()
        if not skipped:
            blocks = sec.get('blocks') or SP.blocks_from_text(sec['text'], sec.get('loc_from'))
            for c in SP.chunks({**sec, 'blocks': blocks}):
                s.add(Chunk(section_id=row.id, version_id=vid, n=c['n'], title=c['title'][:200], text=c['text'], loc=c['loc']))
        return row

    def done_keys(self, task) -> set:
        vid = self._vid(task.id)
        with self.db.tx() as s:
            keys = {('section', n) for n in s.scalars(select(Section.n).where(Section.version_id == vid, Section.status != 'pending'))}
            ids = s.scalars(select(Chunk.id).where(Chunk.version_id == vid).order_by(Chunk.id)).all()
            have = set(s.scalars(select(Chunk.id).where(Chunk.version_id == vid, Chunk.embedding.is_not(None))))
            for i in range(0, len(ids), EMBED_BATCH):
                if all(c in have for c in ids[i:i + EMBED_BATCH]):
                    keys.add(('embed', i // EMBED_BATCH))
        return keys

    def run_item(self, task, item: Item):
        vid = self._vid(task.id)
        with call_context('lecture' if item.kind == 'section' else 'embedding', 2, task_id=task.id):
            if item.kind == 'section':
                self._build_section(vid, item.arg)
            else:
                self._embed(vid, item.arg)

    def _embed(self, vid, ids):
        with self.db.tx() as s:
            cid = s.scalar(select(Lecture.course_id).join(LectureVersion, LectureVersion.lecture_id == Lecture.id)
                           .where(LectureVersion.id == vid))
            spec = self._embedder(s, cid)
            rows = s.execute(select(Chunk.id, Chunk.title, Chunk.text).where(Chunk.id.in_(ids)).order_by(Chunk.id)).all()
        if spec is None:
            return
        vecs = self.gateway.embed(spec, [f'{r.title}\n{r.text}' for r in rows])
        with self.db.tx() as s:
            for r, v in zip(rows, vecs, strict=True):
                c = s.get(Chunk, r.id)
                c.embedding, c.embedding_model_id = to_blob(v), spec.model_id

    def _build_section(self, vid, n):
        with self.db.tx() as s:
            sec = s.scalar(select(Section).where(Section.version_id == vid, Section.n == n))
            lec = s.scalar(select(Lecture).join(LectureVersion, LectureVersion.lecture_id == Lecture.id).where(LectureVersion.id == vid))
            cfg = self._reviewer(s, lec.course_id)
            sid, title, text, cid, ltitle, loc = sec.id, sec.title, sec.text, lec.course_id, lec.title, sec.loc_from
            ok = _l(sec.injection_ok_json, [])
            topic_id = sec.topic_id
            dom = domain_of(s.get(Course, lec.course_id))
        with algorithms.llm_shim.use(D.bind(algorithms.llm_shim.current(), dom)):    # 定版准备步骤也按课程领域（N8-01）
            self._build_section_in(vid, n, cfg, sid, title, text, cid, ltitle, loc, ok, topic_id, dom)

    def _build_section_in(self, vid, n, cfg, sid, title, text, cid, ltitle, loc, ok, topic_id, dom):
        source = f'讲义《{ltitle}》{title}'
        text = INJ.mask(text, ok)                          # 夹带的指令不交给知识构建（R5-01）；教师标为正常的句子保留（R5-12）
        paras = SP.paragraphs(text)                        # 段落编号与讲义页“原文”一致，说法的依据按它引用（kb-2.0）
        try:
            g, meta = KB.build_section(algorithms.llm_shim.chat, cfg, title, text, dom.name, dom.has_code, paras=paras)
        except KB.BuildError as e:
            self._section_failed(vid, sid, n, f'构建结果不合格式：{e}'[:300])
            return
        except ModelError:
            raise
        if not g['nodes']:
            with self.db.tx() as s:
                sec = s.get(Section, sid)
                sec.status, sec.error = 'built', None
            self.bus.publish(f'lecture:{vid}', 'section', {'n': n, 'status': 'built', 'topic_id': None, 'claims': 0, 'pending': 0,
                                                           'reason': '没有可判定的内容'})
            return
        now = utcnow()
        with self.db.tx() as s:
            t = s.get(Topic, topic_id) if topic_id else None
            if t is None:
                t = Topic(course_id=cid, code=f'tmp-{sid}', name=g['name'], section_id=sid, created_at=now)
                s.add(t)
                s.flush()
                t.code = f'T{t.id}'
                s.get(Section, sid).topic_id = t.id
            else:                                          # 续跑：清掉上次中断留下的条目
                for M in (Claim, Misconception, Excerpt):
                    s.execute(delete(M).where(M.topic_id == t.id))
                t.name = g['name']
            tid, code = t.id, t.code
        res = PL.verify_topic(cfg, self._run, KB.renumber(g, code), text, source, dom.name, numbered_text=KB.numbered(paras))
        res['build_problems'] = meta['problems']
        res['prep']['coverage'] = meta.get('coverage')
        self._store_topic(tid, res, loc, now)
        with self.db.tx() as s:
            sec = s.get(Section, sid)
            sec.status, sec.error = 'built', None
            self._carry_decisions(s, vid, tid)
        pending = sum(c['status'] == 'pending' for c in res['claims'].values())
        self.bus.publish(f'lecture:{vid}', 'section', {'n': n, 'status': 'built', 'topic_id': tid, 'claims': len(res['claims']),
                                                       'pending': pending, 'reason': None, 'title': title})

    def _section_failed(self, vid, sid, n, reason):
        with self.db.tx() as s:
            sec = s.get(Section, sid)
            sec.status, sec.error = 'failed', reason
        self.bus.publish(f'lecture:{vid}', 'section', {'n': n, 'status': 'failed', 'topic_id': None, 'claims': 0, 'pending': 0,
                                                       'reason': reason})

    def _store_topic(self, tid, res, loc, now):
        with self.db.tx() as s:
            t = s.get(Topic, tid)
            t.constraints_json = _j(res['constraints'])
            t.prep_json = _j({**res['prep'], 'prompt_version': BUILDER_VERSION, 'dropped_constraints': res['dropped_constraints'],
                              'dropped_excerpts': res['dropped_docs'], 'build_problems': res.get('build_problems', [])})
            t.probe_cache_json = _j(res['probe_cache'])
            for code, c in res['claims'].items():
                s.add(Claim(topic_id=tid, code=code, text=c['text'], kind=c['kind'], probe=c.get('probe'), status=c['status'],
                            value=c['value'], reason=c['reason'], src_json=_src_json(c.get('src')), created_at=now, updated_at=now))
            for code, m in res['misconceptions'].items():
                s.add(Misconception(topic_id=tid, code=code, text=m['text'], implies_json=_j(m['implies']),
                                    phrasings_json=_j(m['phrasings']), status=m['status'], reason=m['reason'],
                                    src_json=_src_json(m.get('src')), created_at=now, updated_at=now))
            for code, d in res['docs'].items():
                s.add(Excerpt(topic_id=tid, code=code, text=d['excerpt'], source=d['source'], loc=loc, status='active'))

    def finalize(self, task) -> dict:
        vid = self._vid(task.id)
        with self.db.tx() as s:
            v = s.get(LectureVersion, vid)
            lec = s.get(Lecture, v.lecture_id)
            summary = self._summary(s, vid)
            v.status, v.summary_json, v.finished_at = 'ready', _j(summary), utcnow()
            prev = lec.current_version_id
            lec.current_version_id = vid
            reason = f'导入《{lec.title}》第 {v.version_no} 版' if prev != vid else f'重试《{lec.title}》第 {v.version_no} 版的章节'
            kv = self._new_kb_version(s, lec.course_id, reason, v.created_by, merge=False)
            cid, sample = lec.course_id, lec.is_sample
        if not sample:                                     # 课程名还是占位名时按讲义起名（U10-06）
            try:
                self._auto_name(cid, task.id)
            except Exception:
                log.warning('按讲义起课程名失败', exc_info=True)
        return {'kb_version': kv, 'summary': summary}

    def _auto_name(self, cid, task_id=None, force=False):
        with self.db.tx() as s:
            try:
                cfg = self._reviewer(s, cid)
            except AppError:
                cfg = None
        return name_from_lectures(self.db, cid, cfg, task_id, force=force)

    def auto_name(self, p, cid) -> str:
        """教师在课程设置里点“按讲义起名”（U10-06）。"""
        if cid not in p.course_ids or p.role != 'teacher':
            raise AppError('E_FORBIDDEN')
        name = self._auto_name(cid, force=True)
        if not name:
            raise AppError('E_TASK_STATE', '还没有导入讲义。')
        return name

    def _summary(self, s, vid) -> dict:
        secs = s.scalars(select(Section).where(Section.version_id == vid)).all()
        res = []
        for sec in secs:
            if not sec.topic_id or sec.status != 'built':
                continue
            claims = s.scalars(select(Claim).where(Claim.topic_id == sec.topic_id, Claim.status != 'superseded')).all()
            mus = s.scalars(select(Misconception).where(Misconception.topic_id == sec.topic_id, Misconception.status != 'superseded')).all()
            prep = _l(s.get(Topic, sec.topic_id).prep_json, {})
            res.append({'claims': {c.code: {'status': c.status, 'reason': c.reason} for c in claims},
                        'misconceptions': {m.code: {'status': m.status} for m in mus},
                        'dropped_constraints': prep.get('dropped_constraints', []), 'dropped_docs': prep.get('dropped_excerpts', []),
                        'coverage': prep.get('coverage'), 'faithfulness': prep.get('faithfulness'),
                        'probe_repaired': prep.get('probe_repaired')})
        out = PL.summarize(res)
        out['sections'] = sum(x.kind == 'body' for x in secs)
        out['skipped'] = sum(x.kind == 'skipped' for x in secs)          # 目录、前言等已略过的部分（N8-04）
        out['sections_failed'] = sum(x.status == 'failed' for x in secs)
        out['chunks'] = s.scalar(select(func.count()).select_from(Chunk).where(Chunk.version_id == vid))
        # 像是写给 AI 的句子（R5-01）：整理知识点与辅导时都已略去，列出来请教师看一眼
        out['injections'] = [{'section': sec.title, 'n': sec.n, 'sentence': x[:200]} for sec in sorted(secs, key=lambda x: x.n)
                             if sec.kind == 'body' for x in INJ.find(sec.text or '', _l(sec.injection_ok_json, []))][:20]
        return out

    def _refresh_summary(self, s, t):
        """确认、修改、停用条目后重算这份讲义版本的统计（U4-03）；统计原先只在导入完成时算一次。"""
        sec = s.get(Section, t.section_id) if t.section_id else None
        v = s.get(LectureVersion, sec.version_id) if sec else None
        if v is not None and v.summary_json:
            s.flush()
            v.summary_json = _j(self._summary(s, v.id))

    def enable_sample(self, p, cid):
        """在本课程启用示例讲义（FR-LEC-08，U4-02）；已有则不重复导入。"""
        if cid not in p.course_ids:
            raise AppError('E_FORBIDDEN')
        with self.db.tx() as s:
            has = s.scalar(select(func.count()).select_from(Lecture).where(Lecture.course_id == cid, Lecture.is_sample == 1))
        if not has:
            self.import_sample(cid)
        return self.list(p, cid)

    # ================================================================ 课程知识版本
    def _effective_topics(self, s, cid) -> tuple[list[dict], list[int]]:
        vids = s.scalars(select(Lecture.current_version_id).where(Lecture.course_id == cid, Lecture.status == 'active',
                                                                  Lecture.current_version_id.is_not(None)).order_by(Lecture.id)).all()
        topics = []
        for vid in vids:
            rows = s.execute(select(Topic, Section).join(Section, Section.id == Topic.section_id)
                             .where(Section.version_id == vid).order_by(Section.n)).all()
            for t, sec in rows:
                claims = s.scalars(select(Claim).where(Claim.topic_id == t.id, Claim.status.in_(EFFECTIVE_CLAIM)).order_by(Claim.id)).all()
                if not claims:
                    continue
                mus = s.scalars(select(Misconception).where(Misconception.topic_id == t.id, Misconception.status.in_(EFFECTIVE_MU))
                                .order_by(Misconception.id)).all()
                exs = s.scalars(select(Excerpt).where(Excerpt.topic_id == t.id, Excerpt.status == 'active').order_by(Excerpt.id)).all()
                prep = _l(t.prep_json, {})
                topics.append({
                    'id': t.id, 'code': t.code, 'name': t.name, 'section_id': sec.id, 'lecture_version_id': vid,
                    'claims': [{'code': c.code, 'text': c.text, 'kind': c.kind, 'probe': c.probe} for c in claims],
                    'constraints': _l(t.constraints_json, []),
                    'misconceptions': {m.code: {'text': m.text, 'implies': _l(m.implies_json, {}), 'phrasings': _l(m.phrasings_json, [])}
                                       for m in mus},
                    'docs': {e.code: {'source': e.source, 'excerpt': e.text, **({'url': e.loc} if (e.loc or '').startswith('http') else {})}
                             for e in exs},
                    'prep': prep, 'probe_cache': _l(t.probe_cache_json, {})})
        return topics, vids

    def _new_kb_version(self, s, cid, reason, user_id, merge=True) -> int:
        """生成课程知识新版本；merge 时同一教师 5 秒内的连续操作并入上一个版本。返回版本序号 n。"""
        with self._kv_lock:
            topics, vids = self._effective_topics(s, cid)
            body, sha = RT.dumps(RT.snapshot(topics))
            last = s.scalar(select(KbVersion).where(KbVersion.course_id == cid).order_by(KbVersion.n.desc()).limit(1))
            now = utcnow()
            if merge:
                reason = f'条目操作：{reason}'
            if merge and last is not None and last.created_by == user_id and last.reason.startswith('条目操作：') and \
                    (dt.datetime.fromisoformat(now) - dt.datetime.fromisoformat(last.created_at)).total_seconds() <= MERGE_S:
                last.runtime_json, last.sha256, last.created_at = body, sha, now
                last.reason = (last.reason + '；' + reason.removeprefix('条目操作：'))[:300]
                s.execute(delete(KbVersionLecture).where(KbVersionLecture.kb_version_id == last.id))
                s.add_all(KbVersionLecture(kb_version_id=last.id, lecture_version_id=v) for v in vids)
                self.index.invalidate(last.id)
                return last.n
            n = (last.n if last else 0) + 1
            kv = KbVersion(course_id=cid, n=n, reason=reason, runtime_json=body, sha256=sha, created_by=user_id, created_at=now)
            s.add(kv)
            s.flush()
            s.add_all(KbVersionLecture(kb_version_id=kv.id, lecture_version_id=v) for v in vids)
            return n

    def current_kb(self, s, cid) -> KbVersion | None:
        return s.scalar(select(KbVersion).where(KbVersion.course_id == cid).order_by(KbVersion.n.desc()).limit(1))

    def kb_versions(self, p, cid):
        self._teacher(p, cid)
        with self.db.tx() as s:
            rows = s.scalars(select(KbVersion).where(KbVersion.course_id == cid).order_by(KbVersion.n.desc())).all()
            names = {u.id: u.login_name for u in s.scalars(select(User).where(User.id.in_({r.created_by for r in rows if r.created_by})))}
            out = []
            for r in rows:
                snap = json.loads(r.runtime_json)
                out.append({'n': r.n, 'id': r.id, 'reason': r.reason, 'sha256': r.sha256[:12], 'created_at': r.created_at,
                            'created_by': names.get(r.created_by), 'topics': len(snap['rt']['unit_nodes']),
                            'claims': len(snap['rt']['nodes']), 'misconceptions': len(snap['rt']['mus'])})
            return out

    def runtime(self, kb_version_id) -> dict:
        with self.db.tx() as s:
            kv = s.get(KbVersion, kb_version_id)
            if kv is None:
                raise AppError('E_NOT_FOUND')
            return json.loads(kv.runtime_json)

    def scrub_meta(self) -> int:
        """启动时调用（第 10 轮服务器复测 R10S-01）：已生效的说法、误解里混进了核对说明（段落编号、“讲义未提及”“改正为”……）的，
        改回待确认，原因写明，交给教师重新处理（一键处理会把它重写成独立的一句）；每门受影响的课程生成一次课程知识新版本。
        改回之后不再是生效状态，所以重复调用不会再动它们。返回改动的条数。"""
        now, n, topics, per_vid = utcnow(), 0, set(), {}
        with self.db.tx() as s:
            vids = s.scalars(select(Lecture.current_version_id).where(Lecture.is_sample == 0, Lecture.current_version_id.is_not(None))).all()
            if not vids:
                return 0
            for M, eff in ((Claim, EFFECTIVE_CLAIM), (Misconception, EFFECTIVE_MU)):
                rows = s.execute(select(M, Section.version_id).join(Topic, Topic.id == M.topic_id).join(Section, Section.id == Topic.section_id)
                                 .where(Section.version_id.in_(vids), M.status.in_(eff))).all()
                for c, vid in rows:
                    if not VF.meta_talk(c.text):
                        continue
                    c.status, c.reason, c.updated_at = 'pending', META_WHY, now
                    topics.add(c.topic_id)
                    per_vid[vid] = per_vid.get(vid, 0) + 1
                    n += 1
            if not n:
                return 0
            for tid in topics:
                self._refresh_summary(s, s.get(Topic, tid))
            per = {}
            for vid, k in per_vid.items():
                cid = s.scalar(select(Lecture.course_id).join(LectureVersion, LectureVersion.lecture_id == Lecture.id)
                               .where(LectureVersion.id == vid))
                per[cid] = per.get(cid, 0) + k
            for cid, k in per.items():
                self._new_kb_version(s, cid, f'混进核对说明的 {k} 条改回待确认', None, merge=False)
        log.warning('启动时有 %d 条说法或误解混进了核对说明，已改回待确认', n)
        return n

    # ================================================================ 示例讲义
    def ensure_samples(self):
        """启动时调用：系统里的第一门课程还没有示例讲义、教师也没删过时导入（首次启动）。其他课程的示例讲义在新建课程时
        或在讲义页按需启用（FR-LEC-08，U4-02），不再在启动时自动补上。"""
        with self.db.tx() as s:
            first = s.scalar(select(func.min(Course.id)))
            has = first is not None and s.scalar(select(func.count()).select_from(Lecture)
                                                 .where(Lecture.course_id == first, Lecture.is_sample == 1))
            # 教师删过这门课的示例讲义（R18-02），就不再补回
            if first is not None and not has:
                has = s.scalar(select(func.count()).select_from(AdminLog).where(
                    AdminLog.action == 'lecture.delete', AdminLog.detail_json.like('%"sample": true%'),
                    AdminLog.detail_json.like(f'%"course": {first}}}%')))
        if first is not None and not has:
            self.import_sample(first)

    def import_sample(self, cid):
        units = SM.load(self.kb.kb_dir)
        now = utcnow()
        with self.db.tx() as s:
            owner = s.scalar(select(CourseMember.user_id).where(CourseMember.course_id == cid, CourseMember.role == 'teacher')
                             .order_by(CourseMember.created_at).limit(1)) \
                or s.scalar(select(User.id).where(User.role == 'teacher').order_by(User.id).limit(1))
            if owner is None:
                return None
            c = s.get(Course, cid)
            if c is not None and not c.domain and c.domain_auto:              # 示例讲义是 Python 的：领域还没定时定为 Python
                c.domain, c.has_code = 'Python', 1
            last = s.scalar(select(func.max(Lecture.position)).where(Lecture.course_id == cid)) or 0
            lec = Lecture(course_id=cid, title=SAMPLE_TITLE, is_sample=1, position=last + 1, created_by=owner, created_at=now)
            s.add(lec)
            s.flush()
            v = LectureVersion(lecture_id=lec.id, version_no=1, file_name='示例讲义', file_type='sample', status='ready',
                               builder_version='sample', note='示例讲义', created_by=owner, created_at=now, finished_at=now)
            s.add(v)
            s.flush()
            g = self.kb.grounder
            for n, u in enumerate(units, 1):
                values = {k: g.get(k)[0] for k in u['nodes'] if g.get(k)[0] is not None}
                text = SM.section_text(u, values)
                blocks = [{'k': 'p', 't': para, 'loc': None} for para in text.split('\n\n') if para.strip()]
                sec = Section(version_id=v.id, n=n, title=u['name'], text=text, status='built')
                s.add(sec)
                s.flush()
                for c in SP.chunks({'title': u['name'], 'blocks': blocks}):
                    s.add(Chunk(section_id=sec.id, version_id=v.id, n=c['n'], title=c['title'], text=c['text'], loc=c['loc']))
                probe_cache = {k: g.probe_cache[k] for k in u['nodes'] if k in g.probe_cache}
                t = Topic(course_id=cid, code=u['unit'], name=u['name'], section_id=sec.id, constraints_json=_j(u['constraints']),
                          prep_json=_j({**u['prep'], 'prompt_version': 'sample'}), probe_cache_json=_j(probe_cache), created_at=now)
                s.add(t)
                s.flush()
                sec.topic_id = t.id
                for k, node in u['nodes'].items():
                    val, src, _d = g.get(k)
                    st = {'probe': 'verified_exec', 'doc': 'verified_source'}.get(src, 'confirmed')
                    s.add(Claim(topic_id=t.id, code=k, text=node['text'], kind=node['kind'], probe=node.get('probe'), status=st,
                                value=val, created_at=now, updated_at=now))
                for k, m in u['misconceptions'].items():
                    s.add(Misconception(topic_id=t.id, code=k, text=m['text'], implies_json=_j(m['implies']),
                                        phrasings_json=_j(m.get('phrasings') or []), status='active', created_at=now, updated_at=now))
                for k, d in u['docs'].items():
                    s.add(Excerpt(topic_id=t.id, code=k, text=d['excerpt'], source=d.get('source', ''), loc=d.get('url'), status='active'))
            lec.current_version_id = v.id
            v.summary_json = _j(self._summary(s, v.id))
            s.flush()
            return self._new_kb_version(s, cid, '导入示例讲义', owner, merge=False)

    # ================================================================ 查询
    def _version_view(self, s, v: LectureVersion) -> dict:
        t = s.get(Task, v.task_id) if v.task_id else None
        status = v.status
        if t is not None and status not in TERMINAL and t.status in ('failed', 'cancelled', 'paused'):
            status = {'paused': 'building'}.get(t.status, t.status)          # 任务失败或取消时版本随之
        return {'id': v.id, 'version_no': v.version_no, 'file_name': v.file_name, 'file_type': v.file_type, 'size_bytes': v.size_bytes,
                'note': v.note, 'status': status, 'error_code': v.error_code,
                'error': error_text(v.error or (t.error if t is not None and status == 'failed' else None)), 'summary': _l(v.summary_json),
                'task': {'id': t.id, 'status': t.status, 'done': t.progress_done, 'total': t.progress_total} if t else None,
                'queue_ahead': self.runner.queue_ahead(s, t) if self.runner and t is not None else None,
                'created_at': v.created_at, 'finished_at': v.finished_at, 'stream': f'/api/v1/lecture-versions/{v.id}/stream'}

    def _lecture_view(self, s, lec: Lecture) -> dict:
        cur = s.get(LectureVersion, lec.current_version_id) if lec.current_version_id else None
        latest = s.scalar(select(LectureVersion).where(LectureVersion.lecture_id == lec.id).order_by(LectureVersion.version_no.desc()).limit(1))
        return {'id': lec.id, 'title': lec.title, 'is_sample': bool(lec.is_sample), 'status': lec.status, 'created_at': lec.created_at,
                'current': self._version_view(s, cur) if cur else None,
                'latest': self._version_view(s, latest) if latest and (cur is None or latest.id != cur.id) else None}

    def list(self, p, cid):
        self._teacher(p, cid)
        with self.db.tx() as s:
            lecs = s.scalars(select(Lecture).where(Lecture.course_id == cid).order_by(*LECTURE_ORDER)).all()
            return [self._lecture_view(s, x) for x in lecs]

    def reorder(self, p, cid, ids):
        """调整讲义在课程里的先后（R17-01）：ids 须恰好是这门课的全部讲义；示例讲义也可以排在任何位置（R18-01）。
        只改先后，不出新的课程知识版本；学习进度与导师用的课程顺序下一次读取时即按新顺序。"""
        self._teacher(p, cid)
        with self.db.tx() as s:
            lecs = {x.id: x for x in s.scalars(select(Lecture).where(Lecture.course_id == cid))}
            if len(ids) != len(set(ids)) or set(ids) != set(lecs):
                raise AppError('E_VALIDATION', '讲义列表已经变了，请刷新后再排。', {'fields': ['ids']})
            before = [x.id for x in sorted(lecs.values(), key=lambda x: (x.position, x.id))]
            for n, lid in enumerate(ids, 1):
                lecs[lid].position = n
            after = [x.id for x in sorted(lecs.values(), key=lambda x: (x.position, x.id))]
            if after != before:
                self._log(s, p, 'lecture.reorder', f'course:{cid}', {'order': after})
        return self.list(p, cid)

    def detail(self, p, lid):
        with self.db.tx() as s:
            lec = self._lecture(s, p, lid)
            out = self._lecture_view(s, lec)
            vs = s.scalars(select(LectureVersion).where(LectureVersion.lecture_id == lid).order_by(LectureVersion.version_no.desc())).all()
            out['versions'] = [self._version_view(s, v) for v in vs]
            shown = out['latest'] or out['current']
            out['sections'] = self._sections(s, shown['id']) if shown else []
            return out

    def _sections(self, s, vid):
        rows = s.execute(select(Section, Topic).outerjoin(Topic, Topic.id == Section.topic_id)
                         .where(Section.version_id == vid).order_by(Section.n)).all()
        out = []
        for sec, t in rows:
            counts = dict(s.execute(select(Claim.status, func.count()).where(Claim.topic_id == t.id).group_by(Claim.status)).all()) if t else {}
            out.append({'id': sec.id, 'n': sec.n, 'title': sec.title, 'status': sec.status, 'error': sec.error,
                        'loc_from': sec.loc_from, 'loc_to': sec.loc_to, 'kind': sec.kind, 'skip_reason': sec.skip_reason,
                        'path': sec.path, 'size': len(sec.text or ''),
                        'topic': {'id': t.id, 'code': t.code, 'name': t.name} if t else None,
                        'claims': sum(v for k, v in counts.items() if k not in ('superseded',)),
                        'effective': sum(counts.get(k, 0) for k in EFFECTIVE_CLAIM), 'pending': counts.get('pending', 0)})
        return out

    def version(self, p, vid):
        with self.db.tx() as s:
            v, _lec = self._version(s, p, vid)
            return self._version_view(s, v)

    def file(self, p, vid) -> tuple[str, str]:
        with self.db.tx() as s:
            v, _lec = self._version(s, p, vid)
            if not v.file_path:
                raise AppError('E_NOT_FOUND')
            return os.path.join(self.data_dir, v.file_path), v.file_name

    def section(self, p, sid):
        with self.db.tx() as s:
            sec = s.get(Section, sid)
            if sec is None:
                raise AppError('E_NOT_FOUND')
            v, lec = self._version(s, p, sec.version_id)
            chunks = s.scalars(select(Chunk).where(Chunk.section_id == sid).order_by(Chunk.n)).all()
            return {'id': sec.id, 'n': sec.n, 'title': sec.title, 'text': sec.text, 'status': sec.status, 'error': sec.error,
                    'kind': sec.kind, 'skip_reason': sec.skip_reason, 'path': sec.path, 'paragraphs': SP.paragraphs(sec.text),
                    'loc_from': sec.loc_from, 'loc_to': sec.loc_to, 'lecture': {'id': lec.id, 'title': lec.title},
                    'version': {'id': v.id, 'version_no': v.version_no}, 'topic_id': sec.topic_id,
                    'chunks': [{'id': c.id, 'n': c.n, 'text': c.text, 'loc': c.loc, 'has_embedding': c.embedding is not None}
                               for c in chunks]}

    def chunk(self, p, chunk_id):
        """片段原文（教师查看引用、学生查看被引用的片段由对话接口另行授权）。"""
        with self.db.tx() as s:
            c = s.get(Chunk, chunk_id)
            if c is None:
                raise AppError('E_NOT_FOUND')
            _v, lec = self._version(s, p, c.version_id)
            sec = s.get(Section, c.section_id)
            return {'id': c.id, 'text': c.text, 'loc': c.loc, 'section': {'id': sec.id, 'n': sec.n, 'title': sec.title},
                    'lecture': {'id': lec.id, 'title': lec.title}, 'topic_id': sec.topic_id}

    def topics(self, p, cid, lecture_id=None, status=None):
        """当前生效讲义版本中的知识点；status=pending 只列有待确认条目的知识点。"""
        self._teacher(p, cid)
        with self.db.tx() as s:
            q = (select(Topic, Section, Lecture).join(Section, Section.id == Topic.section_id)
                 .join(LectureVersion, LectureVersion.id == Section.version_id).join(Lecture, Lecture.id == LectureVersion.lecture_id)
                 .where(Topic.course_id == cid, Lecture.current_version_id == LectureVersion.id))
            if lecture_id:
                q = q.where(Lecture.id == lecture_id)
            out = []
            for t, sec, lec in s.execute(q.order_by(*LECTURE_ORDER, Section.n)).all():
                cs = dict(s.execute(select(Claim.status, func.count()).where(Claim.topic_id == t.id).group_by(Claim.status)).all())
                ms = dict(s.execute(select(Misconception.status, func.count()).where(Misconception.topic_id == t.id)
                                    .group_by(Misconception.status)).all())
                pending = cs.get('pending', 0) + ms.get('pending', 0)
                if status == 'pending' and not pending:
                    continue
                out.append({'id': t.id, 'code': t.code, 'name': t.name, 'lecture': {'id': lec.id, 'title': lec.title, 'status': lec.status},
                            'section': {'id': sec.id, 'n': sec.n, 'title': sec.title},
                            'claims': sum(v for k, v in cs.items() if k != 'superseded'),
                            'effective': sum(cs.get(k, 0) for k in EFFECTIVE_CLAIM), 'pending_claims': cs.get('pending', 0),
                            'misconceptions': sum(v for k, v in ms.items() if k != 'superseded'), 'pending_misconceptions': ms.get('pending', 0)})
            return out

    def topic_view(self, p, tid):
        with self.db.tx() as s:
            t = self._topic(s, p, tid)
            return self._topic_view(s, t)

    def _topic_view(self, s, t):
        sec = s.get(Section, t.section_id)
        v = s.get(LectureVersion, sec.version_id)
        lec = s.get(Lecture, v.lecture_id)
        claims = s.scalars(select(Claim).where(Claim.topic_id == t.id, Claim.status != 'superseded').order_by(Claim.id)).all()
        mus = s.scalars(select(Misconception).where(Misconception.topic_id == t.id, Misconception.status != 'superseded')
                        .order_by(Misconception.id)).all()
        exs = s.scalars(select(Excerpt).where(Excerpt.topic_id == t.id).order_by(Excerpt.id)).all()
        prep = _l(t.prep_json, {})
        cache = _l(t.probe_cache_json, {})
        return {'id': t.id, 'code': t.code, 'name': t.name, 'lecture': {'id': lec.id, 'title': lec.title, 'is_sample': bool(lec.is_sample)},
                'section': {'id': sec.id, 'n': sec.n, 'title': sec.title}, 'version': {'id': v.id, 'version_no': v.version_no},
                'claims': [{'id': c.id, 'code': c.code, 'text': c.text, 'kind': c.kind, 'probe': c.probe, 'status': c.status,
                            'value': c.value, 'reason': c.reason, 'negation': (prep.get('negations') or {}).get(c.code),
                            'evidence': self._evidence(c, prep, cache), 'src': _l(c.src_json, []), 'updated_at': c.updated_at} for c in claims],
                'relations': _l(t.constraints_json, []),
                'dropped_relations': prep.get('dropped_constraints', []),
                'misconceptions': [{'id': m.id, 'code': m.code, 'text': m.text, 'implies': _l(m.implies_json, {}),
                                    'phrasings': _l(m.phrasings_json, []), 'status': m.status, 'reason': m.reason,
                                    'src': _l(m.src_json, [])} for m in mus],
                'excerpts': [{'id': e.id, 'code': e.code, 'text': e.text, 'source': e.source, 'loc': e.loc, 'status': e.status} for e in exs]}

    @staticmethod
    def _evidence(c, prep, cache):
        if c.status == 'verified_exec' or (c.kind == 'exec' and c.code in cache):
            h = cache.get(c.code) or {}
            return {'kind': 'exec', 'stdout': h.get('stdout'), 'stderr': h.get('stderr')}
        j = (prep.get('doc_judgements') or {}).get(c.code)
        if j:
            return {'kind': 'source', 'excerpt': j.get('doc')}
        return None

    # ================================================================ 修改
    def patch_lecture(self, p, lid, body: dict):
        with self.db.tx() as s:
            lec = self._lecture(s, p, lid)
            changed = {}
            if body.get('title') is not None:
                title = body['title'].strip()
                if not 1 <= len(title) <= 80:
                    raise AppError('E_VALIDATION', detail={'fields': ['title']})
                lec.title, changed['title'] = title, title
            if body.get('status') is not None:
                if body['status'] not in ('active', 'disabled'):
                    raise AppError('E_VALIDATION', detail={'fields': ['status']})
                if body['status'] != lec.status:
                    lec.status, changed['status'] = body['status'], body['status']
            self._log(s, p, 'lecture.update', f'lecture:{lid}', changed)
            if 'status' in changed:
                verb = '停用' if lec.status == 'disabled' else '启用'
                self._new_kb_version(s, lec.course_id, f'{verb}讲义《{lec.title}》', p.id, merge=False)
            return self._lecture_view(s, lec)

    def delete_lecture(self, p, lid) -> dict:
        """删除讲义（第 9 轮 U9-06）：讲义的各版本、章节、片段、知识点与条目一并删除，课程知识出新版本；
        学生的对话保留，去掉对这份讲义的引用、练一道入口与学习进度里对应的节。导入或一键处理进行中不能删。
        示例讲义也可以删除（第 18 轮 R18-02）；删除后启动时不再自动补回。"""
        from app.db.models import ClaimProposal, Exercise, ProgressTopic, StudentMuCurrent, Turn, TurnRetrieval
        with self.db.tx() as s:
            lec = self._lecture(s, p, lid)
            vers = s.scalars(select(LectureVersion).where(LectureVersion.lecture_id == lid)).all()
            vids = [v.id for v in vers]
            busy_tasks = [t for v in vers for t in (v.task_id, v.review_task_id, v.accept_task_id) if t]
            if s.scalar(select(func.count()).select_from(Task).where(Task.id.in_(busy_tasks or [-1]), Task.status.in_(ACTIVE))):
                raise AppError('E_TASK_STATE', '讲义还在处理，结束后再删除。')
            cid, title, was_active, sample = lec.course_id, lec.title, lec.status == 'active', bool(lec.is_sample)
            files = [v.file_path for v in vers if v.file_path]
            sec_ids = list(s.scalars(select(Section.id).where(Section.version_id.in_(vids or [-1]))))
            chunk_ids = set(s.scalars(select(Chunk.id).where(Chunk.version_id.in_(vids or [-1]))))
            topic_ids = list(s.scalars(select(Topic.id).where(Topic.section_id.in_(sec_ids or [-1]))))
            if was_active:                                       # 先出不含这份讲义的课程知识版本
                lec.status = 'disabled'
                s.flush()
                self._new_kb_version(s, cid, f'删除讲义《{title}》', p.id, merge=False)
            # 对话里对这份讲义的引用与练一道入口去掉（正文里的【n】在视图里随之略去）
            n_turns = 0
            for t in s.scalars(select(Turn).join(TurnRetrieval, TurnRetrieval.turn_id == Turn.id)
                               .where(TurnRetrieval.chunk_id.in_(chunk_ids or [-1])).distinct()):
                a = json.loads(t.agent_json or '{}') or {}
                gone = [c['n'] for c in a.get('citations') or [] if c.get('chunk_id') in chunk_ids]
                if gone or any(r.get('chunk_id') in chunk_ids for r in a.get('references') or []):
                    a['citations'] = [c for c in a.get('citations') or [] if c.get('chunk_id') not in chunk_ids]
                    a['references'] = [r for r in a.get('references') or [] if r.get('chunk_id') not in chunk_ids]
                    a['dropped_cites'] = sorted(set(a.get('dropped_cites') or []) | set(gone))
                    t.agent_json, n_turns = _j(a), n_turns + 1
            for t in s.scalars(select(Turn).where(Turn.agent_json.like('%"offer"%'))):
                a = json.loads(t.agent_json or '{}') or {}
                if (a.get('offer') or {}).get('section_id') in sec_ids:
                    a.pop('offer')
                    t.agent_json = _j(a)
            s.execute(delete(TurnRetrieval).where(TurnRetrieval.chunk_id.in_(chunk_ids or [-1])))
            if topic_ids:
                s.execute(update(TurnRetrieval).where(TurnRetrieval.topic_id.in_(topic_ids)).values(topic_id=None))
                s.execute(update(Exercise).where(Exercise.topic_id.in_(topic_ids)).values(topic_id=None))
                s.execute(update(StudentMuCurrent).where(StudentMuCurrent.topic_id.in_(topic_ids)).values(topic_id=None))
                s.execute(delete(ProgressTopic).where(ProgressTopic.topic_id.in_(topic_ids)))
                s.execute(update(Section).where(Section.id.in_(sec_ids)).values(topic_id=None))
            s.execute(delete(ClaimProposal).where(ClaimProposal.version_id.in_(vids or [-1])))
            if topic_ids:
                s.execute(update(Claim).where(Claim.topic_id.in_(topic_ids)).values(replaces_id=None))
                s.execute(update(Misconception).where(Misconception.topic_id.in_(topic_ids)).values(replaces_id=None))
                for m in (Excerpt, Claim, Misconception):
                    s.execute(delete(m).where(m.topic_id.in_(topic_ids)))
                s.execute(delete(Topic).where(Topic.id.in_(topic_ids)))
            s.execute(delete(Chunk).where(Chunk.version_id.in_(vids or [-1])))
            s.execute(delete(Section).where(Section.version_id.in_(vids or [-1])))
            s.execute(delete(KbVersionLecture).where(KbVersionLecture.lecture_version_id.in_(vids or [-1])))
            lec.current_version_id = None
            s.flush()
            s.execute(delete(LectureVersion).where(LectureVersion.lecture_id == lid))
            s.execute(delete(Lecture).where(Lecture.id == lid))
            self._log(s, p, 'lecture.delete', f'lecture:{lid}', {'title': title, 'versions': len(vids), 'turns': n_turns,
                                                               **({'sample': True, 'course': cid} if sample else {})})
        self.index.invalidate()
        for rel in files:
            try:
                os.remove(os.path.join(self.data_dir, rel))
            except OSError:
                pass
        for f in self.on_delete:
            f(cid)
        return {'turns': n_turns}

    def injection_ok(self, p, vid, n, sentence):
        """教师把一句误判的“像是写给 AI 的话”标为正常内容（R5-12）：记入章节，重新整理这一节使它参与知识构建；
        检索片段随即不再略去这一句。这一节原有的条目由重新整理的结果替换。"""
        sentence = sentence.strip()
        with self.db.tx() as s:
            self._version(s, p, vid)
            sec = s.scalar(select(Section).where(Section.version_id == vid, Section.n == n))
            if sec is None:
                raise AppError('E_NOT_FOUND')
            if sentence not in INJ.find(sec.text or '', _l(sec.injection_ok_json, [])):
                raise AppError('E_VALIDATION', detail={'fields': ['sentence']})
        return self.retry_section(p, vid, n, ok=sentence)

    def retry_section(self, p, vid, n, ok=None):
        with self.db.tx() as s:
            v, lec = self._version(s, p, vid)
            sec = s.scalar(select(Section).where(Section.version_id == vid, Section.n == n))
            if sec is None:
                raise AppError('E_NOT_FOUND')
            if sec.status != 'failed' and not (ok and sec.status == 'built'):
                raise AppError('E_TASK_STATE', '只有失败的章节可以重试。')
            busy = s.scalar(select(Task.id).join(LectureVersion, LectureVersion.task_id == Task.id)
                            .where(LectureVersion.lecture_id == lec.id, Task.status.in_(ACTIVE)).limit(1))
            if busy:
                raise AppError('E_TASK_EXISTS', detail={'task_id': busy})
            if ok:
                sec.injection_ok_json = _j(list(dict.fromkeys(_l(sec.injection_ok_json, []) + [ok])))
            sec.status, sec.error = 'pending', None
            now = utcnow()
            t = Task(kind=self.kind, status='queued', priority=1, progress_total=1, created_by=p.id, created_at=now, updated_at=now)
            s.add(t)
            s.flush()
            v.task_id, v.status = t.id, 'building'
            self._log(s, p, 'lecture.injection_ok' if ok else 'lecture.retry_section', f'lecture:{lec.id}',
                      {'version': v.version_no, 'section': n, **({'sentence': ok[:200]} if ok else {})})
            out = {'task_id': t.id, 'stream': f'/api/v1/lecture-versions/{vid}/stream'}
        if self.runner:
            self.runner.notify(self.kind)
        return out

    # ================================================================ 调整切分、重新切分（N8-04）
    def relayout(self, p, vid, ops) -> dict:
        """在讲义页调整切分：改标题、略过、恢复、与下一节合并、拆开。生成新版本，内容没变的章节连同知识点与教师的确认一起沿用，
        只重新整理受影响的章节；整理完成后新版本成为当前版本。"""
        with self.db.tx() as s:
            v, lec = self._version(s, p, vid)
            if lec.is_sample:
                raise AppError('E_VALIDATION', '示例讲义不能调整切分。')
            if v.id != lec.current_version_id or v.status != 'ready':
                raise AppError('E_TASK_STATE', '只能调整当前已整理好的版本。')
            rows = s.scalars(select(Section).where(Section.version_id == vid).order_by(Section.n)).all()
            layout = [{'n': r.n, 'title': r.title, 'path': r.path or '', 'text': r.text, 'kind': r.kind, 'skip_reason': r.skip_reason,
                       'loc_from': r.loc_from, 'loc_to': r.loc_to, 'injection_ok_json': r.injection_ok_json, 'src': r.id} for r in rows]
        layout = apply_layout(layout, ops)
        return self._derive(p, vid, layout, '调整切分', {'ops': ops})

    def resplit(self, p, lid) -> dict:
        """按现在的切分规则重新切分当前版本的原件（N8-04），在后台进行。章节原文没变的沿用；重新整理的章节里，
        说法与原来一致的，教师原来的确认与停用照样保留。"""
        with self.db.tx() as s:
            lec = self._lecture(s, p, lid)
            if lec.is_sample:
                raise AppError('E_VALIDATION', '示例讲义不能重新切分。')
            v = s.get(LectureVersion, lec.current_version_id) if lec.current_version_id else None
            if v is None or not v.file_path:
                raise AppError('E_TASK_STATE', '这份讲义还没有整理好的版本。')
            vid = v.id
        return self._derive(p, vid, None, '重新切分', {})

    def _derive(self, p, base_vid, layout, note, detail) -> dict:
        """从 base_vid 派生新版本。layout 为 None 时（重新切分）只建版本，由后台任务解析、切分后再放章节。"""
        now = utcnow()
        with self.db.tx() as s:
            base, lec = self._version(s, p, base_vid)
            busy = s.scalar(select(LectureVersion.id).join(Task, Task.id == LectureVersion.task_id)
                            .where(LectureVersion.lecture_id == lec.id, Task.status.in_(ACTIVE)).limit(1))
            if busy:
                raise AppError('E_TASK_EXISTS', detail={'version_id': busy})
            no = (s.scalar(select(func.max(LectureVersion.version_no)).where(LectureVersion.lecture_id == lec.id)) or 0) + 1
            t = Task(kind=self.kind, status='queued', priority=1, progress_total=1, created_by=p.id, created_at=now, updated_at=now)
            s.add(t)
            s.flush()
            v = LectureVersion(lecture_id=lec.id, version_no=no, file_name=base.file_name, file_type=base.file_type, file_path=base.file_path,
                               file_sha256=base.file_sha256, size_bytes=base.size_bytes, note=note, status='queued', task_id=t.id,
                               base_version_id=base.id if layout is None else None,
                               builder_version=BUILDER_VERSION, created_by=p.id, created_at=now)
            s.add(v)
            s.flush()
            kept = self._place(s, v.id, layout, lec.course_id) if layout is not None else None
            self._log(s, p, 'lecture.relayout' if layout is not None else 'lecture.resplit', f'lecture:{lec.id}',
                      {'version': no, 'from': base.version_no, **({'kept': kept} if kept is not None else {}), **detail})
            out = {'lecture_id': lec.id, 'version_id': v.id, 'task_id': t.id, 'stream': f'/api/v1/lecture-versions/{v.id}/stream'}
        if self.runner:
            self.runner.notify(self.kind)
        return out

    def _place(self, s, vid, layout, cid) -> int:
        """按切分结果放章节：src 指向的旧章节原文没变、已整理好时连同知识点复制过来，其余新建待整理。返回沿用的章节数。"""
        kept = 0
        for n, x in enumerate(layout, 1):
            src = s.get(Section, x['src']) if x.get('src') else None
            if src is not None and src.text == x['text'] and src.kind == x['kind'] == 'body' and src.status == 'built':
                self._clone_section(s, src, vid, n, x['title'], x.get('path'), cid)
                kept += 1
            else:
                self._add_section(s, vid, {**x, 'n': n})
        return kept

    def _clone_section(self, s, src, vid, n, title, path, cid):
        """把已整理好的章节连同知识点、说法、误解、摘录、片段复制到新版本；知识点换新编码，条目编码随之替换。"""
        row = Section(version_id=vid, n=n, title=title[:200], text=src.text, loc_from=src.loc_from, loc_to=src.loc_to, status='built',
                      kind='body', skip_reason=None, path=path or None, injection_ok_json=src.injection_ok_json)
        s.add(row)
        s.flush()
        for c in s.scalars(select(Chunk).where(Chunk.section_id == src.id).order_by(Chunk.n)):
            ctitle = SP.SEP.join(x for x in (path or '', title) if x)
            s.add(Chunk(section_id=row.id, version_id=vid, n=c.n, title=ctitle[:200], text=c.text, loc=c.loc, embedding=c.embedding,
                        embedding_model_id=c.embedding_model_id))
        t0 = s.get(Topic, src.topic_id) if src.topic_id else None
        if t0 is None:
            return row
        t = Topic(course_id=cid, code=f'tmp-{row.id}', name=t0.name, section_id=row.id, created_at=utcnow())
        s.add(t)
        s.flush()
        t.code = f'T{t.id}'
        rx = re.compile(rf'\b{re.escape(t0.code)}(?=[.-])')
        sub = lambda x: rx.sub(t.code, x) if x else x
        t.constraints_json, t.prep_json, t.probe_cache_json = sub(t0.constraints_json), sub(t0.prep_json), sub(t0.probe_cache_json)
        row.topic_id = t.id
        for c in s.scalars(select(Claim).where(Claim.topic_id == t0.id, Claim.status != 'superseded')):
            s.add(Claim(topic_id=t.id, code=sub(c.code), text=c.text, kind=c.kind, probe=c.probe, status=c.status, value=c.value,
                        reason=c.reason, updated_by=c.updated_by, src_json=c.src_json, created_at=c.created_at, updated_at=c.updated_at))
        for m in s.scalars(select(Misconception).where(Misconception.topic_id == t0.id, Misconception.status != 'superseded')):
            s.add(Misconception(topic_id=t.id, code=sub(m.code), text=m.text, implies_json=sub(m.implies_json), phrasings_json=m.phrasings_json,
                                src_json=m.src_json,
                                status=m.status, reason=m.reason, updated_by=m.updated_by, created_at=m.created_at, updated_at=m.updated_at))
        for e in s.scalars(select(Excerpt).where(Excerpt.topic_id == t0.id)):
            s.add(Excerpt(topic_id=t.id, code=sub(e.code), text=e.text, source=e.source, loc=e.loc, status=e.status))
        return row

    def _carry_decisions(self, s, vid, tid) -> int:
        """新版本里重新整理的章节：说法与本讲义其他版本里教师确认或停用过的说法一致（忽略空白）时，沿用教师的决定。"""
        lid = s.scalar(select(LectureVersion.lecture_id).where(LectureVersion.id == vid))
        prior = {}
        q = (select(Claim).join(Topic, Topic.id == Claim.topic_id).join(Section, Section.id == Topic.section_id)
             .join(LectureVersion, LectureVersion.id == Section.version_id)
             .where(LectureVersion.lecture_id == lid, LectureVersion.id != vid, Claim.updated_by.is_not(None),
                    Claim.status.in_(('confirmed', 'disabled'))).order_by(Claim.updated_at))
        for c in s.scalars(q):
            prior[KB.norm_ws(c.text)] = c
        n = 0
        for c in s.scalars(select(Claim).where(Claim.topic_id == tid, Claim.status.in_(('pending', 'verified_exec', 'verified_source')))):
            old = prior.get(KB.norm_ws(c.text))
            if old is not None and not (old.status == 'confirmed' and c.status != 'pending'):
                c.status, c.updated_by, c.reason = old.status, old.updated_by, None if old.status == 'confirmed' else c.reason
                n += 1
        return n

    def _item(self, s, p, M, iid):
        x = s.get(M, iid)
        if x is None:
            raise AppError('E_NOT_FOUND')
        t = self._topic(s, p, x.topic_id)
        return x, t

    def _values(self, s, tid) -> dict:
        return {c.code: c.value for c in s.scalars(select(Claim).where(Claim.topic_id == tid, Claim.status.in_(EFFECTIVE_CLAIM)))
                if c.value is not None}

    def patch_claim(self, p, cid_, body: dict):
        action = body.get('action')
        with self.db.tx() as s:
            c, t = self._item(s, p, Claim, cid_)
            if c.status == 'superseded':
                raise AppError('E_TASK_STATE', '这条说法已被修改过，请在最新的记录上操作。')
            now = utcnow()
            if action == 'confirm':
                if c.status not in ('pending', 'disabled'):
                    raise AppError('E_TASK_STATE', '只有待确认或已停用的说法需要确认。')
                c.status, c.updated_by, c.updated_at = 'confirmed', p.id, now
            elif action == 'disable':
                c.status, c.updated_by, c.updated_at = 'disabled', p.id, now
            elif action == 'edit':
                return self._edit_claim(s, p, c, t, body)
            else:
                raise AppError('E_VALIDATION', detail={'fields': ['action']})
            self._log(s, p, f'claim.{action}', f'claim:{c.id}', {'code': c.code})
            self._refresh_summary(s, t)
            self._new_kb_version(s, t.course_id, f'{c.code} {action}', p.id)
            return self._topic_view(s, t)

    def _edit_claim(self, s, p, c, t, body):
        text = (body.get('text') or c.text).strip()
        probe = body.get('probe') if body.get('probe') is not None else c.probe
        kind = 'exec' if (probe or '').strip() else 'concept'
        if not 1 <= len(text) <= 300:
            raise AppError('E_VALIDATION', detail={'fields': ['text']})
        now = utcnow()
        cfg = self._reviewer(s, t.course_id)
        prep = _l(t.prep_json, {})
        cache = _l(t.probe_cache_json, {})
        status, value, reason = 'pending', None, None
        dom = domain_of(s.get(Course, t.course_id))
        if not dom.has_code:                     # 没有代码的课程不跑验证代码（N8-01）
            kind, probe = 'concept', None
        with call_context('lecture', 1), algorithms.llm_shim.use(D.bind(algorithms.llm_shim.current(), dom)):
            neg = PR.negations(cfg, {c.code: {'text': text}}).get(c.code)
            if kind == 'exec':
                value, reason, hit = VF.run_probe(self._run, probe)
                cache[c.code] = hit
                status = 'verified_exec' if value is not None else 'pending'
            else:
                exs = {e.code: {'excerpt': e.text, 'source': e.source}
                       for e in s.scalars(select(Excerpt).where(Excerpt.topic_id == t.id, Excerpt.status == 'active'))}
                js, detail = PR.doc_judgements(cfg, {c.code: {'text': text}}, exs, {c.code: neg} if neg else {})
                (prep.setdefault('doc_detail', {}))[c.code] = detail.get(c.code, [])
                if c.code in js:
                    status, value = 'verified_source', js[c.code]['value']
                    prep.setdefault('doc_judgements', {})[c.code] = js[c.code]
                else:
                    prep.get('doc_judgements', {}).pop(c.code, None)
                    reason = '讲义中没有找到能判断这条说法的原文'
        if neg:
            prep.setdefault('negations', {})[c.code] = neg
        if kind != 'exec':
            cache.pop(c.code, None)
        t.prep_json, t.probe_cache_json = _j(prep), _j({k: h for k, h in cache.items() if h.get('value') is not None})
        c.status, c.updated_by, c.updated_at = 'superseded', p.id, now
        new = Claim(topic_id=t.id, code=c.code, text=text, kind=kind, probe=probe if kind == 'exec' else None, status=status, value=value,
                    reason=reason, src_json=c.src_json, replaces_id=c.id, updated_by=p.id, created_at=now, updated_at=now)
        s.add(new)
        s.flush()
        self._log(s, p, 'claim.edit', f'claim:{new.id}', {'code': c.code, 'replaces': c.id, 'status': status})
        self._refresh_summary(s, t)
        self._new_kb_version(s, t.course_id, f'{c.code} edit', p.id)
        return {**self._topic_view(s, t), 'new_id': new.id}

    def patch_misconception(self, p, mid, body: dict):
        action = body.get('action')
        with self.db.tx() as s:
            m, t = self._item(s, p, Misconception, mid)
            if m.status == 'superseded':
                raise AppError('E_TASK_STATE', '这条误解已被修改过，请在最新的记录上操作。')
            now = utcnow()
            out_id = None
            if action == 'confirm':
                if m.status not in ('pending', 'disabled'):
                    raise AppError('E_TASK_STATE', '只有待确认或已停用的误解需要确认。')
                m.status, m.updated_by, m.updated_at = 'confirmed', p.id, now
            elif action == 'disable':
                m.status, m.updated_by, m.updated_at = 'disabled', p.id, now
            elif action == 'edit':
                nodes = {c.code: 1 for c in s.scalars(select(Claim).where(Claim.topic_id == t.id, Claim.status != 'superseded'))}
                imp = body.get('implies') if body.get('implies') is not None else _l(m.implies_json, {})
                if not isinstance(imp, dict) or any(v not in (0, 1) for v in imp.values()):
                    raise AppError('E_VALIDATION', detail={'fields': ['implies']})
                text = (body.get('text') or m.text).strip()
                ph = body.get('phrasings') if body.get('phrasings') is not None else _l(m.phrasings_json, [])
                m2, st, why = VF.check_misconception({'text': text, 'implies': imp, 'phrasings': ph}, nodes, self._values(s, t.id))
                if not m2['implies']:
                    raise AppError('E_VALIDATION', '误解至少要对应一条本知识点的说法。', detail={'fields': ['implies']})
                m.status, m.updated_by, m.updated_at = 'superseded', p.id, now
                new = Misconception(topic_id=t.id, code=m.code, text=text, implies_json=_j(m2['implies']), phrasings_json=_j(ph[:5]),
                                    src_json=m.src_json, status=st, reason=why, replaces_id=m.id, updated_by=p.id, created_at=now, updated_at=now)
                s.add(new)
                s.flush()
                out_id = new.id
            else:
                raise AppError('E_VALIDATION', detail={'fields': ['action']})
            self._log(s, p, f'misconception.{action}', f'misconception:{m.id}', {'code': m.code})
            self._refresh_summary(s, t)
            self._new_kb_version(s, t.course_id, f'{m.code} {action}', p.id)
            return {**self._topic_view(s, t), **({'new_id': out_id} if out_id else {})}

    def patch_excerpt(self, p, eid, body: dict):
        action = body.get('action')
        with self.db.tx() as s:
            e, t = self._item(s, p, Excerpt, eid)
            if action == 'disable':
                e.status = 'disabled'
            elif action in ('confirm', 'enable'):
                e.status = 'active'
            elif action == 'edit':
                text = (body.get('text') or '').strip()
                sec = s.get(Section, t.section_id)
                if not text or KB.norm_ws(text) not in KB.norm_ws(sec.text):
                    raise AppError('E_VALIDATION', '摘录必须逐字取自章节原文。', detail={'fields': ['text']})
                e.text = text
            else:
                raise AppError('E_VALIDATION', detail={'fields': ['action']})
            self._log(s, p, f'excerpt.{action}', f'excerpt:{e.id}', {'code': e.code})
            self._refresh_summary(s, t)
            self._new_kb_version(s, t.course_id, f'{e.code} {action}', p.id)
            return self._topic_view(s, t)

    # ================================================================ 进度流
    async def stream(self, p, vid, after=0):
        v = self.version(p, vid)
        topic = f'lecture:{vid}'
        if not self.bus.history(topic) and v['status'] in TERMINAL:
            if v['status'] == 'ready':
                with self.db.tx() as s:
                    lec = s.get(Lecture, s.get(LectureVersion, vid).lecture_id)
                    kv = self.current_kb(s, lec.course_id)
                yield BusEvent(self.bus.base, 'done', {'kb_version': kv.n if kv else None, 'summary': v['summary']})
            else:
                yield BusEvent(self.bus.base, 'failed', {'code': v['error_code'] or 'E_INTERNAL', 'message': v['error'] or '导入失败。',
                                             'resumable': v['error_code'] not in ('E_LECTURE_NO_TEXT', 'E_LECTURE_PARSE')})
            return
        async for ev in self.bus.subscribe(topic, after):
            yield ev
