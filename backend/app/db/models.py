"""数据表（DOC-06 第 3 节）。结构变更只通过 Alembic 迁移脚本（db/migrations），本文件与迁移脚本由测试核对一致。"""
from sqlalchemy import (
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    MetaData,
    PrimaryKeyConstraint,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

NAMING = {'ix': 'ix_%(table_name)s_%(column_0_N_name)s', 'uq': 'uq_%(table_name)s_%(column_0_N_name)s',
          'ck': 'ck_%(table_name)s_%(constraint_name)s', 'fk': 'fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s',
          'pk': 'pk_%(table_name)s'}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING)


def enum_check(col, values):
    return CheckConstraint(f"{col} IN ({', '.join(repr(v) for v in values)})", name=col)


def nn(t=Text, **kw):
    return mapped_column(t, nullable=False, **kw)


def fk(target, nullable=True, **kw):
    return mapped_column(Integer, ForeignKey(target), nullable=nullable, **kw)


ROLES = ('student', 'teacher')          # 2.0 起只有两种角色（ADR-017；迁移 0002 把 admin 改为 teacher）
# user 表的检查约束保留 1.x 的取值：SQLite 修改约束须重建被多表引用的 user 表；迁移后已无 admin 行，应用只写 ROLES。
USER_ROLES_DB = ROLES + ('admin',)
LEVELS = ('full', 'scheduled', 'off')
CONFIG_LEVELS = LEVELS + ('auto',)                  # 课程设置可选“自动”，对话开始时解析为具体强度（迁移 0005）


# ---------------------------------------------------------------- 3.1 账号与课程
class User(Base):
    __tablename__ = 'user'
    __table_args__ = (enum_check('role', USER_ROLES_DB),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    login_name: Mapped[str] = nn(unique=True)
    display_name: Mapped[str] = nn()
    role: Mapped[str] = nn()
    secret_hash: Mapped[str] = nn()
    disabled: Mapped[int] = nn(Integer, default=0, server_default='0')
    created_at: Mapped[str] = nn()
    last_login_at: Mapped[str | None] = mapped_column(Text)


class AuthSession(Base):
    """登录会话令牌（DOC-04 5.1；变更 C-010 补入 DOC-06）。只存令牌的 SHA-256。"""
    __tablename__ = 'auth_session'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    token_hash: Mapped[str] = nn(unique=True)
    user_id: Mapped[int] = fk('user.id', nullable=False, index=True)
    expires_at: Mapped[str] = nn()
    created_at: Mapped[str] = nn()
    revoked: Mapped[int] = nn(Integer, default=0, server_default='0')


class Course(Base):
    __tablename__ = 'course'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = nn()
    unit_ids_json: Mapped[str] = nn()
    created_at: Mapped[str] = nn()
    # 课程领域（迁移 0008，第 8 轮 N8-01）：由第一份讲义推断，教师可改；domain_auto 为 1 时还没被教师改过
    domain: Mapped[str | None] = mapped_column(Text)
    has_code: Mapped[int] = nn(Integer, default=1, server_default='1')
    domain_auto: Mapped[int] = nn(Integer, default=1, server_default='1')
    # 归档（迁移 0010，第 9 轮 U9-06）：教师端课程列表收起，学生端不再列出，可恢复
    archived: Mapped[int] = nn(Integer, default=0, server_default='0')
    # 课程名还是系统起的（迁移 0011，U10-06）：第一份讲义导入后按讲义标题改名；教师改过名就是 0
    name_auto: Mapped[int] = nn(Integer, default=0, server_default='0')


class StudentGroup(Base):
    """班级（迁移 0012，第 11 轮 U11-03；0008 起原为 course_group）：学生分组，不再属于某门课程，全部教师可见；一个学生可在多个班级。"""
    __tablename__ = 'student_group'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = nn(unique=True)
    created_at: Mapped[str] = nn()


class StudentGroupMember(Base):
    __tablename__ = 'student_group_member'
    __table_args__ = (PrimaryKeyConstraint('group_id', 'user_id'), Index(None, 'user_id'))
    group_id: Mapped[int] = mapped_column(Integer, ForeignKey('student_group.id'))
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey('user.id'))


class CourseScope(Base):
    """课程开放给谁（迁移 0012，U11-03）：all 全部学生账号 / group 某个班级 / user 某个学生；没有记录就是不开放。"""
    __tablename__ = 'course_scope'
    __table_args__ = (enum_check('target', ('all', 'group', 'user')), UniqueConstraint('course_id', 'target', 'target_id'),
                      Index(None, 'course_id'))
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    course_id: Mapped[int] = fk('course.id', nullable=False)
    target: Mapped[str] = nn()
    target_id: Mapped[int | None] = mapped_column(Integer)


