"""管理端：模型登记与连接测试、课程配置版本、管理操作记录（DOC-04 5.5，FR-ADM-01~04）。

- 登记模型时校验 base_url 为 http(s) 地址、api_key_env 只含字母数字下划线且对应环境变量存在；数据库只存变量名（FR-ADM-02）。
- api_key_env 只能取部署配置 BAT_MODEL_KEY_ENVS 列出的变量（默认只有 DASHSCOPE_API_KEY），不能借模型登记读出 PATH 等
  其他环境变量；改 base_url 换了主机而没有重新指定密钥变量时拒绝，免得把原有密钥发到新地址（ADV-03）。
- 模型的新建、修改、停用与连接测试只允许系统管理教师（接口层校验），其他教师只读。
- 连接测试发送一条“只回复 OK”的请求，只给出错误类别，不展示模型返回的原始报错。
- 课程配置只追加新版本，已开的会话仍用创建时的版本（FR-ADM-03）。
"""
import json
import os
import re
import time
from urllib.parse import urlsplit

from sqlalchemy import func, select

from app.core.clock import utcnow
from app.core.errors import AppError
from app.core.llm_gateway import ModelError, call_context, default_endpoint_key
from app.db.models import AdminLog, Checkup, Course, CourseConfig, CourseMember, CourseScope, Lecture, Model, Task, User
from app.services.checkup import checkup_state, plain_reason, resolve_level
from app.services.guard import spec_of

KEY_ENV_RE = re.compile(r'^[A-Za-z_][A-Za-z0-9_]{0,63}$')
NAME_RE = re.compile(r'^[\w.\-:/]{1,60}$')
PARAM_KEYS = {'temperature', 'max_tokens', 'extra_body', 'system_prompt_suffix', 'timeout', 'checkup_send_top_k'}


def _j(x):
    return json.dumps(x, ensure_ascii=False)


def model_view(m: Model, latest: Checkup | None = None) -> dict:
    return {'id': m.id, 'name': m.name, 'base_url': m.base_url, 'model_name': m.model_name, 'api_key_env': m.api_key_env,
            'endpoint_key': m.endpoint_key, 'max_concurrency': m.max_concurrency, 'default_params': json.loads(m.default_params_json),
            'strip_think': bool(m.strip_think), 'source': m.source, 'purpose': m.purpose, 'disabled': bool(m.disabled),
            'last_ping_ok': None if m.last_ping_ok is None else bool(m.last_ping_ok), 'last_ping_at': m.last_ping_at,
            'created_at': m.created_at,
            'latest_checkup': None if latest is None else {'id': latest.id, 'recommendation': latest.recommendation,
                                                           'reason': plain_reason(latest.reason), 'rule_version': latest.rule_version}}


def config_view(cfg: CourseConfig, names: dict) -> dict:
    return {'id': cfg.id, 'course_id': cfg.course_id, 'version': cfg.version, 'tutor_model_id': cfg.tutor_model_id,
            'tutor_model': names.get(cfg.tutor_model_id), 'reviewer_model_id': cfg.reviewer_model_id,
            'reviewer_model': names.get(cfg.reviewer_model_id), 'guard_level': cfg.guard_level,
            'embedding_model_id': cfg.embedding_model_id, 'embedding_model': names.get(cfg.embedding_model_id),
            'tutor_params': json.loads(cfg.tutor_params_json), 'note': cfg.note, 'created_at': cfg.created_at}


