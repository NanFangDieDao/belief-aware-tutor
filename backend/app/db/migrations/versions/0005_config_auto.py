"""课程设置的检查强度增加“自动”（DOC-06 2.4 第 3.0 节，变更 C-017 增量 4）

- course_config.guard_level 的检查约束增加 `auto`：按导师模型最近一次完成的体检建议，没有体检结果时按 `full`
  （FR-CHK-09）。对话开始时解析为具体强度写入 session.guard_level，因此 session 的约束不变。
- 回退：`auto` 的设置版本改为 `full` 再恢复原约束。

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-04
"""
from alembic import op

revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None

OLD = "guard_level IN ('full', 'scheduled', 'off')"
NEW = "guard_level IN ('full', 'scheduled', 'off', 'auto')"


def _check(sql):
    with op.batch_alter_table('course_config', recreate='always') as b:
        b.drop_constraint(op.f('ck_course_config_guard_level'), type_='check')
        b.create_check_constraint(op.f('ck_course_config_guard_level'), sql)


def upgrade():
    _check(NEW)


def downgrade():
    op.execute("UPDATE course_config SET guard_level = 'full' WHERE guard_level = 'auto'")
    _check(OLD)
