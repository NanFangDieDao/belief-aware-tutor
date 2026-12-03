"""SSE 输出（DOC-05 4.5、4.8）：事件带序号（id 字段），断线重连时客户端带 Last-Event-ID，服务端只补发其后的事件；每 15 秒一次心跳。"""
import asyncio
import json

from fastapi.responses import StreamingResponse

PING_S = 15.0


def resume_after(request) -> int:
    """续接位置：浏览器自动重连时带 Last-Event-ID 请求头；前端手动重建连接时带查询参数 last_event_id（DOC-05 4.5）。"""
    v = request.headers.get('last-event-id') or request.query_params.get('last_event_id') or ''
    return int(v) if v.isdigit() else 0


def frame(seq, type_, data):
    return f'id: {seq}\nevent: {type_}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n'


def sse_response(gen):
    return StreamingResponse(gen, media_type='text/event-stream',
                             headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'})


async def with_pings(events, ping_s=PING_S):
    """把事件异步迭代器包装为 SSE 文本流，空闲时发心跳。"""
    it = events.__aiter__()
    nxt = asyncio.ensure_future(it.__anext__())
    try:
        while True:
            done, _ = await asyncio.wait({nxt}, timeout=ping_s)
            if not done:
                yield 'event: ping\ndata: {}\n\n'
                continue
            try:
                ev = nxt.result()
            except StopAsyncIteration:
                return
            yield frame(ev.seq, ev.type, ev.data)
            nxt = asyncio.ensure_future(it.__anext__())
    finally:
        nxt.cancel()
