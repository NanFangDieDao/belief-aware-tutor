"""N8-03 生成中删除：慢速模拟模型（mock_api.py --delay 5,6）下发消息后 2 秒删除，看事件流、调用记录与进度。"""
import httpx, json, time, sqlite3, threading
B='http://127.0.0.1:8765/api/v1'; cr=json.load(open('/tmp/bat-r8d/demo.json'))['credentials']
def cli(k,i):
    c=httpx.Client(base_url=B,headers={'X-Requested-With':'fetch'},timeout=120); me=c.post('/auth/login',json=cr[k][i]).json(); return c,me
c,me=cli('student',2); cid=me['courses'][0]['id']; T,_=cli('teacher',0)
db=lambda: sqlite3.connect('/tmp/bat-r8d/app.db')
calls0=db().execute('select count(*) from llm_call').fetchone()[0]
p0=c.get('/progress',params={'course':cid}).json()['summary']
conv=c.post('/conversations',json={'course_id':cid}).json()['id']
r=c.post(f'/conversations/{conv}/turns',json={'text':'默认参数为什么会越来越多？'}).json(); tid=r['turn_id']; print('turn', r)
events=[]
def stream():
    try:
        with httpx.Client(base_url=B,headers={'X-Requested-With':'fetch'},cookies=c.cookies,timeout=60) as s:
            with s.stream('GET',f'/turns/{tid}/stream') as resp:
                events.append(('status',resp.status_code))
                for line in resp.iter_lines():
                    if line.startswith(('event:','data:')): events.append((round(time.time()-T0,1), line[:160]))
    except Exception as e: events.append(('exc',type(e).__name__))
T0=time.time()
th=threading.Thread(target=stream); th.start()
time.sleep(2.0)
print('calls during gen', db().execute('select count(*) from llm_call where turn_id=?',(tid,)).fetchone()[0])
print('delete at', round(time.time()-T0,1)); d=c.delete(f'/conversations/{conv}'); print('DELETE mid-gen', d.status_code, d.text[:100])
print('list contains?', conv in [x['id'] for x in c.get('/conversations',params={'course_id':cid}).json()['items']])
print('teacher list contains?', conv in [x['id'] for x in T.get(f'/courses/{cid}/conversations').json()['items']])
print('GET conv', c.get(f'/conversations/{conv}').status_code, 'GET turn', c.get(f'/turns/{tid}').status_code)
th.join(30); [print('  ',e) for e in events]
time.sleep(20)
x=db()
print('after 20s: session row', x.execute('select id,archived from session where id=?',(conv,)).fetchall(), 'turn rows', x.execute('select id,status from turn where id=?',(tid,)).fetchall(),
      'llm_call rows for turn', x.execute('select count(*) from llm_call where turn_id=?',(tid,)).fetchone()[0], 'total calls delta', x.execute('select count(*) from llm_call').fetchone()[0]-calls0)
print('progress same', c.get('/progress',params={'course':cid}).json()['summary']==p0)
# 新对话不受影响
conv2=c.post('/conversations',json={'course_id':cid}).json()['id']
r=c.post(f'/conversations/{conv2}/turns',json={'text':'is 和 == 有什么区别？'}).json(); print('new conv', conv2, r)
while (v:=c.get(f"/turns/{r['turn_id']}").json())['status'] not in ('done','failed'): time.sleep(1)
print('new turn status', v['status'], 'turn id', r['turn_id'], 'old tid', tid)
