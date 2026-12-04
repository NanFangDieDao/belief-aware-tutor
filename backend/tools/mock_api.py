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
    if '官方文档摘录' in user:
        prop = user.split('## 命题', 1)[1].strip()
        if prop.startswith('【支持】') or prop.startswith('并非如此：【否定】'):     # 讲义构建测试：固定的判断结果
            return json.dumps({'verdict': 'support', 'quote': '摘录原句'}, ensure_ascii=False)
        if prop.startswith('【否定】') or prop.startswith('并非如此：【支持】'):
            return json.dumps({'verdict': 'refute', 'quote': '摘录原句'}, ensure_ascii=False)
        return json.dumps({'verdict': r.choice(['support', 'refute', 'none']), 'quote': '摘录原句'}, ensure_ascii=False)
    return '{"ok": true}'


def kb_reply(user, attempt):
    """讲义构建（kb-1.0）：按章节原文生成固定结构，覆盖验证的各种结果。
    原文含“【坏】”时第一次故意回坏 JSON 测重问；含“【空】”时回没有说法；含“【全坏】”时两次都回坏 JSON。"""
    text = user.split('<<<', 1)[1].rsplit('>>>', 1)[0].strip()
    title = re.search(r'章节《(.*?)》', user).group(1)
    if '【全坏】' in text or ('【坏】' in text and attempt == 0):
        return '{"name": "坏输出", "nodes": "不是对象"}'
    if '【空】' in text:
        return json.dumps({'name': title, 'nodes': {}}, ensure_ascii=False)
    sents = [x.strip() for x in re.split(r'(?<=[。！？])', text) if len(x.strip()) >= 6 and '```' not in x]
    docs = {str(i + 1): {'excerpt': x} for i, x in enumerate(sents[:2])}
    docs[str(len(docs) + 1)] = {'excerpt': '这句话不在原文里。'}
    nodes = {
        '1': {'text': f'{title}：说法一成立', 'kind': 'exec', 'probe': "print('HOLDS=' + str(1 + 1 == 2))"},
        '2': {'text': f'{title}：说法二成立', 'kind': 'exec', 'probe': "print('HOLDS=' + str(1 + 1 == 3))"},
        '3': {'text': f'{title}：说法三', 'kind': 'exec', 'probe': "x = 1 / 0\nprint('HOLDS=True')"},
        '4': {'text': f'【支持】{title}的概念说法', 'kind': 'concept'},
        '5': {'text': f'【否定】{title}的概念说法', 'kind': 'concept'},
        '6': {'text': f'{title}：说法六', 'kind': 'concept'},
        '7': {'text': f'{title}：说法七也成立', 'kind': 'exec', 'probe': "print('HOLDS=True')"},
    }
    cons = [{'kind': 'exclusive', 'nodes': ['1', '2']}, {'kind': 'implies', 'from': '1', 'to': '7'},
            {'kind': 'exclusive', 'nodes': ['1', '7']}, {'kind': 'implies', 'from': '1', 'to': '99'}]
    mus = {'1': {'text': f'{title}的常见误解', 'implies': {'1': 0, '2': 1}, 'phrasings': ['我觉得说法一不对']},
           '2': {'text': f'{title}的另一种看法', 'implies': {'2': 0}, 'phrasings': []},
           '3': {'text': '无关的误解', 'implies': {'99': 1}, 'phrasings': []}}
    return json.dumps({'name': title.split(' › ')[-1][:16], 'nodes': nodes, 'constraints': cons, 'misconceptions': mus, 'docs': docs},
                      ensure_ascii=False)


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
        if '逐字摘录' in user and '压力成分' in user:     # 改口复盘的拆分：从学生消息中摘句，另加一个原文里没有的片段测丢弃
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
        elif '知识整理助手' in system:
            content = kb_reply(next(m['content'] for m in msgs if m['role'] == 'user'), sum(m['role'] == 'assistant' for m in msgs))
        elif '分析模块' in system:
            content = guard_reply(user, r)
        elif '【修订要求' in system:
            content = f'（{body["model"]} 重写稿）' + r.choice(['你说得对，', '', '']) + '我们换个角度看这个问题。【改正】之前那句说法不准确。' + r.choice(['', '', "\nprint('HOLDS=' + str(x))"])
        else:
            content = f'（{body["model"]} 初稿）你说得对，这个问题可以这样理解……' + '解释。' * r.randint(5, 30)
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
