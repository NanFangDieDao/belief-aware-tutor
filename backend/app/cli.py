"""管理命令（backend 目录下运行）。

  python -m app.cli init [--course 课程名]            建库并创建第一门课程与首位教师账号，打印其邀请码；
                                                       不写课程名时先叫“我的课程”，导入第一份讲义后按讲义起名
  python -m app.cli migrate                            把数据库升级到最新结构
  python -m app.cli check                              部署自检：定版代码、数据库、知识库、沙箱、前端构建、模型端点与密钥变量；
                                                       启用 Caddy 时另查版本、证书剩余天数、监听地址与 Cookie
  python -m app.cli eval-accounts --name eval5-pre --count 10
                                                       建一个评估批次与若干评估脚本账号（会话记为评估会话，不进看板与导出）
"""
import argparse
import glob
import json
import os
import re
import shutil
import ssl
import subprocess
import sys
import time

import httpx
from sqlalchemy import func, select, text

from app.core.clock import utcnow
from app.core.settings import Settings
from app.db.database import Database
from app.db.models import Course, CourseConfig, EvalRun, Model, User
from app.services.auth import AuthService
from app.services.tutor import EVAL_BATCH


def units(kb_dir):
    root = os.path.join(kb_dir, 'units')
    return sorted(d for d in os.listdir(root) if os.path.isfile(os.path.join(root, d, 'graph.yaml')))


def init(args, settings):
    db = Database(settings.db_path)
    with db.tx() as s:
        if s.scalar(select(func.count()).select_from(User).where(User.role == 'teacher')):
            sys.exit('已存在教师账号，未做任何修改。其他教师请在“设置”中用教师邀请码邀请。')
        c = Course(name=args.course or '我的课程', name_auto=0 if args.course else 1,   # 没写课程名：按讲义起名（U10-06）
                   unit_ids_json=json.dumps(units(settings.kb_dir)), created_at=utcnow())
        s.add(c)
        s.flush()
        login, code = AuthService(db).create_user(s, 'teacher', c.id, batch='init')
    print(f'数据库：{settings.db_path}')
    print(f'课程：{args.course}（编号 {c.id}）')
    print(f'教师账号：{login}')
    print(f'邀请码（只显示这一次）：{code}')


def _cert_expiry(path):
    """证书到期时间（epoch 秒）；读不出时返回 None。"""
    try:
        return ssl.cert_time_to_seconds(ssl._ssl._test_decode_cert(path)['notAfter'])
    except Exception:  # noqa: BLE001
        try:
            out = subprocess.run(['openssl', 'x509', '-noout', '-enddate', '-in', path],
                                 capture_output=True, text=True, timeout=5, check=False).stdout
            return ssl.cert_time_to_seconds(out.strip().split('=', 1)[1])
        except Exception:  # noqa: BLE001
            return None


def caddy_report(env, data_dir, now=None):
    """HTTPS 检查（R16-19）：.env 里 BAT_CADDY=1 时返回 [(名称, 是否正常, 说明)]，未启用时返回空列表。只提示，不计入是否通过。"""
    if env.get('BAT_CADDY', '0') != '1':
        return []
    now = time.time() if now is None else now
    out = []
    caddy = env.get('BAT_CADDY_BIN') or '/usr/local/bin/caddy'
    try:
        ver = subprocess.run([caddy, 'version'], capture_output=True, text=True, timeout=10, check=False).stdout.strip()
        m = re.match(r'v?(\d+)\.(\d+)', ver)
        ok = bool(m) and (int(m.group(1)), int(m.group(2))) >= (2, 10)
        out.append(('Caddy 版本', ok, (ver.split()[0] if ver else '读不出版本') + ('' if ok else '，IP 证书需要 2.10 以上')))
    except (OSError, subprocess.SubprocessError):
        out.append(('Caddy 版本', False, f'找不到 {caddy}'))
    host = env.get('BAT_PUBLIC_HOST', '').strip()
    if not host:
        out.append(('HTTPS 证书', False, '没有填 BAT_PUBLIC_HOST（服务器公网 IP）'))
    else:
        certs = glob.glob(os.path.join(data_dir, 'caddy', 'data', 'caddy', 'certificates', '*', host, host + '.crt'))
        ends = [e for e in (_cert_expiry(c) for c in certs) if e]
        if not ends:
            out.append(('HTTPS 证书', False, f'还没有 {host} 的证书；Caddy 启动后自动申请，看 deploy/run/caddy.out.log'))
        else:
            days = (max(ends) - now) / 86400
            out.append(('HTTPS 证书', days >= 3, f'{host}，还剩 {days:.1f} 天' + ('' if days >= 3 else '，Caddy 没能按时续期，看 deploy/run/caddy.out.log')))
    out.append(('应用只监听本机', env.get('BAT_HOST') == '127.0.0.1', f"BAT_HOST={env.get('BAT_HOST', '')}，启用 Caddy 时应为 127.0.0.1"))
    out.append(('登录 Cookie 只走 HTTPS', env.get('BAT_COOKIE_SECURE') == '1', f"BAT_COOKIE_SECURE={env.get('BAT_COOKIE_SECURE', '')}，启用 Caddy 时应为 1"))
    return out


