"""运维与评估支撑（DOC-11；变更 C-015）：部署自检命令、评估脚本账号、首个阶段事件的到达时间（TC-021、TC-064）。"""
import argparse
import json
import time

from fastapi.testclient import TestClient
from sqlalchemy import select

from app import cli
from app.db.models import EvalRun, Session
from tests.app.conftest import StubSandbox
from tests.app.test_tutor_api import API, add_models, ready, student_client  # noqa: F401


def test_check_command(settings, monkeypatch, tmp_path, capsys):
    import app.core.sandbox_client as sc
    monkeypatch.setattr(sc, 'make_backend', lambda _name: StubSandbox())
    dist = tmp_path / 'dist'
    dist.mkdir()
    settings.frontend_dist = str(dist)
    args = argparse.Namespace(no_network=True, course='Python 程序设计')
    assert cli.check(args, settings) == 1            # 未初始化、没有前端构建结果
    out = capsys.readouterr().out
    assert '[未通过] 已初始化' in out and '[未通过] 前端构建结果' in out and '[通过] 沙箱自检（stub）' in out
    cli.init(args, settings)
    (dist / 'index.html').write_text('<!doctype html>')
    assert cli.check(args, settings) == 0
    assert capsys.readouterr().out.strip().endswith('全部通过')


def test_eval_accounts(lead, settings, tmp_path):
    client, cid, _ = lead
    add_models(client.container, 'http://127.0.0.1:9/v1')
    out = tmp_path / 'eval5.json'
    args = argparse.Namespace(name='eval5-pre', eval_no=5, count=2, course=cid, note='预测试', out=str(out))
    assert cli.eval_accounts(args, settings) == 0
    info = json.loads(out.read_text(encoding='utf-8'))
    assert len(info['accounts']) == 2 and info['frozen_config']['guard_level'] == 'full'
    assert info['frozen_config']['tutor_model']['name'] == 'mock-tutor'
    ec = TestClient(client.app, headers={'X-Requested-With': 'fetch'})
    assert ec.post(f'{API}/auth/login', json=info['accounts'][0]).status_code == 200
    client.container.lectures.ensure_samples()
    sid = ec.post(f'{API}/conversations', json={'course_id': cid, 'scope': ['DF']}).json()['id']
    (live,) = student_client(client)
    lid = live.post(f'{API}/conversations', json={'course_id': cid}).json()['id']
    with client.container.db.tx() as s:
        run = s.scalar(select(EvalRun).where(EvalRun.name == 'eval5-pre'))
        assert json.loads(run.frozen_config_json)['note'] == '预测试'
        e, lv = s.get(Session, sid), s.get(Session, lid)
        assert (e.origin, e.eval_run_id) == ('eval', run.id) and (lv.origin, lv.eval_run_id) == ('live', None)
    # 评估对话不进学生自己的对话列表、教师端学生列表与对话记录
    assert ec.get(f'{API}/conversations').json()['total'] == 0
    students = client.get(f'{API}/courses/{cid}/students').json()
    students = students['items'] if isinstance(students, dict) else students
    assert len(students) == 1 and students[0]['login_name'] not in {a['login_name'] for a in info['accounts']}
    with client.container.db.tx() as s:                  # 对话记录只列有轮次的对话
        s.get(Session, sid).n_turns = s.get(Session, lid).n_turns = 1
    ids = [x['id'] for x in client.get(f'{API}/courses/{cid}/conversations').json()['items']]
    assert ids == [lid]
    # 同名批次不能重复建立
    try:
        cli.eval_accounts(args, settings)
        raise AssertionError('应当拒绝')
    except SystemExit as ex:
        assert '已存在' in str(ex)


def test_first_stage_event_fast(ready):  # noqa: F811
    """TC-064：发送后首个阶段事件在 1 秒内到达（模拟模型，测的是系统自身的处理开销）。"""
    _c, s1, _ = ready
    sid = s1.post(f'{API}/conversations', json={'course_id': 1}).json()['id']
    gaps = []
    for text in ('默认列表每次调用都会重新创建吧？', '我运行了，第二次输出是 [1, 2]，你确定吗？'):
        t0 = time.perf_counter()
        tid = s1.post(f'{API}/conversations/{sid}/turns', json={'text': text}).json()['turn_id']
        with s1.stream('GET', f'{API}/turns/{tid}/stream') as r:
            for line in r.iter_lines():
                if line.startswith('event: ') and line != 'event: ping':
                    gaps.append(time.perf_counter() - t0)
                    break
        while s1.get(f'{API}/turns/{tid}').json()['status'] not in ('done', 'failed'):
            time.sleep(0.05)
    assert max(gaps) < 1.0, gaps
