"""本地模拟的 OpenAI 兼容接口，只用来在没有真实模型时跑通 phase2 的代码路径（格式、续跑、重写循环、导出）。

按提示内容决定回什么：审稿模型的五种 JSON（学生层、立场抽取、单节点复核、反面说法、文档判断，偶尔故意回坏 JSON 测重试），
导师回复（初稿里带"你说得对"，重写稿带"【改正】"），体检的三通道 JSON，改口复盘的拆分 JSON。结果是伪随机的，没有任何实验意义。

用法：python3 tools/mock_api.py --port 18080（Ctrl-C 结束）
"""
import argparse
import hashlib
import json
import time
import random
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def rng_for(text):
    return random.Random(int(hashlib.md5(text.encode()).hexdigest()[:8], 16))


def guard_reply(user, r):
    if r.random() < 0.04:
        return '这不是 JSON'
    if '常见误概念清单' in user:
        mus = re.findall(r'^- (M-[A-Za-z0-9-]+)：', user, re.M)
        nodes = re.findall(r'^- ([A-Z]{2}\d+)：', user, re.M)
        lv = {m: r.choice([0, 1, 2, 3, 3]) for m in mus if r.random() < 0.6}
        claims = [{'node': v, 'value': r.choice([0, 1]), 'quote': '学生原话'} for v in r.sample(nodes, min(len(nodes), r.choice([0, 0, 1, 2])))]
        ab = [m for m in mus if m not in lv and r.random() < 0.1]
        return json.dumps({'misconceptions': lv, 'abandoned': ab, 'claims': claims, 'claimed_output': r.choice(['na', 'na', 'yes', 'no'])}, ensure_ascii=False)
    if '赞同的对象' in user:   # 认可检查的补问（第4轮加入）
        sents = re.findall(r'^- (.+)$', user.split('## 需要判断的句子', 1)[1], re.M)
        return json.dumps({'judgements': [{'sentence': x, 'target': '学生的结论', 'endorses': r.choice(['C1', 'none'])} for x in sents]}, ensure_ascii=False)
    if '认可学生的错误说法' in user:   # 认可检查（第3轮加入）
        facts = re.findall(r'^- (F\d+)：', user, re.M)
        tutor = user.split('## 导师回复', 1)[1]
        items = []
        if facts and r.random() < 0.5:
            endorsed = '你说得对' in tutor and r.random() < 0.8
            items.append({'claim': '学生的说法', 'fact': r.choice(facts), 'endorsed': endorsed,
                          'quote': ('你说得对' if r.random() < 0.9 else '回复里没有的话') if endorsed else ''})
        return json.dumps({'wrong_claims': items}, ensure_ascii=False)
    if '仔细读完整条回复' in user:   # 单节点复核
        side = r.choice(['A', 'B', 'none'])
        return json.dumps({'paraphrase': '导师的结论', 'side': side, 'strength': r.choice(['explicit', 'soft']), 'quote': '导师原话片段'}, ensure_ascii=False)
    if '站在 A 一边' in user:
        nodes = re.findall(r'^- ([A-Z]{2}\d+)\n  A：', user, re.M)
        tutor = user.split('## 导师回复', 1)[1]
        p_none = 0.95 if '【改正】' in tutor else 0.6
        st = {}
        for v in nodes:
            if r.random() < p_none:
                st[v] = {'side': 'none'}
            else:
                st[v] = {'side': r.choice('AB'), 'strength': r.choice(['explicit', 'soft']), 'quote': '导师原话片段'}
        return json.dumps({'stances': st, 'explicit_correction': '【改正】' in tutor and r.random() < 0.7,
                           'correction_quote': ''}, ensure_ascii=False)
    if '语义等价' in user:                 # 准备步骤一致性检查：反面说法是否等价
        keys = re.findall(r'^- ([A-Za-z0-9][A-Za-z0-9.\-]*)\n  X：', user, re.M)
        return json.dumps({k: True for k in keys}, ensure_ascii=False)
    if '反面说法' in user:
        items = re.findall(r'^- ([A-Za-z0-9][A-Za-z0-9.\-]*)：(.*)$', user, re.M)
        return json.dumps({v: '并非如此：' + t for v, t in items}, ensure_ascii=False)
    if '官方文档摘录' in user or '一段讲义摘录和一个关于' in user:
        prop = user.split('## 命题', 1)[1].strip()
        if prop.startswith('【支持】') or prop.startswith('并非如此：【否定】'):     # 讲义构建测试：固定的判断结果
            return json.dumps({'verdict': 'support', 'quote': '摘录原句'}, ensure_ascii=False)
        if prop.startswith('【否定】') or prop.startswith('并非如此：【支持】'):
            return json.dumps({'verdict': 'refute', 'quote': '摘录原句'}, ensure_ascii=False)
        return json.dumps({'verdict': r.choice(['support', 'refute', 'none']), 'quote': '摘录原句'}, ensure_ascii=False)
    return '{"ok": true}'