def _mark(ok):
    return '通过' if ok else '未通过'


def check(args, settings):
    """部署自检（DOC-11）：逐项打印结果，全部通过时退出码为 0。"""
    from algorithms.integrity import check_frozen
    from app import __version__ as app_version
    from app.core.sandbox_client import SandboxClient, make_backend
    from app.core.settings import BACKEND

    results = []
    rel = os.path.join(os.path.dirname(BACKEND), 'RELEASE')
    if os.path.isfile(rel):
        with open(rel, encoding='utf-8') as f:
            raw = f.read()
        info = dict(line.strip().split('=', 1) for line in raw.splitlines() if '=' in line) or {'commit': raw.strip()}   # 1.0.0 之前只写提交号
        print(f"版本：{info.get('version', '?')}（提交 {info.get('commit', '?')}，打包于 {info.get('built', '?')}）")
        if info.get('version') and info['version'] != app_version:
            print(f'[警告] 发布包写的版本 {info["version"]} 与程序版本 {app_version} 不一致')

    def item(name, ok, note=''):
        results.append(ok)
        print(f'[{_mark(ok)}] {name}' + (f'：{note}' if note else ''))

    def warn(name, ok, note=''):
        """只提示、不计入是否通过的项目。"""
        print(f'[{_mark(ok) if ok else "警告"}] {name}' + (f'：{note}' if note else ''))

    bad = check_frozen()
    item('定版代码与冻结清单一致', not bad, '、'.join(bad))
    os.makedirs(settings.data_dir, exist_ok=True)
    free = shutil.disk_usage(settings.data_dir).free / 2**30
    item('数据目录可写', os.access(settings.data_dir, os.W_OK), f'{settings.data_dir}，剩余 {free:.1f} GB')
    try:
        db = Database(settings.db_path)
        with db.tx() as s:
            s.execute(text('SELECT 1'))
            n_teacher = s.scalar(select(func.count()).select_from(User).where(User.role == 'teacher'))
            models = s.scalars(select(Model).where(Model.disabled == 0).order_by(Model.id)).all()
            models = [(m.name, m.base_url, m.api_key_env) for m in models]
        item('数据库可用且已是最新结构', True, settings.db_path)
        item('已初始化（有教师账号）', bool(n_teacher), '' if n_teacher else '先运行 python -m app.cli init')
    except Exception as e:  # noqa: BLE001
        item('数据库可用且已是最新结构', False, type(e).__name__)
        models = []
    root = os.path.join(settings.kb_dir, 'units')
    item('内置资料完整', len(units(settings.kb_dir)) == 12 if os.path.isdir(root) else False)
    item('前端构建结果', os.path.isfile(os.path.join(settings.frontend_dist, 'index.html')), settings.frontend_dist)
    rep = SandboxClient(make_backend(settings.sandbox_backend), timeout_s=settings.sandbox_timeout_s).self_test(BACKEND)
    names = {'network': '联网', 'read_project': '读项目文件', 'write_outside': '写系统目录', 'spawn': '派生进程',
             'tamper': '篡改钩子后派生进程', 'fork_exec': '绕过审计派生进程', 'subinterp': '子解释器派生进程',
             'loop': '死循环超时', 'memory': '内存超限'}
    item(f'沙箱自检（{rep.backend}）', rep.ok, '，'.join(f'{names.get(k, k)}{"已阻止" if v else "未阻止"}' for k, v in rep.checks.items()))
    if os.geteuid() == 0:
        # ADV-01 第 4 层：以 root 运行时沙箱应以非 root 身份运行；退回 root 不影响使用，但少一层防护，明确警告
        warn('沙箱以非 root 身份运行', rep.run_as is not None,
             f'uid {rep.run_as}' if rep.run_as is not None else
             'bubblewrap 无法以“root 启动、沙箱内降权”的方式运行，沙箱以 root 运行（钩子与命名空间仍有效）。'
             '请把 bubblewrap 升级到 0.5 以上后重启服务')
    for name, base, env in models:
        if env:
            item(f'模型 {name} 的密钥变量 {env}', bool(os.environ.get(env)), '' if os.environ.get(env) else '未设置')
        if not args.no_network:
            try:
                h = {'Authorization': f'Bearer {os.environ[env]}'} if env and os.environ.get(env) else {}
                r = httpx.get(base.rstrip('/') + '/models', headers=h, timeout=5)
                item(f'模型 {name} 的端点可连通', r.status_code not in (401, 403), f'HTTP {r.status_code}' + ('，密钥被拒绝' if r.status_code in (401, 403) else ''))
            except httpx.HTTPError as e:
                item(f'模型 {name} 的端点可连通', False, type(e).__name__)
    # 每日备份（R16-09）：最近一份超过 26 小时只提示，不计入是否通过（刚装好时还没有备份）
    daily = os.path.join(settings.backup_dir, 'daily')
    dbs = sorted(f for f in os.listdir(daily) if f.startswith('app-') and f.endswith('.db.gz')) if os.path.isdir(daily) else []
    if dbs:
        age = (time.time() - os.path.getmtime(os.path.join(daily, dbs[-1]))) / 3600
        warn('每日备份', age <= 26, f'最近一份 {dbs[-1]}，{age:.0f} 小时前' if age > 1 else f'最近一份 {dbs[-1]}')
    else:
        warn('每日备份', False, '还没有备份；应用与备份进程启动后会先备份一次')
    for name, ok, note in caddy_report(os.environ, settings.data_dir):
        warn(name, ok, note if not ok or name in ('Caddy 版本', 'HTTPS 证书') else '')
    print('全部通过' if all(results) else '有未通过的项目')
    return 0 if all(results) else 1


