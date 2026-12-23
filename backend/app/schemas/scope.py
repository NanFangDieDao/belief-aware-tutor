"""班级与学习范围（第 8 轮 N8-05；第 11 轮 U11-03）。"""
from typing import Literal

from pydantic import BaseModel, Field


class GroupIn(BaseModel):
    name: str = Field(min_length=1, max_length=40)


class GroupPatch(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=40)
    add: list[int] = Field(default_factory=list, max_length=500)
    remove: list[int] = Field(default_factory=list, max_length=500)


class GroupRef(BaseModel):
    id: int
    name: str


class GroupRow(BaseModel):
    id: int
    name: str
    members: list[int]
    courses: list[GroupRef] = []         # 开放给这个班级的课程（未归档的）


class StudentRef(BaseModel):
    id: int
    login_name: str


class GroupsOut(BaseModel):
    groups: list[GroupRow]
    students: list[StudentRef]


class ScopeIn(BaseModel):
    mode: Literal['course', 'custom'] = 'custom'    # 讲义用：随课程 / 自定（U11-03）；课程开放范围忽略
    all: bool = False
    groups: list[int] = Field(default_factory=list, max_length=200)
    users: list[int] = Field(default_factory=list, max_length=1000)


class CourseRef(BaseModel):
    label: str                           # 课程现在开放给谁：全体学生 / 2 个班级 / 不开放
    closed: bool


class ScopeOut(BaseModel):
    mode: Literal['course', 'custom'] = 'custom'
    all: bool
    groups: list[GroupRef]
    users: list[StudentRef]
    closed: bool = False
    course: CourseRef | None = None


class CourseScopeOut(BaseModel):
    all: bool
    groups: list[GroupRef]
    users: list[StudentRef]
    closed: bool
    students: int                        # 开放范围算出的学生数
