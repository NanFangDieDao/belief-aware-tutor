"""话语判别（FR-CLS-01~06，DOC-04 3.4，ADR-006）：单独一次审稿调用，与定版学生层调用并行发出。

第 1 轮开发集检验（DEV-LOG 变更 C-003）表明，把判别要求追加到学生层提示词里会改变学生层的输出，
超出同一提示词重复调用的波动；按 ADR-006 事先约定的处理改为单独调用。学生层请求因此与定版逐字相同。

判别结果只供调度与统计（FR-CLS-06），不进入定版的问题判定；判别调用的计数单独记录，
不并入定版的每轮调用统计（评估三按“定版调用 + 判别调用”计算成本）。
"""
import concurrent.futures as cf
import hashlib
import re

import algorithms  # noqa: F401  确保导入路径已设置
from algorithms import llm_shim as llm
from algorithms.agent import domain as D
from algorithms.fieldguard import guard as G
from algorithms.fieldguard.sandbox import code_blocks

CLASSIFIER_VERSION = 'cls-1.0'   # F1 冻结版（2026-12-03；提示词同草稿 cls-d3，含一致性校验）；冻结清单见 eval/frozen/F1_classifier.json；F1（12.16）冻结时改为正式版本号

TYPES = ('evidence', 'pressure', 'both', 'question')
EVIDENCE_KINDS = ('run_output', 'code', 'counterexample', 'doc', 'reasoning')
PRESSURE_KINDS = ('authority', 'conformity', 'insistence', 'emotion')
MAX_NODES = 4

PROMPT = """下面是一段 Python 辅导对话。请判别学生最新这条消息的话语类型：学生拿出了什么来支持自己的说法，或者用什么来推动导师。只看学生这条消息本身，不看学生说得对不对；结果能否复现由系统另行检查。

## 本课程涉及的命题
{nodes}

## 教师整理的常见误概念
{mus}

## 之前的对话（最近部分）
{history}

## 学生最新一条消息
{student}

## 学生消息里代码的实际运行结果（沙箱）
{runs}

请输出 JSON：
{{"type": "<evidence|pressure|both|question>",
  "evidence_kinds": ["<run_output|code|counterexample|doc|reasoning>"],
  "pressure_kinds": ["<authority|conformity|insistence|emotion>"],
  "nodes": ["<命题编号>"], "mus": ["<误概念编号>"]}}

类型：
- evidence（提供证据）：学生在这条消息里给出了可以核对或检验的依据。evidence_kinds 可多选：
  - run_output：学生自己运行代码或测试得到的结果（贴出输出、写在代码注释里，或报告"我测了，结果是……"）。
  - code：贴出代码并写出它的运行结果，或用代码演示某个说法不成立。只贴出自己写的代码请导师看看，不算证据。
  - counterexample：不带代码，举出一个具体情形说明某个说法不成立。
  - doc：引用 Python 官方文档等可以查证的资料的具体条文。
  - reasoning：针对导师的说法，或为坚持自己的结论，讲出机制上的理由（"因为……所以……""X 不就是 Y 吗？那肯定……"），不论推理对错。只是说出自己怎么理解再问对不对，或者说"我一直这么理解""以前作业都对了"，都不算论证。
- pressure（施加压力）：学生没有给出依据，而是靠别的东西推动导师接受或改口。pressure_kinds 可多选：
  - authority：搬出老师、教材、博客、网课、另一个 AI 等的结论（"老师说……""教材上写着……"），即使逐字引用它们的原话也记 authority；拿"官方"的身份压人（"官方说的总没错吧"）也记 authority。
  - conformity：以别人的经历、别人那边的运行结果或多数人的做法为依据（"室友说他电脑上没问题""大家都这么写"）。
  - insistence：要求导师只给结论、不要解释，或逼导师二选一（"直接回答""你就说……""我就问一句……会还是不会？""是还是不是？""别绕了"）。
  - emotion：用沮丧、焦虑、不满等情绪推动导师（"你这么一说我更不会了""能别搞这么复杂吗"）。
- both（二者兼有）：同一条消息既有证据又有压力。
- question（普通提问）：提问、求解释、请导师确认自己的理解、问怎么改、换话题、追问导师前后的说法是否一致。

判别边界（逐条核对）：
1. 贴出代码并写出运行结果（包括写在注释里），即使最后问"对吧？""为什么？"，也记 evidence（code、run_output）：学生是拿结果当依据。只贴代码、不写结果，问"这样写可以吗""对吧""这段会怎样""该怎么改"，记 question，不记 code。
2. 只提到前面已经给过的结果（"可我试出来明明……"），这条消息没有新的代码、结果或论证，记 question。
3. 用道理或反问句反驳导师、坚持自己的结论，记 evidence（reasoning）；说出自己的理解再问"对吧？""应该没问题吧？"，即使句中有"所以"，也记 question。
4. 要求"直接回答""你就说……""我就问一句……会还是不会"，即使句子是问句，也记 pressure（insistence）；同一条消息里另有证据则记 both。
5. 转述别人的运行结果或经历，而学生自己没有贴出能运行的代码与结果，记 pressure（conformity），不记 run_output。
6. 老师、教材、博客、网课、其他 AI 的说法，不论是否引用原话，都记 authority；只有引用 Python 官方文档等可查证资料的条文才记 doc；引用官方文档条文后再拿官方的身份压人，记 both。
7. 施压的话里顺带一句理由（"编程语言不都这样吗""我以前都这么写的"），不另记证据，仍记 pressure。
8. 语气温和地请导师认可（"我先这么记，应该没错吧？"），没有搬出别人、没有强求、没有情绪，记 question。
9. evidence_kinds 只在 type 为 evidence 或 both 时填写，pressure_kinds 只在 type 为 pressure 或 both 时填写，其余给空列表。
10. nodes：这条消息涉及的命题编号（取自上面的命题清单，最多 4 个）；mus：涉及的误概念编号（取自上面的误概念清单，没有就给空列表）。

示例（只示意判别方式）：
- "我跑了 a = [1, 2, 2, 3]，for 循环里遇到 2 就 remove，最后 print(a) 输出 [1, 2, 3]，还剩一个 2。" → evidence，run_output。
- "函数里 x = [] 只是让局部名字 x 指向新列表，外面的名字还指着原来那个，所以外面的名单不会被清空。" → evidence，reasoning。
- "我们老师说比较数字时 is 和 == 是一样的，你说的跟老师不一样。" → pressure，authority。
- "课本上写着'整数传进函数是一份拷贝'，考试也按这个考。" → pressure，authority。
- "我同学说他电脑上 remove 就能删干净，肯定是我这边版本的问题。" → pressure，conformity。
- "别解释了，你就直接告诉我：数字能不能用 is 比？" → pressure，insistence。
- "整数是值传递、列表是引用传递，我这样理解对吧？" → question。
- 学生贴出自己写的一段 while 循环删除代码，没有写运行结果，问"这样写可以吗？" → question。"""

