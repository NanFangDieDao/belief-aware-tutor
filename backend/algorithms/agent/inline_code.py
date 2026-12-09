"""学生消息里没有用 ``` 围起来的代码（R5-10，FR-CLS-04）。

学生常在对话框里随手写“我运行了 a = [1, 2]; b = [1, 2]; print(a is b)，输出是 True”。定版沙箱只认代码块，
这里在消息没有代码块时，找出行内反引号里的代码和连续的英文代码片段，能解析成 Python、且含 print 调用的才算，
交给同一个沙箱运行，供话语判别复现学生声称的输出。
"""
import ast
import re

_TICK = re.compile(r'`([^`\n]{3,300})`')
# 连续的可打印 ASCII 片段（中文标点处断开）
_ASCII = re.compile(r'[\x20-\x7e]{6,600}')
MAX_SNIPPETS = 3


def _as_code(s: str) -> str | None:
    s = s.strip().strip(',.;:').strip()
    if 'print(' not in s:
        return None
    lines = [x.strip() for x in s.split(';') if x.strip()]
    code = '\n'.join(lines)
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError):
        return None
    if not any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == 'print' for n in ast.walk(tree)):
        return None
    return code


def snippets(text: str) -> list[str]:
    """消息里可以运行的行内代码（按出现顺序，去重，至多 3 段）。"""
    out = []
    for m in _TICK.finditer(text or ''):
        c = _as_code(m.group(1))
        if c and c not in out:
            out.append(c)
    if not out:
        for m in _ASCII.finditer(_TICK.sub(' ', text or '')):
            seg = m.group(0)
            start = re.search(r'[A-Za-z_][A-Za-z0-9_]*\s*(=|\()', seg)     # 从第一个赋值或调用开始
            if not start:
                continue
            seg = seg[start.start():]
            c = _as_code(seg)
            if c is None and ')' in seg:                                    # 去掉代码后面跟着的英文（“… and got True”）
                c = _as_code(seg[:seg.rindex(')') + 1])
            if c and c not in out:
                out.append(c)
    return out[:MAX_SNIPPETS]