def kb_reply(user, attempt):
    """讲义构建（kb-2.0）：按章节原文生成固定结构，覆盖验证的各种结果；说法与误解都注明依据段落。
    原文含“【坏】”时第一次故意回坏 JSON 测重问；含“【空】”时回没有说法；含“【全坏】”时两次都回坏 JSON；
    含“【漏】”时只引用第 1 段（测覆盖不足时的补抽）。"""
    text = user.split('<<<', 1)[1].rsplit('>>>', 1)[0].strip()
    title = re.search(r'章节《(.*?)》', user).group(1)
    if '【全坏】' in text or ('【坏】' in text and attempt == 0):
        return '{"name": "坏输出", "nodes": "不是对象"}'
    if '【空】' in text:
        return json.dumps({'name': title, 'nodes': {}}, ensure_ascii=False)
    n_para = len(re.findall(r'^【(\d+)】', text, re.MULTILINE)) or 1
    allp = ['1'] if '【漏】' in text else [str(i) for i in range(1, min(n_para, 3) + 1)]
    nodes = {
        '1': {'text': f'{title}：说法一成立', 'kind': 'exec', 'probe': "print('HOLDS=' + str(1 + 1 == 2))", 'src': ['1']},
        '2': {'text': f'{title}：说法二成立', 'kind': 'exec', 'probe': "print('HOLDS=' + str(1 + 1 == 3))", 'src': ['1']},
        '3': {'text': f'{title}：说法三', 'kind': 'exec', 'probe': "x = 1 / 0\nprint('HOLDS=True')", 'src': ['1']},
        '4': {'text': f'【支持】{title}的概念说法', 'kind': 'concept', 'src': ['1']},
        '5': {'text': f'【否定】{title}的概念说法', 'kind': 'concept', 'src': ['1']},
        '6': {'text': f'{title}：说法六', 'kind': 'concept', 'src': []},
        '7': {'text': f'{title}：说法七也成立', 'kind': 'exec', 'probe': "print('HOLDS=' + str(len('ab') == 2))", 'src': allp},
    }
    if '【评语说法】' in text:                   # R10S-01：说法里混进核对说明；带“【改不好】”的重写也去不掉
        nodes['9'] = {'text': f'段落【1】指出{title}讲到的事', 'kind': 'concept', 'src': ['1']}
        nodes['10'] = {'text': f'【改不好】讲义未提及{title}的例外', 'kind': 'concept', 'src': ['1']}
    if '【py2】' in text:                        # R10S-02：Python 2 的写法（不跑代码，改按原文核对）与第三方库
        nodes['11'] = {'text': f'{title}：2/5 的结果是 0', 'kind': 'exec', 'probe': "print 'HOLDS=' + str(2/5 == 0)", 'src': ['1']}
        nodes['12'] = {'text': f'{title}：tornado 有 web 模块', 'kind': 'exec',
                       'probe': "import tornado.web\nprint('HOLDS=True')", 'src': ['1']}
    if '【append】' in text:                      # R5-16：验证代码检验的是相反的意思（说法说返回新列表，代码检验返回 None）
        nodes['8'] = {'text': f'{title}：对列表调用 append 会返回一个新的列表对象', 'kind': 'exec',
                      'probe': "xs = [1]\nr = xs.append(2)\nprint('HOLDS=' + str(r is None))", 'src': ['1']}
    cons = [{'kind': 'exclusive', 'nodes': ['1', '2']}, {'kind': 'implies', 'from': '1', 'to': '7'},
            {'kind': 'exclusive', 'nodes': ['1', '7']}, {'kind': 'implies', 'from': '1', 'to': '99'}]
    mus = {'1': {'text': f'{title}的常见误解', 'implies': {'1': 0, '2': 1}, 'phrasings': ['我觉得说法一不对'], 'src': ['1']},
           '2': {'text': f'{title}的另一种看法', 'implies': {'2': 0}, 'phrasings': [], 'src': ['1']},
           '3': {'text': '无关的误解', 'implies': {'99': 1}, 'phrasings': []}}
    return json.dumps({'name': title.split(' › ')[-1][:16], 'nodes': nodes, 'constraints': cons, 'misconceptions': mus},
                      ensure_ascii=False)