class AdminService:
    def __init__(self, db, gateway, environ=os.environ, checkups=None, key_envs='DASHSCOPE_API_KEY'):
        self.db, self.gateway, self.environ, self.checkups = db, gateway, environ, checkups
        self.key_envs = {x.strip() for x in key_envs.split(',') if x.strip()}

    def log(self, s, p, action, target=None, detail=None):
        s.add(AdminLog(user_id=p.id, action=action, target=target, detail_json=_j(detail or {}), created_at=utcnow()))

    # ---------------------------------------------------------------- 模型
    def _validate(self, base_url=None, api_key_env=None, params=None, name=None):
        bad = []
        if name is not None and not NAME_RE.match(name):
            bad.append('name')
        if base_url is not None:
            u = urlsplit(base_url)
            if u.scheme not in ('http', 'https') or not u.hostname or u.username or u.password:
                bad.append('base_url')
        if api_key_env and not KEY_ENV_RE.match(api_key_env):
            bad.append('api_key_env')
        if params is not None and (not isinstance(params, dict) or set(params) - PARAM_KEYS):
            bad.append('default_params')
        if bad:
            raise AppError('E_VALIDATION', detail={'fields': bad})
        if api_key_env and api_key_env not in self.key_envs:
            raise AppError('E_VALIDATION', f'密钥变量只能从部署配置允许的名单里选：{"、".join(sorted(self.key_envs)) or "（空）"}。',
                           {'fields': ['api_key_env'], 'allowed': sorted(self.key_envs)})
        if api_key_env and not self.environ.get(api_key_env):
            raise AppError('E_KEY_ENV_MISSING', f'服务器上没有设置环境变量 {api_key_env}。')

    def _latest_checkups(self, s):
        sub = select(Checkup.model_id, func.max(Checkup.id).label('kid')).join(Task, Task.id == Checkup.task_id) \
            .where(Task.status == 'done').group_by(Checkup.model_id).subquery()
        rows = s.execute(select(Checkup).join(sub, Checkup.id == sub.c.kid)).scalars().all()
        return {c.model_id: c for c in rows}

    def list_models(self):
        with self.db.tx() as s:
            latest = self._latest_checkups(s)
            used: dict[int, list[dict]] = {}                 # 哪些课程正在用（U11-03）：各课程当前设置的导师与审稿模型
            cur = select(CourseConfig.course_id, func.max(CourseConfig.version).label('v')).group_by(CourseConfig.course_id).subquery()
            for cfg, name in s.execute(select(CourseConfig, Course.name).join(cur, (cur.c.course_id == CourseConfig.course_id)
                                                                                  & (cur.c.v == CourseConfig.version))
                                       .join(Course, Course.id == CourseConfig.course_id).where(Course.archived == 0).order_by(Course.id)):
                used.setdefault(cfg.tutor_model_id, []).append({'course_id': cfg.course_id, 'name': name, 'role': 'tutor'})
                if cfg.reviewer_model_id != cfg.tutor_model_id:
                    used.setdefault(cfg.reviewer_model_id, []).append({'course_id': cfg.course_id, 'name': name, 'role': 'reviewer'})
                else:
                    used[cfg.tutor_model_id].append({'course_id': cfg.course_id, 'name': name, 'role': 'reviewer'})
            # 未归档课程总数：某模型被全部未归档课程用作导师时，模型页才写“全部课程”（U12-03、W12-03）
            total = s.scalar(select(func.count()).select_from(Course).where(Course.archived == 0)) or 0
            return [{**model_view(m, latest.get(m.id)), 'used_by': used.get(m.id, []), 'courses_total': total}
                    for m in s.scalars(select(Model).order_by(Model.id))]

    def create_model(self, p, body: dict):
        params = body.get('default_params') or {}
        self._validate(body['base_url'], body.get('api_key_env'), params, body['name'])
        with self.db.tx() as s:
            if s.scalar(select(Model).where(Model.name == body['name'])):
                raise AppError('E_VALIDATION', '模型名称已存在。', {'fields': ['name']})
            m = Model(name=body['name'], base_url=body['base_url'].rstrip('/'), model_name=body['model_name'],
                      api_key_env=body.get('api_key_env') or None,
                      endpoint_key=body.get('endpoint_key') or default_endpoint_key(body['base_url']),
                      max_concurrency=body.get('max_concurrency') or 4, default_params_json=_j(params),
                      strip_think=int(body.get('strip_think', True)), source=body.get('source') or 'cloud',
                      purpose=body.get('purpose') or 'chat', created_at=utcnow())
            s.add(m)
            s.flush()
            self.log(s, p, 'model.create', m.name, {'base_url': m.base_url, 'model_name': m.model_name, 'api_key_env': m.api_key_env,
                                                    'default_params': params})
            self.gateway.register(spec_of(m))
            return model_view(m)

    def update_model(self, p, mid, body: dict):
        with self.db.tx() as s:
            m = s.get(Model, mid)
            if m is None:
                raise AppError('E_NOT_FOUND')
            if body.get('base_url') and m.api_key_env and 'api_key_env' not in body \
                    and (urlsplit(body['base_url']).hostname or '').lower() != (urlsplit(m.base_url).hostname or '').lower():
                raise AppError('E_VALIDATION', '换了服务地址的主机，请重新选择密钥变量（或清空）后再保存。',
                               {'fields': ['api_key_env']})
            if 'default_params' in body or 'base_url' in body or 'api_key_env' in body:
                self._validate(body.get('base_url'), body.get('api_key_env', m.api_key_env) if 'api_key_env' in body else None,
                               body.get('default_params'))
            for k in ('base_url', 'model_name', 'endpoint_key', 'max_concurrency', 'source'):
                if body.get(k) is not None:
                    setattr(m, k, body[k].rstrip('/') if k == 'base_url' else body[k])
            if 'api_key_env' in body:
                m.api_key_env = body['api_key_env'] or None
            if body.get('default_params') is not None:
                m.default_params_json = _j(body['default_params'])
            for k in ('strip_think', 'disabled'):
                if body.get(k) is not None:
                    setattr(m, k, int(bool(body[k])))
            self.log(s, p, 'model.update', m.name, dict(body))
            self.gateway.register(spec_of(m))
            return model_view(m, self._latest_checkups(s).get(m.id))

    def ping(self, p, mid):
        with self.db.tx() as s:
            m = s.get(Model, mid)
            if m is None:
                raise AppError('E_NOT_FOUND')
            spec = spec_of(m)
            is_embed = m.purpose == 'embedding'
        if spec.api_key_env and not self.environ.get(spec.api_key_env):
            raise AppError('E_KEY_ENV_MISSING')
        self.gateway.register(spec)
        ok, kind, ms = False, None, None
        try:
            with call_context('ping', priority=0):
                t0 = time.monotonic()
                if is_embed:                                 # 向量模型：生成一条向量
                    self.gateway.embed(spec, ['连接测试'])
                else:
                    spec.params = {**spec.params, 'max_tokens': 16, 'temperature': 0}
                    self.gateway.chat(spec, [{'role': 'user', 'content': '只回复 OK'}])
            ok, ms = True, int((time.monotonic() - t0) * 1000)
        except ModelError as e:
            kind = e.kind
        now = utcnow()
        with self.db.tx() as s:
            m = s.get(Model, mid)
            m.last_ping_ok, m.last_ping_at = int(ok), now
            self.log(s, p, 'model.ping', m.name, {'ok': ok, 'error_kind': kind})
        return {'ok': ok, 'latency_ms': ms, 'error_kind': kind, 'checked_at': now}

    # ---------------------------------------------------------------- 课程配置
    def _names(self, s):
        return {m.id: m.name for m in s.scalars(select(Model))}

    def default_model(self) -> int | None:
        """新建课程时默认用的对话模型（R16-17）：未停用、密钥变量存在、最近一次连接没失败；有完成体检的优先，其次编号小的。"""
        with self.db.tx() as s:
            ok = [m for m in s.scalars(select(Model).where(Model.disabled == 0, Model.purpose != 'embedding').order_by(Model.id))
                  if m.last_ping_ok != 0 and (not m.api_key_env or self.environ.get(m.api_key_env))]
            done = {m.id for m in ok if (checkup_state(s, m.id) or {}).get('latest')}
            pick = next((m for m in ok if m.id in done), ok[0] if ok else None)
            return pick.id if pick else None

    def setup(self, p) -> dict:
        """首次使用六步的计数（R16-07）：模型、体检、学生全系统共用；课程、讲义、开放只数这位教师所在的未归档课程。"""
        def n(s, q):
            return s.scalar(select(func.count()).select_from(q.subquery())) or 0
        with self.db.tx() as s:
            live = select(Course.id).where(Course.archived == 0, Course.id.in_(list(p.course_ids) or [-1]))
            return {
                'models': n(s, select(Model.id).where(Model.disabled == 0, Model.purpose != 'embedding')),
                'checkups': n(s, select(Checkup.id).join(Task, Task.id == Checkup.task_id)
                               .where(Task.status.in_(('done', 'queued', 'running', 'paused')))),
                'courses': n(s, live),
                'configured': n(s, select(CourseConfig.course_id).where(CourseConfig.course_id.in_(live)).distinct()),
                'course_id': s.scalar(select(func.min(Course.id)).where(Course.id.in_(live))),
                'lectures': n(s, select(Lecture.id).where(Lecture.status == 'active', Lecture.course_id.in_(live))),
                'opened': n(s, select(CourseScope.course_id).where(CourseScope.course_id.in_(live)).distinct()),
                'students': n(s, select(User.id).where(User.role == 'student', User.disabled == 0)),
            }

    def get_config(self, p, cid):
        if cid not in p.course_ids:
            raise AppError('E_FORBIDDEN')
        with self.db.tx() as s:
            cfg = s.scalar(select(CourseConfig).where(CourseConfig.course_id == cid).order_by(CourseConfig.version.desc()).limit(1))
            if cfg is None:
                return None
            v = config_view(cfg, self._names(s))
            latest = self._latest_checkups(s)
            v['recommendations'] = {str(mid): (latest[mid].recommendation if mid in latest else None)
                                    for mid in (cfg.tutor_model_id, cfg.reviewer_model_id)}
            v['tutor_checkup'] = checkup_state(s, cfg.tutor_model_id)
            v['effective_level'] = resolve_level(s, cfg.guard_level, cfg.tutor_model_id)
            return v

    def config_history(self, p, cid):
        if cid not in p.course_ids:
            raise AppError('E_FORBIDDEN')
        with self.db.tx() as s:
            names = self._names(s)
            rows = s.scalars(select(CourseConfig).where(CourseConfig.course_id == cid).order_by(CourseConfig.version.desc())).all()
            return [config_view(c, names) for c in rows]

    def put_config(self, p, cid, body: dict):
        if cid not in p.course_ids:
            raise AppError('E_FORBIDDEN')
        params = body.get('tutor_params') or {}
        if set(params) - PARAM_KEYS or body['guard_level'] not in ('auto', 'full', 'scheduled', 'off'):
            raise AppError('E_VALIDATION', detail={'fields': ['tutor_params' if set(params) - PARAM_KEYS else 'guard_level']})
        with self.db.tx() as s:
            if s.get(Course, cid) is None:
                raise AppError('E_NOT_FOUND')
            emb = body.get('embedding_model_id')
            for mid in (body['tutor_model_id'], body['reviewer_model_id']) + ((emb,) if emb else ()):
                m = s.get(Model, mid)
                if m is None or m.disabled:
                    raise AppError('E_CONFIG_INVALID')
                if (m.purpose == 'embedding') != (mid == emb):
                    raise AppError('E_CONFIG_INVALID', f'模型 {m.name} 的用途与所选位置不符。')
                if m.api_key_env and not self.environ.get(m.api_key_env):
                    raise AppError('E_CONFIG_INVALID', f'模型 {m.name} 的密钥环境变量不存在。')
                if m.last_ping_ok == 0:
                    raise AppError('E_CONFIG_INVALID', f'模型 {m.name} 最近一次连接测试未通过。')
            ver = (s.scalar(select(func.max(CourseConfig.version)).where(CourseConfig.course_id == cid)) or 0) + 1
            cfg = CourseConfig(course_id=cid, version=ver, tutor_model_id=body['tutor_model_id'],
                               reviewer_model_id=body['reviewer_model_id'], guard_level=body['guard_level'], embedding_model_id=emb,
                               tutor_params_json=_j(params), note=body.get('note'), created_by=p.id, created_at=utcnow())
            s.add(cfg)
            s.flush()
            self.log(s, p, 'config.update', f'course:{cid}', {'version': ver, 'guard_level': cfg.guard_level,
                                                               'tutor_model_id': cfg.tutor_model_id,
                                                               'reviewer_model_id': cfg.reviewer_model_id})
            # 自动体检（FR-CHK-09）：强度为“自动”且导师模型没有已完成或进行中的体检时，在同一事务中发起。
            # 手动选了具体强度时不需要体检结果，不自动花费 288 次调用（DOC-04 5.5，增量 4 细化）
            started = None
            st = checkup_state(s, cfg.tutor_model_id)
            if self.checkups is not None and cfg.guard_level == 'auto' and st['latest'] is None and st['running'] is None:
                started = self.checkups.begin(s, p, s.get(Model, cfg.tutor_model_id))['checkup_id']
            out = {**config_view(cfg, self._names(s)), 'applies_to': 'new_sessions', 'checkup_started': started,
                   'effective_level': resolve_level(s, cfg.guard_level, cfg.tutor_model_id)}
        if started and self.checkups.runner:
            self.checkups.runner.notify('checkup')
        return out

    # ---------------------------------------------------------------- 管理操作记录
    def logs(self, cid, page=1, size=20):
        """本课程教师的设置与管理操作记录（DOC-05 3.5）。"""
        teachers = select(CourseMember.user_id).where(CourseMember.course_id == cid, CourseMember.role == 'teacher')
        with self.db.tx() as s:
            total = s.scalar(select(func.count()).select_from(AdminLog).where(AdminLog.user_id.in_(teachers)))
            rows = s.execute(select(AdminLog, User.login_name).join(User, User.id == AdminLog.user_id)
                             .where(AdminLog.user_id.in_(teachers))
                             .order_by(AdminLog.id.desc()).offset((page - 1) * size).limit(size)).all()
            return {'items': [{'id': a.id, 'user': login, 'action': a.action, 'target': a.target,
                               'detail': json.loads(a.detail_json or '{}'), 'created_at': a.created_at} for a, login in rows],
                    'total': total, 'page': page, 'size': size}
