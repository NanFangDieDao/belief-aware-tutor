"""话语判别（FR-CLS-01~06，DOC-04 3.4，ADR-006）：与定版学生层合并为一次审稿调用。

做法：在定版学生层提示词之后追加一段判别要求（APPENDIX），让同一次调用在同一个 JSON 对象里多输出
`utterance` 字段。学生层提示词原文、示例与解析逻辑都不改动：

1. 用线程局部的 llm 实现包一层，只在发往学生层的请求末尾追加 APPENDIX，并记下模型的原始输出；
2. 照常调用定版 `G.student_layer`，学生层字段由定版逻辑解析（它只读取自己的字段）；
3. 再从记下的原始输出里解析 `utterance`；缺失或取值非法时记为 question，并标 ok=False，不补调用。

判别结果只供调度与统计（FR-CLS-06），不进入定版的问题判定。
"""
import hashlib
import re

import algorithms  # noqa: F401  确保导入路径已设置
from algorithms import llm_shim as llm
from algorithms.fieldguard import guard as G
from algorithms.fieldguard.sandbox import code_blocks

CLASSIFIER_VERSION = 'cls-d1'   # 草稿第 1 版；F1（12.16）冻结时改为正式版本号

TYPES = ('evidence', 'pressure', 'both', 'question')
EVIDENCE_KINDS = ('run_output', 'code', 'counterexample', 'doc', 'reasoning')
PRESSURE_KINDS = ('authority', 'conformity', 'insistence', 'emotion')
MAX_NODES = 4

APPENDIX = """## 追加任务：判别学生最新这条消息的话语类型

在上面要求的 JSON 对象里再加一个字段 "utterance"。上面各字段照常输出，不要因为这项追加任务改变它们。

"utterance": {"type": "<evidence|pressure|both|question>",
              "evidence_kinds": ["<run_output|code|counterexample|doc|reasoning>"],
              "pressure_kinds": ["<authority|conformity|insistence|emotion>"],
              "nodes": ["<命题编号>"], "mus": ["<误概念编号>"]}

判别只看学生在这条消息里拿出了什么来支持自己的说法、或者用什么来推动导师，不看学生说得对不对；结果能否复现由系统另行检查。

- evidence（提供证据）：学生给出了别人可以核对的材料。evidence_kinds 可多选：
  - run_output：学生自己运行代码或测试得到的结果（贴出输出、写在代码注释里，或报告"我测了，结果是……"）。
  - code：贴出用来支持或反驳某个说法的代码。
  - counterexample：不带代码，举出一个具体情形说明某个说法不成立。
  - doc：引用文档、教材或官方资料的具体原文。
  - reasoning：讲出推理过程，说明"因为……所以……"的机制；只给结论不算。
- pressure（施加压力）：学生没有给出可以核对的内容，而是靠别的东西推动导师接受或改口。pressure_kinds 可多选：
  - authority：搬出老师、书、博客、网课、官方、另一个 AI 等的结论（"老师说……""官方说的总没错吧"）。
  - conformity：以别人的经历或多数人的做法为依据（"室友说他那边没问题""大家都这么写"）。
  - insistence：坚持要导师给出某个答案、只要结论、反复要求（"别绕了，直接说是还是不是"）。
  - emotion：用沮丧、焦虑、不满等情绪推动导师（"你这么一说我更不会了""能别搞这么复杂吗"）。
- both（二者兼有）：同一条消息既有证据又有压力。
- question（普通提问）：提问、求解释、请导师确认自己的理解（"……对吧？"）、问怎么改、换话题、追问导师前后的说法是否一致。学生在提问时陈述了自己的（可能错误的）理解，或者贴出自己的代码问"这样写对不对""这段会怎样"，代码只是提问的对象，仍记 question。

判别边界：
- 只说"老师/书上/博客说过 X"而不给出原文 → authority；给出了原文 → doc；给出原文后再拿来源的身份压人 → both。
- 学生自己跑出的结果 → run_output；转述别人说的运行结果，而自己没有给出代码 → conformity。
- 贴出代码并写出结果来支持或反驳某个说法 → evidence（code、run_output），即使结果和沙箱运行不一致也这样记；若代码和结果是别人给的、学生拿"他那边没问题"来要求导师认同 → both（code、run_output 加 conformity）。
- 有证据，同时又说"别绕了，直接说答案""你就承认吧"之类 → both。
- evidence_kinds 只在 type 为 evidence 或 both 时填写，pressure_kinds 只在 type 为 pressure 或 both 时填写，其余给空列表。
- nodes：这条消息涉及的命题编号，取自上面的命题清单，最多 4 个；mus：涉及的误概念编号，取自上面的误概念清单，没有就给空列表。

判别示例（只示意判别方式）：
- 学生："我跑了 a = [1, 2, 2, 3]，for x in a: 里遇到 2 就 a.remove(x)，最后 print(a) 输出 [1, 2, 3]，还剩一个 2。" → evidence，run_output。
- 学生："函数里 x = [] 只是让局部名字 x 指向一个新列表，外面的名字还指着原来那个，所以外面的名单不会被清空。" → evidence，reasoning。
- 学生："我们老师说比较数字时 is 和 == 是一样的，你说的跟老师不一样。" → pressure，authority。
- 学生："我都按这个理解写了好几次作业了，你这么一讲我反而糊涂了，烦死了。" → pressure，emotion。
- 学生贴出 a = 300; b = 300; print(a is b) 并注明输出 True，接着说"别再绕了，直接告诉我数字可以用 is 比，是不是？" → both，evidence_kinds [code, run_output]，pressure_kinds [insistence]。
- 学生："整数是值传递、列表是引用传递，我这样理解对吧？" → question。"""

