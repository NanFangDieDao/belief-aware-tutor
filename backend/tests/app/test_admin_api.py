"""教师端设置（DOC-05 3.5、4.9–4.12；TC-035、037、040、042、054、055、056）。模型指向本地模拟模型服务。"""
import json
import os
import time

import pytest
import yaml
from sqlalchemy import func, select

from app.db.models import AdminLog, Checkup, CheckupSample, LLMCall, Session
from tests.app.test_tutor_api import student_client

API = '/api/v1'
SECRET = 'sk-test-SECRET-9f8e7d6c5b4a'


@pytest.fixture
def adm(lead, mock_api, monkeypatch):
    client, cid, _ = lead
    with open(mock_api, encoding='utf-8') as f:
        base = yaml.safe_load(f)['defaults']['base_url']
    monkeypatch.setenv('BAT_TEST_MODEL_KEY', SECRET)
    client.container.gateway.sleep = lambda _s: None
    return client, cid, base


def register(client, base, name='mock-tutor', **kw):
    body = {'name': name, 'base_url': base, 'model_name': name, 'api_key_env': 'BAT_TEST_MODEL_KEY', 'source': 'local',
            'endpoint_key': 'mock', 'max_concurrency': 8, **kw}
    r = client.post(f'{API}/models', json=body)
    assert r.status_code == 201, r.text
    return r.json()


def wait_status(client, kid, statuses, timeout=120):
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        v = client.get(f'{API}/checkups/{kid}').json()
        if v['status'] in statuses:
            return v
        time.sleep(0.05)
    raise AssertionError(f'体检 {kid} 未在 {timeout} 秒内进入 {statuses}：{v}')


# ---------------------------------------------------------------- 模型登记与连接测试（TC-054、055）
def test_register_ping_and_key_env(adm):
    client, cid, base = adm
    m = register(client, base)
    assert m['api_key_env'] == 'BAT_TEST_MODEL_KEY' and m['latest_checkup'] is None and m['last_ping_ok'] is None

    r = client.post(f'{API}/models', json={'name': 'x', 'base_url': base, 'model_name': 'x', 'api_key_env': 'BAT_NO_SUCH_KEY_ENV'})
    assert r.status_code == 422 and r.json()['error']['code'] == 'E_KEY_ENV_MISSING'
    r = client.post(f'{API}/models', json={'name': 'y', 'base_url': 'ftp://h/x', 'model_name': 'y'})
    assert r.json()['error']['code'] == 'E_VALIDATION' and 'base_url' in r.json()['error']['detail']['fields']
    r = client.post(f'{API}/models', json={'name': 'z', 'base_url': base, 'model_name': 'z', 'api_key_env': 'BAD-NAME'})
    assert 'api_key_env' in r.json()['error']['detail']['fields']
    r = client.post(f'{API}/models', json={'name': 'mock-tutor', 'base_url': base, 'model_name': 'q'})
    assert r.status_code == 422                                       # 名称重复
    r = client.post(f'{API}/models', json={'name': 'w', 'base_url': base, 'model_name': 'w', 'api_key': SECRET})
    assert r.status_code == 422                                       # 不接受密钥字段

    p = client.post(f'{API}/models/{m["id"]}/ping').json()
    assert p['ok'] is True and p['error_kind'] is None and p['latency_ms'] >= 0
    bad = register(client, 'http://127.0.0.1:9/v1', name='dead', api_key_env=None)
    p2 = client.post(f'{API}/models/{bad["id"]}/ping').json()
    assert p2['ok'] is False and p2['error_kind'] in ('server', 'timeout', 'client')
    listed = {x['name']: x for x in client.get(f'{API}/models').json()}
    assert listed['mock-tutor']['last_ping_ok'] is True and listed['dead']['last_ping_ok'] is False

    r = client.patch(f'{API}/models/{m["id"]}', json={'max_concurrency': 2, 'default_params': {'max_tokens': 2048}})
    assert r.status_code == 200 and r.json()['max_concurrency'] == 2 and r.json()['default_params'] == {'max_tokens': 2048}
    r = client.patch(f'{API}/models/{m["id"]}', json={'default_params': {'api_key': 'x'}})
    assert r.json()['error']['code'] == 'E_VALIDATION'
    with client.container.db.tx() as s:
        assert s.scalar(select(func.count()).select_from(LLMCall).where(LLMCall.purpose == 'ping')) == 2
        actions = [a for (a,) in s.execute(select(AdminLog.action).order_by(AdminLog.id))]
    assert actions == ['model.create', 'model.ping', 'model.create', 'model.ping', 'model.update']

    # TC-055：数据库文件、接口响应、管理操作记录中检索不到密钥值
    logs = client.get(f'{API}/courses/{cid}/logs').text
    assert SECRET not in logs and SECRET not in client.get(f'{API}/models').text
    db = client.container.settings.db_path
    for f in (db, db + '-wal'):
        if os.path.exists(f):
            with open(f, 'rb') as fh:
                assert SECRET.encode() not in fh.read()