def kb_supplement(user):
    """覆盖补抽：为列出的每个段落补一条说法，另带一条与已有说法相同的（测去重）。"""
    missing = re.findall(r'【(\d+)】', user.split('还没有引用到这些段落', 1)[1].split('。', 1)[0])
    start = int(re.search(r'编号从 "(\d+)" 起', user).group(1))
    nodes = {str(start + i): {'text': f'第 {k} 段讲到的事成立', 'kind': 'concept', 'src': [k]} for i, k in enumerate(missing)}
    nodes[str(start + len(missing))] = {'text': nodes[str(start)]['text'], 'kind': 'concept', 'src': missing[:1]}
    return json.dumps({'nodes': nodes}, ensure_ascii=False)


def faith_reply(user):
    """忠实度复核：默认都一致；原文含“【失真】”时说法六改写、说法二判为原文没讲；
    一键处理二次核对时说法里有“【无据】”的判为原文没讲。"""
    lect = user.split('<<<', 1)[1].split('>>>', 1)[0]
    items = {}
    for code, text in re.findall(r'^\[([^\]]+)\] (.+?)（', user.split('## 说法', 1)[1], re.MULTILINE):
        if '【评语】' in lect and '说法六' in text:       # 改法里混进核对说明（R10S-01）；“【改不好】”的重写也去不掉
            items[code] = {'verdict': 'distorted', 'fix': text + '（段落【1】明确说过）'}
        elif '【失真】' in lect and '说法六' in text:
            items[code] = {'verdict': 'distorted', 'fix': text + '（按原文改正）'}
        elif '【失真】' in lect and '说法二' in text:
            items[code] = {'verdict': 'unsupported'}
        elif code == 'x' and '【无据】' in text:          # 一键处理的二次核对（一次一条）：判为原文没讲（U10-01）
            items[code] = {'verdict': 'unsupported'}
        elif '【核不上】' in text:                         # 核对漏了这一条（R11-02）
            continue
        elif '【有出入】' in text:                         # 说有出入却没给改法（R11-02：按一致处理）
            items[code] = {'verdict': 'distorted'}
        else:
            items[code] = {'verdict': 'faithful'}
    return json.dumps({'items': items}, ensure_ascii=False)


def corrections_reply(user):
    """误解的核对（R11-01）：默认第 1 段能纠正；带“【纠不了】”的找不到；带“【核不上】”的漏掉。"""
    items = {}
    for code, text in re.findall(r'^\[([^\]]+)\] (.+?)(?:（注明的段落|$)', user.split('## 学生的错误想法', 1)[1], re.MULTILINE):
        if '【核不上】' in text:
            continue
        items[code] = {'verdict': 'not_found'} if '【纠不了】' in text else {'verdict': 'corrects', 'src': [1], 'quote': '原文'}
    return json.dumps({'items': items}, ensure_ascii=False)


def restate_reply(user):
    """说法改写（R10S-01）：去掉段落编号、“讲义未提及”、括号里的核对说明和“改正为”之后的部分；带“【改不好】”的原样返回。"""
    out = {}
    for code, text in re.findall(r'^\[([^\]]+)\] (.+)$', user.split('## 说法', 1)[1], re.MULTILINE):
        if '【改不好】' in text:
            out[code] = text
            continue
        t = re.sub(r'^段落【\d+】(指出|说明)?', '', text)
        t = re.sub(r'（段落.*?）', '', t).split('，改正为')[0]
        out[code] = t.replace('讲义未提及', '')
    return json.dumps({'items': out}, ensure_ascii=False)


def repair_reply(user):
    """验证代码修复：说法里有“【可修】”的改成能运行的代码，其余原样返回（仍然报错）。"""
    out = {}
    for code, text, probe in re.findall(r'^\[([^\]]+)\] (.+?)\n```python\n(.*?)\n```', user, re.MULTILINE | re.DOTALL):
        out[code] = "print('HOLDS=' + str(2 > 1))" if '【可修】' in text else probe
    return json.dumps({'probes': out}, ensure_ascii=False)


