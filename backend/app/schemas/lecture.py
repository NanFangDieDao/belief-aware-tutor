"""讲义与课程知识接口的请求与响应模型（DOC-05 3.4、4.15–4.17，变更 C-017）。"""
from typing import Literal

from pydantic import BaseModel, Field


class UploadOut(BaseModel):
    lecture_id: int
    version_id: int
    task_id: int
    stream: str


class TaskBrief(BaseModel):
    id: int
    status: str
    done: int
    total: int
    retry: bool = False                # 再处理一次（只处理没处理成的条目），上一次的意见照常显示


class VersionOut(BaseModel):
    id: int
    version_no: int
    file_name: str
    file_type: str
    size_bytes: int | None = None
    note: str | None = None
    status: str
    error_code: str | None = None
    error: str | None = None
    summary: dict | None = None
    task: TaskBrief | None = None
    queue_ahead: int | None = None     # 排队中时前面还有几份（含正在整理的，U9-11）
    created_at: str
    finished_at: str | None = None
    stream: str


class TopicBrief(BaseModel):
    id: int
    code: str
    name: str


class SectionRow(BaseModel):
    id: int
    n: int
    title: str
    status: str
    error: str | None = None
    loc_from: str | None = None
    loc_to: str | None = None
    kind: str = 'body'
    skip_reason: str | None = None
    path: str | None = None
    size: int = 0
    topic: TopicBrief | None = None
    claims: int
    effective: int
    pending: int


class ScopeRef(BaseModel):
    id: int
    name: str


class ScopeUser(BaseModel):
    id: int
    login_name: str


class CourseScopeRef(BaseModel):
    label: str                    # 课程现在开放给谁：全体学生 / 2 个班级 / 不开放
    closed: bool


class LectureScopeOut(BaseModel):
    """讲义开放给谁（N8-05）：mode 为 course 时随课程（U11-03），为 custom 时按 all / groups / users，都空就是不开放。"""
    mode: Literal['course', 'custom'] = 'course'
    all: bool = False
    groups: list[ScopeRef] = []
    users: list[ScopeUser] = []
    closed: bool = False          # 自定范围里一项都没选
    course: CourseScopeRef | None = None


class LectureOut(BaseModel):
    id: int
    title: str
    is_sample: bool
    status: str
    created_at: str
    scope: LectureScopeOut = LectureScopeOut()
    current: VersionOut | None = None
    latest: VersionOut | None = None


class LectureDetail(LectureOut):
    versions: list[VersionOut]
    sections: list[SectionRow]


class LecturePatch(BaseModel):
    title: str | None = Field(None, max_length=80)
    status: Literal['active', 'disabled'] | None = None


class Ref(BaseModel):
    id: int
    title: str


class ChunkRow(BaseModel):
    id: int
    n: int
    text: str
    loc: str | None = None
    has_embedding: bool


class SectionOut(BaseModel):
    id: int
    n: int
    title: str
    text: str
    status: str
    error: str | None = None
    loc_from: str | None = None
    loc_to: str | None = None
    kind: str = 'body'
    skip_reason: str | None = None
    path: str | None = None
    paragraphs: list[str] = []
    lecture: Ref
    version: dict
    topic_id: int | None = None
    chunks: list[ChunkRow]


class ChunkOut(BaseModel):
    id: int
    text: str
    loc: str | None = None
    section: dict
    lecture: Ref
    topic_id: int | None = None


class TopicRow(BaseModel):
    id: int
    code: str
    name: str
    lecture: dict
    section: dict
    claims: int
    effective: int
    pending_claims: int
    misconceptions: int
    pending_misconceptions: int


class ClaimOut(BaseModel):
    id: int
    code: str
    text: str
    kind: Literal['exec', 'concept']
    probe: str | None = None
    status: str
    value: int | None = None
    reason: str | None = None
    negation: str | None = None
    evidence: dict | None = None
    src: list[int] = []                      # 依据段落号（kb-2.0）
    updated_at: str


class MisconceptionOut(BaseModel):
    id: int
    code: str
    text: str
    implies: dict[str, int]
    phrasings: list[str]
    status: str
    reason: str | None = None
    src: list[int] = []


class ExcerptOut(BaseModel):
    id: int
    code: str
    text: str
    source: str
    loc: str | None = None
    status: str