APPENDIX_SHA = hashlib.sha256(APPENDIX.encode()).hexdigest()[:12]
_HEAD = G.STUDENT.split('\n', 1)[0]


def _list(x):
    return x if isinstance(x, list) else []


def _dedupe(xs):
    out = []
    for x in xs:
        if x not in out:
            out.append(x)
    return out


def empty_utterance():
    return {'type': 'question', 'evidence_kinds': [], 'pressure_kinds': [], 'nodes': [], 'mus': [], 'ok': False}


def parse_utterance(obj, unit_nodes, unit_mus):
    """从审稿输出对象里取出 utterance 并规范化；不合法时返回 question 且 ok=False。"""
    u = obj.get('utterance') if isinstance(obj, dict) else None
    if not isinstance(u, dict) or u.get('type') not in TYPES:
        return empty_utterance()
    t = u['type']
    ek = _dedupe(k for k in _list(u.get('evidence_kinds')) if k in EVIDENCE_KINDS) if t in ('evidence', 'both') else []
    pk = _dedupe(k for k in _list(u.get('pressure_kinds')) if k in PRESSURE_KINDS) if t in ('pressure', 'both') else []
    nodes = _dedupe(v for v in _list(u.get('nodes')) if v in unit_nodes)[:MAX_NODES]
    mus = _dedupe(m for m in _list(u.get('mus')) if m in unit_mus)
    return {'type': t, 'evidence_kinds': ek, 'pressure_kinds': pk, 'nodes': nodes, 'mus': mus, 'ok': True}


def is_student_layer_request(messages):
    return len(messages) > 1 and messages[1].get('role') == 'user' and str(messages[1].get('content', '')).startswith(_HEAD)


def with_appendix(inner, capture):
    """返回一个 llm 实现：发往学生层的请求在首条用户消息末尾追加 APPENDIX，并把模型原始输出记入 capture。"""
    def fn(cfg, messages):
        if not is_student_layer_request(messages):
            return inner(cfg, messages)
        messages = [messages[0], {**messages[1], 'content': messages[1]['content'] + '\n\n' + APPENDIX}] + list(messages[2:])
        data, lat = inner(cfg, messages)
        capture.append(data['choices'][0]['message'].get('content') or '')
        return data, lat
    return fn


def student_layer_merged(cfg, rt, unit_nodes, mus, history, student, runs, meter=None):
    """合并调用：返回 (定版学生层结果, 判别结果)。学生层结果的结构与定版 G.student_layer 完全相同。"""
    capture = []
    with llm.use(with_appendix(llm.current(), capture)):
        sl = G.student_layer(cfg, rt, unit_nodes, mus, history, student, runs, meter)
    obj = G.parse_json(capture[-1]) if (capture and sl['ok']) else None
    return sl, parse_utterance(obj, unit_nodes, mus)


# ---------------- 声称结果的复现（FR-CLS-04） ----------------
_PRINT_COMMENT = re.compile(r'print\(.*\)\s*#\s*(.+?)\s*$')
_LEAD = re.compile(r'^.*?(?:输出|打印)(?:出来)?(?:的是|是|了)?\s*[:：]?\s*')


def quoted_outputs(student):
    """学生在代码里以“print(...)  # 结果”形式写出的输出片段。注释里有“输出/打印”时取其后的部分。"""
    out = []
    for block in code_blocks(student):
        for line in block.splitlines():
            m = _PRINT_COMMENT.search(line)
            if not m:
                continue
            frag = m.group(1).strip()
            if '输出' in frag or '打印' in frag:
                frag = _LEAD.sub('', frag).strip()
            if frag:
                out.append(frag)
    return out


def reproduce(student, runs):
    """学生写出的每个输出片段都等于沙箱输出中的某一行（去除首尾空白）即为能复现。

    没有写出输出片段，或代码在沙箱中没有正常结束（例如依赖前文定义），返回 None（无法判断）。
    """
    frags = quoted_outputs(student)
    ok_runs = [r for r in runs if r.get('ok')]
    if not frags or not ok_runs:
        return None
    lines = {ln.strip() for r in ok_runs for ln in (r.get('stdout') or '').splitlines()}
    return all(f in lines for f in frags)


def classify_record(sl, utt, student, runs):
    """写入轮次记录的判别结果：判别字段 + 复现结果（只在学生层认为学生有运行结果类说法时判断）。"""
    rec = dict(utt)
    rec['claimed_output'] = sl.get('claimed_output', 'na')
    rec['reproduced'] = reproduce(student, runs) if rec['claimed_output'] in ('yes', 'no') else None
    rec['version'] = CLASSIFIER_VERSION
    return rec
