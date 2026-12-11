"""课程归档（DOC-06，第 9 轮 U9-06）

- course：加 archived（0 正常，1 已归档：教师端课程列表收起，学生端不再列出，可恢复）。
- 回退：去掉该列。

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-10
"""
import sqlalchemy as sa
from alembic import op

revision = '0010'
down_revision = '0009'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('course', schema=None) as batch_op:
        batch_op.add_column(sa.Column('archived', sa.Integer(), server_default='0', nullable=False))


def downgrade():
    with op.batch_alter_table('course', schema=None) as batch_op:
        batch_op.drop_column('archived')
