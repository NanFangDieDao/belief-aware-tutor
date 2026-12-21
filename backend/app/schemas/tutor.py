"""学生端请求与响应模型（DOC-05 3.2、4.13、4.14，变更 C-017）。学生视图不含判别、规划、路由、初稿、问题、隐藏测试与
参考解答等字段（ADR-012，TC-011）。"""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid')


class Correction(Strict):
    present: bool
    old_quote: str | None
    prior: bool = True          # 此前导师已有说法；首轮的更正不说“之前的说法”（U4-10）


class CodeRun(Strict):
    ok: bool
    stdout: str
    stderr: str


class Citation(Strict):
    n: int
    chunk_id: int
    lecture: str
    section: str
    page: str | None = None


class Best(Strict):
    passed: int
    total: int
    submissions: int


class ChoiceOption(Strict):
    key: str
    text: str


class Reveal(Strict):
    """揭晓后的答案（R16-11）：正确选项、学生所选、讲解；sentence 是结果区的一句话。"""
    answer: str
    picked: str = ''
    explain: str = ''
    sentence: str = ''


class ExerciseView(Strict):
    id: int
    title: str
    statement: str
    starter_code: str
    difficulty: str
    status: str
    best: Best | None = None
    kind: Literal['code', 'choice', 'judge', 'fill', 'short'] = 'code'       # 非编程练习（N8-01）；判断题（R16-01）
    options: list[ChoiceOption] | None = None                       # 选择题的选项；判断题为“对”“错”两项（T / F）
    blanks: int | None = None                                       # 填空题的空数
    reveal: Reveal | None = None                                    # 判断题交一次、选择题答对或交满两次后揭晓（R16-11）


class FailedTest(Strict):
    name: str
    hint: str


class SubmissionView(Strict):
    exercise_id: int
    passed: int
    total: int
    failed: list[FailedTest]
    error: str | None
    not_run: bool = False       # 代码没能运行（语法错误、导入失败），不列测试提示（U4-07）
    kind: str = 'code'          # 练习类型：code / choice / judge / fill / short（N8-01、R16-01）
    title: str = ''             # 练习名，提交记录里显示（R16-05；更早的提交为空）


class Offer(Strict):
    """练题入口（N8-00）：导师认为这一轮讲完适合练一道时，在回复下面给出的节。"""
    section_id: int
    title: str


class ExerciseRetry(Strict):
    """这一轮要出的题没出成（W10-04）：学生端在回复下写“这次没出成题”，“再试一次”按这一节重出；认不出节时为空。"""
    section_id: int | None = None
    title: str | None = None


class TurnView(Strict):
    turn_id: int
    seq: int
    kind: str
    status: str
    student_text: str
    code: str | None
    text: str | None
    feedback: int | None
    error_code: str | None
    correction: Correction
    code_runs: list[CodeRun]
    citations: list[Citation]
    references: list[Citation]
    exercise: ExerciseView | None
    submission: SubmissionView | None
    offer: Offer | None = None
    exercise_failed: ExerciseRetry | None = None
    error: str | None = None            # 失败轮次给学生看的一句话；retryable 表示能重发（U11-02a）
    retryable: bool = False
    created_at: str
    finished_at: str | None


class Suggestion(Strict):
    label: str
    text: str


class ConversationIn(BaseModel):
    course_id: int
    scope: list[str] | None = Field(default=None, max_length=8)      # 只有评估脚本账号可用


class ConversationPatch(BaseModel):
    title: str | None = Field(default=None, max_length=40)
    archived: bool | None = None


class ConversationView(Strict):
    id: int
    course_id: int
    title: str | None
    archived: bool
    started_at: str
    last_active_at: str
    busy: bool
    turns: list[TurnView]
    suggestions: list[Suggestion] | None = None


class ConversationRow(Strict):
    id: int
    course_id: int
    title: str | None
    n_turns: int
    empty: bool = False                 # 一条消息都没发过（U11-02b）
    started_at: str
    last_active_at: str


class ConversationPage(Strict):
    items: list[ConversationRow]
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
    truncated: bool = False             # 输出较长，只显示最后 2000 字（UX-06）


class TurnIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    code: str | None = Field(default=None, max_length=20000)


class TurnAccepted(Strict):
    turn_id: int
    seq: int
    stream: str


class FeedbackIn(BaseModel):
    value: int = Field(ge=-1, le=1)


class ExerciseRequest(BaseModel):
    section_id: int | None = None
    difficulty: Literal['基础', '提高'] = '基础'


class SubmissionIn(BaseModel):
    """编程题交 code；选择题、简答题交 answer；判断题交 answer（T / F）与可选的 reason；填空题交 blanks（逐空）。"""
    code: str | None = Field(default=None, min_length=1, max_length=20000)
    answer: str | None = Field(default=None, min_length=1, max_length=4000)
    blanks: list[str] | None = Field(default=None, max_length=5)
    reason: str | None = Field(default=None, max_length=300)


class SubmissionAccepted(Strict):
    submission_id: int
    passed: int
    total: int
    failed: list[FailedTest]
    error: str | None
    not_run: bool = False
    sentence: str = ''                                              # 选择题、判断题结果区的一句话（R16-11）
    reveal: Reveal | None = None
    turn_id: int
    stream: str


class ProgressSection(Strict):
    section_id: int
    n: int
    title: str
    state: Literal['new', 'learned', 'practiced', 'review']
    last_seen_at: str | None
    submissions: int
    passed: bool


class ProgressLecture(Strict):
    id: int
    title: str
    sample: bool
    sections: list[ProgressSection]


class ProgressSummary(Strict):
    sections: int
    learned: int
    practiced: int
    review: int


class ProgressOut(Strict):
    lectures: list[ProgressLecture]
    summary: ProgressSummary
