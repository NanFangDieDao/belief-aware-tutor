"""定版代码 `from llm import chat, THINK` 的适配模块（DOC-04 2.1）。

签名与返回值与研究点一期的原客户端（vendor/llm_ref.py）完全相同：chat(cfg, messages) -> (data, latency_s)。
实际发送由可替换的实现完成：默认是原客户端；系统运行时替换为模型网关；回归检查时替换为录制或回放客户端。
替换是线程局部的，同一进程里并行的会话可以使用不同实现。
"""
import threading

import llm_ref

THINK = llm_ref.THINK

_default = llm_ref.chat
_local = threading.local()


def set_default(fn):
    """设置进程级默认实现（系统启动时设为模型网关）。"""
    global _default
    _default = fn


class use:
    """在 with 块内（当前线程）改用指定实现。"""

    def __init__(self, fn):
        self.fn = fn

    def __enter__(self):
        self.prev = getattr(_local, 'fn', None)
        _local.fn = self.fn
        return self.fn

    def __exit__(self, *exc):
        _local.fn = self.prev
        return False


def current():
    """当前线程实际生效的实现（用于在其外面再包一层，例如合并调用时追加判别段落）。"""
    return getattr(_local, 'fn', None) or _default


def chat(cfg, messages):
    return current()(cfg, messages)
