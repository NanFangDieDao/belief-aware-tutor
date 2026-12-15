"""第 10 轮服务器复测（R10S-01、R10S-02；TC-192、TC-193 的应用层部分）：导入时说法里的核对说明重写或删掉、Python 2 与第三方库的说法
改按原文核对并带上“（Python 2）”；一键处理的改写不带核对说明；“先停用全部恢复”不恢复带核对说明的条目；
启动时把已生效、带核对说明的条目改回待确认。"""
import json

from sqlalchemy import select

from app.db.models import Claim, ClaimProposal, KbVersion, Misconception, Section, Topic
from tests.app.test_claim_review import MARKED, _accept, _run
from tests.app.test_lecture_api import API, container, kb, upload, wait  # noqa: F401  container、kb 是夹具

NOTES = """# 标记讲义

## 评语

【评语说法】这一节讲的内容用来测试说法里混进核对说明的情况。这里有足够长的一段话，让知识整理能够引用它，并且覆盖到全部段落。

## 旧版

【py2】这一节讲的内容用来测试 Python 2 的写法。>>> 2/5 得到 0，这里有足够长的一段话，让知识整理能够引用它，并且覆盖到全部段落。
"""


def _claims(c, vid):
    with c.db.tx() as s:
        rows = s.execute(select(Claim, Topic.name).join(Topic, Topic.id == Claim.topic_id).join(Section, Section.id == Topic.section_id)
                         .where(Section.version_id == vid)).all()
        return [{'id': x.id, 'text': x.text, 'kind': x.kind, 'status': x.status, 'reason': x.reason, 'topic': name,
                 'topic_id': x.topic_id} for x, name in rows]


def test_import_restates_notes_and_checks_py2_by_text(kb):  # noqa: F811
    """导入时：带核对说明的说法重写成独立的一句，重写不成的删掉；Python 2 写法的说法不跑代码，改按原文核对并带上“（Python 2）”；
    要用第三方库的同样改按原文核对，不加标注。"""
    client, cid, _ = kb
    vid = upload(client, cid, NOTES, name='标记.md').json()['version_id']
    assert wait(client, vid)['status'] == 'ready'
    cs = _claims(client.container, vid)
    texts = [x['text'] for x in cs]
    assert any(t.endswith('评语讲到的事') and not t.startswith('段落') for t in texts)     # 段落【1】指出… → 重写
    assert not any('【改不好】' in t or '段落【' in t or '讲义未' in t for t in texts)      # 重写不成的删掉
    py2 = next(x for x in cs if '2/5 的结果是 0' in x['text'])
    assert py2['text'].endswith('（Python 2）') and py2['kind'] == 'concept'
    lib = next(x for x in cs if 'tornado' in x['text'])
    assert lib['kind'] == 'concept' and '（Python 2）' not in lib['text']
    with client.container.db.tx() as s:
        prep = json.loads(s.get(Topic, py2['topic_id']).prep_json)
    assert set(prep['probe_env'].values()) == {'py2', 'lib'}
    faith = json.loads(s_prep(client.container, cs, '评语'))['faithfulness']
    assert faith['restated'] and faith['meta_dropped']


def s_prep(c, cs, topic_prefix):
    tid = next(x['topic_id'] for x in cs if x['topic'].startswith(topic_prefix))
    with c.db.tx() as s:
        return s.get(Topic, tid).prep_json


