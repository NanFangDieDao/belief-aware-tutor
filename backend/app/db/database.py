"""数据库连接（DOC-06 第 1 节）：SQLite WAL、外键开启、busy_timeout 5000 毫秒；结构由 Alembic 迁移脚本建立。"""
import contextlib
import os
import time

from sqlalchemy import create_engine, event
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker

MIGRATIONS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'migrations')


def make_engine(db_path):
    os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
    eng = create_engine(f'sqlite:///{db_path}', connect_args={'check_same_thread': False, 'timeout': 5})

    @event.listens_for(eng, 'connect')
    def _pragmas(dbapi_conn, _rec):
        cur = dbapi_conn.cursor()
        cur.execute('PRAGMA journal_mode=WAL')
        cur.execute('PRAGMA foreign_keys=ON')
        cur.execute('PRAGMA busy_timeout=5000')
        cur.close()
    return eng


def migrate(engine, revision='head', downgrade=False):
    """把数据库升级到最新迁移版本（测试与回退时可指定版本与方向）。"""
    from alembic import command
    from alembic.config import Config
    cfg = Config()
    cfg.set_main_option('script_location', MIGRATIONS)
    with engine.connect() as conn:
        # 修改检查约束须重建被引用的表（迁移 0003 起）：迁移期间关闭外键检查（只能在事务外设置），完成后整体核对再打开
        conn.exec_driver_sql('PRAGMA foreign_keys=OFF')
        conn.commit()
        try:
            with conn.begin():
                cfg.attributes['connection'] = conn
                (command.downgrade if downgrade else command.upgrade)(cfg, revision)
            bad = conn.exec_driver_sql('PRAGMA foreign_key_check').fetchall()
            if bad:
                raise RuntimeError(f'迁移后外键核对未通过：{bad[:5]}')
        finally:
            conn.exec_driver_sql('PRAGMA foreign_keys=ON')
            conn.commit()


class Database:
    def __init__(self, db_path, run_migrations=True):
        self.path = db_path
        self.engine = make_engine(db_path)
        if run_migrations:
            migrate(self.engine)
        self.Session = sessionmaker(self.engine, expire_on_commit=False)

    @contextlib.contextmanager
    def tx(self, retries=3):
        """一个短事务；写锁超时重试 3 次，间隔 100 毫秒（DOC-04 第 9 节）。调用方的代码块只执行一次，重试只针对提交。"""
        s = self.Session()
        try:
            yield s
            for i in range(retries + 1):
                try:
                    s.commit()
                    break
                except OperationalError as e:
                    if 'locked' not in str(e) or i == retries:
                        raise
                    time.sleep(0.1)
        except BaseException:
            s.rollback()
            raise
        finally:
            s.close()

    def dispose(self):
        self.engine.dispose()
