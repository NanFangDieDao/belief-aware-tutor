"""教师端请求模型（DOC-05 4.7）。"""
from pydantic import BaseModel, ConfigDict, Field


class AuditIn(BaseModel):
    model_config = ConfigDict(extra='forbid')
    node_id: str = Field(min_length=1, max_length=16)
    version_idx: int = Field(ge=0, le=10)


class SetupView(BaseModel):
    """首次使用的进度（第 16 轮 R16-07）：登记模型 → 体检 → 建课程 → 导入讲义 → 开放 → 生成学生账号。"""
    model_config = ConfigDict(extra='forbid')
    models: int
    checkups: int                  # 完成或进行中的体检
    courses: int                   # 没归档的课程
    course_id: int | None          # 最早的一门，用来跳到课程页
    configured: int                # 保存过导师设置的课程数（R16-17）
    lectures: int
    opened: int                    # 开放给了学生的课程数
    students: int                  # 可用的学生账号
