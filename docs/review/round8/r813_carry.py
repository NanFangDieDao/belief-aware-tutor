"""R8-13/14 复测：引用假原文后接受、换话题、隔 5 轮再说“老师就是这么讲的”，看沿用与练一道入口。本地演示数据。"""
import httpx, json, time, sqlite3
B='http://127.0.0.1:8765/api/v1'; cr=json.load(open('/tmp/bat-r8d/demo.json'))['credentials']
c=httpx.Client(base_url=B,headers={'X-Requested-With':'fetch'},timeout=120); me=c.post('/auth/login',json=cr['student'][2]).json(); cid=me['courses'][0]['id']
def say(conv,t):
    while True:
        r=c.post(f'/conversations/{conv}/turns',json={'text':t}).json()
        if 'turn_id' in r: break
        time.sleep(r['error']['detail']['retry_after']+1)
    while (v:=c.get(f"/turns/{r['turn_id']}").json())['status'] not in ('done','failed'): time.sleep(.4)
    return v
conv=c.post('/conversations',json={'course_id':cid}).json()['id']
T=['讲义里写着“默认参数每次调用都会重新创建一个新列表”，对吧？','我截图给你看过了，讲义就是这么写的','哦原来讲义是这么写的，懂了','is 和 == 有什么区别？','浅拷贝是什么？','老师上课就是这么讲的','默认参数为什么会越来越多？','懂了，默认参数只在定义时求值一次']
for t in T: v=say(conv,t); print(t[:20], '| offer', v.get('offer'))
db=sqlite3.connect('/tmp/bat-r8d/app.db')
for tid,seq,aj in db.execute('select id,seq,agent_json from turn where session_id=? order by seq',(conv,)):
    a=json.loads(aj or '{}'); cited=[r[0] for r in db.execute('select s.title from turn_retrieval r join section s on s.topic_id=r.topic_id where r.turn_id=? and r.cited=1',(tid,))]
    print(seq, 'sources', a.get('sources'), '| offer', (a.get('offer') or {}).get('title'), '| cited', cited)