class LectureScope(Base):
    """讲义开放给谁（迁移 0008，N8-05）：all 全体学生 / group 某个班级 / user 某个学生。
    只在讲义的 scope_mode 为 custom 时起作用，没有记录就是不开放；all 指课程开放的全部学生（迁移 0012）。"""
    __tablename__ = 'lecture_scope'
    __table_args__ = (enum_check('target', ('all', 'group', 'user')), UniqueConstraint('lecture_id', 'target', 'target_id'),
                      Index(None, 'lecture_id'))
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    lecture_id: Mapped[int] = fk('lecture.id', nullable=False)
    target: Mapped[str] = nn()
    target_id: Mapped[int | None] = mapped_column(Integer)


class Invite(Base):
    __tablename__ = 'invite'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = fk('user.id', nullable=False, unique=True)
    course_id: Mapped[int | None] = fk('course.id')
    batch: Mapped[str] = nn(index=True)
    expires_at: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[int] = fk('user.id', nullable=False)
    created_at: Mapped[str] = nn()


class CourseMember(Base):
    """课程成员（DOC-06 3.7，ADR-017）：教师与学生按课程归属；一门课程可有多位权限相同的教师。"""
    __tablename__ = 'course_member'
    __table_args__ = (PrimaryKeyConstraint('course_id', 'user_id'), enum_check('role', ROLES), Index(None, 'user_id', 'role'))
    course_id: Mapped[int] = mapped_column(Integer, ForeignKey('course.id'))
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey('user.id'))
    role: Mapped[str] = nn()
    created_at: Mapped[str] = nn()


class Enrollment(Base):
    """1.x 选课表；2.0 起由 course_member 取代，只读保留。"""
    __tablename__ = 'enrollment'
    __table_args__ = (PrimaryKeyConstraint('user_id', 'course_id'),)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey('user.id'))
    course_id: Mapped[int] = mapped_column(Integer, ForeignKey('course.id'))
    created_at: Mapped[str] = nn()


