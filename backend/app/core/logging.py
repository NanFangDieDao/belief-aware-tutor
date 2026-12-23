"""应用日志（DOC-04 第 8 节）：JSON 行格式，按天切分，保留 30 天；每个请求带请求编号。不记录学生消息全文、模型回复与密钥。"""
import contextvars
import json
import logging
import logging.handlers
import os
import sys
import time

request_id: contextvars.ContextVar[str] = contextvars.ContextVar('request_id', default='-')


class JsonFormatter(logging.Formatter):
    def format(self, record):
        d = {'time': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(record.created)), 'level': record.levelname,
             'module': record.name, 'request_id': request_id.get(), 'message': record.getMessage()}
        for k in ('turn_id', 'task_id', 'status', 'path', 'method', 'ms'):
            if hasattr(record, k):
                d[k] = getattr(record, k)
        if record.exc_info:
            d['exc'] = self.formatException(record.exc_info)
        return json.dumps(d, ensure_ascii=False)


def setup_logging(log_dir: str, level=logging.INFO):
    root = logging.getLogger('app')
    root.setLevel(level)
    root.propagate = False
    for h in list(root.handlers):
        root.removeHandler(h)
    if log_dir == '-':
        h = logging.StreamHandler(sys.stderr)
    else:
        os.makedirs(log_dir, exist_ok=True)
        # 按大小轮转（R16-09）：每个文件 20 MB，保留 10 个，日志最多约 220 MB；应用只有一个进程，不会争用
        h = logging.handlers.RotatingFileHandler(os.path.join(log_dir, 'app.log'), maxBytes=20 * 2**20, backupCount=10,
                                                 encoding='utf-8')
    h.setFormatter(JsonFormatter())
    root.addHandler(h)
    return root
