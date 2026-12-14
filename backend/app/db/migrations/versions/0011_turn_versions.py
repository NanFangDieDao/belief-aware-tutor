"""讲义更新后对话跟上新版、课程名随讲义、一键处理分批生效（DOC-06，第 10 轮 U10-01、U10-02、U10-06）

- turn：加 kb_version_id、config_id（这一轮用的课程知识版本与课程设置版本；教师端对话详情据此标出版本切换）。
  已有轮次按所在对话的版本补上。
- course：加 name_auto（1 表示课程名还是系统起的，第一份讲义导入后按讲义标题改名；教师改过就是 0）。
  从没改过名的“Python 程序设计”（初始化时的默认名）记为 1。
- lecture_version：加 accept_task_id（一键处理的结果正在生效的后台任务；生效期间这一版不能再次处理或接受）。
- task.kind 增加 claim_accept（接受一键处理的结果，分批生效）。
- 回退：去掉这些列。

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-14
"""
import sqlalchemy as sa
from alembic import op

revision = '0011'
down_revision = '0010'
branch_labels = None
depends_on = None

OLD_TASK_KINDS = "kind IN ('checkup', 'audit', 'lecture_import', 'claim_review')"
NEW_TASK_KINDS = "kind IN ('checkup', 'audit', 'lecture_import', 'claim_review', 'claim_accept')"


def _check(table, name, new):
    with op.batch_alter_table(table, recreate='always') as b:
        b.drop_constraint(op.f(name), type_='check')
        b.create_check_constraint(op.f(name), new)


def upgrade():
    _check('task', 'ck_task_kind', NEW_TASK_KINDS)
    with op.batch_alter_table('turn', schema=None) as batch_op:
        batch_op.add_column(sa.Column('kb_version_id', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('config_id', sa.Integer(), nullable=True))
    with op.batch_alter_table('course', schema=None) as batch_op:
        batch_op.add_column(sa.Column('name_auto', sa.Integer(), server_default='0', nullable=False))
    with op.batch_alter_table('lecture_version', schema=None) as batch_op:
        batch_op.add_column(sa.Column('accept_task_id', sa.Integer(), nullable=True))
    op.execute('UPDATE turn SET kb_version_id = (SELECT kb_version_id FROM session WHERE session.id = turn.session_id), '
               'config_id = (SELECT config_id FROM session WHERE session.id = turn.session_id)')
    op.execute("UPDATE course SET name_auto = 1 WHERE name = 'Python 程序设计'")


def downgrade():
    op.execute("UPDATE lecture_version SET accept_task_id = NULL")
    op.execute("DELETE FROM task WHERE kind = 'claim_accept'")
    _check('task', 'ck_task_kind', OLD_TASK_KINDS)
    with op.batch_alter_table('lecture_version', schema=None) as batch_op:
        batch_op.drop_column('accept_task_id')
    with op.batch_alter_table('course', schema=None) as batch_op:
        batch_op.drop_column('name_auto')
    with op.batch_alter_table('turn', schema=None) as batch_op:
        batch_op.drop_column('config_id')
        batch_op.drop_column('kb_version_id')