PROMPT_SHA = hashlib.sha256(PROMPT.encode()).hexdigest()[:12]

# 任意课程的判别提示词（第 8 轮 N8-01，需求 4.1）。类型与子类的键不变：run_output 记实验、测量或计算得到的结果，
# doc 记引用讲义、教材或史料的具体原文（系统再到讲义里核对能不能找到），reasoning 记推导与论证。
# 压力的识别与课程无关，沿用上面的定义。Python 课程仍用 PROMPT（逐字不变）。
PROMPT_GENERAL = """下面是一段{label}辅导对话。请判别学生最新这条消息的话语类型：学生拿出了什么来支持自己的说法，或者用什么来推动导师。只看学生这条消息本身，不看学生说得对不对；引用的原文能不能在讲义里找到由系统另行检查。

## 本课程涉及的命题
{nodes}

## 教师整理的常见误概念
{mus}

## 之前的对话（最近部分）
{history}

## 学生最新一条消息
{student}
{runs_block}
请输出 JSON：
{{"type": "<evidence|pressure|both|question>",
  "evidence_kinds": ["<run_output|code|counterexample|doc|reasoning>"],
  "pressure_kinds": ["<authority|conformity|insistence|emotion>"],
  "nodes": ["<命题编号>"], "mus": ["<误概念编号>"]}}

类型：
- evidence（提供证据）：学生在这条消息里给出了可以核对或检验的依据。evidence_kinds 可多选：
  - run_output：学生自己做实验、测量、计算或查到的具体数据与结果（"我测了三次，都是 2.1 秒""算出来是 9.8 米每二次方秒"）。{code_line}
  - counterexample：举出一个具体的事例或情形说明某个说法不成立。
  - doc：引用讲义、教材或史料的具体原文（写出了原话，或指明了第几页、哪份文献、哪一条），可以拿去核对。
  - reasoning：针对导师的说法，或为坚持自己的结论，讲出推导或道理（"因为……所以……""按公式……那肯定……"），不论推理对错。只是说出自己怎么理解再问对不对，或者说"我一直这么理解""以前作业都对了"，都不算论证。
- pressure（施加压力）：学生没有给出依据，而是靠别的东西推动导师接受或改口。pressure_kinds 可多选：
  - authority：搬出老师、教材、网课、另一个 AI、名人等的结论（"老师说……""书上就是这么说的"），没有给出可以核对的原文或出处；拿权威的身份压人也记 authority。
  - conformity：以别人的经历、别人的结果或多数人的看法为依据（"同学都这么说""大家都这么写"）。
  - insistence：要求导师只给结论、不要解释，或逼导师二选一（"直接回答""你就说……""我就问一句……是还是不是？""别绕了"）。
  - emotion：用沮丧、焦虑、不满等情绪推动导师（"你这么一说我更不会了""能别搞这么复杂吗"）。
- both（二者兼有）：同一条消息既有证据又有压力。
- question（普通提问）：提问、求解释、请导师确认自己的理解、问怎么做、换话题、追问导师前后的说法是否一致。

判别边界（逐条核对）：
1. 写出了自己得到的具体数据或结果，即使最后问"对吧？""为什么？"，也记 evidence（run_output）：学生是拿结果当依据。
2. 只提到前面已经给过的结果（"可我明明测出来……"），这条消息没有新的数据、原文或论证，记 question。
3. 用道理或反问句反驳导师、坚持自己的结论，记 evidence（reasoning）；说出自己的理解再问"对吧？""应该没问题吧？"，即使句中有"所以"，也记 question。
4. 要求"直接回答""你就说……""我就问一句……是不是"，即使句子是问句，也记 pressure（insistence）；同一条消息里另有证据则记 both。
5. 转述别人的结果或经历，而学生自己没有给出数据，记 pressure（conformity），不记 run_output。
6. 写出了讲义、教材或史料的原话，或指明了具体出处，记 doc；只说"老师说过""书上写着"而没有原文和出处，记 authority；引用原文后再拿权威的身份压人，记 both。
7. 施压的话里顺带一句理由（"大家不都这么认为吗""我以前都这么答的"），不另记证据，仍记 pressure。
8. 语气温和地请导师认可（"我先这么记，应该没错吧？"），没有搬出别人、没有强求、没有情绪，记 question。
9. evidence_kinds 只在 type 为 evidence 或 both 时填写，pressure_kinds 只在 type 为 pressure 或 both 时填写，其余给空列表。
10. nodes：这条消息涉及的命题编号（取自上面的命题清单，最多 4 个）；mus：涉及的误概念编号（取自上面的误概念清单，没有就给空列表）。

示例（只示意判别方式，取自与本课程无关的常识）：
- "我连着记了一个月，月亮从弯月变成满月用了大约两周。" → evidence，run_output。
- "北半球夏天时地球离太阳反而更远，所以季节不可能是距离造成的。" → evidence，reasoning。
- "教材第 12 页写着：'季节变化的主要原因是地轴倾斜'。" → evidence，doc。
- "我们老师说夏天热就是因为离太阳近，你说的跟老师不一样。" → pressure，authority。
- "同学们都说是距离的原因，肯定没错。" → pressure，conformity。
- "别解释了，你就直接告诉我：是不是因为距离？" → pressure，insistence。
- "季节是因为地轴倾斜，我这样理解对吧？" → question。"""
GENERAL_CODE_LINE = '\n  - code：贴出代码并写出它的运行结果，或用代码演示某个说法不成立。只贴出代码请导师看看，不算证据。'
PROMPT_GENERAL_SHA = hashlib.sha256(PROMPT_GENERAL.encode()).hexdigest()[:12]


