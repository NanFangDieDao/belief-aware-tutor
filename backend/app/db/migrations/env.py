"""Alembic 运行环境：由 app.db.database.migrate 传入连接；命令行使用时读取 BAT_DB_PATH。"""
import os
import sys

from alembic import context
from sqlalchemy import create_engine

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))))
from app.db.models import Base

target_metadata = Base.metadata


def run():
    conn = context.config.attributes.get('connection')
    if conn is None:
        from app.core.settings import Settings
        engine = create_engine(f'sqlite:///{Settings.from_env().db_path}')
        with engine.begin() as c:
            context.configure(connection=c, target_metadata=target_metadata, render_as_batch=True)
            with context.begin_transaction():
                context.run_migrations()
        return
    context.configure(connection=conn, target_metadata=target_metadata, render_as_batch=True)
    with context.begin_transaction():
        context.run_migrations()


run()