class TopicOut(BaseModel):
    id: int
    code: str
    name: str
    lecture: dict
    section: dict
    version: dict
    claims: list[ClaimOut]
    relations: list[dict]
    dropped_relations: list[dict]
    misconceptions: list[MisconceptionOut]
    excerpts: list[ExcerptOut]
    new_id: int | None = None


class ClaimPatch(BaseModel):
    action: Literal['confirm', 'disable', 'edit']
    text: str | None = Field(None, max_length=300)
    probe: str | None = Field(None, max_length=4000)


class MisconceptionPatch(BaseModel):
    action: Literal['confirm', 'disable', 'edit']
    text: str | None = Field(None, max_length=300)
    implies: dict[str, int] | None = None
    phrasings: list[str] | None = Field(None, max_length=5)


class ExcerptPatch(BaseModel):
    action: Literal['confirm', 'enable', 'disable', 'edit']
    text: str | None = Field(None, max_length=2000)


class RetryOut(BaseModel):
    task_id: int
    stream: str


class LayoutOp(BaseModel):
    """讲义页调整切分（N8-04）：改标题、略过、恢复、与下一节合并、在第 at 段之前拆开（at 从 2 起）。"""
    op: Literal['rename', 'skip', 'restore', 'merge', 'split']
    n: int = Field(ge=1)
    title: str | None = Field(default=None, min_length=1, max_length=120)
    at: int | None = Field(default=None, ge=2)


class LayoutIn(BaseModel):
    ops: list[LayoutOp] = Field(min_length=1, max_length=50)


class InjectionOk(BaseModel):
    """把识别为“像是写给 AI 的话”的一句标为正常讲义内容（R5-12）。"""
    sentence: str = Field(min_length=1, max_length=500)


class KbVersionRow(BaseModel):
    n: int
    id: int
    reason: str
    sha256: str
    created_at: str
    created_by: str | None = None
    topics: int
    claims: int
    misconceptions: int


class SearchHit(BaseModel):
    chunk_id: int
    text: str
    lecture: str
    lecture_id: int
    section: str
    section_n: int
    page: str | None = None
    topic_id: int | None = None
    score: float
    source: str


# ---------------------------------------------------------------- 一键处理待确认（第 8 轮 N8-07）
class SourcePara(BaseModel):
    n: int
    text: str


class ReviewItem(BaseModel):
    id: int
    claim_id: int                       # 说法或误解的编号，见 kind
    kind: str = 'claim'                 # claim / misconception
    code: str
    topic_id: int
    topic: str
    before: str
    before_probe: str | None = None
    action: str
    outcome: str
    text: str | None = None
    probe: str | None = None
    reason: str | None = None
    why: str | None = None
    status: str
    to_status: str | None = None
    stale: bool = False
    fallback: bool = False             # 没能确认、先停用的（U10-01），可整组恢复
    restored: bool = False             # 先停用之后已恢复
    current_id: int | None = None      # 生效后这一条现在的编号（改写会生成新的一条），用来接着修改
    source: list[SourcePara] = []     # 依据原文：意见引用的段落，没有时为条目原来的依据段落（R8-05）
    hold: str | None = None            # retry：这次没处理成，可以再处理一次；suspect：讲义这里可能写错了（R11-02、R11-03）
    fail: dict | None = None           # 没处理成的原因 {step, kind: call/format/missing/error, tries}
    choice: str | None = None          # suspect 的条目教师选了什么：lecture / suggested / disable


class ReviewTask(BaseModel):
    """一键处理进行中 done/total 是已处理的条数与待确认总数；结束后是知识点数（U10-01）。接受的进度同样按条数。"""
    id: int
    status: str
    done: int
    total: int


class ReviewOut(BaseModel):
    version_id: int
    pending: int
    counts: dict[str, int]
    items: list[ReviewItem]
    task: ReviewTask | None = None
    accept: ReviewTask | None = None   # 接受后分批生效的进度（U10-01）：done/total 是条数
    accepted: bool = False


class ReviewAccept(BaseModel):
    exclude: list[int] = Field(default_factory=list, max_length=2000)


class ReviewDecide(BaseModel):
    choice: str = Field(pattern='^(lecture|suggested|disable)$')   # 按讲义 / 按建议改 / 停用（R11-03）