def test_review_rewrite_without_notes_and_restore_skips_notes(kb):  # noqa: F811
    """一键处理的改写带核对说明时重写成独立的一句；“先停用全部恢复”不恢复带核对说明的条目。"""
    client, cid, _ = kb
    text = MARKED.replace('## 丙组【改写】', '## 丙组【评语改写】')
    vid = upload(client, cid, text, name='标记.md').json()['version_id']
    assert wait(client, vid)['status'] == 'ready'
    res = _run(client, vid)
    rew = [x for x in res['items'] if x['topic'].startswith('丙组') and x['kind'] == 'claim']
    assert rew and all(x['outcome'] == 'rewritten' and '改正为' not in x['text'] for x in rew)
    _accept(client, vid)
    fb = [x for x in client.get(f'{API}/lecture-versions/{vid}/review').json()['items'] if x['fallback'] and x['status'] == 'accepted']
    assert len(fb) >= 2
    with client.container.db.tx() as s:                     # 其中一条的文字带核对说明（旧数据）
        s.get(Claim, fb[0]['claim_id']).text = '讲义未提及这一点，改正为：' + fb[0]['before']
    back = client.post(f'{API}/lecture-versions/{vid}/review/restore').json()
    by = {x['id']: x for x in back['items']}
    assert not by[fb[0]['id']]['restored'] and all(by[x['id']]['restored'] for x in fb[1:])
    with client.container.db.tx() as s:
        assert s.get(Claim, fb[0]['claim_id']).status == 'disabled'
        assert s.get(ClaimProposal, fb[1]['id']) is not None


def test_startup_scrub_moves_notes_back_to_pending(kb):  # noqa: F811
    """启动时：已生效、带核对说明的说法改回待确认，原因写明，课程知识出一个新版本；再调用一次不再改动。"""
    client, cid, _ = kb
    vid = upload(client, cid, MARKED, name='标记.md').json()['version_id']
    assert wait(client, vid)['status'] == 'ready'
    c = client.container
    live = [x for x in _claims(c, vid) if x['status'] in ('verified_exec', 'verified_source', 'confirmed')]
    with c.db.tx() as s:
        s.get(Claim, live[0]['id']).text = '段落【3】明确说' + live[0]['text']
        n0 = len(s.scalars(select(KbVersion).where(KbVersion.course_id == cid)).all())
    assert c.lectures.scrub_meta() == 1
    with c.db.tx() as s:
        row = s.get(Claim, live[0]['id'])
        assert row.status == 'pending' and row.reason == '说法里混进了核对说明'
        kvs = s.scalars(select(KbVersion).where(KbVersion.course_id == cid).order_by(KbVersion.n)).all()
        assert len(kvs) == n0 + 1 and kvs[-1].reason == '混进核对说明的 1 条改回待确认'
        assert s.get(Claim, live[1]['id']).status == live[1]['status']
    assert c.lectures.scrub_meta() == 0
    assert client.get(f'{API}/lecture-versions/{vid}/review').json()['pending'] >= 1


def test_fix_probe_does_not_revive_notes(kb):  # noqa: F811
    """R10S-06：被清理改回待确认的带核对说明的说法，一键处理给出“修正验证代码”时不再原文生效：重写成独立的一句后按原文核对，
    接受后新条目文字干净；误解同样。再启动清理不再改动，不会来回循环。"""
    client, cid, _ = kb
    vid = upload(client, cid).json()['version_id']
    assert wait(client, vid)['status'] == 'ready'
    c = client.container
    ex = next(x for x in _claims(c, vid) if x['status'] == 'verified_exec')
    with c.db.tx() as s:
        s.get(Claim, ex['id']).text = ex['text'] + '（段落【3】明确说，改正为：原说法）'
        mu = s.scalars(select(Misconception).where(Misconception.topic_id == ex['topic_id'], Misconception.status == 'active')).first()
        mu.text = '段落【1】指出' + mu.text
        mu_id, mu_text = mu.id, mu.text
    assert c.lectures.scrub_meta() == 2
    res = _run(client, vid)
    got = next(x for x in res['items'] if x['claim_id'] == ex['id'])
    assert got['action'] == 'fix_probe' and got['outcome'] == 'rewritten' and got['to_status'] == 'confirmed'
    assert got['text'] == ex['text']
    m = next(x for x in res['items'] if x['kind'] == 'misconception' and x['claim_id'] == mu_id)
    assert m['outcome'] == 'confirmed' and m['text'] == mu_text.removeprefix('段落【1】指出')
    _accept(client, vid)
    with c.db.tx() as s:
        new = s.scalars(select(Claim).where(Claim.replaces_id == ex['id'])).one()
        assert new.text == ex['text'] and new.status == 'confirmed' and new.kind == 'concept'
        assert s.get(Misconception, mu_id).text == m['text'] and s.get(Misconception, mu_id).status == 'confirmed'
    assert c.lectures.scrub_meta() == 0