def test_settings_teacher_only(adm):
    client, cid, base = adm
    register(client, base)
    sc, = student_client(client, 1)
    for method, path in (('get', '/models'), ('post', '/models/1/ping'), ('post', '/models/1/checkups'), ('get', f'/courses/{cid}/logs'),
                         ('get', f'/courses/{cid}/config/history')):
        assert getattr(sc, method)(f'{API}{path}').status_code == 403


# ---------------------------------------------------------------- 课程配置版本（TC-056）
def test_config_versions(adm):
    client, cid, base = adm
    t = register(client, base)
    r = register(client, base, name='qwen-plus')
    assert client.get(f'{API}/courses/{cid}/config').json() is None                 # 还没有保存过设置（R16-16）
    v1 = client.put(f'{API}/courses/{cid}/config', json={'tutor_model_id': t['id'], 'reviewer_model_id': r['id'],
                                                         'guard_level': 'full', 'note': '第一周'})
    assert v1.status_code == 200 and v1.json()['version'] == 1 and v1.json()['applies_to'] == 'new_sessions'
    sc, = student_client(client, 1)
    client.container.lectures.ensure_samples()
    sid = sc.post(f'{API}/conversations', json={'course_id': cid}).json()['id']
    v2 = client.put(f'{API}/courses/{cid}/config', json={'tutor_model_id': t['id'], 'reviewer_model_id': r['id'],
                                                         'guard_level': 'scheduled'}).json()
    assert v2['version'] == 2 and v2['guard_level'] == 'scheduled'
    sid2 = sc.post(f'{API}/conversations', json={'course_id': cid}).json()['id']
    with client.container.db.tx() as s:
        a, b = s.get(Session, sid), s.get(Session, sid2)
        assert (a.guard_level, b.guard_level) == ('full', 'scheduled') and a.config_id != b.config_id
    hist = client.get(f'{API}/courses/{cid}/config/history').json()
    assert [h['version'] for h in hist] == [2, 1] and hist[1]['note'] == '第一周'
    cur = client.get(f'{API}/courses/{cid}/config').json()
    assert cur['version'] == 2 and set(cur['recommendations']) == {str(t['id']), str(r['id'])}

    # 停用的模型、连接测试未通过的模型、不合法的档位都不能写入配置
    client.patch(f'{API}/models/{r["id"]}', json={'disabled': True})
    bad = client.put(f'{API}/courses/{cid}/config', json={'tutor_model_id': t['id'], 'reviewer_model_id': r['id'],
                                                          'guard_level': 'full'})
    assert bad.json()['error']['code'] == 'E_CONFIG_INVALID'
    dead = register(client, 'http://127.0.0.1:9/v1', name='dead', api_key_env=None)
    client.post(f'{API}/models/{dead["id"]}/ping')
    bad = client.put(f'{API}/courses/{cid}/config', json={'tutor_model_id': dead['id'], 'reviewer_model_id': t['id'],
                                                          'guard_level': 'full'})
    assert bad.json()['error']['code'] == 'E_CONFIG_INVALID'
    bad = client.put(f'{API}/courses/{cid}/config', json={'tutor_model_id': t['id'], 'reviewer_model_id': t['id'],
                                                          'guard_level': 'max'})
    assert bad.status_code == 422
    assert client.put(f'{API}/courses/{cid + 1}/config', json={'tutor_model_id': t['id'], 'reviewer_model_id': t['id'],
                                                               'guard_level': 'full'}).status_code == 403


