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
import os
import re
import secrets
import threading
import time

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from sqlalchemy import func, select, update

from algorithms.agent import domain as D
from app.core.clock import after, parse, utcnow
from app.core.errors import AppError
from app.db.models import AdminLog, AuthSession, Course, CourseConfig, CourseGroup, CourseGroupMember, CourseMember, Invite, User

ALPHABET = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789'
PREFIX = {'student': ('S', 3), 'teacher': ('T', 2)}
# 登录失败减速（ADV-05、R2-05）：正确的邀请码任何时候都能登录，不因别人（包括同一出口地址的同学）的失败被拒。
# 失败按“来源地址 + 账号”计数，第 n 次（n ≥ FREE_FAILS + 1）失败后要等 2ⁿ 秒（封顶 WAIT_CAP 秒），等待期间输错的
# 返回 E_AUTH_LOCKED 并给出剩余秒数；同一来源 WINDOW_S 内失败满 IP_MAX_FAILS 次后，该来源每次输错都要等 WAIT_CAP 秒。
# 等待只拦输错的尝试：每次尝试都先核对邀请码（argon2，单次约几十毫秒），邀请码约 8.5×10¹¹ 种，逐个猜不现实。
# 计数从第一次失败起 WINDOW_S 秒后清零；计数表有容量上限，过期的条目随时清掉，不会因为乱填账号名无限增长。
FREE_FAILS, WAIT_CAP, WINDOW_S = 2, 60, 600
IP_MAX_FAILS, MAX_ENTRIES = 50, 20000
# 核对的开销（R3-01）：argon2 每次约 64 MB、几十毫秒。全系统同时核对至多 VERIFY_SLOTS 个，其余排队至多 VERIFY_QUEUE_S 秒；
# 同一来源同时只核对 1 个，排队的至多 SOURCE_QUEUE 个、各等至多 SOURCE_WAIT_S 秒（全班同时登录时依次核对，
# 几十人约两三秒），再多的直接返回 E_AUTH_LOCKED 并请 1 秒后再试。这样一个来源至多占用少量线程，内存有上限。
VERIFY_SLOTS = max(1, min(4, os.cpu_count() or 1))
VERIFY_QUEUE_S, SOURCE_QUEUE, SOURCE_WAIT_S = 5.0, 8, 3.0
BATCH_RE = re.compile(r'^[\w\-]{1,40}$')


