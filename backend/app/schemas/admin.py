"""管理端请求模型（DOC-05 3.4、4.9–4.12）。响应不含任何密钥内容，只有环境变量名（FR-ADM-02）。"""
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid')


class ModelIn(Strict):
    name: str = Field(min_length=1, max_length=60)
    base_url: str = Field(min_length=1, max_length=300)
    model_name: str = Field(min_length=1, max_length=120)
    api_key_env: str | None = Field(default=None, max_length=64)
    endpoint_key: str | None = Field(default=None, max_length=120)
    source: Literal['cloud', 'local'] = 'cloud'
    max_concurrency: int = Field(default=4, ge=1, le=64)
    default_params: dict[str, Any] = Field(default_factory=dict)
    strip_think: bool = True
    purpose: Literal['chat', 'embedding'] = 'chat'          # 对话模型或向量模型（变更 C-017）


class ModelPatch(Strict):
    base_url: str | None = Field(default=None, min_length=1, max_length=300)
    model_name: str | None = Field(default=None, min_length=1, max_length=120)
    api_key_env: str | None = Field(default=None, max_length=64)
    endpoint_key: str | None = Field(default=None, max_length=120)
    source: Literal['cloud', 'local'] | None = None
    max_concurrency: int | None = Field(default=None, ge=1, le=64)
    default_params: dict[str, Any] | None = None
    strip_think: bool | None = None
    disabled: bool | None = None


class ConfigIn(Strict):
    tutor_model_id: int
    reviewer_model_id: int
    guard_level: Literal['auto', 'full', 'scheduled', 'off']
    embedding_model_id: int | None = None                   # 可选的向量模型（FR-ADM-03，变更 C-017）
    tutor_params: dict[str, Any] = Field(default_factory=dict)
    note: str | None = Field(default=None, max_length=200)


class ExportRow(BaseModel):
    """最近导出（第 13 轮 U13-03）：本课 24 小时内发起的导出。status：done 可下载、running 打包中、failed 失败、lost 服务重启后中断。"""
    export_id: str
    created_at: str
    by: str
    since: str | None = None
    until: str | None = None
    status: Literal['done', 'running', 'failed', 'lost']
    size: int | None = None
    expires_at: str
    download: str


class ExportIn(Strict):
    course_id: int
    since: str | None = Field(default=None, pattern=r'^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$')
    until: str | None = Field(default=None, pattern=r'^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$')