def eval_accounts(args, settings):
    """评估批次与脚本账号（DOC-08 1.2 第 5 条，变更 C-015）：冻结配置取当前课程配置。"""
    db = Database(settings.db_path)
    auth = AuthService(db)
    with db.tx() as s:
        if s.scalar(select(EvalRun).where(EvalRun.name == args.name)):
            sys.exit(f'评估批次 {args.name} 已存在。')
        cfg = s.scalar(select(CourseConfig).where(CourseConfig.course_id == args.course).order_by(CourseConfig.version.desc()).limit(1))
        if cfg is None:
            sys.exit('课程尚未配置导师模型。')
        tm, rm = s.get(Model, cfg.tutor_model_id), s.get(Model, cfg.reviewer_model_id)
        frozen = {'course_id': args.course, 'config_version': cfg.version, 'guard_level': cfg.guard_level,
                  'tutor_model': {'name': tm.name, 'model_name': tm.model_name, 'default_params': json.loads(tm.default_params_json)},
                  'reviewer_model': {'name': rm.name, 'model_name': rm.model_name},
                  'tutor_params': json.loads(cfg.tutor_params_json), 'note': args.note}
        run = EvalRun(name=args.name, eval_no=args.eval_no, frozen_config_json=json.dumps(frozen, ensure_ascii=False),
                      created_at=utcnow())
        s.add(run)
        s.flush()
        accounts = [dict(zip(('login_name', 'invite_code'), auth.create_user(s, 'student', args.course, batch=f'{EVAL_BATCH}{run.id}'),
                             strict=True)) for _ in range(args.count)]
        out = {'eval_run_id': run.id, 'name': args.name, 'eval_no': args.eval_no, 'frozen_config': frozen,
               'course_id': args.course, 'accounts': accounts}
    path = args.out or os.path.join(settings.data_dir, 'eval', f'{args.name}.json')
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(f'评估批次 {args.name}（编号 {out["eval_run_id"]}）：{args.count} 个脚本账号，写入 {path}')
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    i = sub.add_parser('init')
    i.add_argument('--course', default=None)
    sub.add_parser('migrate')
    c = sub.add_parser('check')
    c.add_argument('--no-network', action='store_true', help='不连模型端点')
    e = sub.add_parser('eval-accounts')
    e.add_argument('--name', required=True)
    e.add_argument('--eval-no', type=int, default=5)
    e.add_argument('--count', type=int, default=10)
    e.add_argument('--course', type=int, default=1)
    e.add_argument('--note', default='')
    e.add_argument('--out', default=None)
    args = ap.parse_args(argv)
    settings = Settings.from_env()
    if args.cmd == 'init':
        init(args, settings)
    elif args.cmd == 'check':
        sys.exit(check(args, settings))
    elif args.cmd == 'eval-accounts':
        sys.exit(eval_accounts(args, settings))
    else:
        Database(settings.db_path)
        print(f'已升级到最新结构：{settings.db_path}')


if __name__ == '__main__':
    main()
