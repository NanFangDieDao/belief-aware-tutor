"""导出界面文字清单（R16-05）：前端所有用户看得到的文字 + 后端返回给界面的固定文字，按页面分组，写成 Markdown。

前端：.vue 的模板文字与属性值（placeholder、aria-label、title、label……）、脚本里含中文的字符串；.ts 里含中文的字符串。
后端：app/ 与 algorithms/agent/ 下含中文的字符串常量，去掉文档字符串、日志、注释和提示词（给模型看的长文本）。
只收含中文的文字；同一文件里重复的只列一次，带行号。

用法（backend 目录下）：python -m tools.export_strings --out ../strings.md
"""
import argparse
import ast
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.dirname(HERE)
REPO = os.path.dirname(BACKEND)
FRONT = os.path.join(REPO, 'frontend', 'src')
CJK = re.compile(r'[\u4e00-\u9fff]')

# 文件 → 页面（路由见 frontend/src/router）
PAGES = {
    'views/LoginView.vue': '登录页', 'views/NotFound.vue': '找不到页面',
    'views/learn/ChatPage.vue': '学生 · 对话', 'views/learn/ProgressPage.vue': '学生 · 学习进度',
    'views/teach/InsightsPage.vue': '教师 · 学情', 'views/teach/ConversationsPage.vue': '教师 · 对话记录',
    'views/teach/ConversationPage.vue': '教师 · 对话详情', 'views/teach/StudentsPage.vue': '教师 · 学生名单',
    'views/teach/StudentPage.vue': '教师 · 学生详情', 'views/teach/students/AccountsPage.vue': '教师 · 学生 › 账号',
    'views/teach/students/GroupsPage.vue': '教师 · 学生 › 班级', 'views/teach/courses/CoursesPage.vue': '教师 · 课程列表',
    'views/teach/courses/CourseDetailPage.vue': '教师 · 课程详情', 'views/teach/lectures/LecturePage.vue': '教师 · 讲义页',
    'views/teach/settings/ModelsPage.vue': '教师 · 设置 › 模型与体检', 'views/teach/settings/CheckupPage.vue': '教师 · 体检报告',
    'views/teach/settings/ComparePage.vue': '教师 · 体检对比', 'views/teach/settings/ExportPage.vue': '教师 · 设置 › 数据导出',
    'views/teach/settings/TeachersPage.vue': '教师 · 设置 › 教师账号',
    'views/teach/settings/checkupText.ts': '教师 · 体检报告', 'views/teach/settings/compareText.ts': '教师 · 体检对比',
    'nav.ts': '多页共用（侧栏、工具栏、菜单等）', 'App.vue': '全局', 'main.ts': '全局',
}
SHARED = {
    'components/chat/': '学生对话里的组件（教师对话详情也用）', 'components/charts/': '数据页图表',
    'components/landing/': '登录页', 'components/teach/': '教师端各页共用', 'components/': '多页共用（侧栏、工具栏、菜单等）',
    'stores/': '全局（提示、状态）', 'utils/': '全局（格式与用词）', 'composables/': '全局', 'api/': '全局（网络错误）',
    'router': '全局（页面标题、跳转）', 'ui': '全局（提示框）',
}


def page_of(rel: str) -> str:
    if rel in PAGES:
        return PAGES[rel]
    for k, v in SHARED.items():
        if rel.startswith(k):
            return v
    return '其他'


def _strip_comments_js(s: str) -> str:
    s = re.sub(r'/\*.*?\*/', lambda m: '\n' * m.group(0).count('\n'), s, flags=re.S)
    return re.sub(r'(^|[^:\'"`\\])//[^\n]*', r'\1', s)


def front_strings(path: str) -> list[tuple[int, str]]:
    src = open(path, encoding='utf-8').read()
    src = re.sub(r'<style.*?</style>', lambda m: '\n' * m.group(0).count('\n'), src, flags=re.S)
    src = re.sub(r'<!--.*?-->', lambda m: '\n' * m.group(0).count('\n'), src, flags=re.S)
    out = []

    def add(pos, text):
        text = ' '.join(text.split())
        if CJK.search(text):
            out.append((src.count('\n', 0, pos) + 1, text))
    if path.endswith('.vue'):
        m = re.search(r'<template>(.*)</template>', src, flags=re.S)
        if m:
            base = m.start(1)
            tpl = m.group(1)
            for t in re.finditer(r'>([^<>]+)<', tpl):            # 标签之间的文字（含 {{ }} 插值，原样列出）
                add(base + t.start(1), t.group(1))
            for t in re.finditer(r'\s([:@]?[\w.-]+)="([^"]*)"', tpl):   # 属性值
                v = t.group(2)
                if t.group(1).startswith(':') or t.group(1).startswith('@'):
                    for q in re.finditer(r"'([^'\n]*)'|`([^`]*)`", v):
                        add(base + t.start(2), q.group(1) or q.group(2) or '')
                else:
                    add(base + t.start(2), v)
        sm = re.search(r'<script[^>]*>(.*?)</script>', src, flags=re.S)
        code, base = (sm.group(1), sm.start(1)) if sm else ('', 0)
    else:
        code, base = src, 0
    code = _strip_comments_js(code)
    for q in re.finditer(r"'((?:[^'\\\n]|\\.)*)'|\"((?:[^\"\\\n]|\\.)*)\"|`((?:[^`\\]|\\.)*)`", code):
        add(base + q.start(), q.group(1) or q.group(2) or q.group(3) or '')
    seen, res = set(), []
    for ln, t in out:
        if t not in seen:
            seen.add(t)
            res.append((ln, t))
    return sorted(res)


