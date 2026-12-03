"""学生端请求与响应模型（DOC-05 3.2、4.2–4.5）。学生视图不含判别、路由、初稿、问题等字段（ADR-012，TC-011）。"""
from pydantic import BaseModel, ConfigDict, Field


class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid')


class TaskOut(Strict):
    idx: int
    title: str
    prompt: str
    starter: str


class UnitOut(Strict):
    id: str
    title: str
    tasks: list[TaskOut]


class SessionIn(BaseModel):
    course_id: int
    unit_id: str = Field(min_length=1, max_length=8)


class Correction(Strict):
    present: bool
    old_quote: str | None


class CodeRun(Strict):
    ok: bool
    stdout: str
    stderr: str


class TurnView(Strict):
    turn_id: int
    seq: int
    status: str
    student_text: str
    code: str | None
    text: str | None
    feedback: int | None
    error_code: str | None
    correction: Correction
    code_runs: list[CodeRun]
    created_at: str
    finished_at: str | None


class SessionView(Strict):
    id: int
    course_id: int
    unit_id: str
    unit_title: str
    started_at: str
    last_active_at: str
    busy: bool
    turns: list[TurnView]


class SessionRow(Strict):
    id: int
    course_id: int
    unit_id: str
    unit_title: str
    n_turns: int
    started_at: str
    last_active_at: str


class SessionPage(Strict):
    items: list[SessionRow]
    total: int
    page: int
    size: int


class RunIn(BaseModel):
    code: str = Field(min_length=1, max_length=20000)


class RunOut(Strict):
    ok: bool
    stdout: str
    stderr: str
    elapsed_ms: int
    limited: str | None


class TurnIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    code: str | None = Field(default=None, max_length=20000)


class TurnAccepted(Strict):
    turn_id: int
    seq: int
    stream: str


class FeedbackIn(BaseModel):
    value: int = Field(ge=-1, le=1)