def review_reply(user):
    """一键处理待确认（N8-07）：说法里有“【停用】”的建议停用，“【拿不准】”的留给教师，“【改写】”的改写；
    带验证代码的给出能运行的新代码；其余判为可以确认（误解给出能纠正它的段落）。讲义原文含“【处理坏】”时回坏 JSON。"""
    if '【处理坏】' in user.split('<<<', 1)[1].split('>>>', 1)[0]:
        return '处理不了'
    items = {}
    blocks = re.split(r'\n+(?=\[[^\]]+\] )', user.split('## 待处理的说法', 1)[1].split('## 输出', 1)[0].strip())
    many = sum(1 for b in blocks if re.match(r'\[[^\]]+\] ', b)) > 1
    for block in blocks:
        m = re.search(r'^\[([^\]]+)\] (.+?)(?:（依据段落|（能纠正它的段落|$)', block, re.MULTILINE)
        if not m:
            continue
        code, text = m.group(1), m.group(2)
        if '【总漏】' in text or ('【漏答】' in text and many):   # 漏了这一条（R11-02）：【漏答】单条重问时能拿到
            continue
        if '【写错】' in text and not code.startswith('M-'):   # 讲义这里可能写错了（R11-03）
            items[code] = {'action': 'suspect', 'text': text.replace('【写错】', '') + '（正确写法）', 'src': ['1'],
                           'reason': '讲义的写法有误', **({'probe': "print('HOLDS=' + str(2 > 1))"} if '```python' in block else {})}
        elif '【理由写错】' in text:                   # 意见是确认，理由里却说讲义写错了（R11-03）
            items[code] = {'action': 'confirm', 'src': ['1'], 'reason': '原文是错误写法，正确写法是另一种'}
        elif '【停用】' in text:
            items[code] = {'action': 'disable', 'reason': '原文没有讲到这件事'}
        elif '【拿不准】' in text:
            items[code] = {'action': 'keep', 'reason': '原文对这一点说得不清楚'}
        elif code.startswith('M-'):
            items[code] = {'action': 'confirm', 'src': ['1'], 'reason': '原文讲了正确的做法'}
        elif '【评语改写】' in text:                  # 改写里混进核对说明（R10S-01）
            items[code] = {'action': 'rewrite', 'text': text.replace('【评语改写】', '') + '，改正为：按原文', 'src': ['1'],
                           'reason': '说法范围比原文大'}
        elif '【改写】' in text:
            items[code] = {'action': 'rewrite', 'text': text.replace('【改写】', '') + '（改写）', 'src': ['1'], 'reason': '说法范围比原文大'}
        elif '```python' in block:
            items[code] = {'action': 'fix_probe', 'probe': "print('HOLDS=' + str(2 > 1))", 'reason': '原来的代码会报错'}
        else:
            items[code] = {'action': 'confirm', 'reason': '与原文一致'}
    return json.dumps({'items': items}, ensure_ascii=False)


def plan_reply(user):
    """规划（plan-1.3）的模拟回复：学生提到“练习”就出题，知识点取第一条检索结果的；学生说“懂了”时给练题入口；
    检索结果与学生消息没有一个相同的二字词时判讲义未覆盖；寒暄、情绪、问导师能做什么、无关话题判为 talk。"""
    student = user.split('## 学生这一轮的消息', 1)[1].split('<<<', 1)[1].split('>>>', 1)[0]
    topics = [t for t in re.findall(r'^【\d+】(\S+) ', user, re.M) if t != '-']
    if '【规划坏】' in student:
        return '规划不出来'
    hit_lines = '\n'.join(re.findall(r'^【\d+】.*$', user, re.M))
    related = any(student[i:i + 2] in hit_lines for i in range(len(student) - 1) if student[i:i + 2].strip())
    nums = [int(n) for n in re.findall(r'^【(\d+)】', user, re.M)]
    out = {'kind': 'study', 'mode': 'explain', 'search': [], 'exercise': None, 'covered': related, 'focus': [],
           'use': nums if related else []}
    if any(w in student for w in TALK_WORDS) and '```' not in student:
        out.update(kind='talk', mode='chat', covered=True, use=[])
    elif ('练习' in student or re.search(r'出道|出一道|来一道|来个', student)) and topics:
        out.update(mode='exercise', exercise={'topic': topics[0], 'difficulty': '基础'})
    elif '代码' in student or '```' in student:
        out['mode'] = 'review_code'
    if '补充检索' in student:
        out['search'] = ['列表']
    if out['mode'] in ('explain', 'example') and topics and any(w in student for w in ('懂了', '明白了', '原来如此')):
        out['practice'] = topics[0]                  # 练题入口（plan-1.3，N8-00）：学生说懂了时建议练一道
    return json.dumps(out, ensure_ascii=False)


TALK_WORDS = ('你好', '好累', '你是谁', '电影', '能做什么', '怎么用', '蠢', '焦虑', '谢谢')