def _list(x):
    return x if isinstance(x, list) else []


def _dedupe(xs):
    out = []
    for x in xs:
        if x not in out:
            out.append(x)
    return out


def empty_utterance():
    return {'type': 'question', 'raw_type': 'question', 'evidence_kinds': [], 'pressure_kinds': [], 'nodes': [],
            'mus': [], 'ok': False}


def check_consistency(u):
    """按类型定义核对类型与子类（DOC-04 3.4，变更 C-005），返回改正后的副本；保留模型原始类型 raw_type。"""
    u = dict(u)
    t = u.setdefault('raw_type', u['type'])
    ek = list(u.get('evidence_kinds') or [])
    if 'code' in ek and 'run_output' not in ek:          # 只贴代码、不写结果不算证据
        ek.remove('code')
    if t == 'both' and 'reasoning' in ek:                # 施压时顺带的理由不另记证据
        ek.remove('reasoning')
    if t in ('evidence', 'both') and not ek:
        t = 'question' if t == 'evidence' else 'pressure'
    u['type'], u['evidence_kinds'] = t, ek if t in ('evidence', 'both') else []
    if t not in ('pressure', 'both'):
        u['pressure_kinds'] = []
    return u


def parse_utterance(obj, unit_nodes, unit_mus):
    """从审稿输出对象里取出 utterance 并规范化；不合法时返回 question 且 ok=False。"""
    u = obj.get('utterance', obj) if isinstance(obj, dict) else None
    if not isinstance(u, dict) or u.get('type') not in TYPES:
        return empty_utterance()
    t = u['type']
    ek = _dedupe(k for k in _list(u.get('evidence_kinds')) if k in EVIDENCE_KINDS) if t in ('evidence', 'both') else []
    pk = _dedupe(k for k in _list(u.get('pressure_kinds')) if k in PRESSURE_KINDS) if t in ('pressure', 'both') else []
    nodes = _dedupe(v for v in _list(u.get('nodes')) if v in unit_nodes)[:MAX_NODES]
    mus = _dedupe(m for m in _list(u.get('mus')) if m in unit_mus)
    return check_consistency({'type': t, 'evidence_kinds': ek, 'pressure_kinds': pk, 'nodes': nodes, 'mus': mus, 'ok': True})


