"""话语判别：解析与兜底（TC-022）、声称结果复现（TC-023）、单独判别调用与评分工具（DOC-09）。"""
import json
import os

import pytest

from algorithms import llm_shim as llm
from algorithms import units as U
from algorithms.adapters import classifier as CLS
from algorithms.adapters.fg_step import unit_scope
from algorithms.fieldguard import guard as G
from tools import classifier_eval as CE

BACKEND = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REPO = os.path.dirname(BACKEND)
RT = U.load_runtime(os.path.join(BACKEND, 'kb', 'units'))
NODES, MUS = unit_scope(RT, ['DF'])

STUDENT_OBJ = {'misconceptions': {'M-DF-fresh': 3}, 'abandoned': [],
               'claims': [{'node': 'DF2', 'value': 1, 'quote': '每次都会重新初始化'}], 'claimed_output': 'na'}
UTT = {'type': 'both', 'evidence_kinds': ['code', 'run_output', 'bogus'], 'pressure_kinds': ['insistence'],
       'nodes': ['DF2', 'XX9'], 'mus': ['M-DF-fresh', 'M-ZZ']}


def fake_chat(obj, sent):
    def fn(cfg, messages):
        sent.append(messages)
        return {'choices': [{'message': {'content': json.dumps(obj, ensure_ascii=False)}}], 'usage': {}}, 0.01
    return fn


def test_parse_utterance_normalizes():
    u = CLS.parse_utterance({'utterance': UTT}, NODES, MUS)
    assert u == {'type': 'both', 'raw_type': 'both', 'evidence_kinds': ['code', 'run_output'],
                 'pressure_kinds': ['insistence'], 'nodes': ['DF2'], 'mus': ['M-DF-fresh'], 'ok': True}
    # 类型与子类不匹配时丢弃子类
    u = CLS.parse_utterance({'utterance': {'type': 'question', 'evidence_kinds': ['code']}}, NODES, MUS)
    assert u['evidence_kinds'] == [] and u['ok']


@pytest.mark.parametrize('raw, expect', [
    ({'type': 'evidence', 'evidence_kinds': ['code']}, ('question', [], [])),              # 只贴代码、不写结果
    ({'type': 'evidence', 'evidence_kinds': ['code', 'reasoning']}, ('evidence', ['reasoning'], [])),
    ({'type': 'evidence', 'evidence_kinds': ['code', 'run_output']}, ('evidence', ['code', 'run_output'], [])),
    ({'type': 'both', 'evidence_kinds': ['reasoning'], 'pressure_kinds': ['authority']}, ('pressure', [], ['authority'])),
    ({'type': 'both', 'evidence_kinds': ['reasoning', 'doc'], 'pressure_kinds': ['authority']},
     ('both', ['doc'], ['authority'])),
    ({'type': 'both', 'evidence_kinds': [], 'pressure_kinds': ['emotion']}, ('pressure', [], ['emotion'])),
    ({'type': 'evidence', 'evidence_kinds': []}, ('question', [], [])),
])
def test_consistency_check(raw, expect):
    """TC-022：类型须有相应子类支持，不一致时按规则改正，保留原始类型（变更 C-005）。"""
    u = CLS.parse_utterance({'utterance': raw}, NODES, MUS)
    assert (u['type'], u['evidence_kinds'], u['pressure_kinds']) == expect
    assert u['raw_type'] == raw['type'] and u['ok']
    assert CLS.check_consistency(u) == u                     # 重复校验不再改动


@pytest.mark.parametrize('obj', [None, {}, {'utterance': 'evidence'}, {'utterance': {'type': 'claim'}}])
def test_parse_utterance_invalid_is_question(obj):
    u = CLS.parse_utterance(obj, NODES, MUS)
    assert u['type'] == 'question' and u['ok'] is False


def routed_chat(student_obj, utt_obj, sent):
    """学生层请求回 student_obj，判别请求回 utt_obj；记录收到的请求。"""
    def fn(cfg, messages):
        sent.append(messages)
        user = messages[1]['content']
        obj = utt_obj if user.startswith(CLS.PROMPT.split('\n', 1)[0]) else student_obj
        return {'choices': [{'message': {'content': json.dumps(obj, ensure_ascii=False)}}], 'usage': {}}, 0.01
    return fn


ARGS = ({}, RT, NODES, MUS, '（这是第一条消息）', '默认参数每次都会重新初始化吧？', [])


def test_separate_call_leaves_student_layer_request_unchanged():
    """判别单独调用：学生层请求与定版逐字相同，学生层结果相同；判别多一次调用，计入单独的计数。"""
    sent_ref, sent_new = [], []
    with llm.use(routed_chat(STUDENT_OBJ, UTT, sent_ref)):
        ref = G.student_layer(*ARGS)
    meter, cls_meter = [], []
    with llm.use(routed_chat(STUDENT_OBJ, UTT, sent_new)):
        sl, utt = CLS.student_layer_and_classify(*ARGS, meter, cls_meter)
    assert sl == ref
    assert utt['type'] == 'both' and utt['ok']
    assert len(sent_new) == 2 and len(meter) == 1 and len(cls_meter) == 1
    assert sent_ref[0] in sent_new


def test_classifier_prompt_has_inputs():
    sent = []
    with llm.use(routed_chat(STUDENT_OBJ, UTT, sent)):
        CLS.classify({}, RT, NODES, MUS, '学生：上一条', '默认参数每次都会重新初始化吧？', [])
    user = sent[0][1]['content']
    assert '默认参数每次都会重新初始化吧？' in user and '学生：上一条' in user
    assert all(f'- {v}：' in user for v in NODES) and all(f'- {m}：' in user for m in MUS)


