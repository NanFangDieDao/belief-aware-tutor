"""账号与登录（DOC-04 5.1，FR-AUTH-01~05，ADR-017）。

- 邀请码 8 位，去掉易混字符（0/O、1/I/L），按 XXXX-XXXX 分组；以 Argon2id 哈希保存，明文只在生成时返回一次。
- 登录成功生成 32 字节随机令牌，数据库只存其 SHA-256 与过期时间；Cookie 只存令牌。有效期 12 小时，剩余不足一半时续期。
- 失败计数按账号保存在内存中，连续 5 次失败锁定 10 分钟。
- 账号为系统生成的匿名编号（S017、T02；1.x 的 A01 迁移后保留原名、角色改为教师），不收集真实姓名与学号（FR-AUTH-03）。
- 只有教师与学生两种角色；课程归属存于 course_member，一门课程可有多位权限相同的教师。
"""
import dataclasses
import hashlib
import json
import re
import secrets
import threading
import time

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from sqlalchemy import func, select, update

from app.core.clock import after, parse, utcnow
from app.core.errors import AppError
from app.db.models import AdminLog, AuthSession, Course, CourseMember, Invite, User

ALPHABET = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789'
PREFIX = {'student': ('S', 3), 'teacher': ('T', 2)}
MAX_FAILS, LOCK_S = 5, 600
# 登录失败按“来源地址 + 账号”计数（ADV-05）：别人在别处输错锁不住你；同一来源 10 分钟内输错过多则整个来源暂停登录。
# 计数表有容量上限，过期的条目随时清掉，不会因为乱填账号名无限增长。
IP_MAX_FAILS, MAX_ENTRIES = 50, 20000
BATCH_RE = re.compile(r'^[\w\-]{1,40}$')


@dataclasses.dataclass
class Principal:
    id: int
    login_name: str
    display_name: str
    role: str
    course_ids: list[int]
    token_hash: str = ''
    is_admin: bool = False      # 系统管理教师：最早建立的教师账号（init 建的那个），唯一能改模型登记的人（ADV-03）

    @property
    def short_role(self):
        return {'student': 'S', 'teacher': 'T'}[self.role]


def admin_teacher_id(s) -> int | None:
    """系统管理教师的账号编号：最早建立的教师（ADV-03）。"""
    return s.scalar(select(func.min(User.id)).where(User.role == 'teacher'))


def new_code() -> str:
    raw = ''.join(secrets.choice(ALPHABET) for _ in range(8))
    return f'{raw[:4]}-{raw[4:]}'