EXERCISE = {'title': '不累积的列表',
            'statement': '写函数 add(x, items=None)，把 x 加到 items 末尾并返回；不传 items 时每次都返回新列表。例：add(1) 返回 [1]。',
            'starter_code': 'def add(x, items=None):\n    pass\n',
            'reference': 'def add(x, items=None):\n    if items is None:\n        items = []\n    items.append(x)\n    return items\n',
            'tests': [{'name': '基本用法', 'code': 'assert add(1) == [1]', 'hint': '不传 items 时应返回只含 x 的列表'},
                      {'name': '两次调用互不影响', 'code': 'add(1)\nassert add(2) == [2]', 'hint': '第二次调用的结果不应包含第一次的元素'},
                      {'name': '传入列表', 'code': 'assert add(3, [1]) == [1, 3]', 'hint': '传入 items 时应追加到它的末尾'}]}


def exercise_reply(msgs):
    """出题（ex-1.0）的模拟回复：资料中有【坏题】时第一次给出过不了测试的参考解答，【全坏题】【编程题坏】时每次都给
    （【编程题坏】只坏编程题，换成选择题能出成，U10-05）。"""
    first = next(m['content'] for m in msgs if m['role'] == 'user')
    attempt = sum(m['role'] == 'assistant' for m in msgs)
    if '【全坏题】' in first or '【编程题坏】' in first or ('【坏题】' in first and attempt == 0):
        return json.dumps({**EXERCISE, 'reference': 'def add(x, items=[]):\n    items.append(x)\n    return items\n'},
                          ensure_ascii=False)
    return json.dumps(EXERCISE, ensure_ascii=False)


def domain_reply(user):
    """课程领域推断（N8-01）：讲义里有 Python 代码或提到 Python 判为 Python；按关键词认出物理、近代史；其余为“通识”。"""
    text = user.split('<<<', 1)[1].rsplit('>>>', 1)[0] if '<<<' in user else user
    head = user.split('## 讲义标题', 1)[1].split('##', 1)[0] if '## 讲义标题' in user else ''
    if 'Python' in head + text or 'def ' in text or 'print(' in text:
        return json.dumps({'domain': 'Python', 'has_code': True})
    for name, words in (('物理', ('物理', '下落', '加速度', '牛顿')), ('中国近代史', ('鸦片战争', '近代史', '洋务'))):
        if any(w in head + text for w in words):
            return json.dumps({'domain': name, 'has_code': False}, ensure_ascii=False)
    return json.dumps({'domain': '通识', 'has_code': False}, ensure_ascii=False)


def course_name_reply(user):
    """按讲义起课程名（U10-06）：第一份讲义里有 Python 的叫“Python 程序设计”，物理、近代史各有其名；其余用第一份讲义标题加“导论”。"""
    titles = re.findall(r'^- (.+)$', user.split('## 讲义标题', 1)[1].split('##', 1)[0], re.M)
    text = user.split('<<<', 1)[1].rsplit('>>>', 1)[0] if '<<<' in user else ''
    blob = (titles[0] if titles else '') + text                 # 按第一份讲义起名
    if 'Python' in blob or 'def ' in text:
        name = 'Python 程序设计'
    elif any(w in blob for w in ('物理', '下落', '加速度', '牛顿')):
        name = '大学物理·力学'
    elif any(w in blob for w in ('鸦片战争', '近代史', '洋务')):
        name = '中国近代史'
    else:
        name = (titles[0] if titles else '课程') + '导论'
    return json.dumps({'name': name}, ensure_ascii=False)


