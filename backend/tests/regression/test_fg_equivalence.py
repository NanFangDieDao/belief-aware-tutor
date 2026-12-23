"""TC-034、TC-109：回归检查代码等价模式。

在 6 段开发会话（每类场景各一段）上，用模拟模型服务录制定版 run_session，再回放给逐轮实现，要求逐轮完全一致；
并确认人为改动一处编排逻辑后能检出偏离。
"""
import os

import pytest

from tools import regression as R

FIXTURES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'fixtures')
pytestmark = pytest.mark.regression


@pytest.fixture(scope='module')
def recorded(mock_api, tmp_path_factory):
    out = tmp_path_factory.mktemp('rec')
    tutor, guard = R.load_env(mock_api, 'mock-tutor')
    R.record(R.load_sessions(os.path.join(FIXTURES, 'sessions')), tutor, guard, str(out))
    return str(out)


def test_replay_matches_frozen(recorded):
    assert R.replay(recorded)


def test_replay_matches_frozen_on_agent_path(recorded):
    """TC-109：逐步并入检查范围并接上课程上下文钩子（空上下文）后，逐轮判定仍与定版一致。"""
    assert R.replay(recorded, scoped=True)


def test_detects_changed_orchestration(recorded, monkeypatch):
    from algorithms.adapters import fg_step
    monkeypatch.setattr(fg_step, 'leak_issues', lambda text, rules: [])   # 去掉 LEAK 判定
    assert not R.replay(recorded)