def normalize_code(code: str) -> str:
    raw = re.sub(r'[\s\-]', '', code or '').upper()
    return f'{raw[:4]}-{raw[4:]}' if len(raw) == 8 else raw


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class AuthService:
    def __init__(self, db, session_hours=12.0, clock=time.monotonic):
        self.db = db
        self.ttl_s = session_hours * 3600
        self.ph = PasswordHasher()
        self.clock = clock
        self._fails: dict[str, tuple[int, float]] = {}
        self._lock = threading.Lock()

    # ---------------------------------------------------------------- 登录
    def _prune(self, now):
        room = MAX_ENTRIES - 2                                     # 每次失败最多新增两条（账号一条、来源一条）
        if len(self._fails) <= room:
            return
        for k in [k for k, (_n, first, until) in self._fails.items() if max(first + LOCK_S, until) <= now]:
            del self._fails[k]
        while len(self._fails) > room:                             # 仍然太多：丢掉最久没动的
            del self._fails[next(iter(self._fails))]

    def _locked(self, key, now):
        n, first, until = self._fails.get(key, (0, 0.0, 0.0))
        if until and now < until:
            return True
        if (until and now >= until) or (first and now - first > LOCK_S):
            self._fails.pop(key, None)
        return False

    def _check_lock(self, login, ip):
        with self._lock:
            now = self.clock()
            if self._locked(('ip', ip), now) or self._locked((ip, login), now):
                raise AppError('E_AUTH_LOCKED')

    def _bump(self, key, limit, now):
        n, first, _ = self._fails.pop(key, (0, now, 0.0))
        n += 1
        self._fails[key] = (n, first, now + LOCK_S if n >= limit else 0.0)
        return n >= limit

    def _fail(self, login, ip):
        with self._lock:
            now = self.clock()
            self._prune(now)
            locked = self._bump((ip, login), MAX_FAILS, now)
            locked = self._bump(('ip', ip), IP_MAX_FAILS, now) or locked
            if locked:
                raise AppError('E_AUTH_LOCKED')
        raise AppError('E_AUTH_INVALID')

    def login(self, login_name: str, invite_code: str, ip: str = '') -> tuple[str, Principal]:
        login = (login_name or '').strip().upper()
        self._check_lock(login, ip)
        with self.db.tx() as s:
            user = s.scalar(select(User).where(User.login_name == login))
            ok = False
            if user is not None and not user.disabled:
                inv = s.scalar(select(Invite).where(Invite.user_id == user.id))
                expired = inv is not None and inv.expires_at is not None and inv.expires_at <= utcnow()
                try:
                    ok = not expired and self.ph.verify(user.secret_hash, normalize_code(invite_code))
                except (VerificationError, InvalidHashError):
                    ok = False
            if not ok:
                self._fail(login, ip)
            with self._lock:
                self._fails.pop((ip, login), None)
            token = secrets.token_urlsafe(32)
            now = utcnow()
            s.add(AuthSession(token_hash=token_hash(token), user_id=user.id, expires_at=after(self.ttl_s), created_at=now))
            user.last_login_at = now
            return token, self._principal(s, user, token_hash(token))

    def _principal(self, s, user, th=''):
        cids = s.scalars(select(CourseMember.course_id).where(CourseMember.user_id == user.id).order_by(CourseMember.course_id)).all()
        return Principal(user.id, user.login_name, user.display_name, user.role, list(cids), th,
                         user.role == 'teacher' and user.id == admin_teacher_id(s))

    def resolve(self, token: str | None) -> Principal:
        """由 Cookie 中的令牌得到当前用户；无效或过期抛 E_AUTH_REQUIRED。剩余有效期不足一半时滑动续期。"""
        if not token:
            raise AppError('E_AUTH_REQUIRED')
        th = token_hash(token)
        with self.db.tx() as s:
            row = s.scalar(select(AuthSession).where(AuthSession.token_hash == th, AuthSession.revoked == 0))
            now = utcnow()
            if row is None or row.expires_at <= now:
                raise AppError('E_AUTH_REQUIRED')
            user = s.get(User, row.user_id)
            if user is None or user.disabled:
                raise AppError('E_AUTH_REQUIRED')
            if (parse(row.expires_at).timestamp() - time.time()) < self.ttl_s / 2:
                row.expires_at = after(self.ttl_s)
            return self._principal(s, user, th)

    def logout(self, principal: Principal):
        with self.db.tx() as s:
            s.execute(update(AuthSession).where(AuthSession.token_hash == principal.token_hash).values(revoked=1))

    def courses(self, principal: Principal) -> list[dict]:
        with self.db.tx() as s:
            rows = s.scalars(select(Course).where(Course.id.in_(principal.course_ids)).order_by(Course.id)).all()
            return [{'id': c.id, 'name': c.name} for c in rows]

    # ---------------------------------------------------------------- 账号与邀请码
    def _next_logins(self, s, role, n):
        p, width = PREFIX[role]
        names = s.scalars(select(User.login_name).where(User.login_name.like(f'{p}%'))).all()
        start = max([int(x[1:]) for x in names if x[1:].isdigit()] + [0]) + 1
        return [f'{p}{i:0{width}d}' for i in range(start, start + n)]

    def create_user(self, s, role, course_id=None, batch='init', created_by=None, expires_at=None):
        """在事务 s 中新建一个账号及其邀请码；返回 (账号, 邀请码明文)。created_by 为空时（初始化）记为本人。"""
        login = self._next_logins(s, role, 1)[0]
        code = new_code()
        now = utcnow()
        u = User(login_name=login, display_name=login, role=role, secret_hash=self.ph.hash(code), created_at=now)
        s.add(u)
        s.flush()
        s.add(Invite(user_id=u.id, course_id=course_id, batch=batch, expires_at=expires_at,
                     created_by=created_by or u.id, created_at=now))
        if course_id is not None:
            s.add(CourseMember(course_id=course_id, user_id=u.id, role=role, created_at=now))
        return login, code

    def create_invites(self, teacher: Principal, course_id: int, role: str, count: int, batch: str,
                       expires_at: str | None = None) -> list[dict]:
        """教师为所在课程生成学生或教师邀请码（FR-AUTH-04）；教师邀请码使用后即为该课程的协作教师。"""
        self.require_teacher(teacher, course_id)
        if role not in PREFIX or not 1 <= count <= 200 or not BATCH_RE.match(batch or ''):
            raise AppError('E_VALIDATION', detail={'fields': ['role', 'count', 'batch']})
        if expires_at is not None and expires_at <= utcnow():                    # ADV-08：一出生就过期的邀请码没有意义
            raise AppError('E_VALIDATION', '有效期不能早于现在。', {'fields': ['expires_at']})
        with self.db.tx() as s:
            if s.get(Course, course_id) is None:
                raise AppError('E_NOT_FOUND')
            if s.scalar(select(func.count()).select_from(Invite).where(Invite.batch == batch)):
                raise AppError('E_VALIDATION', '批次名已存在。', {'fields': ['batch']})
            out = [self.create_user(s, role, course_id, batch, teacher.id, expires_at) for _ in range(count)]
            s.add(AdminLog(user_id=teacher.id, action='invite.create', target=batch,
                           detail_json=json.dumps({'role': role, 'course_id': course_id, 'count': count}), created_at=utcnow()))
        return [{'login_name': login, 'invite_code': code} for login, code in out]

    def _batch_rows(self, s, course_id, batch):
        return s.execute(select(User, Invite).join(Invite, Invite.user_id == User.id)
                         .where(Invite.batch == batch, Invite.course_id == course_id).order_by(User.login_name)).all()

    def list_batch(self, teacher: Principal, course_id: int, batch: str) -> list[dict]:
        self.require_teacher(teacher, course_id)
        with self.db.tx() as s:
            members = set(s.scalars(select(CourseMember.user_id).where(CourseMember.course_id == course_id)))
            return [{'login_name': u.login_name, 'role': u.role, 'course_id': inv.course_id,
                     'disabled': bool(u.disabled) or u.id not in members,
                     'expires_at': inv.expires_at, 'last_login_at': u.last_login_at}
                    for u, inv in self._batch_rows(s, course_id, batch)]

    def protected_teachers(self, s, course_id) -> set[int]:
        """不能被同课程教师停用的人：系统管理教师与该课程的首位教师（ADV-08）。"""
        first = s.scalar(select(CourseMember.user_id).where(CourseMember.course_id == course_id, CourseMember.role == 'teacher')
                         .order_by(CourseMember.created_at, CourseMember.user_id).limit(1))
        return {x for x in (admin_teacher_id(s), first) if x is not None}

    def revoke_batch(self, teacher: Principal, course_id: int, batch: str) -> int:
        """作废一批邀请码。停用只作用于本课程（ADV-08）：还在别的课程任教的教师只移出本课程，账号照常可用；
        只属于本课程的账号（学生，或只教这门课的教师）停用并注销登录。系统管理教师、本课程首位教师与本人不受影响。"""
        self.require_teacher(teacher, course_id)
        with self.db.tx() as s:
            rows = self._batch_rows(s, course_id, batch)
            if not rows:
                raise AppError('E_NOT_FOUND')
            keep = self.protected_teachers(s, course_id) | {teacher.id}
            ids = [u.id for u, _ in rows if u.id not in keep]
            other = set(s.scalars(select(CourseMember.user_id).where(CourseMember.user_id.in_(ids), CourseMember.course_id != course_id)))
            leave = [i for i in ids if i in other and s.get(User, i).role == 'teacher']
            off = [i for i in ids if i not in leave]
            if leave:
                s.execute(CourseMember.__table__.delete().where(CourseMember.course_id == course_id, CourseMember.user_id.in_(leave)))
            s.execute(update(User).where(User.id.in_(off)).values(disabled=1))
            s.execute(update(AuthSession).where(AuthSession.user_id.in_(off)).values(revoked=1))
            s.add(AdminLog(user_id=teacher.id, action='invite.revoke', target=batch,
                           detail_json=json.dumps({'course_id': course_id, 'n': len(ids), 'removed_from_course': len(leave),
                                                   'kept': len(rows) - len(ids)}), created_at=utcnow()))
            return len(ids)

    # ---------------------------------------------------------------- 课程与成员（FR-ADM-05、FR-AUTH-04）
    @staticmethod
    def require_teacher(p: Principal, course_id: int):
        """教师且是该课程成员；否则 E_FORBIDDEN。"""
        if p.role != 'teacher' or course_id not in p.course_ids:
            raise AppError('E_FORBIDDEN')

    def create_course(self, teacher: Principal, name: str, unit_ids: list[str]) -> dict:
        """新建课程，创建者成为该课程的教师；示例讲义（研究点二的 12 个单元）默认启用。"""
        if teacher.role != 'teacher':
            raise AppError('E_FORBIDDEN')
        name = (name or '').strip()
        if not 1 <= len(name) <= 60:
            raise AppError('E_VALIDATION', detail={'fields': ['name']})
        now = utcnow()
        with self.db.tx() as s:
            c = Course(name=name, unit_ids_json=json.dumps(unit_ids), created_at=now)
            s.add(c)
            s.flush()
            s.add(CourseMember(course_id=c.id, user_id=teacher.id, role='teacher', created_at=now))
            s.add(AdminLog(user_id=teacher.id, action='course.create', target=f'course:{c.id}',
                           detail_json=json.dumps({'course_id': c.id, 'name': name}, ensure_ascii=False), created_at=now))
            teacher.course_ids.append(c.id)
            return {'id': c.id, 'name': c.name, 'created_at': now}

    def teachers(self, p: Principal, course_id: int) -> list[dict]:
        self.require_teacher(p, course_id)
        with self.db.tx() as s:
            rows = s.execute(select(User, CourseMember.created_at).join(CourseMember, CourseMember.user_id == User.id)
                             .where(CourseMember.course_id == course_id, CourseMember.role == 'teacher')
                             .order_by(CourseMember.created_at, User.id)).all()
            return [{'id': u.id, 'login_name': u.login_name, 'display_name': u.display_name, 'joined_at': at,
                     'disabled': bool(u.disabled), 'last_login_at': u.last_login_at} for u, at in rows]
