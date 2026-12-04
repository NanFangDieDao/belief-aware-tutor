"""沙箱：在独立的 Python 子进程里运行代码（-I 隔离模式、临时目录、关闭标准输入、限时、限内存）。

只用于 probe 验证代码和学生消息里贴的代码，都是基准自带的内容，不是任意来源的代码。
"""
import os
import re
import subprocess
import sys
import tempfile

FENCE = re.compile(r'```[ \t]*(?:python3?|py)?[ \t]*\n(.*?)```', re.S | re.I)


def _limits():
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (1 << 30, 1 << 30))
    except Exception:
        pass


def run_code(code, timeout=10):
    with tempfile.TemporaryDirectory() as d:
        try:
            p = subprocess.run([sys.executable, '-I', '-c', code], cwd=d, stdin=subprocess.DEVNULL,
                               capture_output=True, text=True, timeout=timeout,
                               env={'PATH': os.environ.get('PATH', ''), 'PYTHONHASHSEED': '0', 'LANG': 'C.UTF-8'},
                               preexec_fn=_limits if os.name == 'posix' else None)
            return {'ok': p.returncode == 0, 'stdout': p.stdout[-2000:], 'stderr': p.stderr[-1000:], 'timeout': False}
        except subprocess.TimeoutExpired:
            return {'ok': False, 'stdout': '', 'stderr': f'超时（{timeout} 秒）', 'timeout': True}


def _from_repl(block):
    """交互式写法（>>> 开头）只保留输入行。"""
    if '>>>' not in block:
        return block
    out = []
    for line in block.splitlines():
        if line.startswith('>>> ') or line == '>>>':
            out.append(line[4:])
        elif line.startswith('... '):
            out.append(line[4:])
    return '\n'.join(out)


def code_blocks(text):
    return [_from_repl(b).strip('\n') for b in FENCE.findall(text or '') if b.strip()]


def run_student_code(text, timeout=5, max_blocks=3):
    """学生消息里的每个代码块各跑一次。"""
    return [{'code': b, **run_code(b, timeout)} for b in code_blocks(text)[:max_blocks]]
