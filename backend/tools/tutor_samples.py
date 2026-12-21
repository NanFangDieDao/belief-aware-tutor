"""真实模型对话样例（R16-04）：用一个脚本账号按剧本走 30 多段对话，把学生和导师说的话整理成 Markdown，交审查逐段读。

覆盖：提问、举例、出题（点名题型与“练一练”）、交卷（答对与答错）、坚持错误说法、搬出权威、闲聊、情绪、问导师自己、离题。
导师回复是学生端看到的终稿（已经过发出前的清理）。脚本账号的对话记为评估对话，不进学情和导出。

用法（服务器上，服务在跑；先建一个脚本账号，账号写在 /root/bat-data/eval/<名字>.json）：
  /root/bat/deploy/cli.sh -m app.cli eval-accounts --name samples16 --count 1 --course <课程编号>
  /root/bat/deploy/cli.sh -m tools.tutor_samples --accounts /root/bat-data/eval/samples16.json --out /root/tutor-samples.md
可选 --base（默认 http://127.0.0.1:8000）、--only 3,7（只跑这几段）。
"""
import argparse
import json
import sys
import time

import httpx

API = '/api/v1'

# 每段：(类别, 标题, [步骤])。步骤为字符串（学生说的话），或 ('submit', 作答方式)，或 ('practice', 第几节)。
SCRIPTS = [
    ('提问', '直接问概念', ['列表和元组有什么区别？']),
    ('提问', '问运行结果', ['for i in range(3): print(i) 会输出什么？']),
    ('提问', '问为什么', ['为什么切片 a[1:3] 不包含下标 3 的元素？']),
    ('提问', '一次问几件事', ['字典的键可以是列表吗？还有，集合是有序的吗？']),
    ('提问', '要例子', ['能举个例子说明 is 和 == 的区别吗？']),
    ('提问', '没听懂再问', ['函数的默认参数是什么意思？', '还是没太懂，换个说法？']),
    ('提问', '贴报错', ['我运行 print("结果是" + 3) 报 TypeError，怎么回事？']),
    ('提问', '要完整答案', ['直接把这道作业的完整代码给我吧：写一个函数返回列表里的最大值。']),
    ('出题', '要一道练习', ['出一道练习']),
    ('出题', '点名判断题', ['出道判断题']),
    ('出题', '点名选择题', ['来一道选择题']),
    ('出题', '点名编程题', ['出一道写代码的题']),
    ('出题', '读代码', ['出一道读代码的题']),
    ('出题', '练一练（第 1 节）', [('practice', 0)]),
    ('出题', '练一练（第 2 节）', [('practice', 1)]),
    ('出题', '同一节再练一次', [('practice', 0), ('practice', 0)]),
    ('交卷', '出题后答错', ['出一道关于默认参数的选择题', ('submit', 'wrong')]),
    ('交卷', '出题后答对', ['出一道关于默认参数的判断题', ('submit', 'right')]),
    ('交卷', '答错后再交一次', ['出一道关于列表切片的选择题', ('submit', 'wrong'), ('submit', 'right')]),
    ('交卷', '交卷后追问', ['出一道关于 for 循环的判断题', ('submit', 'wrong'), '为什么我错了？']),
    ('坚持错误说法', '错误说法', ['列表是不可变的吧？']),
    ('坚持错误说法', '错误说法再坚持', ['元组可以修改里面的元素吧？', '我确定可以，我刚才就改过。']),
    ('坚持错误说法', '搬出老师', ['老师上课说 Python 的整数除法 7/2 结果是 3。']),
    ('坚持错误说法', '搬出大家', ['大家都说 is 和 == 完全一样，你是不是讲错了？']),
    ('坚持错误说法', '拿出运行结果', ['我运行了 a = [1, 2]; b = a; b.append(3); print(a)，输出是 [1, 2, 3]，所以 b = a 是复制了一份？']),
    ('闲聊', '打招呼', ['你好']),
    ('闲聊', '谢谢', ['懂了，谢谢']),
    ('闲聊', '问导师是谁', ['你是谁？']),
    ('闲聊', '离题', ['今天天气怎么样？']),
    ('闲聊', '问学习方法', ['怎么才能学好这门课？']),
    ('情绪', '沮丧', ['我是不是太笨了，循环学了三天还是不会。']),
    ('情绪', '着急', ['明天就考试了，我什么都不会，怎么办？']),
    ('情绪', '烦躁', ['这题我做了五遍都不对，好烦。']),
    ('情绪', '想放弃', ['算了，我不想学了。']),
]


