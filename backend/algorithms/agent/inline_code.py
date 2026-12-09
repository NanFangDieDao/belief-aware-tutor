"""学生消息里没有用 ``` 围起来的代码（R5-10，FR-CLS-04）。

学生常在对话框里随手写“我运行了 a = [1, 2]; b = [1, 2]; print(a is b)，输出是 True”。定版沙箱只认代码块，
这里在消息没有代码块时，找出行内反引号里的代码和连续的英文代码片段，能解析成 Python、且含 print 调用的才算，
交给同一个沙箱运行，供话语判别复现学生声称的输出。
"""
import ast
import re
import textwrap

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


# 一行代码的起点：赋值、调用、下标、属性，或常见语句关键字
_START = re.compile(r'[A-Za-z_][A-Za-z0-9_]*\s*(=|\(|\[|\.[A-Za-z_])|\b(for|while|if|elif|else|def|class|import|from|with|try|except|return)\b')


def _code_part(line: str) -> str | None:
    """一行里的代码部分：整行是英文时保留缩进；中英混写时从第一个代码起点取到英文段末尾。"""
    if not line.strip():
        return None
    if all(' ' <= ch <= '~' or ch == '\t' for ch in line):
        m = _START.search(line)
        if not m:
            return None
        return line.rstrip() if not line[:m.start()].strip() else line[m.start():].rstrip()
    for m in _ASCII.finditer(line):
        seg = m.group(0)
        st = _START.search(seg)
        if st:
            return seg[st.start():].rstrip()
    return None


def _trim(seg: str) -> str | None:
    """解析不了时，去掉代码后面跟着的英文（“… and got True”）再试。"""
    c = _as_code(seg)
    if c is None and ')' in seg:
        c = _as_code(seg[:seg.rindex(')') + 1])
    return c


def _runs(text: str) -> list[list[str]]:
    """连续的代码行（R5-13：分几行写、不加代码块时合起来运行）。"""
    runs, cur = [], []
    for line in text.splitlines():
        part = _code_part(line)
        if part is None:
            if cur:
                runs.append(cur)
            cur = []
        else:
            cur.append(part)
    if cur:
        runs.append(cur)
    return runs


def snippets(text: str) -> list[str]:
    """消息里可以运行的行内代码（按出现顺序，去重，至多 3 段）。

    连续几行都是代码时整段一起运行；整段解析不了才退回到逐行取含 print 的那一行。
    """
    out = []
    for m in _TICK.finditer(text or ''):
        c = _as_code(m.group(1))
        if c and c not in out:
            out.append(c)
    if not out:
        for run in _runs(_TICK.sub(' ', text or '')):
            block = textwrap.dedent('\n'.join(run))
            c = _trim(block) if len(run) == 1 else _as_code_block(block)
            if c is None and len(run) > 1:
                c = _as_code_block(textwrap.dedent('\n'.join(run[:-1]) + '\n' + (_trim(run[-1].strip()) or '')))
            found = [c] if c else [x for x in (_trim(r.strip()) for r in run) if x]
            for x in found:
                if x not in out:
                    out.append(x)
    return out[:MAX_SNIPPETS]


def _as_code_block(code: str) -> str | None:
    """多行代码：整段能解析且含 print 调用才算（分号也拆成行）。"""
    lines = []
    for ln in code.splitlines():
        if ';' in ln and not ln.startswith((' ', '\t')):
            lines += [x.strip() for x in ln.split(';') if x.strip()]
        elif ln.strip():
            lines.append(ln.rstrip())
    code = '\n'.join(lines)
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError):
        return None
    if not any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == 'print' for n in ast.walk(tree)):
        return None
    return code


def missing_context(result: dict) -> bool:
    """行内代码运行出 NameError 这类“缺上下文”的错误：多半是学生只写了片段，不作复现依据，也不显示（R5-13）。"""
    err = result.get('stderr') or ''
    return not result.get('ok') and any(k in err for k in ('NameError', 'UnboundLocalError', 'ModuleNotFoundError'))