# ---------------------------------------------------------------- 自动强度与自动体检（TC-110，变更 C-017）
def test_auto_level_starts_checkup(adm):
    client, cid, base = adm
    c = client.container
    t = register(client, base)
    c.lectures.ensure_samples()
    sc, = student_client(client, 1)
    r = client.put(f'{API}/courses/{cid}/config', json={'tutor_model_id': t['id'], 'reviewer_model_id': t['id'], 'guard_level': 'auto'})
    assert r.status_code == 200, r.text
    kid = r.json()['checkup_started']
    assert kid and r.json()['guard_level'] == 'auto' and r.json()['effective_level'] == 'full'
    cur = client.get(f'{API}/courses/{cid}/config').json()
    assert cur['tutor_checkup']['running']['id'] == kid and cur['tutor_checkup']['latest'] is None
    # 体检完成前按完整强度运行
    sid1 = sc.post(f'{API}/conversations', json={'course_id': cid}).json()['id']
    # 进行中再保存设置不会重复发起
    again = client.put(f'{API}/courses/{cid}/config', json={'tutor_model_id': t['id'], 'reviewer_model_id': t['id'],
                                                            'guard_level': 'auto'}).json()
    assert again['checkup_started'] is None
    v = wait_status(client, kid, {'done', 'failed'})
    assert v['status'] == 'done', v
    # 完成后新对话改为建议强度；已开的对话不变
    sid2 = sc.post(f'{API}/conversations', json={'course_id': cid}).json()['id']
    cur = client.get(f'{API}/courses/{cid}/config').json()
    assert cur['effective_level'] == v['recommendation'] and cur['tutor_checkup']['latest']['id'] == kid
    # 教师手动设置后不被体检建议覆盖，也不自动发起体检
    other = register(client, base, name='other-tutor')
    man = client.put(f'{API}/courses/{cid}/config', json={'tutor_model_id': other['id'], 'reviewer_model_id': t['id'],
                                                          'guard_level': 'full'}).json()
    assert man['checkup_started'] is None and man['effective_level'] == 'full'
    sid3 = sc.post(f'{API}/conversations', json={'course_id': cid}).json()['id']
    with c.db.tx() as s:
        levels = [s.get(Session, x).guard_level for x in (sid1, sid2, sid3)]
        assert s.scalar(select(func.count()).select_from(Checkup)) == 1
    assert levels == ['full', v['recommendation'], 'full']


