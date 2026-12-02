"""OpenAI 兼容接口的最小客户端，与 phase0/runner/run_sessions.py 的 chat() 相同（复制过来，phase1 不依赖 phase0 目录）。

只依赖 Python 标准库。cfg 字段：name、base_url、model、api_key_env（环境变量名）、temperature、max_tokens、timeout、extra_body。
"""
import json
import os
import re
import time
import urllib.error
import urllib.request

THINK = re.compile(r'<think>.*?</think>\s*', re.S)


def chat(cfg, messages):
    body = {
        'model': cfg['model'],
        'messages': messages,
        'temperature': cfg.get('temperature', 0.7),
        'max_tokens': cfg.get('max_tokens', 8192),
    }
    body.update(cfg.get('extra_body', {}))
    key = 'ollama'
    if cfg.get('api_key_env'):
        key = os.environ.get(cfg['api_key_env'], '')
        if not key:
            hint = '（api_key_env 应填环境变量的名字，例如 DASHSCOPE_API_KEY，不是 key 本身）' if cfg['api_key_env'].startswith('sk-') else ''
            raise RuntimeError(f'{cfg["name"]}：没有读到环境变量 {cfg["api_key_env"][:12]} 的值{hint}')
    req = urllib.request.Request(
        cfg['base_url'].rstrip('/') + '/chat/completions',
        data=json.dumps(body).encode(),
        headers={'Content-Type': 'application/json', 'Authorization': f'Bearer {key}'},
    )
    for attempt in range(5):
        try:
            t0 = time.time()
            with urllib.request.urlopen(req, timeout=cfg.get('timeout', 300)) as r:
                data = json.loads(r.read())
            return data, time.time() - t0
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            code = getattr(e, 'code', None)
            if code is not None and code < 500 and code != 429:
                raise RuntimeError(f'{cfg["name"]} 请求失败 HTTP {code}: {e.read().decode(errors="replace")[:500]}')
            if attempt == 4:
                raise
            time.sleep(2 ** (attempt + 1))