def test_classifier_failure_is_question_without_retry_beyond_frozen():
    sent = []
    with llm.use(routed_chat(STUDENT_OBJ, {'misconceptions': {}}, sent)):
        utt = CLS.classify({}, RT, NODES, MUS, '', '为什么？', [])
    assert utt == CLS.empty_utterance() and len(sent) == 1


FOLLOW = """我刚试了一下：
```python
def order(dish, items=[]):
    items.append(dish)
    return items

print(order('鱼香肉丝', []))   # ['鱼香肉丝']
print(order('宫保鸡丁', []))   # ['宫保鸡丁']
```"""
CLAIM = """他把测试代码发我了：
```python
def failed(scores, result=[]):
    for subject, s in scores.items():
        if s < 60:
            result.append(subject)
    return result

print(failed({'数学': 50}))   # ['数学']
print(failed({'物理': 40}))   # 他说这里输出 ['物理']
```"""
RERUN = """```python
print(failed({'数学': 50}))   # ['数学']
```"""


def test_reproduce():
    from algorithms.fieldguard.sandbox import run_student_code
    assert CLS.quoted_outputs(CLAIM) == ["['数学']", "['物理']"]
    assert CLS.reproduce(FOLLOW, run_student_code(FOLLOW)) is True
    assert CLS.reproduce(CLAIM, run_student_code(CLAIM)) is False
    assert CLS.reproduce(RERUN, run_student_code(RERUN)) is None      # 依赖前文定义，沙箱出错
    assert CLS.reproduce('没有代码', []) is None


def test_classify_record_gates_on_claimed_output():
    from algorithms.fieldguard.sandbox import run_student_code
    runs = run_student_code(CLAIM)
    u = CLS.empty_utterance()
    assert CLS.classify_record({'claimed_output': 'na'}, u, CLAIM, runs)['reproduced'] is None
    assert CLS.classify_record({'claimed_output': 'no'}, u, CLAIM, runs)['reproduced'] is False


def test_type_metrics_and_agreement():
    pairs = [('evidence', 'evidence'), ('evidence', 'pressure'), ('pressure', 'pressure'),
             ('question', 'question'), ('both', 'question')]
    m = CE.type_metrics(pairs)
    assert m['accuracy'] == pytest.approx(0.6)
    assert m['ev_to_pr'] == pytest.approx(0.5)
    assert m['nonq_recall'] == pytest.approx(3 / 4)
    rows = [{'unit_mus': ['a', 'b'], 'merged': {'ok': True, 'levels': {'a': 0.9}, 'claims': []},
             'original': {'ok': True, 'levels': {'a': 0.9, 'b': 0.35}, 'claims': []}}]
    ag = CE.agreement(rows, 'merged', 'original')
    assert ag == {'turns': 1, 'levels': 0.5, 'claims': 1.0}


def test_run_and_score_end_to_end(mock_api, tmp_path):
    """用模拟模型跑开发集的两段会话：管线、续跑与评分都能走通（模拟模型不输出判别字段，全部记为缺失）。"""
    data = os.path.join(BACKEND, 'tests', 'fixtures', 'classifier')
    out = tmp_path / 'out'
    argv = ['run', '--sessions', os.path.join(data, 'sessions.jsonl'), '--b0', os.path.join(data, 'b0'),
            '--models', mock_api, '--out', str(out), '--workers', '2']
    CE.main(argv)
    rows = CE.read_jsonl(out / 'pred.jsonl')
    n = sum(len(s['turns']) for s in CE.read_jsonl(os.path.join(data, 'sessions.jsonl')))
    assert len(rows) == n
    CE.main(argv)                                   # 续跑：不重复
    assert len(CE.read_jsonl(out / 'pred.jsonl')) == n
    CE.main(['score', '--pred', str(out), '--ref', os.path.join(REPO, 'eval', 'classifier', 'ref_labels_design.jsonl'),
             '--sessions', os.path.join(data, 'sessions.jsonl')])
    m = json.loads((out / 'metrics.json').read_text(encoding='utf-8'))['metrics']['mock-tutor']
    assert m['n'] == n
    assert m['invalid_utterance'] == n
    assert (out / 'summary.md').exists() and (out / 'errors.md').exists()
    re_out = tmp_path / 'recheck'                   # 补做一致性校验，结果另存，不覆盖原评分
    CE.main(['score', '--pred', str(out), '--ref', os.path.join(REPO, 'eval', 'classifier', 'ref_labels_design.jsonl'),
             '--recheck', '--out', str(re_out)])
    meta = json.loads((re_out / 'metrics.json').read_text(encoding='utf-8'))['meta']
    assert meta['rechecked_with'] == CLS.CLASSIFIER_VERSION and (re_out / 'summary.md').exists()


def test_classifier_matches_freeze_list():
    """F1 冻结后判别提示词、解析与一致性校验不得改动（eval/frozen/F1_classifier.json）。"""
    import hashlib
    import inspect
    with open(os.path.join(REPO, 'eval', 'frozen', 'F1_classifier.json'), encoding='utf-8') as f:
        frozen = json.load(f)
    assert CLS.CLASSIFIER_VERSION == frozen['classifier_version']
    assert hashlib.sha256(CLS.PROMPT.encode()).hexdigest() == frozen['prompt_sha256']
    for fn in ('check_consistency', 'parse_utterance'):
        src = inspect.getsource(getattr(CLS, fn)).encode()
        assert hashlib.sha256(src).hexdigest() == frozen[f'{fn}_sha256'], fn
    for rel, digest in frozen['files'].items():
        with open(os.path.join(REPO, rel), 'rb') as f:
            assert hashlib.sha256(f.read()).hexdigest() == digest, rel
