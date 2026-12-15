"""课程作为独立的一层：班级不再属于课程，课程有自己的开放范围，讲义可以随课程开放（DOC-06，第 11 轮 U11-03）

- student_group、student_group_member：从 course_group、course_group_member 原样复制，编号不变，lecture_scope 里
  target='group' 的引用不用改。重名的班级名字前加“课程名 · ”，仍重名再加序号。复制完删掉旧的两张表。
- course_scope：课程开放给谁（all / group / user），没有记录就是不开放。由现有成员推出，保证人人照旧能学：
  本课程原有的每个班级记一条 group；不在本课程任何班级里的学生（测评账号、已停用的除外，W11-05）各记一条 user。
- lecture.scope_mode：course 随课程（以后新导入的默认），custom 按 lecture_scope。原来开放给“全体”的讲义
  （只有 all 记录）就是课程里的全部学生，改为 course（W11-04）；其余记为 custom，记录原样保留。学生能看到的讲义不变。
- 回退：班级按 course_scope 的 group 记录找回所属课程，没有记录的挂到成员最多的课程；随课程的讲义把课程的
  开放范围抄成讲义自己的记录；删掉新表与新列。

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-15
"""
import datetime as dt

import sqlalchemy as sa
from alembic import op

revision = '0012'
down_revision = '0011'
branch_labels = None
depends_on = None

EVAL = "SELECT user_id FROM invite WHERE batch LIKE 'eval:%'"


def _now():
    return dt.datetime.now(dt.UTC).strftime('%Y-%m-%dT%H:%M:%SZ')


def upgrade():
    op.create_table(
        'student_group',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('name', sa.Text(), nullable=False),
        sa.Column('created_at', sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_student_group')),
        sa.UniqueConstraint('name', name=op.f('uq_student_group_name')),
    )
    op.create_table(
        'student_group_member',
        sa.Column('group_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['group_id'], ['student_group.id'], name=op.f('fk_student_group_member_group_id_student_group')),
        sa.ForeignKeyConstraint(['user_id'], ['user.id'], name=op.f('fk_student_group_member_user_id_user')),
        sa.PrimaryKeyConstraint('group_id', 'user_id', name=op.f('pk_student_group_member')),
    )
    with op.batch_alter_table('student_group_member', schema=None) as b:
        b.create_index(b.f('ix_student_group_member_user_id'), ['user_id'], unique=False)
    op.create_table(
        'course_scope',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('course_id', sa.Integer(), nullable=False),
        sa.Column('target', sa.Text(), nullable=False),
        sa.Column('target_id', sa.Integer(), nullable=True),
        sa.CheckConstraint("target IN ('all', 'group', 'user')", name=op.f('ck_course_scope_target')),
        sa.ForeignKeyConstraint(['course_id'], ['course.id'], name=op.f('fk_course_scope_course_id_course')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_course_scope')),
        sa.UniqueConstraint('course_id', 'target', 'target_id', name=op.f('uq_course_scope_course_id_target_target_id')),
    )
    with op.batch_alter_table('course_scope', schema=None) as b:
        b.create_index(b.f('ix_course_scope_course_id'), ['course_id'], unique=False)
    with op.batch_alter_table('lecture', recreate='always') as b:
        b.add_column(sa.Column('scope_mode', sa.Text(), server_default='course', nullable=False))
        b.create_check_constraint(op.f('ck_lecture_scope_mode'), "scope_mode IN ('course', 'custom')")

    c = op.get_bind()
    x = lambda q, **kw: c.execute(sa.text(q), kw)
    x("UPDATE lecture SET scope_mode = 'custom'")
    # 只开放给“全体”的讲义 = 课程里的全部学生 = 随课程（W11-04）
    x("""UPDATE lecture SET scope_mode = 'course' WHERE id IN (
          SELECT lecture_id FROM lecture_scope GROUP BY lecture_id HAVING SUM(target <> 'all') = 0)""")
    x("DELETE FROM lecture_scope WHERE lecture_id IN (SELECT id FROM lecture WHERE scope_mode = 'course')")
    # 班级：编号不变，重名的加课程名，仍重名加序号
    used: set[str] = set()
    for gid, cid, name, at in x('SELECT g.id, g.course_id, g.name, g.created_at FROM course_group g ORDER BY g.id').all():
        new = name
        if new in used:
            cname = x('SELECT name FROM course WHERE id = :c', c=cid).scalar() or ''
            new = f'{cname} · {name}'
            k = 2
            while new in used:
                new = f'{cname} · {name} {k}'
                k += 1
        used.add(new)
        x('INSERT INTO student_group (id, name, created_at) VALUES (:i, :n, :t)', i=gid, n=new, t=at)
    x('INSERT INTO student_group_member (group_id, user_id) SELECT group_id, user_id FROM course_group_member')
    # 课程开放范围：本课程的班级各一条，不在本课程任何班级里的学生各一条
    x("INSERT INTO course_scope (course_id, target, target_id) SELECT course_id, 'group', id FROM course_group ORDER BY course_id, id")
    x(f"""INSERT INTO course_scope (course_id, target, target_id)
          SELECT m.course_id, 'user', m.user_id FROM course_member m
          WHERE m.role = 'student' AND m.user_id NOT IN ({EVAL})
            AND m.user_id NOT IN (SELECT id FROM user WHERE disabled = 1)
            AND m.user_id NOT IN (SELECT gm.user_id FROM course_group_member gm JOIN course_group g ON g.id = gm.group_id
                                  WHERE g.course_id = m.course_id)
          ORDER BY m.course_id, m.user_id""")
    op.drop_table('course_group_member')
    op.drop_table('course_group')


def downgrade():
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
    with op.batch_alter_table('course_group_member', schema=None) as b:
        b.create_index(b.f('ix_course_group_member_user_id'), ['user_id'], unique=False)

    c = op.get_bind()
    x = lambda q, **kw: c.execute(sa.text(q), kw)
    first = x('SELECT MIN(id) FROM course').scalar()
    for gid, name, at in x('SELECT id, name, created_at FROM student_group ORDER BY id').all():
        cid = x("SELECT course_id FROM course_scope WHERE target = 'group' AND target_id = :g ORDER BY course_id LIMIT 1", g=gid).scalar()
        if cid is None:
            cid = x("""SELECT m.course_id FROM student_group_member gm JOIN course_member m ON m.user_id = gm.user_id
                       WHERE gm.group_id = :g GROUP BY m.course_id ORDER BY COUNT(*) DESC, m.course_id LIMIT 1""", g=gid).scalar()
        cid = cid if cid is not None else first
        if cid is None:
            continue
        x('INSERT INTO course_group (id, course_id, name, created_at) VALUES (:i, :c, :n, :t)', i=gid, c=cid, n=name, t=at)
    x('INSERT INTO course_group_member (group_id, user_id) SELECT group_id, user_id FROM student_group_member '
      'WHERE group_id IN (SELECT id FROM course_group)')
    # 随课程的讲义：把课程的开放范围抄成讲义自己的记录
    x("""INSERT OR IGNORE INTO lecture_scope (lecture_id, target, target_id)
         SELECT l.id, s.target, s.target_id FROM lecture l JOIN course_scope s ON s.course_id = l.course_id
         WHERE l.scope_mode = 'course'""")
    with op.batch_alter_table('lecture', recreate='always') as b:
        b.drop_constraint(op.f('ck_lecture_scope_mode'), type_='check')
        b.drop_column('scope_mode')
    op.drop_table('course_scope')
    op.drop_table('student_group_member')
    op.drop_table('student_group')
