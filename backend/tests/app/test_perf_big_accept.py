"""大讲义一键处理的压力测试（第 10 轮 U10-01 复测要求）：默认跳过，BAT_PERF=1 时运行。

做法：模拟模型下导入一份 ≥200 节的讲义（说法 ≥3000、待确认 ≥300），跑一键处理并接受；
接受分批生效的同时导入另一份讲义，并对另一份讲义的说法逐条确认，记下各自耗时。
建议限两核运行：BAT_PERF=1 taskset -c 0,1 python -m pytest -q -s tests/app/test_perf_big_accept.py
"""
import json
import os
import time

import pytest

from tests.app.test_lecture_api import API, LECTURE, container, kb, upload, wait  # noqa: F401  container、kb 是夹具

pytestmark = pytest.mark.skipif(os.environ.get('BAT_PERF') != '1', reason='压力测试：BAT_PERF=1 时运行')
SECTIONS = int(os.environ.get('BAT_PERF_SECTIONS', '320'))


def big_lecture(n: int) -> str:
    parts = ['# 大讲义压力测试\n']
    for i in range(1, n + 1):
        parts.append(f'## 第{i}节 主题{i}\n')
        for k in range(1, 4):
            parts.append(f'第{i}节第{k}段：这一段讲的是主题{i}的第{k}个要点，这里有足够长的一段话，让知识整理能够引用它，并且覆盖到全部段落。\n')
    return '\n'.join(parts)


def _poll(client, vid, key, timeout):
    t0 = time.time()
    while time.time() - t0 < timeout:
        out = client.get(f'{API}/lecture-versions/{vid}/review').json()
        if out[key] and out[key]['status'] not in ('queued', 'running', 'paused'):
            return out
        time.sleep(0.5)
    raise AssertionError(f'{key} 超时')


def _timed(monkeypatch, cls, name, slow):
    real = getattr(cls, name)

    def wrap(*a, **k):
        t = time.time()
        try:
            return real(*a, **k)
        finally:
            slow[name] = max(slow.get(name, 0), round((time.time() - t) * 1000))
    monkeypatch.setattr(cls, name, wrap)


def test_big_lecture_accept_under_load(kb, monkeypatch):  # noqa: F811
    from app.services.claim_review import ClaimAcceptHandler
    from app.services.lecture import LectureService
    client, cid, _ = kb
    rec = {'sections': SECTIONS}
    slow = {}                                                       # 各环节单次最长耗时（毫秒）
    for cls, name in ((ClaimAcceptHandler, 'run_item'), (ClaimAcceptHandler, 'finalize'),
                      (LectureService, '_summary'), (LectureService, '_new_kb_version')):
        _timed(monkeypatch, cls, name, slow)
    t0 = time.time()
    r = upload(client, cid, big_lecture(SECTIONS), name='大讲义.md')
    assert r.status_code == 202, r.text
    vid = r.json()['version_id']
    v = wait(client, vid, timeout=3600)
    assert v['status'] == 'ready', v
    rec['import_s'] = round(time.time() - t0, 1)
    topics = client.get(f'{API}/courses/{cid}/topics').json()
    rec['claims'] = sum(t['claims'] + t['misconceptions'] for t in topics)
    before = client.get(f'{API}/lecture-versions/{vid}/review').json()
    rec['pending'] = before['pending']
    print('\nSIZE ' + json.dumps(rec, ensure_ascii=False))
    if SECTIONS >= 200:
        assert rec['claims'] >= 3000 and rec['pending'] >= 300, rec

    t0 = time.time()
    assert client.post(f'{API}/lecture-versions/{vid}/review').status_code == 202
    res = _poll(client, vid, 'task', 3600)
    assert res['task']['status'] == 'done', res['task']
    rec['review_s'] = round(time.time() - t0, 1)
    rec['counts'] = res['counts']
    assert res['counts'].get('needs_you', 0) == 0

    t0 = time.time()
    assert client.post(f'{API}/lecture-versions/{vid}/review/accept', json={'exclude': []}).status_code == 202
    r2 = upload(client, cid, LECTURE, name='小讲义.md')               # 生效的同时导入另一份讲义
    assert r2.status_code == 202, r2.text
    lats, views = [], []
    small = None
    while True:
        t1 = time.time()
        out = client.get(f'{API}/lecture-versions/{vid}/review').json()
        views.append(time.time() - t1)
        if small is None and client.get(f'{API}/lecture-versions/{r2.json()["version_id"]}').json()['status'] == 'ready':
            small = time.time() - t0
            mine = [t for t in client.get(f'{API}/courses/{cid}/topics').json() if t['lecture']['id'] == r2.json()['lecture_id']]
            for t in mine:                                          # 另一份讲义的说法逐条确认，不能被生效任务卡住
                for c in client.get(f'{API}/topics/{t["id"]}').json()['claims']:
                    if c['status'] == 'pending':
                        t1 = time.time()
                        rr = client.patch(f'{API}/claims/{c["id"]}', json={'action': 'confirm'})
                        lats.append(time.time() - t1)
                        assert rr.status_code == 200, rr.text
        if out['accept'] and out['accept']['status'] not in ('queued', 'running', 'paused'):
            break
        assert time.time() - t0 < 3600, '生效超时'
        time.sleep(0.2)
    rec['accept_s'] = round(time.time() - t0, 1)
    rec['accept_status'] = out['accept']['status']
    assert out['accept']['status'] == 'done' and out['pending'] == 0, out['accept']
    if small is None:
        small = time.time() - t0
        assert wait(client, r2.json()['version_id'], timeout=600)['status'] == 'ready'
    rec['small_import_s'] = round(small, 1)
    rec['confirms'] = len(lats)
    rec['confirm_max_ms'] = round(max(lats, default=0) * 1000)
    rec['review_view_max_ms'] = round(max(views) * 1000)
    rec['slowest_ms'] = slow
    print('\nPERF ' + json.dumps(rec, ensure_ascii=False))
