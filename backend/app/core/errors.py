"""统一错误码（DOC-05 第 6 节）。服务层抛 AppError，接口层统一转为 {"error": {...}}。"""
import re

STATUS = {
    'E_AUTH_REQUIRED': 401, 'E_AUTH_INVALID': 401, 'E_AUTH_LOCKED': 429, 'E_FORBIDDEN': 403,
    'E_NOT_FOUND': 404, 'E_VALIDATION': 422, 'E_SESSION_BUSY': 409, 'E_RATE_LIMITED': 429,
    'E_SANDBOX_BUSY': 503, 'E_SANDBOX_UNAVAILABLE': 503, 'E_MODEL_TIMEOUT': 504, 'E_MODEL_RATE_LIMIT': 503,
    'E_MODEL_UNREACHABLE': 502, 'E_KEY_ENV_MISSING': 422, 'E_CONFIG_INVALID': 422, 'E_TASK_EXISTS': 409,
    'E_TASK_STATE': 409, 'E_AUDIT_NO_CHANGE': 422, 'E_INTERNAL': 500,
    'E_FILE_TYPE': 415, 'E_FILE_TOO_LARGE': 413, 'E_LECTURE_NO_TEXT': 422, 'E_LECTURE_PARSE': 422,   # 变更 C-017
    'E_CONVERSATION_BUSY': 409, 'E_EXERCISE_CLOSED': 409, 'E_LECTURE_DUPLICATE': 409,
    'E_INTERRUPTED': 409,               # 只出现在轮次记录与推送里（服务重启、对话被删除）
}

MESSAGES = {
    'E_AUTH_REQUIRED': '请重新登录', 'E_AUTH_INVALID': '账号或邀请码不对',
    'E_AUTH_LOCKED': '输错次数较多，稍后再试', 'E_FORBIDDEN': '没有权限',
    'E_NOT_FOUND': '内容不存在', 'E_VALIDATION': '输入有误', 'E_SESSION_BUSY': '上一条还在回复',
    'E_RATE_LIMITED': '太频繁了，稍后再试', 'E_SANDBOX_BUSY': '运行排队中，稍后再试',
    'E_SANDBOX_UNAVAILABLE': '暂时不能运行代码', 'E_MODEL_TIMEOUT': '回复超时，可以重发',
    'E_MODEL_RATE_LIMIT': '模型繁忙，可以重发', 'E_MODEL_UNREACHABLE': '模型暂时连不上，可以重发',
    'E_KEY_ENV_MISSING': '密钥变量不存在', 'E_CONFIG_INVALID': '课程设置里的模型不可用',
    'E_TASK_EXISTS': '已经在处理中', 'E_TASK_STATE': '现在不能这样操作',
    'E_AUDIT_NO_CHANGE': '这一轮没有可分析的改口', 'E_INTERRUPTED': '这一轮中断了，可以重发',
    'E_INTERNAL': '出错了，可以重试',
    'E_FILE_TYPE': '只支持 PDF、Word、PPT、Markdown 和文本文件',
    'E_FILE_TOO_LARGE': '文件超过 30 MB', 'E_LECTURE_NO_TEXT': '没有读到文字，扫描版需先转成文字版',
    'E_LECTURE_PARSE': '文件打不开，可能已损坏',
    'E_CONVERSATION_BUSY': '上一条还在回复', 'E_EXERCISE_CLOSED': '这道练习已结束',
    'E_LECTURE_DUPLICATE': '这门课已有这份讲义',
}


class AppError(Exception):
    def __init__(self, code: str, message: str | None = None, detail: dict | None = None):
        assert code in STATUS, code
        super().__init__(code)
        self.code = code
        self.status = STATUS[code]
        self.message = message or MESSAGES[code]
        self.detail = detail or {}

    def body(self):
        return {'error': {'code': self.code, 'message': self.message, 'detail': self.detail}}


def error_text(err: str | None) -> str | None:
    """任务记录里的错误（错误码、异常类名或已写好的中文）转成给人看的一句话（R16-08）。"""
    if not err:
        return None
    if err in MESSAGES:
        return MESSAGES[err]
    if re.fullmatch(r'[A-Za-z_][\w.]*', err):
        return '中途出错，已完成的部分保留，可以续跑。'
    return err
