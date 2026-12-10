"""学习范围与课程领域（DOC-06 第 3.1 节，第 8 轮 N8-05、N8-01）

- course：加 domain（课程领域名）、has_code（是否涉及编程）、domain_auto（为 1 时还没被教师改过，可由讲义推断）。
  已有课程写 Python / 1 / 0，行为不变。
- course_group、course_group_member：班级与成员。每门课的每个已有学生邀请批次各生成一个同名班级，成员为这一批的学生。
- lecture_scope：讲义开放给谁（all / group / user）。已有讲义各写一条 all，行为不变；以后新导入的讲义没有记录，不对学生开放。
- exercise：加 kind（code / choice / fill / short），已有练习为 code。
- 回退：去掉新表与新列。

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-10
"""
import datetime as dt

import sqlalchemy as sa
from alembic import op

revision = '0008'
down_revision = '0007'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('course', schema=None) as batch_op:
        batch_op.add_column(sa.Column('domain', sa.Text(), nullable=True))
        batch_op.add_column(sa.Column('has_code', sa.Integer(), server_default='1', nullable=False))
        batch_op.add_column(sa.Column('domain_auto', sa.Integer(), server_default='1', nullable=False))
    with op.batch_alter_table('exercise', schema=None) as batch_op:
        batch_op.add_column(sa.Column('kind', sa.Text(), server_default='code', nullable=False))
    op.create_table(
        'course_group',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('course_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.Text(), nullable=False),
        sa.Column('created_at', sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(['course_id'], ['course.id'], name=op.f('fk_course_group_course_id_course')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_course_group')),
        sa.UniqueConstraint('course_id', 'name', name=op.f('uq_course_group_course_id_name')),
    )
    op.create_table(
        'course_group_member',
        sa.Column('group_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['group_id'], ['course_group.id'], name=op.f('fk_course_group_member_group_id_course_group')),
        sa.ForeignKeyConstraint(['user_id'], ['user.id'], name=op.f('fk_course_group_member_user_id_user')),
        sa.PrimaryKeyConstraint('group_id', 'user_id', name=op.f('pk_course_group_member')),
    )
    with op.batch_alter_table('course_group_member', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_course_group_member_user_id'), ['user_id'], unique=False)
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
    with op.batch_alter_table('lecture_scope', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_lecture_scope_lecture_id'), ['lecture_id'], unique=False)

    # 已有数据：课程领域为 Python（教师改过之前也不再推断，保持现状）；讲义开放给全体；邀请批次生成同名班级
    conn = op.get_bind()
    conn.execute(sa.text("UPDATE course SET domain = 'Python', has_code = 1, domain_auto = 0"))
    conn.execute(sa.text("INSERT INTO lecture_scope (lecture_id, target, target_id) SELECT id, 'all', NULL FROM lecture"))
    now = dt.datetime.now(dt.UTC).strftime('%Y-%m-%dT%H:%M:%SZ')
    rows = conn.execute(sa.text(
        "SELECT DISTINCT i.course_id, i.batch FROM invite i JOIN user u ON u.id = i.user_id "
        "JOIN course_member m ON m.user_id = u.id AND m.course_id = i.course_id "
        "WHERE u.role = 'student' AND i.course_id IS NOT NULL AND i.batch NOT LIKE 'eval%' ORDER BY i.course_id, i.batch")).all()
    for cid, batch in rows:
        gid = conn.execute(sa.text('INSERT INTO course_group (course_id, name, created_at) VALUES (:c, :n, :t) RETURNING id'),
                           {'c': cid, 'n': batch[:40], 't': now}).scalar()
        conn.execute(sa.text(
            "INSERT INTO course_group_member (group_id, user_id) SELECT :g, i.user_id FROM invite i JOIN user u ON u.id = i.user_id "
            "JOIN course_member m ON m.user_id = u.id AND m.course_id = i.course_id "
            "WHERE i.course_id = :c AND i.batch = :b AND u.role = 'student'"), {'g': gid, 'c': cid, 'b': batch})


def downgrade():
    with op.batch_alter_table('lecture_scope', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_lecture_scope_lecture_id'))
    op.drop_table('lecture_scope')
    with op.batch_alter_table('course_group_member', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_course_group_member_user_id'))
    op.drop_table('course_group_member')
    op.drop_table('course_group')
    with op.batch_alter_table('exercise', schema=None) as batch_op:
        batch_op.drop_column('kind')
    with op.batch_alter_table('course', schema=None) as batch_op:
        batch_op.drop_column('domain_auto')
        batch_op.drop_column('has_code')
        batch_op.drop_column('domain')
