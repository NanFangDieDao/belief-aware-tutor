"""两种角色与课程成员（DOC-06 2.1 第 3.7、8.1 节，变更 C-017 增量 1）

- 新建 course_member；按 enrollment 写入成员，角色取账号角色。
- 管理员改为教师，并作为全部课程的教师；每个被改的账号在 admin_log 记一条 `migrate.admin_to_teacher`，供回退。
- enrollment 保留只读。

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-04
"""
import sqlalchemy as sa
from alembic import op

revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('course_member',
    sa.Column('course_id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('role', sa.Text(), nullable=False),
    sa.Column('created_at', sa.Text(), nullable=False),
    sa.CheckConstraint("role IN ('student', 'teacher')", name=op.f('ck_course_member_role')),
    sa.ForeignKeyConstraint(['course_id'], ['course.id'], name=op.f('fk_course_member_course_id_course')),
    sa.ForeignKeyConstraint(['user_id'], ['user.id'], name=op.f('fk_course_member_user_id_user')),
    sa.PrimaryKeyConstraint('course_id', 'user_id', name=op.f('pk_course_member'))
    )
    op.create_index(op.f('ix_course_member_user_id_role'), 'course_member', ['user_id', 'role'], unique=False)

    conn = op.get_bind()
    now = conn.exec_driver_sql("SELECT strftime('%Y-%m-%dT%H:%M:%SZ','now')").scalar()
    admins = conn.exec_driver_sql("SELECT id, login_name FROM user WHERE role = 'admin'").fetchall()
    for uid, login in admins:
        conn.exec_driver_sql(
            "INSERT INTO admin_log (user_id, action, target, detail_json, created_at) VALUES (?, ?, ?, ?, ?)",
            (uid, 'migrate.admin_to_teacher', login, '{"revision": "0002"}', now))
    conn.exec_driver_sql("UPDATE user SET role = 'teacher' WHERE role = 'admin'")
    conn.exec_driver_sql(
        "INSERT INTO course_member (course_id, user_id, role, created_at) "
        "SELECT e.course_id, e.user_id, u.role, e.created_at FROM enrollment e JOIN user u ON u.id = e.user_id")
    for uid, _login in admins:
        conn.exec_driver_sql(
            "INSERT OR IGNORE INTO course_member (course_id, user_id, role, created_at) "
            "SELECT id, ?, 'teacher', ? FROM course", (uid, now))


def downgrade():
    conn = op.get_bind()
    conn.exec_driver_sql(
        "UPDATE user SET role = 'admin' WHERE id IN "
        "(SELECT user_id FROM admin_log WHERE action = 'migrate.admin_to_teacher')")
    conn.exec_driver_sql("DELETE FROM admin_log WHERE action = 'migrate.admin_to_teacher'")
    # 2.0 期间新加入课程的成员补写回 enrollment，使 1.x 仍能看到其课程
    conn.exec_driver_sql(
        "INSERT OR IGNORE INTO enrollment (user_id, course_id, created_at) "
        "SELECT m.user_id, m.course_id, m.created_at FROM course_member m JOIN user u ON u.id = m.user_id "
        "WHERE u.role != 'admin'")
    op.drop_index(op.f('ix_course_member_user_id_role'), table_name='course_member')
    op.drop_table('course_member')