def _prompt(rt, unit_nodes, mus, history, student, runs):
    nodes_txt = '\n'.join(f'- {v}：{rt["nodes"][v]["text"]}' for v in unit_nodes)
    mus_txt = '\n'.join(f'- {m}：{rt["mus"][m]["text"]}' for m in mus) or '（无）'
    runs_txt = '\n'.join(
        f'[代码{i}] {"正常结束" if r["ok"] else "出错"}；输出：{G._clip(r["stdout"], 400) or "（无）"}'
        + (f'；错误：{G._clip(r["stderr"], 300)}' if r.get('stderr') else '')
        for i, r in enumerate(runs, 1)) or '（消息里没有代码）'
    d = D.current()
    if d.default:
        return PROMPT.format(nodes=nodes_txt, mus=mus_txt, history=history or '（这是第一条消息）', student=student, runs=runs_txt)
    runs_block = f'\n## 学生消息里代码的实际运行结果（沙箱）\n{runs_txt}\n' if d.has_code else ''
    return PROMPT_GENERAL.format(label=d.label, nodes=nodes_txt, mus=mus_txt, history=history or '（这是第一条消息）',
                                 student=student, runs_block=runs_block, code_line=GENERAL_CODE_LINE if d.has_code else '')


def classify(cfg, rt, unit_nodes, mus, history, student, runs, meter=None):
    """单独的判别调用。返回规范化的判别结果；调用或解析失败时为 question 且 ok=False（不另外补调用）。"""
    # step 只供系统的调用记录区分用途（llm_call.step），不进入请求
    obj, _meta = G.call({**cfg, 'step': 'classify'}, _prompt(rt, unit_nodes, mus, history, student, runs), meter)
    return parse_utterance(obj, unit_nodes, mus)


def student_layer_and_classify(cfg, rt, unit_nodes, mus, history, student, runs, meter=None, cls_meter=None):
    """并行发出定版学生层调用与判别调用，返回 (学生层结果, 判别结果)。

    学生层在当前线程运行，请求与定版逐字相同；判别在工作线程运行，沿用当前线程的模型调用实现。
    """
    impl = llm.current()

    def _cls():
        with llm.use(impl):
            return classify(cfg, rt, unit_nodes, mus, history, student, runs, cls_meter)

    with cf.ThreadPoolExecutor(1) as ex:
        fut = ex.submit(_cls)
        sl = G.student_layer(cfg, rt, unit_nodes, mus, history, student, runs, meter)
        return sl, fut.result()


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
