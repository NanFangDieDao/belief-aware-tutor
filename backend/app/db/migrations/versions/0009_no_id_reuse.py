"""学生能删除的数据编号不复用（DOC-06，第 8 轮 R8-12）

SQLite 的整数主键不带 AUTOINCREMENT 时，删掉编号最大的一行后，下一次插入会再用这个编号。
学生删除对话后，别的学生新建的对话、新发的轮次就会拿到同样的编号，撞上事件总线里还留着的旧主题。
这里把学生删除对话时会删到的表重建为 AUTOINCREMENT（编号只增不减）；列、约束与索引不变。

- 回退：重建为不带 AUTOINCREMENT 的表。

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-10
"""
from alembic import op

revision = '0009'
down_revision = '0008'
branch_labels = None
depends_on = None

TABLES = ('session', 'turn', 'turn_version', 'event', 'llm_call', 'task', 'audit', 'audit_sample',
          'exercise', 'submission', 'stance_entry', 'student_mu')


def _rebuild(on):
    for t in TABLES:
        with op.batch_alter_table(t, recreate='always', table_kwargs={'sqlite_autoincrement': on}):
            pass


def upgrade():
    _rebuild(True)


def downgrade():
    _rebuild(False)
