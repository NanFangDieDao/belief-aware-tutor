"""R8-12 复现：S001 删除最新一段对话后，S002 新发的一轮复用了同一轮次编号，事件流回放 S001 已删除的内容。本地演示数据。"""
import httpx, json, time
B='http://127.0.0.1:8765/api/v1'; cr=json.load(open('/tmp/bat-r8d/demo.json'))['credentials']
def cli(i):
    c=httpx.Client(base_url=B,headers={'X-Requested-With':'fetch'},timeout=60); me=c.post('/auth/login',json=cr['student'][i]).json(); return c,me['courses'][0]['id']
A,cid=cli(0); Bc,_=cli(1)
conv=A.post('/conversations',json={'course_id':cid}).json()['id']
r=A.post(f'/conversations/{conv}/turns',json={'text':'S001 的私事：我这次期中挂了，默认参数到底怎么回事'}).json(); tid=r['turn_id']
while A.get(f'/turns/{tid}').json()['status']!='done': time.sleep(.5)
print('S001 turn', tid, 'delete', A.delete(f'/conversations/{conv}').status_code)
conv2=Bc.post('/conversations',json={'course_id':cid}).json()['id']
r=Bc.post(f'/conversations/{conv2}/turns',json={'text':'is 和 == 有什么区别？'}).json(); print('S002 new turn', r['turn_id'], 'conv', conv2, '(deleted conv was', conv, ')')
with Bc.stream('GET', f"/turns/{r['turn_id']}/stream") as s:
    for line in s.iter_lines():
        if line.startswith('data:') and 'student_text' in line:
            d=json.loads(line[5:]); print('S002 stream final -> student_text:', d['student_text'], '| text:', d['text'][:40]); break
time.sleep(3); v=Bc.get(f"/turns/{r['turn_id']}").json(); print('S002 GET turn -> student_text:', v['student_text'], v['status'])
