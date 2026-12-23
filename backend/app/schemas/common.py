"""通用请求与响应模型（DOC-05 2、3.1、4.1）。"""
from typing import Literal

from pydantic import BaseModel, Field


class UserOut(BaseModel):
    id: int
    login_name: str
    display_name: str
    role: Literal['student', 'teacher']
    is_admin: bool = False          # 系统管理教师（ADV-03）


class CourseOut(BaseModel):
    id: int
    name: str
    configured: bool = True         # 已保存过课程设置（导师模型等）；未保存时学生不能开始对话（U4-01）
    domain: str | None = None       # 课程领域（N8-01）：由第一份讲义推断，教师可改；还没确定时为空
    has_code: bool = True           # 课程里有没有可运行的 Python 代码；没有时学生端不显示代码面板和运行
    domain_auto: bool = False       # 领域还是推断出来的（教师没有改过）
    archived: bool = False          # 已归档（U9-06）：教师端课程列表收起；学生端不列出
    name_auto: bool = False         # 课程名是按讲义起的或还是占位名（U10-06）；教师改过名为 False
    ended: bool = False             # 学生：这门课已不开放，但他学过，只能看（U11-03）


class CourseCard(CourseOut):
    """课程页的卡片（U11-03）。"""
    lectures: int = 0               # 启用中的讲义数
    scope: str = '不开放'           # 开放给（摘要）：全体学生 / 2 个班级 / 不开放
    closed: bool = True
    students: int = 0               # 开放范围算出的学生数
    pending: int = 0                # 待确认条目（含误解）：启用中讲义的当前版本（U13-03）
    active_7d: int = 0              # 近 7 天来提问的学生数（去重）
    active_week: list[int] = Field(default_factory=lambda: [0] * 7)   # 近 7 天每天来提问的学生数，最后一个是今天
    updated_at: str = ''            # 最后更新：讲义版本、导师设置或课程本身最近的时间


class LoginIn(BaseModel):
    login_name: str = Field(min_length=1, max_length=20)
    invite_code: str = Field(min_length=1, max_length=20)


class MeOut(BaseModel):
    user: UserOut
    courses: list[CourseOut]


class HealthOut(BaseModel):
    status: Literal['ok', 'degraded']
    detail: dict | None = None


class InviteIn(BaseModel):
    role: Literal['student', 'teacher']
    count: int = Field(ge=1, le=200)
    batch: str = Field(min_length=1, max_length=40, pattern=r'^[\w\-]+$')
    expires_at: str | None = Field(default=None, pattern=r'^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$')
    group_id: int | None = None                                    # 学生邀请码：放进已有的班级（N8-05）
    group: str | None = Field(default=None, min_length=1, max_length=40)   # 或新建这个班级；都不给时新建与批次同名的班级


class InviteCode(BaseModel):
    login_name: str
    invite_code: str


class InviteCreated(BaseModel):
    batch: str
    items: list[InviteCode]


class InviteRow(BaseModel):
    login_name: str
    role: str
    course_id: int | None
    disabled: bool
    expires_at: str | None
    last_login_at: str | None


class BatchRow(BaseModel):
    batch: str
    role: str
    count: int
    active: int                      # 仍有效的账号数
    created_at: str
    group: str | None = None         # 学生批次所在的班级（U11-03）
    expires_at: str | None = None    # 有效期（U13-04）：批内最晚的到期时间，不限期为空
    logged_in: int = 0               # 登录过的账号数（U13-04）


class InviteBatch(BaseModel):
    batch: str
    items: list[InviteRow]


class CourseIn(BaseModel):
    name: str = Field('', max_length=60)       # 可不填：先叫“新课程”，第一份讲义整理完按讲义起名（W10-06）
    with_sample: bool = False                  # 启用示例讲义（FR-LEC-08，U4-02；默认不启用）
    copy_config_from: int | None = None        # 沿用这门课程当前的设置作为新课程的 v1（U4-01）


class CourseRename(BaseModel):
    """修改课程（U4-11；N8-01 加课程领域与有没有代码）：只改给出的字段。"""
    name: str | None = Field(default=None, min_length=1, max_length=60)
    domain: str | None = Field(default=None, min_length=1, max_length=12)
    has_code: bool | None = None
    auto_name: bool = False         # 按讲义重新起名（U10-06）；与 name 同时给时以 name 为准
    archived: bool | None = None    # 归档或恢复（U9-06）


class CourseCreated(BaseModel):
    id: int
    name: str
    created_at: str
    configured: bool = False
    with_sample: bool = False


class TeacherRow(BaseModel):
    id: int
    login_name: str
    display_name: str
    joined_at: str
    disabled: bool
    last_login_at: str | None


class CourseName(BaseModel):
    id: int
    name: str
    archived: bool = False           # 已归档（W12-04：任教课程数不算它，弹出列表放最后）


class TeacherAccount(BaseModel):
    """设置 › 教师账号（U11-03）。"""
    id: int
    login_name: str
    display_name: str
    disabled: bool
    last_login_at: str | None
    admin: bool                      # 系统管理教师
    batch: str | None
    courses: list[CourseName]        # 任教的课程


class TeacherAdd(BaseModel):
    user_id: int


class RevokeOut(BaseModel):
    batch: str
    revoked: int
