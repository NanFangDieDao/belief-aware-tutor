"""讲义在课程里的先后（DOC-06，第 17 轮 R17-01）

教师在课程的讲义列表里调整讲义的先后；学生的学习进度、导师用的课程顺序都按它排，示例讲义总在最后。
- lecture.position（NN，默认 0）：同一门课里从 1 起。升级时按原来学生看到的顺序（先非示例、再按编号）编号。
- 回退：删掉这一列。

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-22
"""
import sqlalchemy as sa
from alembic import op

revision = '0014'
down_revision = '0013'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('lecture', recreate='always') as b:
        b.add_column(sa.Column('position', sa.Integer(), server_default='0', nullable=False))
    c = op.get_bind()
    rows = c.execute(sa.text('SELECT id, course_id FROM lecture ORDER BY course_id, is_sample, id')).all()
    n = {}
    for lid, cid in rows:
        n[cid] = n.get(cid, 0) + 1
        c.execute(sa.text('UPDATE lecture SET position = :p WHERE id = :i'), {'p': n[cid], 'i': lid})


def downgrade():
    with op.batch_alter_table('lecture', recreate='always') as b:
        b.drop_column('position')