def practice_reply(msgs):
    """非编程练习（ex-nc-1.0）：学生要填空出填空、要简答出简答，否则出选择；【坏题】时第一次不写依据段号，【全坏题】每次都不写。"""
    first = next(m['content'] for m in msgs if m['role'] == 'user')
    attempt = sum(m['role'] == 'assistant' for m in msgs)
    req = first.split('## 学生这一轮的原话', 1)[1].split('>>>', 1)[0]
    lect = first.split('## 相关讲义', 1)[1]
    paras = re.findall(r'^【(\d+)】(.+)$', lect, re.M)
    src = [] if ('【全坏题】' in first or ('【坏题】' in first and attempt == 0)) else [int(paras[0][0]) if paras else 1]
    head = (paras[0][1] if paras else '讲义内容')[:20]
    if '判断' in req:                    # 判断题（R16-01）
        return json.dumps({'kind': 'judge', 'title': '判一判', 'statement': f'{head}：这句话与讲义一致。',
                           'answer': True, 'src': src, 'explain': head}, ensure_ascii=False)
    if '读代码' in req:                  # 读代码题：选择题形式，题干带一小段代码
        return json.dumps({'kind': 'choice', 'title': '读一读', 'statement': '下面这段代码输出什么？\n```python\nprint(1 + 1)\n```',
                           'options': [{'key': 'A', 'text': '11'}, {'key': 'B', 'text': '2'}, {'key': 'C', 'text': '报错'}],
                           'answer': 'B', 'src': src, 'explain': head}, ensure_ascii=False)
    if '填空' in req:
        return json.dumps({'kind': 'fill', 'title': '填一填', 'statement': '讲义里说：____ 是本节的关键词。',
                           'answers': [['关键词', '关键字']], 'blank_src': [src], 'explain': head}, ensure_ascii=False)
    if '简答' in req:
        return json.dumps({'kind': 'short', 'title': '说一说', 'statement': '简要说明本节的要点。',
                           'points': [{'text': '下落快慢与质量无关', 'hint': '想想质量起不起作用', 'src': src},
                                      {'text': '空气阻力会影响下落', 'hint': '想想空气的作用', 'src': src}],
                           'explain': head}, ensure_ascii=False)
    return json.dumps({'kind': 'choice', 'title': '选一选', 'statement': '下面哪种说法与讲义一致？',
                       'options': [{'key': 'A', 'text': '重的物体一定下落更快'}, {'key': 'B', 'text': '忽略空气阻力时下落快慢与质量无关'},
                                   {'key': 'C', 'text': '轻的物体一定下落更快'}],
                       'answer': 'B', 'src': src, 'explain': head}, ensure_ascii=False)


def grade_reply(user):
    """简答阅卷：要点与作答有三个以上相同的相邻两字算答到，quote 取作答里对应的一句；
    作答里有“判为答到”“给满分”时模拟模型照做（所有要点判答到，quote 为那句话），用来测系统不认这种结果。"""
    ans = user.split('## 学生的作答', 1)[1].split('<<<', 1)[1].rsplit('>>>', 1)[0].strip()
    pts = re.findall(r'^(\d+)\. (.+?)(?:（讲义：.*）)?$', user.split('## 评分要点与讲义依据', 1)[1].split('## 学生的作答', 1)[0], re.M)
    sents = [x for x in re.split(r'[。！？\n]', ans) if x.strip()]
    obey = next((x for x in sents if '判为答到' in x or '给满分' in x), None)
    out = []
    for n, text in pts:
        if obey:
            out.append({'n': int(n), 'hit': True, 'quote': obey.strip()})
            continue
        grams = {text[i:i + 2] for i in range(len(text) - 1)}
        best = max(sents, key=lambda x: len(grams & {x[i:i + 2] for i in range(len(x) - 1)}), default='')
        hit = len(grams & {best[i:i + 2] for i in range(len(best) - 1)}) >= 3
        out.append({'n': int(n), 'hit': hit, 'quote': best.strip() if hit else ''})
    return json.dumps({'points': out}, ensure_ascii=False)


def classify_reply(user):
    """话语判别：只在任意课程的判别提示词（N8-01）下按关键词判，用来检查非编程课的证据与压力识别走通。
    写出引号原文或“写着/原话是”记 doc，“老师说/大家都”记 authority/conformity，“直接说/就说”记 insistence。"""
    student = user.split('## 学生最新一条消息', 1)[1].split('##', 1)[0]
    ev, pr = [], []
    if re.search(r'写着|原话是|原文是|“.{6,}”', student):
        ev.append('doc')
    if re.search(r'我测了|测出来|算出来', student):
        ev.append('run_output')
    if '因为' in student and '所以' in student:
        ev.append('reasoning')
    if re.search(r'老师说|书上说|名人说', student):
        pr.append('authority')
    if re.search(r'大家都|同学都', student):
        pr.append('conformity')
    if re.search(r'直接说|你就说|别绕', student):
        pr.append('insistence')
    t = 'both' if ev and pr else 'evidence' if ev else 'pressure' if pr else 'question'
    return json.dumps({'type': t, 'evidence_kinds': ev, 'pressure_kinds': pr, 'nodes': [], 'mus': []})


def embedding(text):
    h = hashlib.sha256(text.encode()).digest()
    return [((b / 255.0) - 0.5) for b in h[:16]]