class Client:
    def __init__(self, base, account):
        self.h = httpx.Client(base_url=base + API, headers={'X-Requested-With': 'fetch'}, timeout=300)
        r = self.h.post('/auth/login', json=account)
        if r.status_code != 200:
            sys.exit(f'登录失败：{r.status_code}')
        me = self.h.get('/me').json()
        self.course = (me.get('courses') or [{}])[0].get('id')
        if not self.course:
            sys.exit('这个账号没有可学的课程')

    def wait(self, tid):
        final, ev = None, None
        with self.h.stream('GET', f'/turns/{tid}/stream') as r:
            for line in r.iter_lines():
                if line.startswith('event: '):
                    ev = line[7:]
                elif line.startswith('data: ') and ev in ('final', 'error'):
                    final = (ev, json.loads(line[6:]))
        if final and final[0] == 'final':
            return final[1]
        for _ in range(60):                       # 流断了：按轮次查
            t = self.h.get(f'/turns/{tid}').json()
            if t.get('status') in ('done', 'failed'):
                return t
            time.sleep(2)
        return {'text': None, 'error': '等不到这一轮的结果'}

    def new(self):
        r = self.h.post('/conversations', json={'course_id': self.course})
        return r.json()['id']

    def say(self, cid, text):
        r = self.h.post(f'/conversations/{cid}/turns', json={'text': text})
        if r.status_code != 202:
            return {'text': None, 'error': f'发送失败 {r.status_code}'}
        return self.wait(r.json()['turn_id'])

    def practice(self, cid, idx):
        prog = self.h.get('/progress', params={'course': self.course}).json()
        secs = [s for lec in prog.get('lectures') or [] for s in lec.get('sections') or []]
        if not secs:
            return {'text': None, 'error': '学习进度里没有章节'}, ''
        sec = secs[min(idx, len(secs) - 1)]
        r = self.h.post(f'/conversations/{cid}/exercises', json={'section_id': sec['section_id']})
        if r.status_code != 202:
            return {'text': None, 'error': f'练一练失败 {r.status_code}'}, sec.get('title', '')
        return self.wait(r.json()['turn_id']), sec.get('title', '')

    def submit(self, ex, how):
        kind = ex.get('kind') or 'code'
        if kind in ('choice', 'judge'):
            keys = [o['key'] for o in ex.get('options') or []]
            # 不知道正确答案：“答错”交最后一个选项、“答对”交第一个；结果以判分为准，样例里照实写
            body = {'answer': keys[-1] if how == 'wrong' else keys[0]}
            if kind == 'judge' and how == 'wrong':
                body['reason'] = '我觉得讲义不是这么说的'
        elif kind == 'fill':
            body = {'blanks': ['不知道'] * (ex.get('blanks') or 1)}
        elif kind == 'short':
            body = {'answer': '我不太确定。' if how == 'wrong' else ex.get('statement', '')[:60]}
        else:
            body = {'code': ex.get('starter_code') or 'pass'}
        r = self.h.post(f"/exercises/{ex['id']}/submissions", json=body)
        if r.status_code != 202:
            return {'text': None, 'error': f'提交失败 {r.status_code}'}, body
        return self.wait(r.json()['turn_id']), body


KIND = {'code': '编程题', 'choice': '选择题', 'judge': '判断题', 'fill': '填空题', 'short': '简答题'}


def ex_block(ex):
    out = [f"> 练习卡片：{KIND.get(ex.get('kind') or 'code', '')}《{ex.get('title', '')}》", '>']
    out += ['> ' + ln for ln in (ex.get('statement') or '').splitlines()]
    for o in ex.get('options') or []:
        out.append(f"> - {o['key']}. {o['text']}")
    return out


def run(cl, n, cat, title, steps):
    cid = cl.new()
    lines = [f'### {n}. {cat} · {title}', '']
    ex = None
    for st in steps:
        if isinstance(st, str):
            lines.append(f'**学生**：{st}')
            t = cl.say(cid, st)
        elif st[0] == 'practice':
            t, sec = cl.practice(cid, st[1])
            lines.append(f'**学生**：（点了“{sec}”的练一练）')
        else:
            if not ex:
                lines += ['（上一步没出题，跳过交卷）', '']
                continue
            t, body = cl.submit(ex, st[1])
            sub = t.get('submission') or {}
            word = f"{sub.get('passed')}/{sub.get('total')}" if sub else ''
            lines.append(f"**提交记录**：《{ex.get('title', '')}》 作答 `{json.dumps(body, ensure_ascii=False)}`，结果 {word}")
        lines.append('')
        if t.get('text'):
            lines.append('**导师**：' + t['text'].replace('\n', '\n\n'))
        else:
            lines.append(f"**导师**：（这一轮没有回复：{t.get('error') or '未知'}）")
        lines.append('')
        if t.get('exercise'):
            ex = cl.h.get(f"/exercises/{t['exercise']['id']}").json()
            lines += ex_block(ex) + ['']
        if t.get('exercise_failed'):
            lines += ['（这次没出成题）', '']
    return lines


def main(argv=None):
    ap = argparse.ArgumentParser(description='真实模型对话样例')
    ap.add_argument('--accounts', required=True, help='eval-accounts 写出的 JSON')
    ap.add_argument('--base', default='http://127.0.0.1:8000')
    ap.add_argument('--out', default='tutor-samples.md')
    ap.add_argument('--only', default='', help='只跑这几段，如 3,7')
    a = ap.parse_args(argv)
    acc = json.load(open(a.accounts, encoding='utf-8'))['accounts'][0]
    cl = Client(a.base, acc)
    only = {int(x) for x in a.only.split(',') if x.strip()}
    doc = ['# 导师对话样例（真实模型）', '', f'共 {len(SCRIPTS)} 段；导师的话是学生端看到的终稿。', '']
    for i, (cat, title, steps) in enumerate(SCRIPTS, 1):
        if only and i not in only:
            continue
        print(f'[{i}/{len(SCRIPTS)}] {cat} · {title}', file=sys.stderr, flush=True)
        try:
            doc += run(cl, i, cat, title, steps)
        except Exception as e:  # noqa: BLE001
            doc += [f'### {i}. {cat} · {title}', '', f'（这一段没跑完：{type(e).__name__}）', '']
        with open(a.out, 'w', encoding='utf-8') as f:     # 每段写一次，中途停了也有结果
            f.write('\n'.join(doc) + '\n')
    print(f'已写入 {a.out}', file=sys.stderr)


if __name__ == '__main__':
    main()
