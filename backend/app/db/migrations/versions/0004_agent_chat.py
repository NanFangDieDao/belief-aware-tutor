"""对话、练习与学习进度（DOC-06 2.3 第 3.0、3.8 节，变更 C-017 增量 3）

- 新表：turn_retrieval、exercise、submission、progress_topic。
- session：unit_id 可空；加 title、kb_version_id、archived。turn：加 kind（message / submission）、plan_json、
  context_text、agent_json。student_mu_current：加 topic_id。
- 已有对话关联到示例讲义的知识版本（DOC-06 8.1 第 4 步）不在迁移中做：示例讲义由服务启动时导入，
  关联在其后由 `ConversationService.backfill` 完成。

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-04
"""
import sqlalchemy as sa
from alembic import op

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('exercise',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('session_id', sa.Integer(), nullable=False),
    sa.Column('turn_id', sa.Integer(), nullable=False),
    sa.Column('topic_id', sa.Integer(), nullable=True),
    sa.Column('title', sa.Text(), nullable=False),
    sa.Column('statement', sa.Text(), nullable=False),
    sa.Column('starter_code', sa.Text(), nullable=False),
    sa.Column('tests_json', sa.Text(), nullable=False),
    sa.Column('reference', sa.Text(), nullable=False),
    sa.Column('difficulty', sa.Text(), nullable=False),
    sa.Column('attempts', sa.Integer(), nullable=False),
    sa.Column('status', sa.Text(), nullable=False),
    sa.Column('prompt_version', sa.Text(), nullable=False),
    sa.Column('created_at', sa.Text(), nullable=False),
    sa.CheckConstraint("difficulty IN ('基础', '提高')", name=op.f('ck_exercise_difficulty')),
    sa.CheckConstraint("status IN ('ready', 'closed')", name=op.f('ck_exercise_status')),
    sa.ForeignKeyConstraint(['session_id'], ['session.id'], name=op.f('fk_exercise_session_id_session')),
    sa.ForeignKeyConstraint(['topic_id'], ['topic.id'], name=op.f('fk_exercise_topic_id_topic')),
    sa.ForeignKeyConstraint(['turn_id'], ['turn.id'], name=op.f('fk_exercise_turn_id_turn')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_exercise'))
    )
    with op.batch_alter_table('exercise', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_exercise_session_id'), ['session_id'], unique=False)

    op.create_table('progress_topic',
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('course_id', sa.Integer(), nullable=False),
    sa.Column('topic_id', sa.Integer(), nullable=False),
    sa.Column('first_seen_at', sa.Text(), nullable=False),
    sa.Column('last_seen_at', sa.Text(), nullable=False),
    sa.Column('n_seen', sa.Integer(), server_default='0', nullable=False),
    sa.Column('n_submissions', sa.Integer(), server_default='0', nullable=False),
    sa.Column('passed', sa.Integer(), server_default='0', nullable=False),
    sa.Column('updated_at', sa.Text(), nullable=False),
    sa.ForeignKeyConstraint(['course_id'], ['course.id'], name=op.f('fk_progress_topic_course_id_course')),
    sa.ForeignKeyConstraint(['topic_id'], ['topic.id'], name=op.f('fk_progress_topic_topic_id_topic')),
    sa.ForeignKeyConstraint(['user_id'], ['user.id'], name=op.f('fk_progress_topic_user_id_user')),
    sa.PrimaryKeyConstraint('user_id', 'course_id', 'topic_id', name=op.f('pk_progress_topic'))
    )
    with op.batch_alter_table('progress_topic', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_progress_topic_course_id_topic_id'), ['course_id', 'topic_id'], unique=False)

    op.create_table('turn_retrieval',
    sa.Column('turn_id', sa.Integer(), nullable=False),
    sa.Column('rank', sa.Integer(), nullable=False),
    sa.Column('chunk_id', sa.Integer(), nullable=False),
    sa.Column('topic_id', sa.Integer(), nullable=True),
    sa.Column('score', sa.Float(), nullable=False),
    sa.Column('source', sa.Text(), nullable=False),
    sa.Column('activated', sa.Integer(), server_default='0', nullable=False),
    sa.Column('cited', sa.Integer(), server_default='0', nullable=False),
    sa.CheckConstraint("source IN ('fts', 'vec', 'both', 'extra')", name=op.f('ck_turn_retrieval_source')),
    sa.ForeignKeyConstraint(['chunk_id'], ['chunk.id'], name=op.f('fk_turn_retrieval_chunk_id_chunk')),
    sa.ForeignKeyConstraint(['topic_id'], ['topic.id'], name=op.f('fk_turn_retrieval_topic_id_topic')),
    sa.ForeignKeyConstraint(['turn_id'], ['turn.id'], name=op.f('fk_turn_retrieval_turn_id_turn')),
    sa.PrimaryKeyConstraint('turn_id', 'rank', name=op.f('pk_turn_retrieval'))
    )
    op.create_table('submission',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('exercise_id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('turn_id', sa.Integer(), nullable=True),
    sa.Column('code', sa.Text(), nullable=False),
    sa.Column('passed', sa.Integer(), nullable=False),
    sa.Column('total', sa.Integer(), nullable=False),
    sa.Column('results_json', sa.Text(), nullable=False),
    sa.Column('error', sa.Text(), nullable=True),
    sa.Column('created_at', sa.Text(), nullable=False),
    sa.ForeignKeyConstraint(['exercise_id'], ['exercise.id'], name=op.f('fk_submission_exercise_id_exercise')),
    sa.ForeignKeyConstraint(['turn_id'], ['turn.id'], name=op.f('fk_submission_turn_id_turn')),
    sa.ForeignKeyConstraint(['user_id'], ['user.id'], name=op.f('fk_submission_user_id_user')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_submission'))
    )
    with op.batch_alter_table('submission', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_submission_exercise_id'), ['exercise_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_submission_user_id'), ['user_id'], unique=False)

    with op.batch_alter_table('session', schema=None) as batch_op:
        batch_op.add_column(sa.Column('title', sa.Text(), nullable=True))
        batch_op.add_column(sa.Column('kb_version_id', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('archived', sa.Integer(), server_default='0', nullable=False))
        batch_op.alter_column('unit_id',
               existing_type=sa.TEXT(),
               nullable=True)
        batch_op.create_foreign_key(batch_op.f('fk_session_kb_version_id_kb_version'), 'kb_version', ['kb_version_id'], ['id'])

    with op.batch_alter_table('student_mu_current', schema=None) as batch_op:
        batch_op.add_column(sa.Column('topic_id', sa.Integer(), nullable=True))
        batch_op.create_foreign_key(batch_op.f('fk_student_mu_current_topic_id_topic'), 'topic', ['topic_id'], ['id'])

    with op.batch_alter_table('turn', schema=None) as batch_op:
        batch_op.add_column(sa.Column('kind', sa.Text(), server_default='message', nullable=False))
        batch_op.add_column(sa.Column('plan_json', sa.Text(), nullable=True))
        batch_op.add_column(sa.Column('context_text', sa.Text(), nullable=True))
        batch_op.add_column(sa.Column('agent_json', sa.Text(), nullable=True))
        batch_op.create_check_constraint(op.f('ck_turn_kind'), "kind IN ('message', 'submission')")



def downgrade():
    op.execute("DELETE FROM turn_retrieval")
    op.execute("DELETE FROM submission")
    op.execute("DELETE FROM exercise")
    op.execute("DELETE FROM progress_topic")
    with op.batch_alter_table('turn', schema=None) as batch_op:
        batch_op.drop_constraint(op.f('ck_turn_kind'), type_='check')
        batch_op.drop_column('agent_json')
        batch_op.drop_column('context_text')
        batch_op.drop_column('plan_json')
        batch_op.drop_column('kind')

    with op.batch_alter_table('student_mu_current', schema=None) as batch_op:
        batch_op.drop_constraint(batch_op.f('fk_student_mu_current_topic_id_topic'), type_='foreignkey')
        batch_op.drop_column('topic_id')

    op.execute("UPDATE session SET unit_id = '' WHERE unit_id IS NULL")     # 2.0 新建的对话没有单元
    with op.batch_alter_table('session', schema=None) as batch_op:
        batch_op.drop_constraint(batch_op.f('fk_session_kb_version_id_kb_version'), type_='foreignkey')
        batch_op.alter_column('unit_id',
               existing_type=sa.TEXT(),
               nullable=False)
        batch_op.drop_column('archived')
        batch_op.drop_column('kb_version_id')
        batch_op.drop_column('title')

    with op.batch_alter_table('submission', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_submission_user_id'))
        batch_op.drop_index(batch_op.f('ix_submission_exercise_id'))

    op.drop_table('submission')
    op.drop_table('turn_retrieval')
    with op.batch_alter_table('progress_topic', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_progress_topic_course_id_topic_id'))

    op.drop_table('progress_topic')
    with op.batch_alter_table('exercise', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_exercise_session_id'))

    op.drop_table('exercise')
