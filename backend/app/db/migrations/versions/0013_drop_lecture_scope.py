"""讲义不再单独设开放范围，开放范围只在课程上设（DOC-06，第 17 轮 U17-01，项目负责人 12-22 提出）

课程选用哪些讲义（讲义启用或停用），学生能用的讲义 = 课程开放给他、且启用中的讲义。
- 原来设为“不开放”的讲义（scope_mode 为 custom、没有任何记录）改为停用，学生照旧看不到。
- 其余自定范围的讲义改为随课程：开放给课程里的全部学生（范围只会变大，不会让谁看不到原来能看的讲义）。
- 删掉 lecture_scope 表和 lecture.scope_mode 列。
- 回退：建回表和列，全部讲义记为随课程（course）。

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-22
"""
import sqlalchemy as sa
from alembic import op

revision = '0013'
down_revision = '0012'
branch_labels = None
depends_on = None


def upgrade():
    c = op.get_bind()
    c.execute(sa.text("""UPDATE lecture SET status = 'disabled'
                         WHERE scope_mode = 'custom' AND id NOT IN (SELECT lecture_id FROM lecture_scope)"""))
    with op.batch_alter_table('lecture_scope', schema=None) as b:
        b.drop_index(b.f('ix_lecture_scope_lecture_id'))
    op.drop_table('lecture_scope')
    with op.batch_alter_table('lecture', recreate='always') as b:
        b.drop_constraint(op.f('ck_lecture_scope_mode'), type_='check')
        b.drop_column('scope_mode')


def downgrade():
    with op.batch_alter_table('lecture', recreate='always') as b:
        b.add_column(sa.Column('scope_mode', sa.Text(), server_default='course', nullable=False))
        b.create_check_constraint(op.f('ck_lecture_scope_mode'), "scope_mode IN ('course', 'custom')")
    op.create_table(
        'lecture_scope',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('lecture_id', sa.Integer(), nullable=False),
        sa.Column('target', sa.Text(), nullable=False),
        sa.Column('target_id', sa.Integer(), nullable=True),
        sa.CheckConstraint("target IN ('all', 'group', 'user')", name=op.f('ck_lecture_scope_target')),
        sa.ForeignKeyConstraint(['lecture_id'], ['lecture.id'], name=op.f('fk_lecture_scope_lecture_id_lecture')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_lecture_scope')),
        sa.UniqueConstraint('lecture_id', 'target', 'target_id', name=op.f('uq_lecture_scope_lecture_id_target_target_id')),
    )
    with op.batch_alter_table('lecture_scope', schema=None) as b:
        b.create_index(b.f('ix_lecture_scope_lecture_id'), ['lecture_id'], unique=False)
