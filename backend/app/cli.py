"""管理命令（backend 目录下运行）。

  python -m app.cli init --course "Python 程序设计"   建库并创建第一门课程（启用全部 12 个单元）与第一个管理员账号，打印其邀请码
  python -m app.cli migrate                            把数据库升级到最新结构
"""
import argparse
import json
import os
import sys

from sqlalchemy import func, select

from app.core.clock import utcnow
from app.core.settings import Settings
from app.db.database import Database
from app.db.models import Course, User
from app.services.auth import AuthService


def units(kb_dir):
    root = os.path.join(kb_dir, 'units')
    return sorted(d for d in os.listdir(root) if os.path.isfile(os.path.join(root, d, 'graph.yaml')))


def init(args, settings):
    db = Database(settings.db_path)
    with db.tx() as s:
        if s.scalar(select(func.count()).select_from(User).where(User.role == 'admin')):
            sys.exit('已存在管理员账号，未做任何修改。')
        c = Course(name=args.course, unit_ids_json=json.dumps(units(settings.kb_dir)), created_at=utcnow())
        s.add(c)
        s.flush()
        login, code = AuthService(db).create_user(s, 'admin', c.id, batch='init')
    print(f'数据库：{settings.db_path}')
    print(f'课程：{args.course}（编号 {c.id}）')
    print(f'管理员账号：{login}')
    print(f'邀请码（只显示这一次）：{code}')


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    i = sub.add_parser('init')
    i.add_argument('--course', default='Python 程序设计')
    sub.add_parser('migrate')
    args = ap.parse_args(argv)
    settings = Settings.from_env()
    if args.cmd == 'init':
        init(args, settings)
    else:
        Database(settings.db_path)
        print(f'已升级到最新结构：{settings.db_path}')


if __name__ == '__main__':
    main()
