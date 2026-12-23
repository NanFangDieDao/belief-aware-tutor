"""讲义先后完全由教师定（DOC-06，第 18 轮 R18-01）

0014 时示例讲义固定排在最后，排序键是 (is_sample, position, id)；用户要求示例讲义也能拖到前面，排序键改为 (position, id)。
0014 之后新建的示例讲义 position 为 0，换键后会跳到最前，所以这里按旧键把每门课的讲义重新从 1 编号：
升级前后教师和学生看到的顺序不变。
- 回退：不改数据（旧键下顺序同样不变）。

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-23
"""
import sqlalchemy as sa
from alembic import op

revision = '0015'
down_revision = '0014'
branch_labels = None
depends_on = None


def upgrade():
    c = op.get_bind()
    rows = c.execute(sa.text('SELECT id, course_id FROM lecture ORDER BY course_id, is_sample, position, id')).all()
    n = {}
    for lid, cid in rows:
        n[cid] = n.get(cid, 0) + 1
        c.execute(sa.text('UPDATE lecture SET position = :p WHERE id = :i'), {'p': n[cid], 'i': lid})


def downgrade():
    pass
