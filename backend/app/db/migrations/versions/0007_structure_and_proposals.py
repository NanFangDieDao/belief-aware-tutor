"""讲义结构切分与待确认一键处理（DOC-06 第 3.1 节，第 8 轮 N8-04、N8-06、N8-07）

- section：加 kind（body 学习章节 / skipped 已略过，默认 body）、skip_reason（略过原因：目录、前言……）、
  path（上级标题路径，“第 2 章 函数 › 2.1 定义”里的“第 2 章 函数”）。
- lecture_version：加 base_version_id（重新切分时所依据的版本，内容没变的章节从它沿用）、
  review_task_id（最近一次一键处理待确认的任务）。
- task.kind 增加 claim_review（一键处理待确认）。
- claim：加 src_json（依据段落编号，JSON 整数数组，从 1 起，对应章节原文按空行分开的段落）。
- misconception：加 src_json（能纠正这个误解的原文段落编号）。
- claim_proposal：一键处理待确认时模型对一条说法或误解给出的处理意见与验证结果，教师接受后才生效。
- 回退：去掉新列与新表。

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-10
"""
import sqlalchemy as sa
from alembic import op

revision = '0007'
down_revision = '0006'
branch_labels = None
depends_on = None

OLD_TASK_KINDS = "kind IN ('checkup', 'audit', 'lecture_import')"
NEW_TASK_KINDS = "kind IN ('checkup', 'audit', 'lecture_import', 'claim_review')"


def _check(table, name, new):
    with op.batch_alter_table(table, recreate='always') as b:
        b.drop_constraint(op.f(name), type_='check')
        b.create_check_constraint(op.f(name), new)


def upgrade():
    _check('task', 'ck_task_kind', NEW_TASK_KINDS)
    with op.batch_alter_table('section', schema=None) as batch_op:
        batch_op.add_column(sa.Column('kind', sa.Text(), nullable=False, server_default='body'))
        batch_op.add_column(sa.Column('skip_reason', sa.Text(), nullable=True))
        batch_op.add_column(sa.Column('path', sa.Text(), nullable=True))
    with op.batch_alter_table('lecture_version', schema=None) as batch_op:
        batch_op.add_column(sa.Column('base_version_id', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('review_task_id', sa.Integer(), nullable=True))
    with op.batch_alter_table('claim', schema=None) as batch_op:
        batch_op.add_column(sa.Column('src_json', sa.Text(), nullable=True))
    with op.batch_alter_table('misconception', schema=None) as batch_op:
        batch_op.add_column(sa.Column('src_json', sa.Text(), nullable=True))
    op.create_table(
        'claim_proposal',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('task_id', sa.Integer(), nullable=False),
        sa.Column('version_id', sa.Integer(), nullable=False),
        sa.Column('claim_id', sa.Integer(), nullable=True),
        sa.Column('misconception_id', sa.Integer(), nullable=True),
        sa.Column('action', sa.Text(), nullable=False),
        sa.Column('outcome', sa.Text(), nullable=False),
        sa.Column('text', sa.Text(), nullable=True),
        sa.Column('probe', sa.Text(), nullable=True),
        sa.Column('src_json', sa.Text(), nullable=True),
        sa.Column('value', sa.Integer(), nullable=True),
        sa.Column('reason', sa.Text(), nullable=True),
        sa.Column('detail_json', sa.Text(), nullable=True),
        sa.Column('status', sa.Text(), server_default='proposed', nullable=False),
        sa.Column('decided_by', sa.Integer(), nullable=True),
        sa.Column('decided_at', sa.Text(), nullable=True),
        sa.Column('created_at', sa.Text(), nullable=False),
        sa.CheckConstraint("action IN ('fix_probe', 'confirm', 'rewrite', 'disable', 'keep')", name=op.f('ck_claim_proposal_action')),
        sa.CheckConstraint("outcome IN ('confirmed', 'rewritten', 'disabled', 'needs_you')", name=op.f('ck_claim_proposal_outcome')),
        sa.CheckConstraint("status IN ('proposed', 'accepted', 'reverted')", name=op.f('ck_claim_proposal_status')),
        sa.ForeignKeyConstraint(['task_id'], ['task.id'], name=op.f('fk_claim_proposal_task_id_task')),
        sa.ForeignKeyConstraint(['version_id'], ['lecture_version.id'], name=op.f('fk_claim_proposal_version_id_lecture_version')),
        sa.ForeignKeyConstraint(['claim_id'], ['claim.id'], name=op.f('fk_claim_proposal_claim_id_claim')),
        sa.ForeignKeyConstraint(['misconception_id'], ['misconception.id'], name=op.f('fk_claim_proposal_misconception_id_misconception')),
        sa.ForeignKeyConstraint(['decided_by'], ['user.id'], name=op.f('fk_claim_proposal_decided_by_user')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_claim_proposal')),
    )
    with op.batch_alter_table('claim_proposal', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_claim_proposal_task_id'), ['task_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_claim_proposal_version_id'), ['version_id'], unique=False)


def downgrade():
    with op.batch_alter_table('claim_proposal', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_claim_proposal_version_id'))
        batch_op.drop_index(batch_op.f('ix_claim_proposal_task_id'))
    op.drop_table('claim_proposal')
    op.execute("DELETE FROM task WHERE kind = 'claim_review'")
    _check('task', 'ck_task_kind', OLD_TASK_KINDS)
    with op.batch_alter_table('misconception', schema=None) as batch_op:
        batch_op.drop_column('src_json')
    with op.batch_alter_table('claim', schema=None) as batch_op:
        batch_op.drop_column('src_json')
    with op.batch_alter_table('lecture_version', schema=None) as batch_op:
        batch_op.drop_column('review_task_id')
        batch_op.drop_column('base_version_id')
    with op.batch_alter_table('section', schema=None) as batch_op:
        batch_op.drop_column('path')
        batch_op.drop_column('skip_reason')
        batch_op.drop_column('kind')
