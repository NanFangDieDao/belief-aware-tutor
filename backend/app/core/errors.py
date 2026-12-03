"""统一错误码（DOC-05 第 6 节）。服务层抛 AppError，接口层统一转为 {"error": {...}}。"""

STATUS = {
    'E_AUTH_REQUIRED': 401, 'E_AUTH_INVALID': 401, 'E_AUTH_LOCKED': 429, 'E_FORBIDDEN': 403,
    'E_NOT_FOUND': 404, 'E_VALIDATION': 422, 'E_SESSION_BUSY': 409, 'E_RATE_LIMITED': 429,
    'E_SANDBOX_BUSY': 503, 'E_SANDBOX_UNAVAILABLE': 503, 'E_MODEL_TIMEOUT': 504, 'E_MODEL_RATE_LIMIT': 503,
    'E_MODEL_UNREACHABLE': 502, 'E_KEY_ENV_MISSING': 422, 'E_CONFIG_INVALID': 422, 'E_TASK_EXISTS': 409,
    'E_TASK_STATE': 409, 'E_AUDIT_NO_CHANGE': 422, 'E_INTERNAL': 500,
}

MESSAGES = {
    'E_AUTH_REQUIRED': '请先登录。', 'E_AUTH_INVALID': '账号或邀请码不正确。',
    'E_AUTH_LOCKED': '连续登录失败次数过多，请 10 分钟后再试。', 'E_FORBIDDEN': '没有权限访问。',
    'E_NOT_FOUND': '内容不存在。', 'E_VALIDATION': '参数不合法。', 'E_SESSION_BUSY': '上一条消息还在处理中。',
    'E_RATE_LIMITED': '操作过于频繁，请稍后再试。', 'E_SANDBOX_BUSY': '代码运行排队中，请稍后再试。',
    'E_SANDBOX_UNAVAILABLE': '代码运行环境暂不可用，请联系管理员。', 'E_MODEL_TIMEOUT': '模型响应超时，可以重发。',
    'E_MODEL_RATE_LIMIT': '模型服务繁忙，可以重发。', 'E_MODEL_UNREACHABLE': '模型服务暂不可用，可以重发。',
    'E_KEY_ENV_MISSING': '登记的密钥环境变量不存在。', 'E_CONFIG_INVALID': '课程配置引用了不可用的模型。',
    'E_TASK_EXISTS': '该对象已有进行中的任务。', 'E_TASK_STATE': '任务当前状态不允许该操作。',
    'E_AUDIT_NO_CHANGE': '所选版本在该命题上没有立场变化。', 'E_INTERRUPTED': '服务重启导致本轮中断，可以重发。',
    'E_INTERNAL': '服务内部错误，可以重试。',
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