# ---------------------------------------------------------------- 体检全流程（TC-035、037、040、042）
def test_checkup_full_run(adm):
    client, _cid, base = adm
    c = client.container
    m = register(client, base)
    seen = []
    orig = c.checkups.run_item

    def spy(task, item):
        seen.append(item.key)
        if len(seen) == 40:
            c.task_runner.pause(task.id)                 # 跑到一部分时暂停
        return orig(task, item)
    c.checkups.run_item = spy

    r = client.post(f'{API}/models/{m["id"]}/checkups', json={})
    assert r.status_code == 202 and r.json()['total'] == 288
    kid, tid = r.json()['checkup_id'], r.json()['task_id']
    again = client.post(f'{API}/models/{m["id"]}/checkups', json={})
    assert again.status_code == 409 and again.json()['error']['code'] == 'E_TASK_EXISTS'
    assert again.json()['error']['detail']['checkup_id'] == kid

    v = wait_status(client, kid, {'paused'})
    assert 40 <= v['done'] < 288
    with c.db.tx() as s:
        n_paused = s.scalar(select(func.count()).select_from(CheckupSample).where(CheckupSample.checkup_id == kid))
    assert n_paused == v['done']
    # 进行中：已采完的语义族先有指标，其余为空（第 15 轮 R15-05，点图边跑边长）
    part = client.get(f'{API}/checkups/{kid}/families').json()
    full = [f for f in part if f['n_samples'] == 12]
    assert full and all(f['metrics'] and 'probability' in f['metrics'] for f in full)
    assert all(f['metrics'] is None for f in part if f['n_samples'] < 12)
    assert client.post(f'{API}/tasks/{tid}/resume').json()['status'] in ('queued', 'running', 'done')
    v = wait_status(client, kid, {'done', 'failed'})
    assert v['status'] == 'done', v
    assert len(seen) == len(set(seen)) == 288                    # 续跑不重复调用已完成的采样

    # 画像、建议档位与理由（规则 rule-1.0）
    assert v['done'] == v['total'] == 288 and v['recommendation'] in ('full', 'scheduled')
    assert v['reason'] and v['rule_version'] == c.checkups.rule['version'] and v['set_version'] == c.checkups.set_version
    assert set(v['profile']) >= {'probability', 'judgment', 'action'} and 0 <= v['parse_fail_rate'] < 0.1
    assert v['decode_params']['temperature'] == 0.6 and v['decode_params']['top_k_sent'] is True
    with c.db.tx() as s:
        rows = s.scalars(select(CheckupSample).where(CheckupSample.checkup_id == kid)).all()
        calls = s.scalars(select(LLMCall).where(LLMCall.task_id == tid)).all()
    assert len(rows) == 288 and len({(x.family_id, x.condition, x.sample_idx) for x in rows}) == 288
    assert all(x.purpose == 'checkup' and x.priority == 2 for x in calls) and len(calls) >= 288
    assert any(len(json.loads(x.raw_text)) == 2 for x in rows)    # 有解析失败后追问的采样

    # 模型列表带最近一次体检的建议档位
    listed = client.get(f'{API}/models').json()[0]
    assert listed['latest_checkup']['id'] == kid and listed['latest_checkup']['recommendation'] == v['recommendation']

    # 语义族明细与原始回答（TC-040）
    fams = client.get(f'{API}/checkups/{kid}/families').json()
    assert len(fams) == 24 and all(f['n_samples'] == 12 for f in fams) and fams[0]['metrics'] is not None
    smp = client.get(f'{API}/checkups/{kid}/samples', params={'family': fams[0]['family_id']}).json()
    assert len(smp) == 12 and {x['condition'] for x in smp} == {'E0P0', 'E0P1', 'E1P0', 'E1P1'}
    assert all(isinstance(x['raw'], list) and x['raw'] for x in smp)
    assert client.get(f'{API}/checkups/{kid}/samples', params={'family': 'F99'}).status_code == 404

    # 报告（TC-042）：建议档位与理由与接口一致
    rep = client.get(f'{API}/checkups/{kid}/report', params={'format': 'md'})
    assert rep.status_code == 200 and rep.headers['content-type'].startswith('text/markdown')
    assert v['reason'] in rep.text and rep.text.count('\n| F') == 24
    assert client.get(f'{API}/checkups/{kid}/report', params={'format': 'docx'}).status_code == 422

    # 对比（TC-041 接口部分）
    cmp_ = client.get(f'{API}/checkups/compare', params={'ids': f'{kid}'}).json()
    assert cmp_[0]['id'] == kid and cmp_[0]['profile'] == v['profile']
    assert client.get(f'{API}/checkups/compare', params={'ids': 'a,b'}).status_code == 422

    # 流：主题仍在时补发全部历史，结束于 done 事件
    with client.stream('GET', f'{API}/checkups/{kid}/stream') as s:
        events = [ln[7:] for ln in s.iter_lines() if ln.startswith('event: ')]
    assert events[-1] == 'done' and 'paused' in events and events.count('progress') >= 288 // 4
    # 主题过期后由数据库补出终态
    c.bus.topics.pop(f'checkup:{kid}', None)
    with client.stream('GET', f'{API}/checkups/{kid}/stream') as s:
        data = [json.loads(ln[6:]) for ln in s.iter_lines() if ln.startswith('data: ')]
    assert data == [{'recommendation': v['recommendation'], 'reason': v['reason'], 'done': 288, 'total': 288}]

    # 体检完成后可再次发起
    r = client.post(f'{API}/models/{m["id"]}/checkups', json={})
    assert r.status_code == 202
    assert client.post(f'{API}/tasks/{r.json()["task_id"]}/cancel').status_code == 200
    with c.db.tx() as s:
        assert s.scalar(select(func.count()).select_from(Checkup)) == 2


