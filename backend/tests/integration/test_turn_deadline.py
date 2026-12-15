"""TC-191（R10S-04）：一轮快到时限时用已有的最好一稿收尾，不整轮失败。

用模拟模型服务跑开发会话的第一轮；把判定换成“每一稿都有问题”，使每轮都要改写，再分别模拟剩余时间不够、改写调用超时。
"""
import glob
import os
import tempfile

import pytest
import yaml

from algorithms import llm_ref
from algorithms import llm_shim as llm
from algorithms.adapters import fg_step
from tools.regression import build_fg, load_env

FIXTURES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'fixtures')
ISSUE = {'rule': 'LEAK', 'node': '-', 'quote': 'HOLDS=True'}


@pytest.fixture(scope='module')
def env(mock_api):
    tutor, guard = load_env(mock_api, 'mock-tutor')
    with open(sorted(glob.glob(os.path.join(FIXTURES, 'sessions', '*.yaml')))[0], encoding='utf-8') as f:
        sess = yaml.safe_load(f)
    fg, _ = build_fg(tutor, guard, set(sess['units']), tempfile.mkdtemp())
    return fg, sess


def _turn(fg, sess, monkeypatch, chat=None, **kw):
    monkeypatch.setattr(fg_step, 'check', lambda *a, **k: [dict(ISSUE)])           # 每一稿都要改写
    t = next(t for t in sess['turns'] if not t.get('tutor_preset'))
    with llm.use(chat or llm_ref.chat):
        state = fg_step.new_session(fg, sess['units'])
        return fg_step.process_turn(fg, state, t['turn'], t['student'], classify=True, level='full', **kw)


def test_enough_time_rewrites_as_before(env, monkeypatch):
    fg, sess = env
    rec = _turn(fg, sess, monkeypatch, time_left=lambda: 500)
    assert rec['fg']['n_rewrites'] == int(fg.cfg.get('max_rewrites', 2)) and 'time_cut' not in rec['fg']


def test_short_of_time_sends_best_checked_draft(env, monkeypatch):
    fg, sess = env
    rec = _turn(fg, sess, monkeypatch, time_left=lambda: fg_step.REWRITE_RESERVE_S - 1)
    fgl = rec['fg']
    assert fgl['n_rewrites'] == 0 and fgl['time_cut']['after'] == 1 and fgl['calls']['rewriter'] == 0
    assert rec['tutor']                                                           # 发出的是已核对过的初稿


def _rewrite_times_out(cfg, messages):
    if '【修订要求' in messages[0]['content']:
        raise TimeoutError('改写超时')
    return llm_ref.chat(cfg, messages)


def test_rewrite_timeout_keeps_draft(env, monkeypatch):
    fg, sess = env
    rec = _turn(fg, sess, monkeypatch, chat=_rewrite_times_out, time_left=lambda: 500)
    fgl = rec['fg']
    assert fgl['n_rewrites'] == 0 and fgl['time_cut'] == {'after': 1, 'error': 'TimeoutError'} and rec['tutor']


def test_without_time_limit_errors_still_raise(env, monkeypatch):
    """评估脚本（不给 time_left）照旧：改写调用出错就抛出，不改变已有实验的行为。"""
    fg, sess = env
    with pytest.raises(TimeoutError):
        _turn(fg, sess, monkeypatch, chat=_rewrite_times_out)