NEW_COURSE_NAME = '新课程'                  # 新建课程没填名字时的占位名（W10-06）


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
        self._slots = threading.BoundedSemaphore(VERIFY_SLOTS)
        self._sources: dict[str, list] = {}         # 来源 → [锁, 正在核对或排队的个数]
        self.clock = clock
        self._fails: dict[str, tuple[int, float]] = {}
        self._lock = threading.Lock()

    # ---------------------------------------------------------------- 登录
    def _prune(self, now):
        room = MAX_ENTRIES - 2                                     # 每次失败最多新增两条（账号一条、来源一条）
        if len(self._fails) <= room:
            return
        for k in [k for k, (_n, first, until) in self._fails.items() if max(first + WINDOW_S, until) <= now]:
            del self._fails[k]
        while len(self._fails) > room:                             # 仍然太多：丢掉最久没动的
            del self._fails[next(iter(self._fails))]

    def _entry(self, key, now):
        e = self._fails.get(key)
        if e is not None and now - e[1] > WINDOW_S and now >= e[2]:
            del self._fails[key]
            return None
        return e

    def _wait(self, ip, login, now):
        """这次尝试之前还要等的秒数（取账号与来源两者中较长的）。"""
        return max([e[2] - now for e in (self._entry((ip, login), now), self._entry(('ip', ip), now)) if e] + [0.0])

    def _bump(self, key, now, wait_of):
        e = self._fails.pop(key, None) or (0, now, 0.0)
        n = e[0] + 1
        w = wait_of(n)
        self._fails[key] = (n, e[1], max(e[2], now + w) if w else e[2])

    def _fail(self, login, ip):
        with self._lock:
            now = self.clock()
            self._prune(now)
            waiting = self._wait(ip, login, now) > 0
            self._bump((ip, login), now, lambda n: min(WAIT_CAP, 2 ** n) if n > FREE_FAILS else 0)
            self._bump(('ip', ip), now, lambda n: WAIT_CAP if n >= IP_MAX_FAILS else 0)
            wait = self._wait(ip, login, now)
        if waiting or wait > 0:
            secs = max(1, int(wait + 0.999))
            raise AppError('E_AUTH_LOCKED', f'输错次数较多，{secs} 秒后再试', {'retry_after': secs})
        raise AppError('E_AUTH_INVALID')

    def _verify(self, secret_hash, code, ip):
        """限并发地核对邀请码（R3-01）。"""
        busy = AppError('E_AUTH_LOCKED', '登录的人较多，1 秒后再试', {'retry_after': 1})
        with self._lock:
            src = self._sources.setdefault(ip, [threading.Lock(), 0])
            if src[1] >= SOURCE_QUEUE:
                raise busy
            src[1] += 1
        try:
            if not src[0].acquire(timeout=SOURCE_WAIT_S):
                raise busy
            try:
                if not self._slots.acquire(timeout=VERIFY_QUEUE_S):
                    raise busy
                try:
                    return self.ph.verify(secret_hash, code)
                except (VerificationError, InvalidHashError):
                    return False
                finally:
                    self._slots.release()
            finally:
                src[0].release()
        finally:
            with self._lock:
                src[1] -= 1
                if src[1] == 0 and self._sources.get(ip) is src:
                    del self._sources[ip]

    def login(self, login_name: str, invite_code: str, ip: str = '') -> tuple[str, Principal]:
        login = (login_name or '').strip().upper()
        with self.db.tx() as s:                     # 先取出要核对的内容；核对在事务外做，排队时不占数据库
            user = s.scalar(select(User).where(User.login_name == login))
            secret = None
            if user is not None and not user.disabled:
                inv = s.scalar(select(Invite).where(Invite.user_id == user.id))
                expired = inv is not None and inv.expires_at is not None and inv.expires_at <= utcnow()
                secret = None if expired else (user.id, user.secret_hash)
        ok = secret is not None and self._verify(secret[1], normalize_code(invite_code), ip)
        if not ok:
            self._fail(login, ip)
        with self.db.tx() as s:
            user = s.get(User, secret[0])
            if user is None or user.disabled or user.secret_hash != secret[1]:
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
            q = select(Course).where(Course.id.in_(principal.course_ids))
            if principal.role != 'teacher':                  # 归档的课程不再列给学生（U9-06）
                q = q.where(Course.archived == 0)
            rows = s.scalars(q.order_by(Course.id)).all()
            done = set(s.scalars(select(CourseConfig.course_id).where(CourseConfig.course_id.in_([c.id for c in rows]))).all())
            return [{'id': c.id, 'name': c.name, 'configured': c.id in done, **course_domain(c)} for c in rows]

    def rename_course(self, teacher: Principal, cid: int, name: str | None = None, domain: str | None = None,
                      has_code: bool | None = None, archived: bool | None = None) -> dict:
        """修改课程名（U4-11）、课程领域与有没有代码（N8-01），本课程教师可改。改过领域后不再由讲义推断。"""
        self.require_teacher(teacher, cid)
        if name is not None:
            name = name.strip()
            if not 1 <= len(name) <= 60:
                raise AppError('E_VALIDATION', detail={'fields': ['name']})
        if domain is not None:
            domain = D.clean_name(domain)
            if not domain:
                raise AppError('E_VALIDATION', detail={'fields': ['domain']})
        with self.db.tx() as s:
            c = s.get(Course, cid)
            if c is None:
                raise AppError('E_NOT_FOUND')
            before = {'name': c.name, 'domain': c.domain, 'has_code': bool(c.has_code)}
            if name is not None:
                c.name, c.name_auto = name, 0                 # 教师起的名字不再按讲义改（U10-06）
            if domain is not None:
                c.domain, c.domain_auto = domain, 0
            if has_code is not None:
                c.has_code, c.domain_auto = int(has_code), 0
            if archived is not None and int(archived) != c.archived:
                c.archived = int(archived)
                s.add(AdminLog(user_id=teacher.id, action='course.archive' if archived else 'course.restore', target=f'course:{cid}',
                               detail_json=json.dumps({'name': c.name}, ensure_ascii=False), created_at=utcnow()))
            after = {'name': c.name, 'domain': c.domain, 'has_code': bool(c.has_code)}
            changed = {k: {'from': before[k], 'to': after[k]} for k in before if before[k] != after[k]}
            if changed:
                action = 'course.rename' if set(changed) == {'name'} else 'course.update'
                s.add(AdminLog(user_id=teacher.id, action=action, target=f'course:{cid}',
                               detail_json=json.dumps(changed if action == 'course.update' else changed['name'], ensure_ascii=False),
                               created_at=utcnow()))
            return {'id': c.id, 'name': c.name, **course_domain(c)}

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
                       expires_at: str | None = None, group_id: int | None = None, group: str | None = None) -> list[dict]:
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
            gid = self._invite_group(s, course_id, group_id, group or batch) if role == 'student' else None
            out = [self.create_user(s, role, course_id, batch, teacher.id, expires_at) for _ in range(count)]
            if gid is not None:                                   # 新学生进入所选班级（N8-05）
                ids = s.scalars(select(User.id).where(User.login_name.in_([login for login, _c in out]))).all()
                s.add_all(CourseGroupMember(group_id=gid, user_id=u) for u in ids)
            s.add(AdminLog(user_id=teacher.id, action='invite.create', target=batch,
                           detail_json=json.dumps({'role': role, 'course_id': course_id, 'count': count}), created_at=utcnow()))
        return [{'login_name': login, 'invite_code': code} for login, code in out]

    @staticmethod
    def _invite_group(s, course_id, group_id, name) -> int:
        if group_id is not None:
            g = s.get(CourseGroup, group_id)
            if g is None or g.course_id != course_id:
                raise AppError('E_VALIDATION', detail={'fields': ['group_id']})
            return g.id
        g = s.scalar(select(CourseGroup).where(CourseGroup.course_id == course_id, CourseGroup.name == name.strip()))
        if g is None:
            g = CourseGroup(course_id=course_id, name=name.strip()[:40], created_at=utcnow())
            s.add(g)
            s.flush()
        return g.id

    def _batch_rows(self, s, course_id, batch):
        return s.execute(select(User, Invite).join(Invite, Invite.user_id == User.id)
                         .where(Invite.batch == batch, Invite.course_id == course_id).order_by(User.login_name)).all()

    def batches(self, teacher: Principal, course_id: int) -> list[dict]:
        """本课程的邀请批次（U9-07）：批次名、角色、账号数、仍有效的数目、生成时间，新的在前。评估批次不列。"""
        self.require_teacher(teacher, course_id)
        with self.db.tx() as s:
            members = set(s.scalars(select(CourseMember.user_id).where(CourseMember.course_id == course_id)))
            out: dict[str, dict] = {}
            for u, inv in s.execute(select(User, Invite).join(Invite, Invite.user_id == User.id)
                                    .where(Invite.course_id == course_id, ~Invite.batch.startswith('eval:'))):
                b = out.setdefault(inv.batch, {'batch': inv.batch, 'role': u.role, 'count': 0, 'active': 0, 'created_at': inv.created_at, 'last': 0})
                b['count'] += 1
                b['active'] += int(not u.disabled and u.id in members)
                b['created_at'], b['last'] = max(b['created_at'], inv.created_at), max(b['last'], inv.id)
            return [{k: v for k, v in b.items() if k != 'last'} for b in sorted(out.values(), key=lambda x: x['last'], reverse=True)]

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
        """新建课程，创建者成为该课程的教师。示例讲义与沿用设置由接口层按请求处理（U4-01、U4-02）。"""
        if teacher.role != 'teacher':
            raise AppError('E_FORBIDDEN')
        name = (name or '').strip()
        if len(name) > 60:
            raise AppError('E_VALIDATION', detail={'fields': ['name']})
        auto = 0 if name else 1                     # 没填课程名：先叫“新课程”，第一份讲义整理完按讲义起名（W10-06）
        name = name or NEW_COURSE_NAME
        now = utcnow()
        with self.db.tx() as s:
            c = Course(name=name, unit_ids_json=json.dumps(unit_ids), created_at=now, has_code=0,   # 学科与有无代码待第一份讲义推断（U9-01）
                       name_auto=auto)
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


def course_domain(c: Course) -> dict:
    return {'domain': c.domain or None, 'has_code': bool(c.has_code), 'domain_auto': bool(c.domain_auto), 'archived': bool(c.archived),
            'name_auto': bool(c.name_auto)}
