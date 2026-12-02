import os
import socket
import subprocess
import sys
import time

import pytest

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BACKEND)
FIXTURES = os.path.join(BACKEND, 'tests', 'fixtures')


def _free_port():
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
    s.close()
    return port


@pytest.fixture(scope='session')
def mock_api(tmp_path_factory):
    """启动本地模拟模型服务，返回指向它的 models.yaml 路径。"""
    port = _free_port()
    proc = subprocess.Popen([sys.executable, os.path.join(BACKEND, 'tools', 'mock_api.py'), '--port', str(port)],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(50):
        try:
            socket.create_connection(('127.0.0.1', port), timeout=0.2).close()
            break
        except OSError:
            time.sleep(0.1)
    with open(os.path.join(FIXTURES, 'models_mock.yaml'), encoding='utf-8') as f:
        text = f.read().replace('18080', str(port))
    path = tmp_path_factory.mktemp('mock') / 'models.yaml'
    path.write_text(text, encoding='utf-8')
    yield str(path)
    proc.terminate()
