"""第 16 轮 R16-19：以公网 IP 走 HTTPS（Caddy + 短期 IP 证书）的部署文件与自检提示（TC-235）。"""
import argparse
import configparser
import os
import shutil
import subprocess
import time

import pytest

from app import cli
from app.core.settings import BACKEND
from tests.app.conftest import StubSandbox

DEPLOY = os.path.join(os.path.dirname(BACKEND), 'deploy')
HOST = '203.0.113.7'


def _fake_caddy(tmp_path, ver):
    p = tmp_path / f'caddy-{ver}'
    p.write_text(f'#!/bin/sh\necho "{ver} h1:abc="\n')
    p.chmod(0o755)
    return str(p)


def _cert(data_dir, days):
    if not shutil.which('openssl'):
        pytest.skip('没有 openssl')
    d = os.path.join(data_dir, 'caddy', 'data', 'caddy', 'certificates', 'acme-v02.api.letsencrypt.org-directory', HOST)
    os.makedirs(d, exist_ok=True)
    subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-subj', f'/CN={HOST}', '-days', str(days),
                    '-keyout', os.path.join(d, HOST + '.key'), '-out', os.path.join(d, HOST + '.crt')],
                   check=True, capture_output=True)


def _env(caddy, **kw):
    env = {'BAT_CADDY': '1', 'BAT_PUBLIC_HOST': HOST, 'BAT_CADDY_BIN': caddy, 'BAT_HOST': '127.0.0.1', 'BAT_COOKIE_SECURE': '1'}
    env.update(kw)
    return env


def test_deploy_files_for_ip_https():
    with open(os.path.join(DEPLOY, 'Caddyfile.ip'), encoding='utf-8') as f:
        caddyfile = f.read()
    body = '\n'.join(line for line in caddyfile.splitlines() if not line.lstrip().startswith('#'))
    for need in ('default_sni {$BAT_PUBLIC_HOST}', 'protocols h1 h2', '{$BAT_PUBLIC_HOST} {', 'profile shortlived',
                 'reverse_proxy 127.0.0.1:{$BAT_PORT:8000}', 'flush_interval -1'):
        assert need in body, need
    assert 'encode' not in body and 'email' not in body           # 静态资源已预压缩；不留邮箱
    conf = configparser.RawConfigParser()
    conf.read(os.path.join(DEPLOY, 'supervisord.conf'), encoding='utf-8')
    prog = dict(conf.items('program:caddy'))
    assert prog['command'].endswith('/run_caddy.sh') and prog['autorestart'] == 'unexpected' and prog['exitcodes'] == '0'
    run = os.path.join(DEPLOY, 'run_caddy.sh')
    assert os.access(run, os.X_OK)
    with open(run, encoding='utf-8') as f:
        script = f.read()
    assert 'BAT_CADDY:-0}" != "1"' in script and 'XDG_DATA_HOME="$DIR/data"' in script and '/caddy"' in script
    with open(os.path.join(DEPLOY, 'env.example'), encoding='utf-8') as f:
        env = f.read()
    for line in ('BAT_CADDY=0', 'BAT_PUBLIC_HOST=', 'BAT_CADDY_BIN=/usr/local/bin/caddy'):
        assert f'\n{line}\n' in env, line


def test_caddy_report_off_by_default(tmp_path):
    assert cli.caddy_report({}, str(tmp_path)) == []
    assert cli.caddy_report({'BAT_CADDY': '0'}, str(tmp_path)) == []


def test_caddy_report_all_good(tmp_path):
    _cert(str(tmp_path), 6)
    rep = {n: (ok, note) for n, ok, note in cli.caddy_report(_env(_fake_caddy(tmp_path, 'v2.10.2')), str(tmp_path))}
    assert all(ok for ok, _ in rep.values()), rep
    assert rep['Caddy 版本'][1] == 'v2.10.2' and rep['HTTPS 证书'][1] == f'{HOST}，还剩 6.0 天'


def test_caddy_report_warns(tmp_path):
    _cert(str(tmp_path), 2)
    rep = {n: (ok, note) for n, ok, note in
           cli.caddy_report(_env(_fake_caddy(tmp_path, 'v2.8.4'), BAT_HOST='0.0.0.0', BAT_COOKIE_SECURE='0'), str(tmp_path))}
    assert not any(ok for ok, _ in rep.values()), rep
    assert '2.10' in rep['Caddy 版本'][1] and '续期' in rep['HTTPS 证书'][1]
    # 证书按剩余天数判断：同一张证书，5 天后再看就过期了
    later = cli.caddy_report(_env(_fake_caddy(tmp_path, 'v2.10.2')), str(tmp_path), now=time.time() - 3 * 86400)
    assert {n: ok for n, ok, _ in later}['HTTPS 证书'] is True


def test_caddy_report_missing_pieces(tmp_path):
    rep = {n: (ok, note) for n, ok, note in
           cli.caddy_report(_env(str(tmp_path / 'nope'), BAT_PUBLIC_HOST=''), str(tmp_path))}
    assert rep['Caddy 版本'] == (False, f'找不到 {tmp_path / "nope"}')
    assert 'BAT_PUBLIC_HOST' in rep['HTTPS 证书'][1]
    rep = {n: note for n, _, note in cli.caddy_report(_env(_fake_caddy(tmp_path, 'v2.10.2')), str(tmp_path))}
    assert '还没有' in rep['HTTPS 证书']


def test_check_prints_https_warnings_without_failing(settings, monkeypatch, tmp_path, capsys):
    import app.core.sandbox_client as sc
    monkeypatch.setattr(sc, 'make_backend', lambda _name: StubSandbox())
    dist = tmp_path / 'dist'
    dist.mkdir()
    (dist / 'index.html').write_text('<!doctype html>')
    settings.frontend_dist = str(dist)
    args = argparse.Namespace(no_network=True, course='课程')
    cli.init(args, settings)
    for k, v in _env(_fake_caddy(tmp_path, 'v2.10.2'), BAT_HOST='0.0.0.0').items():
        monkeypatch.setenv(k, v)
    assert cli.check(args, settings) == 0                # 只提示，不计入是否通过
    out = capsys.readouterr().out
    assert '[通过] Caddy 版本：v2.10.2' in out and '[警告] HTTPS 证书：还没有' in out
    assert '[警告] 应用只监听本机：BAT_HOST=0.0.0.0' in out and '[通过] 登录 Cookie 只走 HTTPS' in out