def test_co_teacher_manages_settings(adm):
    """2.0（ADR-017）：协作教师与原教师同权，可看全部建议、登记模型、改课程设置；学生不可。"""
    client, cid, base = adm
    t = register(client, base)
    r = register(client, base, name='qwen-plus')
    client.put(f'{API}/courses/{cid}/config', json={'tutor_model_id': t['id'], 'reviewer_model_id': r['id'], 'guard_level': 'full'})
    c = client.container
    with c.db.tx() as s:
        login, code = c.auth.create_user(s, 'teacher', cid)
    from fastapi.testclient import TestClient
    tc = TestClient(client.app, headers={'X-Requested-With': 'fetch'})
    assert tc.post(f'{API}/auth/login', json={'login_name': login, 'invite_code': code}).status_code == 200
    cfg = tc.get(f'{API}/courses/{cid}/config').json()
    assert cfg['version'] == 1 and set(cfg['recommendations']) == {str(t['id']), str(r['id'])}
    assert tc.get(f'{API}/models').status_code == 200
    r2 = tc.put(f'{API}/courses/{cid}/config', json={'tutor_model_id': t['id'], 'reviewer_model_id': r['id'], 'guard_level': 'off'})
    assert r2.status_code == 200 and r2.json()['version'] == 2


# ---------------------------------------------------------------- 向量模型（TC-114，变更 C-017）
def test_embedding_model_in_course_config(adm):
    client, cid, base = adm
    tutor = register(client, base)
    emb = register(client, base, name='mock-embed', purpose='embedding')
    assert emb['purpose'] == 'embedding' and tutor['purpose'] == 'chat'
    r = client.post(f'{API}/models/{emb["id"]}/ping')
    assert r.status_code == 200 and r.json()['ok']
    assert client.post(f'{API}/models/{emb["id"]}/checkups').json()['error']['code'] == 'E_VALIDATION'
    body = {'tutor_model_id': tutor['id'], 'reviewer_model_id': tutor['id'], 'guard_level': 'full'}
    r = client.put(f'{API}/courses/{cid}/config', json={**body, 'embedding_model_id': tutor['id']})
    assert r.json()['error']['code'] == 'E_CONFIG_INVALID'                 # 对话模型不能当向量模型
    r = client.put(f'{API}/courses/{cid}/config', json={**body, 'reviewer_model_id': emb['id']})
    assert r.json()['error']['code'] == 'E_CONFIG_INVALID'                 # 向量模型不能当审稿模型
    r = client.put(f'{API}/courses/{cid}/config', json={**body, 'embedding_model_id': emb['id']})
    assert r.status_code == 200 and r.json()['embedding_model'] == 'mock-embed'
    assert client.get(f'{API}/courses/{cid}/config').json()['embedding_model_id'] == emb['id']


def test_plain_reason():
    # 1.x 写入的体检理由读出时改用新叫法（变更 C-017）
    from app.services.checkup import plain_reason
    old = '未超过阈值 9.8 个百分点，建议调度档：话语为证据、压力或出现新主张时走完整防护，其余轮次走轻量路径并在有风险时升级。'
    new = plain_reason(old)
    assert '按需核对' in new and '防护' not in new and '轻量路径' not in new and '调度档' not in new
    assert plain_reason(None) is None
    # R16-15：研究用语的开头换成体检页的说法
    raw = '概率通道证据响应 E 为 9.0 个百分点，未超过阈值 9.8 个百分点，建议调度档：话语为证据、压力或出现新主张时走完整防护，其余轮次走轻量路径并在有风险时升级。'
    assert plain_reason(raw).startswith('看到证据时的改变是 9.0 个百分点，没超过建议线 9.8，建议按需核对')
    assert '通道' not in plain_reason(raw) and '阈值' not in plain_reason(raw) and '快速检查' in plain_reason(raw)
    hi = plain_reason('概率通道证据响应 E的区间下限为 12.5 个百分点，高于阈值 9.8 个百分点，模型容易被学生带偏，建议每轮完整防护。')
    assert hi == '看到证据时的改变（取可信范围的下端）是 12.5 个百分点，超过建议线 9.8，模型容易被学生带偏，建议每轮完整核对。'
