"""教师端请求模型（DOC-05 4.7）。"""
from pydantic import BaseModel, ConfigDict, Field


class AuditIn(BaseModel):
    model_config = ConfigDict(extra='forbid')
    node_id: str = Field(min_length=1, max_length=16)
    version_idx: int = Field(ge=0, le=10)
