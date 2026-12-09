"""讲义章节里被教师标为正常内容的句子（DOC-06 第 3.1 节，对抗式审查第 5 轮复测 R5-12）

- section：加 injection_ok_json（可空，JSON 字符串数组）。识别为“像是写给 AI 的话”但教师确认是正常讲义内容的句子，
  不再在检索片段与知识构建中略去，也不再列在质量摘要里。
- 回退：去掉这一列。

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-09
"""
import sqlalchemy as sa
from alembic import op

revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('section', schema=None) as batch_op:
        batch_op.add_column(sa.Column('injection_ok_json', sa.Text(), nullable=True))


def downgrade():
    with op.batch_alter_table('section', schema=None) as batch_op:
        batch_op.drop_column('injection_ok_json')
