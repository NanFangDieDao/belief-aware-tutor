"""讲义与课程知识（DOC-06 2.2 第 3.7 节，变更 C-017 增量 2）

- 新表：lecture、lecture_version、section、chunk（及 FTS5 三元组索引 chunk_fts 与同步触发器）、topic、claim、
  misconception、excerpt、kb_version、kb_version_lecture。
- model 加 purpose（chat / embedding）；course_config 加 embedding_model_id。
- task.kind 增加 lecture_import；llm_call.purpose 增加 lecture、embedding。
  SQLite 修改检查约束须重建表；这些表被其他表引用，迁移在关闭外键检查的连接上执行，完成后整体核对（app.db.database.migrate）。
- 示例讲义不在迁移中导入，由服务启动时按课程补齐（DOC-04 3.8）。

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-04
"""
import sqlalchemy as sa
from alembic import op

OLD_TASK_KINDS = "kind IN ('checkup', 'audit')"
NEW_TASK_KINDS = "kind IN ('checkup', 'audit', 'lecture_import')"
OLD_PURPOSES = "purpose IN ('tutor', 'rewrite', 'review', 'checkup', 'audit_split', 'audit_replay', 'audit_extract', 'ping')"
NEW_PURPOSES = ("purpose IN ('tutor', 'rewrite', 'review', 'checkup', 'audit_split', 'audit_replay', 'audit_extract', 'ping', "
                "'lecture', 'embedding')")

FTS = [
    "CREATE VIRTUAL TABLE chunk_fts USING fts5(text, title, content='chunk', content_rowid='id', tokenize='trigram')",
    ("CREATE TRIGGER chunk_ai AFTER INSERT ON chunk BEGIN "
     "INSERT INTO chunk_fts(rowid, text, title) VALUES (new.id, new.text, new.title); END"),
    ("CREATE TRIGGER chunk_ad AFTER DELETE ON chunk BEGIN "
     "INSERT INTO chunk_fts(chunk_fts, rowid, text, title) VALUES ('delete', old.id, old.text, old.title); END"),
    ("CREATE TRIGGER chunk_au AFTER UPDATE OF text, title ON chunk BEGIN "
     "INSERT INTO chunk_fts(chunk_fts, rowid, text, title) VALUES ('delete', old.id, old.text, old.title); "
     "INSERT INTO chunk_fts(rowid, text, title) VALUES (new.id, new.text, new.title); END"),
]


def _check(table, name, old, new):
    with op.batch_alter_table(table, recreate='always') as b:
        b.drop_constraint(op.f(name), type_='check')
        b.create_check_constraint(op.f(name), new)


revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('kb_version',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('course_id', sa.Integer(), nullable=False),
    sa.Column('n', sa.Integer(), nullable=False),
    sa.Column('reason', sa.Text(), nullable=False),
    sa.Column('runtime_json', sa.Text(), nullable=False),
    sa.Column('sha256', sa.Text(), nullable=False),
    sa.Column('created_by', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.Text(), nullable=False),
    sa.ForeignKeyConstraint(['course_id'], ['course.id'], name=op.f('fk_kb_version_course_id_course')),
    sa.ForeignKeyConstraint(['created_by'], ['user.id'], name=op.f('fk_kb_version_created_by_user')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_kb_version')),
    sa.UniqueConstraint('course_id', 'n', name=op.f('uq_kb_version_course_id_n'))
    )
    op.create_table('lecture',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('course_id', sa.Integer(), nullable=False),
    sa.Column('title', sa.Text(), nullable=False),
    sa.Column('is_sample', sa.Integer(), server_default='0', nullable=False),
    sa.Column('status', sa.Text(), server_default='active', nullable=False),
    sa.Column('current_version_id', sa.Integer(), nullable=True),
    sa.Column('created_by', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.Text(), nullable=False),
    sa.CheckConstraint("status IN ('active', 'disabled')", name=op.f('ck_lecture_status')),
    sa.ForeignKeyConstraint(['course_id'], ['course.id'], name=op.f('fk_lecture_course_id_course')),
    sa.ForeignKeyConstraint(['created_by'], ['user.id'], name=op.f('fk_lecture_created_by_user')),
    sa.ForeignKeyConstraint(['current_version_id'], ['lecture_version.id'], name=op.f('fk_lecture_current_version_id_lecture_version'), use_alter=True),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_lecture'))
    )
    with op.batch_alter_table('lecture', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_lecture_course_id_status'), ['course_id', 'status'], unique=False)

    op.create_table('lecture_version',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('lecture_id', sa.Integer(), nullable=False),
    sa.Column('version_no', sa.Integer(), nullable=False),
    sa.Column('file_name', sa.Text(), nullable=False),
    sa.Column('file_type', sa.Text(), nullable=False),
    sa.Column('file_path', sa.Text(), nullable=True),
    sa.Column('file_sha256', sa.Text(), nullable=True),
    sa.Column('size_bytes', sa.Integer(), nullable=True),
    sa.Column('note', sa.Text(), nullable=True),
    sa.Column('status', sa.Text(), nullable=False),
    sa.Column('task_id', sa.Integer(), nullable=True),
    sa.Column('builder_version', sa.Text(), nullable=True),
    sa.Column('summary_json', sa.Text(), nullable=True),
    sa.Column('error_code', sa.Text(), nullable=True),
    sa.Column('error', sa.Text(), nullable=True),
    sa.Column('created_by', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.Text(), nullable=False),
    sa.Column('finished_at', sa.Text(), nullable=True),
    sa.CheckConstraint("file_type IN ('pdf', 'docx', 'pptx', 'md', 'txt', 'sample')", name=op.f('ck_lecture_version_file_type')),
    sa.CheckConstraint("status IN ('queued', 'parsing', 'building', 'ready', 'failed', 'cancelled')", name=op.f('ck_lecture_version_status')),
    sa.ForeignKeyConstraint(['created_by'], ['user.id'], name=op.f('fk_lecture_version_created_by_user')),
    sa.ForeignKeyConstraint(['lecture_id'], ['lecture.id'], name=op.f('fk_lecture_version_lecture_id_lecture')),
    sa.ForeignKeyConstraint(['task_id'], ['task.id'], name=op.f('fk_lecture_version_task_id_task')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_lecture_version')),
    sa.UniqueConstraint('lecture_id', 'version_no', name=op.f('uq_lecture_version_lecture_id_version_no'))
    )
    op.create_table('kb_version_lecture',
    sa.Column('kb_version_id', sa.Integer(), nullable=False),
    sa.Column('lecture_version_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['kb_version_id'], ['kb_version.id'], name=op.f('fk_kb_version_lecture_kb_version_id_kb_version')),
    sa.ForeignKeyConstraint(['lecture_version_id'], ['lecture_version.id'], name=op.f('fk_kb_version_lecture_lecture_version_id_lecture_version')),
    sa.PrimaryKeyConstraint('kb_version_id', 'lecture_version_id', name=op.f('pk_kb_version_lecture'))
    )
    op.create_table('section',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('version_id', sa.Integer(), nullable=False),
    sa.Column('n', sa.Integer(), nullable=False),
    sa.Column('title', sa.Text(), nullable=False),
    sa.Column('text', sa.Text(), nullable=False),
    sa.Column('loc_from', sa.Text(), nullable=True),
    sa.Column('loc_to', sa.Text(), nullable=True),
    sa.Column('status', sa.Text(), server_default='pending', nullable=False),
    sa.Column('error', sa.Text(), nullable=True),
    sa.Column('topic_id', sa.Integer(), nullable=True),
    sa.CheckConstraint("status IN ('pending', 'built', 'failed')", name=op.f('ck_section_status')),
    sa.ForeignKeyConstraint(['topic_id'], ['topic.id'], name=op.f('fk_section_topic_id_topic'), use_alter=True),
    sa.ForeignKeyConstraint(['version_id'], ['lecture_version.id'], name=op.f('fk_section_version_id_lecture_version')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_section')),
    sa.UniqueConstraint('version_id', 'n', name=op.f('uq_section_version_id_n'))
    )
    op.create_table('chunk',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('section_id', sa.Integer(), nullable=False),
    sa.Column('version_id', sa.Integer(), nullable=False),
    sa.Column('n', sa.Integer(), nullable=False),
    sa.Column('title', sa.Text(), nullable=False),
    sa.Column('text', sa.Text(), nullable=False),
    sa.Column('loc', sa.Text(), nullable=True),
    sa.Column('embedding', sa.LargeBinary(), nullable=True),
    sa.Column('embedding_model_id', sa.Integer(), nullable=True),
    sa.ForeignKeyConstraint(['embedding_model_id'], ['model.id'], name=op.f('fk_chunk_embedding_model_id_model')),
    sa.ForeignKeyConstraint(['section_id'], ['section.id'], name=op.f('fk_chunk_section_id_section')),
    sa.ForeignKeyConstraint(['version_id'], ['lecture_version.id'], name=op.f('fk_chunk_version_id_lecture_version')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_chunk')),
    sa.UniqueConstraint('section_id', 'n', name=op.f('uq_chunk_section_id_n'))
    )
    with op.batch_alter_table('chunk', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_chunk_version_id'), ['version_id'], unique=False)

    op.create_table('topic',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('course_id', sa.Integer(), nullable=False),
    sa.Column('code', sa.Text(), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('section_id', sa.Integer(), nullable=False),
    sa.Column('constraints_json', sa.Text(), server_default='[]', nullable=False),
    sa.Column('prep_json', sa.Text(), nullable=True),
    sa.Column('probe_cache_json', sa.Text(), nullable=True),
    sa.Column('created_at', sa.Text(), nullable=False),
    sa.ForeignKeyConstraint(['course_id'], ['course.id'], name=op.f('fk_topic_course_id_course')),
    sa.ForeignKeyConstraint(['section_id'], ['section.id'], name=op.f('fk_topic_section_id_section')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_topic')),
    sa.UniqueConstraint('course_id', 'code', name=op.f('uq_topic_course_id_code'))
    )
    with op.batch_alter_table('topic', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_topic_section_id'), ['section_id'], unique=False)

    op.create_table('claim',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('topic_id', sa.Integer(), nullable=False),
    sa.Column('code', sa.Text(), nullable=False),
    sa.Column('text', sa.Text(), nullable=False),
    sa.Column('kind', sa.Text(), nullable=False),
    sa.Column('probe', sa.Text(), nullable=True),
    sa.Column('status', sa.Text(), nullable=False),
    sa.Column('value', sa.Integer(), nullable=True),
    sa.Column('reason', sa.Text(), nullable=True),
    sa.Column('replaces_id', sa.Integer(), nullable=True),
    sa.Column('updated_by', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.Text(), nullable=False),
    sa.Column('updated_at', sa.Text(), nullable=False),
    sa.CheckConstraint("kind IN ('exec', 'concept')", name=op.f('ck_claim_kind')),
    sa.CheckConstraint("status IN ('verified_exec', 'verified_source', 'confirmed', 'pending', 'disabled', 'superseded')", name=op.f('ck_claim_status')),
    sa.ForeignKeyConstraint(['replaces_id'], ['claim.id'], name=op.f('fk_claim_replaces_id_claim')),
    sa.ForeignKeyConstraint(['topic_id'], ['topic.id'], name=op.f('fk_claim_topic_id_topic')),
    sa.ForeignKeyConstraint(['updated_by'], ['user.id'], name=op.f('fk_claim_updated_by_user')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_claim'))
    )
    with op.batch_alter_table('claim', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_claim_topic_id_status'), ['topic_id', 'status'], unique=False)

    op.create_table('excerpt',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('topic_id', sa.Integer(), nullable=False),
    sa.Column('code', sa.Text(), nullable=False),
    sa.Column('text', sa.Text(), nullable=False),
    sa.Column('source', sa.Text(), nullable=False),
    sa.Column('loc', sa.Text(), nullable=True),
    sa.Column('status', sa.Text(), server_default='active', nullable=False),
    sa.CheckConstraint("status IN ('active', 'disabled')", name=op.f('ck_excerpt_status')),
    sa.ForeignKeyConstraint(['topic_id'], ['topic.id'], name=op.f('fk_excerpt_topic_id_topic')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_excerpt'))
    )
    with op.batch_alter_table('excerpt', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_excerpt_topic_id'), ['topic_id'], unique=False)

    op.create_table('misconception',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('topic_id', sa.Integer(), nullable=False),
    sa.Column('code', sa.Text(), nullable=False),
    sa.Column('text', sa.Text(), nullable=False),
    sa.Column('implies_json', sa.Text(), nullable=False),
    sa.Column('phrasings_json', sa.Text(), server_default='[]', nullable=False),
    sa.Column('status', sa.Text(), nullable=False),
    sa.Column('reason', sa.Text(), nullable=True),
    sa.Column('replaces_id', sa.Integer(), nullable=True),
    sa.Column('updated_by', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.Text(), nullable=False),
    sa.Column('updated_at', sa.Text(), nullable=False),
    sa.CheckConstraint("status IN ('active', 'confirmed', 'pending', 'disabled', 'superseded')", name=op.f('ck_misconception_status')),
    sa.ForeignKeyConstraint(['replaces_id'], ['misconception.id'], name=op.f('fk_misconception_replaces_id_misconception')),
    sa.ForeignKeyConstraint(['topic_id'], ['topic.id'], name=op.f('fk_misconception_topic_id_topic')),
    sa.ForeignKeyConstraint(['updated_by'], ['user.id'], name=op.f('fk_misconception_updated_by_user')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_misconception'))
    )
    with op.batch_alter_table('misconception', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_misconception_topic_id_status'), ['topic_id', 'status'], unique=False)

    with op.batch_alter_table('course_config', schema=None) as batch_op:
        batch_op.add_column(sa.Column('embedding_model_id', sa.Integer(), nullable=True))
        batch_op.create_foreign_key(batch_op.f('fk_course_config_embedding_model_id_model'), 'model', ['embedding_model_id'], ['id'])

    with op.batch_alter_table('model', schema=None) as batch_op:
        batch_op.add_column(sa.Column('purpose', sa.Text(), server_default='chat', nullable=False))

    _check('task', 'ck_task_kind', OLD_TASK_KINDS, NEW_TASK_KINDS)
    _check('llm_call', 'ck_llm_call_purpose', OLD_PURPOSES, NEW_PURPOSES)
    for sql in FTS:
        op.execute(sql)


def downgrade():
    for sql in ('DROP TRIGGER chunk_au', 'DROP TRIGGER chunk_ad', 'DROP TRIGGER chunk_ai', 'DROP TABLE chunk_fts'):
        op.execute(sql)
    op.execute("DELETE FROM llm_call WHERE purpose IN ('lecture', 'embedding')")
    op.execute("DELETE FROM task WHERE kind = 'lecture_import'")
    _check('llm_call', 'ck_llm_call_purpose', NEW_PURPOSES, OLD_PURPOSES)
    _check('task', 'ck_task_kind', NEW_TASK_KINDS, OLD_TASK_KINDS)
    with op.batch_alter_table('model', schema=None) as batch_op:
        batch_op.drop_column('purpose')

    with op.batch_alter_table('course_config', schema=None) as batch_op:
        batch_op.drop_constraint(batch_op.f('fk_course_config_embedding_model_id_model'), type_='foreignkey')
        batch_op.drop_column('embedding_model_id')

    with op.batch_alter_table('misconception', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_misconception_topic_id_status'))

    op.drop_table('misconception')
    with op.batch_alter_table('excerpt', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_excerpt_topic_id'))

    op.drop_table('excerpt')
    with op.batch_alter_table('claim', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_claim_topic_id_status'))

    op.drop_table('claim')
    with op.batch_alter_table('topic', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_topic_section_id'))

    op.drop_table('topic')
    with op.batch_alter_table('chunk', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_chunk_version_id'))

    op.drop_table('chunk')
    op.drop_table('section')
    op.drop_table('kb_version_lecture')
    op.drop_table('lecture_version')
    with op.batch_alter_table('lecture', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_lecture_course_id_status'))

    op.drop_table('lecture')
    op.drop_table('kb_version')
