"""已删除对话里仍在运行的轮次与分析任务（N8-03，DOC-04 5.2）。

学生删除对话时，这段对话的数据在一个事务里删掉；正在生成的那一轮和正在跑的分析原因任务记在这里。
之后网关拒绝为它们发出新的模型请求，也不再写调用记录，处理线程随之以“中断”结束，不留下孤立记录。
每个容器一份（编号只在同一个数据库里有意义），只在本进程内有效：重启后未完成的轮次本来就会标为中断（DOC-06 5.3）。
轮次在收尾删掉自己的行时用 forget 移出；分析任务的行保留为“已取消”，编号不会被复用。
"""
import threading


class Cancels:
    def __init__(self):
        self._turns: set[int] = set()
        self._tasks: set[int] = set()
        self._lock = threading.Lock()

    def drop(self, turns=(), tasks=()):
        with self._lock:
            self._turns.update(t for t in turns if t is not None)
            self._tasks.update(t for t in tasks if t is not None)

    def dropped(self, turn_id=None, task_id=None) -> bool:
        with self._lock:
            return (turn_id is not None and turn_id in self._turns) or (task_id is not None and task_id in self._tasks)

    def forget(self, turn_id):
        with self._lock:
            self._turns.discard(turn_id)