PROMPT_NAME = re.compile(r'(SYSTEM|PROMPT|MAKE|CHECK|FIT|PICK|GRADE|RULE|USER|TEMPLATE|_TEXT$|^MODE|^ABOUT|^STYLE)')
BACK_DIRS = [('app', '后端'), ('algorithms/agent', '智能体')]
SKIP_FILES = {'algorithms/agent/context.py', 'algorithms/agent/plan.py', 'algorithms/agent/inject.py', 'algorithms/agent/domain.py',
              'algorithms/agent/style.py'}           # 这些文件里的中文全是给模型看的提示词


def back_strings(path: str) -> list[tuple[int, str]]:
    tree = ast.parse(open(path, encoding='utf-8').read())
    skip = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                skip.add(id(first.value))                       # 文档字符串
        if isinstance(node, ast.Call):
            f = node.func
            name = f.attr if isinstance(f, ast.Attribute) else getattr(f, 'id', '')
            owner = getattr(getattr(f, 'value', None), 'id', '')
            if owner in ('log', 'logger', 'logging') or name in ('debug', 'info', 'warning', 'exception', 'error') and owner:
                for sub in ast.walk(node):
                    skip.add(id(sub))
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            nm = node.targets[0].id
            if nm.isupper() and PROMPT_NAME.search(nm):
                for sub in ast.walk(node.value):
                    skip.add(id(sub))
    out, seen = [], set()
    for node in ast.walk(tree):
        if id(node) in skip:
            continue
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and CJK.search(node.value):
            t = ' '.join(node.value.split())
            if len(t) > 160 or t in seen:
                continue
            seen.add(t)
            out.append((node.lineno, t))
        elif isinstance(node, ast.JoinedStr):
            parts = []
            for v in node.values:
                parts.append(v.value if isinstance(v, ast.Constant) else '{…}')
                skip.update(id(x) for x in ast.walk(v))
            t = ' '.join(''.join(parts).split())
            if CJK.search(t) and len(t) <= 160 and t not in seen:
                seen.add(t)
                out.append((node.lineno, t))
    return sorted(out)


def cell(s: str) -> str:
    return s.replace('|', '｜').replace('\n', ' ')


def main(argv=None):
    ap = argparse.ArgumentParser(description='导出界面文字清单')
    ap.add_argument('--out', default=os.path.join(REPO, 'strings.md'))
    a = ap.parse_args(argv)
    groups: dict[str, list[tuple[str, int, str]]] = {}
    n_front = n_back = 0
    for root, _d, files in os.walk(FRONT):
        for f in sorted(files):
            if not f.endswith(('.vue', '.ts')) or f.endswith('.d.ts') or '.spec.' in f:
                continue
            p = os.path.join(root, f)
            rel = os.path.relpath(p, FRONT)
            items = front_strings(p)
            n_front += len(items)
            for ln, t in items:
                groups.setdefault(page_of(rel), []).append((f'frontend/src/{rel}', ln, t))
    for d, label in BACK_DIRS:
        for root, _d, files in os.walk(os.path.join(BACKEND, d)):
            if '__pycache__' in root or '/migrations' in root:
                continue
            for f in sorted(files):
                if not f.endswith('.py'):
                    continue
                p = os.path.join(root, f)
                rel = os.path.relpath(p, BACKEND)
                if rel in SKIP_FILES:
                    continue
                items = back_strings(p)
                n_back += len(items)
                for ln, t in items:
                    groups.setdefault(f'{label}返回给界面的文字（{os.path.dirname(rel)}）', []).append((f'backend/{rel}', ln, t))
    lines = ['# 界面文字清单', '',
             f'前端 {n_front} 条，后端 {n_back} 条。按页面分组；“文字”里的 {{{{ … }}}} 和 {{…}} 是运行时填进去的内容。',
             '后端只列可能出现在界面上的固定文字（错误提示、状态、默认标题、过程面板说明等），给模型看的提示词不列。', '']
    order = list(dict.fromkeys(list(PAGES.values()) + list(SHARED.values())))
    for g in sorted(groups, key=lambda k: (order.index(k) if k in order else len(order), k)):
        lines += [f'## {g}', '', '| 位置 | 文字 |', '|---|---|']
        lines += [f'| `{f}:{ln}` | {cell(t)} |' for f, ln, t in groups[g]]
        lines.append('')
    with open(a.out, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))
    print(f'前端 {n_front} 条，后端 {n_back} 条 → {a.out}')


if __name__ == '__main__':
    main()