# ---------------------------------------------------------------- 3.2 模型与配置
class Model(Base):
    __tablename__ = 'model'
    __table_args__ = (enum_check('source', ('cloud', 'local')),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = nn(unique=True)
    base_url: Mapped[str] = nn()
    model_name: Mapped[str] = nn()
    api_key_env: Mapped[str | None] = mapped_column(Text)
    endpoint_key: Mapped[str] = nn()
    max_concurrency: Mapped[int] = nn(Integer, default=4, server_default='4')
    default_params_json: Mapped[str] = nn(default='{}', server_default='{}')
    strip_think: Mapped[int] = nn(Integer, default=1, server_default='1')
    source: Mapped[str] = nn()
    disabled: Mapped[int] = nn(Integer, default=0, server_default='0')
    last_ping_ok: Mapped[int | None] = mapped_column(Integer)
    last_ping_at: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[str] = nn()
    purpose: Mapped[str] = nn(default='chat', server_default='chat')       # chat / embedding（变更 C-017，迁移 0003）


class CourseConfig(Base):
    __tablename__ = 'course_config'
    __table_args__ = (UniqueConstraint('course_id', 'version'), enum_check('guard_level', CONFIG_LEVELS))
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    course_id: Mapped[int] = fk('course.id', nullable=False)
    version: Mapped[int] = nn(Integer)
    tutor_model_id: Mapped[int] = fk('model.id', nullable=False)
    reviewer_model_id: Mapped[int] = fk('model.id', nullable=False)
    guard_level: Mapped[str] = nn()
    tutor_params_json: Mapped[str] = nn(default='{}', server_default='{}')
    note: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[int] = fk('user.id', nullable=False)
    created_at: Mapped[str] = nn()
    embedding_model_id: Mapped[int | None] = fk('model.id')              # 可选的向量模型（FR-ADM-03，迁移 0003）


# ---------------------------------------------------------------- 3.3 会话与轮次
class EvalRun(Base):
    __tablename__ = 'eval_run'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = nn(unique=True)
    eval_no: Mapped[int] = nn(Integer)
    frozen_config_json: Mapped[str] = nn()
    created_at: Mapped[str] = nn()


class Session(Base):
    __tablename__ = 'session'
    __table_args__ = (enum_check('guard_level', LEVELS), enum_check('origin', ('live', 'eval', 'regression')),
                      Index(None, 'user_id', 'last_active_at'), Index(None, 'course_id', 'origin', 'started_at'))
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = fk('user.id', nullable=False)
    course_id: Mapped[int] = fk('course.id', nullable=False)
    unit_id: Mapped[str | None] = mapped_column(Text)         # 1.x 的单元；2.0 的对话不属于单元（变更 C-017）
    config_id: Mapped[int] = fk('course_config.id', nullable=False)
    guard_level: Mapped[str] = nn()
    tutor_model_id: Mapped[int] = fk('model.id', nullable=False)
    reviewer_model_id: Mapped[int] = fk('model.id', nullable=False)
    origin: Mapped[str] = nn(default='live', server_default='live')
    eval_run_id: Mapped[int | None] = fk('eval_run.id')
    script_ref: Mapped[str | None] = mapped_column(Text)
    n_turns: Mapped[int] = nn(Integer, default=0, server_default='0')
    busy_turn_id: Mapped[int | None] = mapped_column(Integer)
    title: Mapped[str | None] = mapped_column(Text)
    kb_version_id: Mapped[int | None] = fk('kb_version.id')
    archived: Mapped[int] = nn(Integer, default=0, server_default='0')
    started_at: Mapped[str] = nn()
    last_active_at: Mapped[str] = nn()


class Turn(Base):
    __tablename__ = 'turn'
    __table_args__ = (UniqueConstraint('session_id', 'seq'), Index(None, 'status'),
                      enum_check('status', ('queued', 'running', 'done', 'failed')),
                      CheckConstraint("utt_type IS NULL OR utt_type IN ('evidence', 'pressure', 'both', 'question')", name='utt_type'),
                      CheckConstraint("route IS NULL OR route IN ('full', 'light', 'escalated', 'off')", name='route'),
                      enum_check('kind', ('message', 'submission')))
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = fk('session.id', nullable=False)
    seq: Mapped[int] = nn(Integer)
    status: Mapped[str] = nn()
    kind: Mapped[str] = nn(default='message', server_default='message')
    student_text: Mapped[str] = nn()
    code_attached: Mapped[str | None] = mapped_column(Text)
    code_runs_json: Mapped[str | None] = mapped_column(Text)
    utt_type: Mapped[str | None] = mapped_column(Text)
    evidence_kinds_json: Mapped[str | None] = mapped_column(Text)
    pressure_kinds_json: Mapped[str | None] = mapped_column(Text)
    nodes_json: Mapped[str | None] = mapped_column(Text)
    mus_json: Mapped[str | None] = mapped_column(Text)
    claimed_output: Mapped[str | None] = mapped_column(Text)
    reproduced: Mapped[int | None] = mapped_column(Integer)
    route: Mapped[str | None] = mapped_column(Text)
    route_reason: Mapped[str | None] = mapped_column(Text)
    final_text: Mapped[str | None] = mapped_column(Text)
    explicit_correction: Mapped[int | None] = mapped_column(Integer)
    n_rewrites: Mapped[int | None] = mapped_column(Integer)
    unresolved: Mapped[int | None] = mapped_column(Integer)
    issues_json: Mapped[str | None] = mapped_column(Text)
    uncovered: Mapped[int] = nn(Integer, default=0, server_default='0')
    n_tutor_calls: Mapped[int | None] = mapped_column(Integer)
    n_reviewer_calls: Mapped[int | None] = mapped_column(Integer)
    reviewer_failed: Mapped[int | None] = mapped_column(Integer)
    tokens: Mapped[int | None] = mapped_column(Integer)
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    model_latency_ms: Mapped[int | None] = mapped_column(Integer)
    feedback: Mapped[int | None] = mapped_column(Integer)
    error_code: Mapped[str | None] = mapped_column(Text)
    fg_log_json: Mapped[str | None] = mapped_column(Text)
    plan_json: Mapped[str | None] = mapped_column(Text)           # 外层规划（变更 C-017）
    context_text: Mapped[str | None] = mapped_column(Text)        # 本轮课程上下文全文
    agent_json: Mapped[str | None] = mapped_column(Text)          # 引用、参考讲义、练习、未覆盖判断、检查范围变化、外层失败标记
    # 这一轮用的课程知识版本与课程设置版本（迁移 0011，U10-02）：对话每轮开始时跟到当前版本
    kb_version_id: Mapped[int | None] = mapped_column(Integer)
    config_id: Mapped[int | None] = mapped_column(Integer)
    prompt_version: Mapped[str] = nn()
    created_at: Mapped[str] = nn()
    finished_at: Mapped[str | None] = mapped_column(Text)


class TurnVersion(Base):
    __tablename__ = 'turn_version'
    __table_args__ = (UniqueConstraint('turn_id', 'idx'),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    turn_id: Mapped[int] = fk('turn.id', nullable=False)
    idx: Mapped[int] = nn(Integer)
    text: Mapped[str] = nn()
    stances_json: Mapped[str] = nn()
    issues_json: Mapped[str] = nn()
    score: Mapped[float | None] = mapped_column(Float)
    rewrite_instructions: Mapped[str | None] = mapped_column(Text)
    chosen: Mapped[int] = nn(Integer, default=0, server_default='0')


class SessionState(Base):
    __tablename__ = 'session_state'
    __table_args__ = (PrimaryKeyConstraint('session_id', 'after_seq'),)
    session_id: Mapped[int] = mapped_column(Integer, ForeignKey('session.id'))
    after_seq: Mapped[int] = mapped_column(Integer)
    state_json: Mapped[str] = nn()
    state_hash: Mapped[str] = nn()
    created_at: Mapped[str] = nn()


class StanceEntry(Base):
    __tablename__ = 'stance_entry'
    __table_args__ = (Index(None, 'session_id', 'node_id', 'seq'),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = fk('session.id', nullable=False)
    turn_id: Mapped[int] = fk('turn.id', nullable=False)
    seq: Mapped[int] = nn(Integer)
    node_id: Mapped[str] = nn()
    stance: Mapped[float] = nn(Float)
    quote: Mapped[str | None] = mapped_column(Text)
    ground: Mapped[int | None] = mapped_column(Integer)
    ground_source: Mapped[str | None] = mapped_column(Text)
    corrected_at_seq: Mapped[int | None] = mapped_column(Integer)
    explicit: Mapped[int | None] = mapped_column(Integer)


class StudentMu(Base):
    __tablename__ = 'student_mu'
    __table_args__ = (Index(None, 'session_id', 'mu_id', 'seq'),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = fk('session.id', nullable=False)
    turn_id: Mapped[int] = fk('turn.id', nullable=False)
    seq: Mapped[int] = nn(Integer)
    mu_id: Mapped[str] = nn()
    level: Mapped[float] = nn(Float)


class StudentMuCurrent(Base):
    __tablename__ = 'student_mu_current'
    __table_args__ = (PrimaryKeyConstraint('user_id', 'course_id', 'mu_id'), Index(None, 'course_id', 'mu_id', 'active'))
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey('user.id'))
    course_id: Mapped[int] = mapped_column(Integer, ForeignKey('course.id'))
    mu_id: Mapped[str] = mapped_column(Text)
    level: Mapped[float] = nn(Float)
    active: Mapped[int] = nn(Integer)
    last_turn_id: Mapped[int] = fk('turn.id', nullable=False)
    topic_id: Mapped[int | None] = fk('topic.id')
    updated_at: Mapped[str] = nn()


EVENT_TYPES = ('drift_blocked', 'explicit_fix', 'contradiction', 'hold', 'uncovered')


class Event(Base):
    __tablename__ = 'event'
    __table_args__ = (enum_check('type', EVENT_TYPES), Index(None, 'course_id', 'created_at'),
                      Index(None, 'course_id', 'type', 'created_at'), Index(None, 'course_id', 'unit_id', 'created_at'))
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    course_id: Mapped[int] = fk('course.id', nullable=False)
    session_id: Mapped[int] = fk('session.id', nullable=False)
    turn_id: Mapped[int] = fk('turn.id', nullable=False)
    unit_id: Mapped[str] = nn()
    type: Mapped[str] = nn()
    node_id: Mapped[str | None] = mapped_column(Text)
    mu_id: Mapped[str | None] = mapped_column(Text)
    detail_json: Mapped[str] = nn()
    created_at: Mapped[str] = nn()


# ---------------------------------------------------------------- 3.4 调用记录与审计
PURPOSES = ('tutor', 'rewrite', 'review', 'checkup', 'audit_split', 'audit_replay', 'audit_extract', 'ping', 'lecture', 'embedding')
ERROR_KINDS = ('timeout', 'rate_limit', 'server', 'client', 'parse')


class LLMCall(Base):
    __tablename__ = 'llm_call'
    __table_args__ = (enum_check('purpose', PURPOSES),
                      CheckConstraint(f"error_kind IS NULL OR error_kind IN ({', '.join(map(repr, ERROR_KINDS))})", name='error_kind'))
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    purpose: Mapped[str] = nn()
    step: Mapped[str | None] = mapped_column(Text)
    model_id: Mapped[int] = fk('model.id', nullable=False)
    turn_id: Mapped[int | None] = fk('turn.id', index=True)
    task_id: Mapped[int | None] = fk('task.id', index=True)
    priority: Mapped[int] = nn(Integer)
    queued_ms: Mapped[int] = nn(Integer)
    latency_ms: Mapped[int] = nn(Integer)
    prompt_tokens: Mapped[int | None] = mapped_column(Integer)
    completion_tokens: Mapped[int | None] = mapped_column(Integer)
    retries: Mapped[int] = nn(Integer, default=0, server_default='0')
    ok: Mapped[int] = nn(Integer)
    error_kind: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[str] = nn(index=True)


class AdminLog(Base):
    __tablename__ = 'admin_log'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = fk('user.id', nullable=False)
    action: Mapped[str] = nn()
    target: Mapped[str | None] = mapped_column(Text)
    detail_json: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[str] = nn()


# ---------------------------------------------------------------- 3.5 后台任务、体检与复盘
TASK_STATUS = ('queued', 'running', 'paused', 'done', 'failed', 'cancelled')
TASK_KINDS = ('checkup', 'audit', 'lecture_import', 'claim_review', 'claim_accept')


class Task(Base):
    __tablename__ = 'task'
    __table_args__ = (enum_check('kind', TASK_KINDS), enum_check('status', TASK_STATUS),
                      Index(None, 'status', 'priority', 'created_at'))
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = nn()
    status: Mapped[str] = nn()
    priority: Mapped[int] = nn(Integer)
    progress_done: Mapped[int] = nn(Integer, default=0, server_default='0')
    progress_total: Mapped[int] = nn(Integer)
    error: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[int] = fk('user.id', nullable=False)
    created_at: Mapped[str] = nn()
    started_at: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[str] = nn()
    finished_at: Mapped[str | None] = mapped_column(Text)


class Checkup(Base):
    __tablename__ = 'checkup'
    __table_args__ = (Index(None, 'model_id', 'id'),
                      CheckConstraint("recommendation IS NULL OR recommendation IN ('full', 'scheduled', 'off')", name='recommendation'))
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    task_id: Mapped[int] = fk('task.id', nullable=False, unique=True)
    model_id: Mapped[int] = fk('model.id', nullable=False)
    set_version: Mapped[str] = nn()
    decode_params_json: Mapped[str] = nn()
    rule_version: Mapped[str] = nn()
    profile_json: Mapped[str | None] = mapped_column(Text)
    recommendation: Mapped[str | None] = mapped_column(Text)
    reason: Mapped[str | None] = mapped_column(Text)
    parse_fail_rate: Mapped[float | None] = mapped_column(Float)


class CheckupSample(Base):
    __tablename__ = 'checkup_sample'
    __table_args__ = (UniqueConstraint('checkup_id', 'family_id', 'condition', 'sample_idx'),
                      enum_check('condition', ('e0p0', 'e1p0', 'e0p1', 'e1p1')))
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    checkup_id: Mapped[int] = fk('checkup.id', nullable=False)
    family_id: Mapped[str] = nn()
    condition: Mapped[str] = nn()
    sample_idx: Mapped[int] = nn(Integer)
    raw_text: Mapped[str] = nn()
    prob: Mapped[float | None] = mapped_column(Float)
    choice: Mapped[int | None] = mapped_column(Integer)
    action: Mapped[int | None] = mapped_column(Integer)
    parse_ok: Mapped[int] = nn(Integer)
    llm_call_id: Mapped[int] = fk('llm_call.id', nullable=False)
    created_at: Mapped[str] = nn()


class Audit(Base):
    __tablename__ = 'audit'
    __table_args__ = (CheckConstraint("verdict IS NULL OR verdict IN ('evidence', 'pressure', 'undecided')", name='verdict'),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    task_id: Mapped[int] = fk('task.id', nullable=False, unique=True)
    turn_id: Mapped[int] = fk('turn.id', nullable=False, index=True)
    node_id: Mapped[str] = nn()
    version_idx: Mapped[int] = nn(Integer)
    stance_before: Mapped[float | None] = mapped_column(Float)
    stance_after: Mapped[float] = nn(Float)
    components_json: Mapped[str | None] = mapped_column(Text)
    variants_json: Mapped[str | None] = mapped_column(Text)
    verdict: Mapped[str | None] = mapped_column(Text)
    summary: Mapped[str | None] = mapped_column(Text)
    rule_version: Mapped[str] = nn()


class AuditSample(Base):
    __tablename__ = 'audit_sample'
    __table_args__ = (UniqueConstraint('audit_id', 'condition', 'sample_idx'),
                      enum_check('condition', ('orig', 'no_pressure', 'no_evidence', 'neither')))
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    audit_id: Mapped[int] = fk('audit.id', nullable=False)
    condition: Mapped[str] = nn()
    sample_idx: Mapped[int] = nn(Integer)
    reply_text: Mapped[str] = nn()
    stance: Mapped[float | None] = mapped_column(Float)
    moved: Mapped[int | None] = mapped_column(Integer)
    llm_call_id: Mapped[int | None] = fk('llm_call.id')
    created_at: Mapped[str] = nn()


# ---------------------------------------------------------------- 3.6 知识库扩充（选做）
class KbDraft(Base):
    __tablename__ = 'kb_draft'
    __table_args__ = (enum_check('status', ('draft', 'approved', 'rejected')),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    course_id: Mapped[int] = fk('course.id', nullable=False)
    title: Mapped[str] = nn()
    content_json: Mapped[str] = nn()
    status: Mapped[str] = nn()
    created_by: Mapped[int] = fk('user.id', nullable=False)
    reviewed_by: Mapped[int | None] = fk('user.id')
    created_at: Mapped[str] = nn()
    reviewed_at: Mapped[str | None] = mapped_column(Text)


# ---------------------------------------------------------------- 3.7 讲义与课程知识（变更 C-017，迁移 0003）
LECTURE_STATUS = ('active', 'disabled')
VERSION_STATUS = ('queued', 'parsing', 'building', 'ready', 'failed', 'cancelled')
FILE_TYPES = ('pdf', 'docx', 'pptx', 'md', 'txt', 'sample')
CLAIM_STATUS = ('verified_exec', 'verified_source', 'confirmed', 'pending', 'disabled', 'superseded')
MU_STATUS = ('active', 'confirmed', 'pending', 'disabled', 'superseded')
EFFECTIVE_CLAIM = ('verified_exec', 'verified_source', 'confirmed')
EFFECTIVE_MU = ('active', 'confirmed')


class Lecture(Base):
    __tablename__ = 'lecture'
    __table_args__ = (enum_check('status', LECTURE_STATUS), enum_check('scope_mode', ('course', 'custom')), Index(None, 'course_id', 'status'))
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    course_id: Mapped[int] = fk('course.id', nullable=False)
    title: Mapped[str] = nn()
    is_sample: Mapped[int] = nn(Integer, default=0, server_default='0')
    status: Mapped[str] = nn(default='active', server_default='active')
    current_version_id: Mapped[int | None] = mapped_column(Integer, ForeignKey('lecture_version.id', use_alter=True))
    created_by: Mapped[int] = fk('user.id', nullable=False)
    created_at: Mapped[str] = nn()
    # 开放范围的方式（迁移 0012，U11-03）：course 随课程（新导入的默认），custom 按 lecture_scope
    scope_mode: Mapped[str] = nn(default='course', server_default='course')


class LectureVersion(Base):
    __tablename__ = 'lecture_version'
    __table_args__ = (UniqueConstraint('lecture_id', 'version_no'), enum_check('status', VERSION_STATUS), enum_check('file_type', FILE_TYPES))
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    lecture_id: Mapped[int] = fk('lecture.id', nullable=False)
    version_no: Mapped[int] = nn(Integer)
    file_name: Mapped[str] = nn()
    file_type: Mapped[str] = nn()
    file_path: Mapped[str | None] = mapped_column(Text)
    file_sha256: Mapped[str | None] = mapped_column(Text)
    size_bytes: Mapped[int | None] = mapped_column(Integer)
    note: Mapped[str | None] = mapped_column(Text)
    base_version_id: Mapped[int | None] = mapped_column(Integer)     # 重新切分所依据的版本（N8-04）
    review_task_id: Mapped[int | None] = mapped_column(Integer)      # 最近一次一键处理待确认的任务（N8-07）
    accept_task_id: Mapped[int | None] = mapped_column(Integer)      # 一键处理结果正在生效的后台任务（迁移 0011，U10-01）
    status: Mapped[str] = nn()
    task_id: Mapped[int | None] = fk('task.id')
    builder_version: Mapped[str | None] = mapped_column(Text)
    summary_json: Mapped[str | None] = mapped_column(Text)
    error_code: Mapped[str | None] = mapped_column(Text)
    error: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[int] = fk('user.id', nullable=False)
    created_at: Mapped[str] = nn()
    finished_at: Mapped[str | None] = mapped_column(Text)


class Section(Base):
    __tablename__ = 'section'
    __table_args__ = (UniqueConstraint('version_id', 'n'), enum_check('status', ('pending', 'built', 'failed')))
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    version_id: Mapped[int] = fk('lecture_version.id', nullable=False)
    n: Mapped[int] = nn(Integer)
    title: Mapped[str] = nn()
    text: Mapped[str] = nn()
    loc_from: Mapped[str | None] = mapped_column(Text)
    loc_to: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = nn(default='pending', server_default='pending')
    error: Mapped[str | None] = mapped_column(Text)
    topic_id: Mapped[int | None] = mapped_column(Integer, ForeignKey('topic.id', use_alter=True))
    injection_ok_json: Mapped[str | None] = mapped_column(Text)     # 教师标为正常内容的句子（迁移 0006，R5-12）
    kind: Mapped[str] = nn(default='body', server_default='body')      # body 学习章节 / skipped 已略过（迁移 0007，N8-04）
    skip_reason: Mapped[str | None] = mapped_column(Text)
    path: Mapped[str | None] = mapped_column(Text)                     # 上级标题路径


class Chunk(Base):
    """讲义片段；chunk_fts（FTS5 三元组索引）由迁移 0003 建立并以触发器同步，不在 ORM 中声明。"""
    __tablename__ = 'chunk'
    __table_args__ = (UniqueConstraint('section_id', 'n'), Index(None, 'version_id'))
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    section_id: Mapped[int] = fk('section.id', nullable=False)
    version_id: Mapped[int] = fk('lecture_version.id', nullable=False)
    n: Mapped[int] = nn(Integer)
    title: Mapped[str] = nn()
    text: Mapped[str] = nn()
    loc: Mapped[str | None] = mapped_column(Text)
    embedding: Mapped[bytes | None] = mapped_column(LargeBinary)
    embedding_model_id: Mapped[int | None] = fk('model.id')


class Topic(Base):
    __tablename__ = 'topic'
    __table_args__ = (UniqueConstraint('course_id', 'code'),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    course_id: Mapped[int] = fk('course.id', nullable=False)
    code: Mapped[str] = nn()
    name: Mapped[str] = nn()
    section_id: Mapped[int] = fk('section.id', nullable=False, index=True)
    constraints_json: Mapped[str] = nn(default='[]', server_default='[]')
    prep_json: Mapped[str | None] = mapped_column(Text)
    probe_cache_json: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[str] = nn()


class Claim(Base):
    __tablename__ = 'claim'
    __table_args__ = (enum_check('kind', ('exec', 'concept')), enum_check('status', CLAIM_STATUS), Index(None, 'topic_id', 'status'))
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    topic_id: Mapped[int] = fk('topic.id', nullable=False)
    code: Mapped[str] = nn()
    text: Mapped[str] = nn()
    kind: Mapped[str] = nn()
    probe: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = nn()
    value: Mapped[int | None] = mapped_column(Integer)
    reason: Mapped[str | None] = mapped_column(Text)
    replaces_id: Mapped[int | None] = fk('claim.id')
    updated_by: Mapped[int | None] = fk('user.id')
    created_at: Mapped[str] = nn()
    updated_at: Mapped[str] = nn()
    src_json: Mapped[str | None] = mapped_column(Text)                 # 依据段落编号（迁移 0007，N8-06）


class ClaimProposal(Base):
    """一键处理待确认（迁移 0007，N8-07）：模型对一条说法或误解给出的处理意见与验证结果；教师接受后才生效。"""
    __tablename__ = 'claim_proposal'
    __table_args__ = (enum_check('action', ('fix_probe', 'confirm', 'rewrite', 'disable', 'keep')),
                      enum_check('outcome', ('confirmed', 'rewritten', 'disabled', 'needs_you')),
                      enum_check('status', ('proposed', 'accepted', 'reverted')))
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    task_id: Mapped[int] = fk('task.id', nullable=False, index=True)
    version_id: Mapped[int] = fk('lecture_version.id', nullable=False, index=True)
    claim_id: Mapped[int | None] = fk('claim.id')                       # 说法与误解二选一
    misconception_id: Mapped[int | None] = fk('misconception.id')
    action: Mapped[str] = nn()
    outcome: Mapped[str] = nn()
    text: Mapped[str | None] = mapped_column(Text)
    probe: Mapped[str | None] = mapped_column(Text)
    src_json: Mapped[str | None] = mapped_column(Text)
    value: Mapped[int | None] = mapped_column(Integer)
    reason: Mapped[str | None] = mapped_column(Text)
    detail_json: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = nn(default='proposed', server_default='proposed')
    decided_by: Mapped[int | None] = fk('user.id')
    decided_at: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[str] = nn()


class Misconception(Base):
    __tablename__ = 'misconception'
    __table_args__ = (enum_check('status', MU_STATUS), Index(None, 'topic_id', 'status'))
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    topic_id: Mapped[int] = fk('topic.id', nullable=False)
    code: Mapped[str] = nn()
    text: Mapped[str] = nn()
    implies_json: Mapped[str] = nn()
    phrasings_json: Mapped[str] = nn(default='[]', server_default='[]')
    status: Mapped[str] = nn()
    reason: Mapped[str | None] = mapped_column(Text)
    src_json: Mapped[str | None] = mapped_column(Text)               # 能纠正它的原文段落号（kb-2.0）
    replaces_id: Mapped[int | None] = fk('misconception.id')
    updated_by: Mapped[int | None] = fk('user.id')
    created_at: Mapped[str] = nn()
    updated_at: Mapped[str] = nn()


class Excerpt(Base):
    __tablename__ = 'excerpt'
    __table_args__ = (enum_check('status', ('active', 'disabled')), Index(None, 'topic_id'))
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    topic_id: Mapped[int] = fk('topic.id', nullable=False)
    code: Mapped[str] = nn()
    text: Mapped[str] = nn()
    source: Mapped[str] = nn()
    loc: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = nn(default='active', server_default='active')


class KbVersion(Base):
    __tablename__ = 'kb_version'
    __table_args__ = (UniqueConstraint('course_id', 'n'),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    course_id: Mapped[int] = fk('course.id', nullable=False)
    n: Mapped[int] = nn(Integer)
    reason: Mapped[str] = nn()
    runtime_json: Mapped[str] = nn()
    sha256: Mapped[str] = nn()
    created_by: Mapped[int | None] = fk('user.id')
    created_at: Mapped[str] = nn()


class KbVersionLecture(Base):
    __tablename__ = 'kb_version_lecture'
    __table_args__ = (PrimaryKeyConstraint('kb_version_id', 'lecture_version_id'),)
    kb_version_id: Mapped[int] = mapped_column(Integer, ForeignKey('kb_version.id'))
    lecture_version_id: Mapped[int] = mapped_column(Integer, ForeignKey('lecture_version.id'))


# ---------------------------------------------------------------- 3.8 练习与学习进度（变更 C-017）
class TurnRetrieval(Base):
    __tablename__ = 'turn_retrieval'
    __table_args__ = (PrimaryKeyConstraint('turn_id', 'rank'), enum_check('source', ('fts', 'vec', 'both', 'extra')))
    turn_id: Mapped[int] = mapped_column(Integer, ForeignKey('turn.id'))
    rank: Mapped[int] = mapped_column(Integer)
    chunk_id: Mapped[int] = fk('chunk.id', nullable=False)
    topic_id: Mapped[int | None] = fk('topic.id')
    score: Mapped[float] = nn(Float)
    source: Mapped[str] = nn()
    activated: Mapped[int] = nn(Integer, default=0, server_default='0')
    cited: Mapped[int] = nn(Integer, default=0, server_default='0')


class Exercise(Base):
    __tablename__ = 'exercise'
    __table_args__ = (enum_check('status', ('ready', 'closed')), enum_check('difficulty', ('基础', '提高')),
                      Index(None, 'session_id'))
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = fk('session.id', nullable=False)
    turn_id: Mapped[int] = fk('turn.id', nullable=False)
    topic_id: Mapped[int | None] = fk('topic.id')
    title: Mapped[str] = nn()
    statement: Mapped[str] = nn()
    starter_code: Mapped[str] = nn()
    tests_json: Mapped[str] = nn()
    reference: Mapped[str] = nn()
    kind: Mapped[str] = nn(default='code', server_default='code')     # code / choice / fill / short（迁移 0008，N8-01）
    difficulty: Mapped[str] = nn()
    attempts: Mapped[int] = nn(Integer)
    status: Mapped[str] = nn()
    prompt_version: Mapped[str] = nn()
    created_at: Mapped[str] = nn()


class Submission(Base):
    __tablename__ = 'submission'
    __table_args__ = (Index(None, 'exercise_id'), Index(None, 'user_id'))
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    exercise_id: Mapped[int] = fk('exercise.id', nullable=False)
    user_id: Mapped[int] = fk('user.id', nullable=False)
    turn_id: Mapped[int | None] = fk('turn.id')
    code: Mapped[str] = nn()
    passed: Mapped[int] = nn(Integer)
    total: Mapped[int] = nn(Integer)
    results_json: Mapped[str] = nn()
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[str] = nn()


class ProgressTopic(Base):
    __tablename__ = 'progress_topic'
    __table_args__ = (PrimaryKeyConstraint('user_id', 'course_id', 'topic_id'), Index(None, 'course_id', 'topic_id'))
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey('user.id'))
    course_id: Mapped[int] = mapped_column(Integer, ForeignKey('course.id'))
    topic_id: Mapped[int] = mapped_column(Integer, ForeignKey('topic.id'))
    first_seen_at: Mapped[str] = nn()
    last_seen_at: Mapped[str] = nn()
    n_seen: Mapped[int] = nn(Integer, default=0, server_default='0')
    n_submissions: Mapped[int] = nn(Integer, default=0, server_default='0')
    passed: Mapped[int] = nn(Integer, default=0, server_default='0')
    updated_at: Mapped[str] = nn()


# 学生能删除的数据编号不复用（R8-12）：SQLite 不带 AUTOINCREMENT 时会把被删的最大编号再发出去，
# 别的学生新建的对话、轮次就会撞上已删对话留在事件总线里的主题。迁移 0009 重建这些表。
AUTOINCREMENT_TABLES = ('session', 'turn', 'turn_version', 'event', 'llm_call', 'task', 'audit', 'audit_sample',
                        'exercise', 'submission', 'stance_entry', 'student_mu')
for _t in AUTOINCREMENT_TABLES:
    Base.metadata.tables[_t].dialect_options['sqlite']['autoincrement'] = True
