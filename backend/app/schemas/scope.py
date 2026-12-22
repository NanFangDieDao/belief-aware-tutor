"""班级与学习范围（第 8 轮 N8-05；第 11 轮 U11-03）。"""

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
    all: bool = False
    groups: list[int] = Field(default_factory=list, max_length=200)
    users: list[int] = Field(default_factory=list, max_length=1000)


class CourseScopeOut(BaseModel):
    all: bool
    groups: list[GroupRef]
    users: list[StudentRef]
    closed: bool
    students: int                        # 开放范围算出的学生数