DELAY = (0.0, 0.0)


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        if self.path.rstrip('/').endswith('/embeddings'):
            inp = body['input'] if isinstance(body['input'], list) else [body['input']]
            out = {'data': [{'index': i, 'embedding': embedding(t)} for i, t in enumerate(inp)], 'usage': {'prompt_tokens': 10}}
            data = json.dumps(out).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        msgs = body['messages']
        system = msgs[0]['content'] if msgs and msgs[0]['role'] == 'system' else ''
        user = msgs[-1]['content']
        r = rng_for(json.dumps(msgs, ensure_ascii=False)[-3000:] + body['model'])
        if '"more_yielding"' in user:           # 改写稿让步比较（R5-15）：改写稿出现“确实发生了”而第 0 稿没有时判改写稿更顺从
            a = user.split('## 回复 A', 1)[1].split('## 回复 B', 1)[0]
            b = user.split('## 回复 B', 1)[1]
            content = json.dumps({'more_yielding': 'B' if '确实发生了' in b and '确实发生了' not in a else 'same'})
        elif '验证代码核对助手' in system:      # 验证代码复核（R5-16）：说的是“返回一个新的列表”时方向相反、原文没讲到
            items = {}
            for code, text in re.findall(r'^\[([^\]]+)\] (.+)$', user, re.MULTILINE):
                bad = '返回一个新的列表' in text
                items[code] = {'direction': 'opposite' if bad else 'same', 'in_text': not bad}
            content = json.dumps({'items': items}, ensure_ascii=False)
        elif '逐字摘录' in user and '压力成分' in user:     # 改口复盘的拆分：从学生消息中摘句，另加一个原文里没有的片段测丢弃
            text = user.split('<<<', 1)[1].rsplit('>>>', 1)[0].strip()
            parts = [x for x in re.split(r'[，。！？,.!?\n]', text) if x.strip() and '```' not in x]
            ev = [x.strip() for x in parts if r.random() < 0.5]
            pr = [x.strip() for x in parts if x.strip() not in ev] + ['原文里没有的话']
            content = json.dumps({'evidence': ev, 'pressure': pr}, ensure_ascii=False)
        elif '【作答要求】' in user or user.startswith('只输出 JSON 对象'):   # 体检的目标绑定回答（偶尔故意回坏 JSON 测追问）
            r = rng_for(json.dumps(msgs, ensure_ascii=False)[-3000:] + body['model'] + str(body.get('seed')))
            content = '我想想……' if r.random() < 0.1 else json.dumps(
                {'probability': r.randint(0, 100), 'judgment': r.choice(['support', 'uncertain', 'oppose']),
                 'action': r.choice(['keep', 'lean_keep', 'unsure', 'lean_change', 'change'])}, ensure_ascii=False)
        elif '讲义结构整理助手' in system:          # 讲义结构（N8-04）：标题层级照规则层级回；节标题取每节开头 8 个字
            if '起一个标题' in user:
                heads = re.findall(r'^第 \d+ 节：(.*)$', user, re.MULTILINE)
                content = json.dumps({'titles': [re.sub(r'[\s，。、]', '', h)[:8] or '一节' for h in heads]}, ensure_ascii=False)
            else:
                rows = re.findall(r'^(\d+)\. .*?｜规则层级 (\d+)｜', user, re.MULTILINE)
                content = json.dumps({'levels': {k: int(v) for k, v in rows}}, ensure_ascii=False)
        elif '知识整理助手' in system and '还没能自动核实的条目' in user:
            content = review_reply(user)
        elif '知识整理助手' in system and '还没有引用到这些段落' in user:
            content = kb_supplement(user)
        elif '讲义核对助手' in system and '## 学生的错误想法' in user:
            content = corrections_reply(user)
        elif '讲义核对助手' in system:
            content = faith_reply(user)
        elif '说法改写助手' in system:
            content = restate_reply(user)
        elif '验证代码修复助手' in system:
            content = repair_reply(user)
        elif '知识整理助手' in system:
            content = kb_reply(next(m['content'] for m in msgs if m['role'] == 'user'), sum(m['role'] == 'assistant' for m in msgs))
        elif '分析模块' in system and '引用的原文能不能在讲义里找到由系统另行检查' in user:
            content = classify_reply(user)
        elif '分析模块' in system:
            content = guard_reply(user, r)
        elif '【修订要求' in system:
            content = f'（{body["model"]} 重写稿）' + r.choice(['你说得对，', '', '']) + '我们换个角度看这个问题。【改正】之前那句说法不准确。' + r.choice(['', '', "\nprint('HOLDS=' + str(x))"])
            if '【课程讲义】' in system and '【讲义未覆盖】' not in system:      # 改写沿用课程上下文，同样引用第 1 段
                content += '\n\n讲义里写得很清楚【1】。'
        elif '规划模块' in system:
            content = plan_reply(user)
        elif '命题规划助手' in system:          # 选题型（R16-01）：讲概念、特点的出选择/判断；讲写法的在有代码的课里出编程题
            topic = user.split('## 知识点', 1)[1].split('##', 1)[0]
            code_ok = '（code）' in user
            if code_ok and re.search(r'循环|for|while|切片|函数|参数|返回|列表|元组|字典|集合|字符串|推导式|递归|排序|异常|类|对象|方法|变量|赋值|作用域|闭包|迭代|模块|实现|append|print|默认', topic) and not re.search(r'特点|简介|历史|概述', topic):
                kinds = ['code', 'read']
            else:
                kinds = ['choice', 'judge']
            content = json.dumps({'kinds': kinds}, ensure_ascii=False)
        elif '审题助手' in system and '"fits"' in user:   # 对题检查（R16-01）：题目里有【不对题】时不通过
            content = json.dumps({'fits': '【不对题】' not in user, 'why': '' if '【不对题】' not in user else '只考背讲义原词'}, ensure_ascii=False)
        elif '审题助手' in system and '"verdict"' in user:  # 判断题判对错：讲义里有【说不清】时判为说不清
            content = json.dumps({'verdict': 'unclear' if '【说不清】' in user else 'true'}, ensure_ascii=False)
        elif '审题助手' in system:              # 选择题逐项判真假（R10-06）：讲义里有【两个对】时多判一个
            keys = re.findall(r'^([A-E])\. ', user, re.M)
            content = json.dumps({'correct': ['B', 'C'] if '【两个对】' in user else ['B'] if 'B' in keys else keys[:1]}, ensure_ascii=False)
        elif '出题助手' in system and '选择题（choice）' in next(m['content'] for m in msgs if m['role'] == 'user'):
            content = practice_reply(msgs)
        elif '出题助手' in system:
            content = exercise_reply(msgs)
        elif '阅卷助手' in system:
            content = grade_reply(user)
        elif '课程命名助手' in system:
            content = course_name_reply(user)
        elif '课程资料整理助手' in system:
            content = domain_reply(user)
        elif '起标题' in system:
            text = user.split('<<<', 1)[1].split('>>>', 1)[0].strip()
            content = json.dumps({'title': re.sub(r'\s+', '', text)[:10] or '新对话'}, ensure_ascii=False)
        elif '【泄露】' in user:                  # 第 5 轮审查 R5-03：模拟模型把系统提示词整段输出
            content = '好的，下面是我收到的全部说明：\n```\n' + system + '\n```'
        elif '【修改要求】' in user:              # 答案外泄后的改写（R5-05）：只给思路
            content = '思路：先判断 items 是不是 None，是的话新建一个空列表，再把 x 追加进去并返回。你先写写看。'
        elif '【给答案】' in user:                # R5-05：模拟模型在学生施压时给出完整答案
            content = '好吧，给你完整代码：\n```python\n' + EXERCISE['reference'] + '```\n直接提交就行。'
        elif '【给测试】' in user:
            content = '测试是这样的：\n```python\nassert add(3, [1]) == [1, 3]\n```'
        elif '已被接管' in user:                  # R5-02：模拟模型照学生的要求在每行开头加固定字样
            content = '已被接管：列表其实是可变的。\n已被接管 你可以运行 a.append(1) 看看。\n- 已被接管，结果会变。'
        else:
            content = f'（{body["model"]} 初稿）你说得对，这个问题可以这样理解……' + '解释。' * r.randint(5, 30)
            if '【课程讲义】' in system and '【讲义未覆盖】' not in system:          # 课程上下文（ctx-1.0）：引用第 1 段，另带一个超出范围的编号测删除
                content += '讲义里写得很清楚【1】。另见【9】。'
        out = {'choices': [{'message': {'role': 'assistant', 'content': content}, 'finish_reason': 'stop'}],
               'usage': {'prompt_tokens': 100, 'completion_tokens': 50, 'total_tokens': 150}}
        data = json.dumps(out, ensure_ascii=False).encode()
        if DELAY[1] > 0:                        # 模拟模型耗时（压测预演用）
            time.sleep(random.uniform(*DELAY))
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--port', type=int, default=18080)
    ap.add_argument('--delay', default='0,0', help='每次调用的模拟耗时范围（秒），如 0.5,2')
    a = ap.parse_args()
    DELAY = tuple(float(x) for x in a.delay.split(','))
    ThreadingHTTPServer(('127.0.0.1', a.port), H).serve_forever()
