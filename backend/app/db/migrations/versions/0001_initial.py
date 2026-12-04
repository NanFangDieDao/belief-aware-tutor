"""初始结构（DOC-06 1.2）

Revision ID: 0001
Revises: 
Create Date: 2026-12-03 14:01:06.944026
"""
import sqlalchemy as sa
from alembic import op

revision = '0001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('course',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('unit_ids_json', sa.Text(), nullable=False),
    sa.Column('created_at', sa.Text(), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_course'))
    )
    op.create_table('eval_run',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('eval_no', sa.Integer(), nullable=False),
    sa.Column('frozen_config_json', sa.Text(), nullable=False),
    sa.Column('created_at', sa.Text(), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_eval_run')),
    sa.UniqueConstraint('name', name=op.f('uq_eval_run_name'))
    )
    op.create_table('model',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('base_url', sa.Text(), nullable=False),
    sa.Column('model_name', sa.Text(), nullable=False),
    sa.Column('api_key_env', sa.Text(), nullable=True),
    sa.Column('endpoint_key', sa.Text(), nullable=False),
    sa.Column('max_concurrency', sa.Integer(), server_default='4', nullable=False),
    sa.Column('default_params_json', sa.Text(), server_default='{}', nullable=False),
    sa.Column('strip_think', sa.Integer(), server_default='1', nullable=False),
    sa.Column('source', sa.Text(), nullable=False),
    sa.Column('disabled', sa.Integer(), server_default='0', nullable=False),
    sa.Column('last_ping_ok', sa.Integer(), nullable=True),
    sa.Column('last_ping_at', sa.Text(), nullable=True),
    sa.Column('created_at', sa.Text(), nullable=False),
    sa.CheckConstraint("source IN ('cloud', 'local')", name=op.f('ck_model_source')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_model')),
    sa.UniqueConstraint('name', name=op.f('uq_model_name'))
    )
    op.create_table('user',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('login_name', sa.Text(), nullable=False),
    sa.Column('display_name', sa.Text(), nullable=False),
    sa.Column('role', sa.Text(), nullable=False),
    sa.Column('secret_hash', sa.Text(), nullable=False),
    sa.Column('disabled', sa.Integer(), server_default='0', nullable=False),
    sa.Column('created_at', sa.Text(), nullable=False),
    sa.Column('last_login_at', sa.Text(), nullable=True),
    sa.CheckConstraint("role IN ('student', 'teacher', 'admin')", name=op.f('ck_user_role')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_user')),
    sa.UniqueConstraint('login_name', name=op.f('uq_user_login_name'))
    )
    op.create_table('admin_log',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('action', sa.Text(), nullable=False),
    sa.Column('target', sa.Text(), nullable=True),
    sa.Column('detail_json', sa.Text(), nullable=True),
    sa.Column('created_at', sa.Text(), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['user.id'], name=op.f('fk_admin_log_user_id_user')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_admin_log'))
    )
    op.create_table('auth_session',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('token_hash', sa.Text(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('expires_at', sa.Text(), nullable=False),
    sa.Column('created_at', sa.Text(), nullable=False),
    sa.Column('revoked', sa.Integer(), server_default='0', nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['user.id'], name=op.f('fk_auth_session_user_id_user')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_auth_session')),
    sa.UniqueConstraint('token_hash', name=op.f('uq_auth_session_token_hash'))
    )
    with op.batch_alter_table('auth_session', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_auth_session_user_id'), ['user_id'], unique=False)

    op.create_table('course_config',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('course_id', sa.Integer(), nullable=False),
    sa.Column('version', sa.Integer(), nullable=False),
    sa.Column('tutor_model_id', sa.Integer(), nullable=False),
    sa.Column('reviewer_model_id', sa.Integer(), nullable=False),
    sa.Column('guard_level', sa.Text(), nullable=False),
    sa.Column('tutor_params_json', sa.Text(), server_default='{}', nullable=False),
    sa.Column('note', sa.Text(), nullable=True),
    sa.Column('created_by', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.Text(), nullable=False),
    sa.CheckConstraint("guard_level IN ('full', 'scheduled', 'off')", name=op.f('ck_course_config_guard_level')),
    sa.ForeignKeyConstraint(['course_id'], ['course.id'], name=op.f('fk_course_config_course_id_course')),
    sa.ForeignKeyConstraint(['created_by'], ['user.id'], name=op.f('fk_course_config_created_by_user')),
    sa.ForeignKeyConstraint(['reviewer_model_id'], ['model.id'], name=op.f('fk_course_config_reviewer_model_id_model')),
    sa.ForeignKeyConstraint(['tutor_model_id'], ['model.id'], name=op.f('fk_course_config_tutor_model_id_model')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_course_config')),
    sa.UniqueConstraint('course_id', 'version', name=op.f('uq_course_config_course_id_version'))
    )
    op.create_table('enrollment',
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('course_id', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.Text(), nullable=False),
    sa.ForeignKeyConstraint(['course_id'], ['course.id'], name=op.f('fk_enrollment_course_id_course')),
    sa.ForeignKeyConstraint(['user_id'], ['user.id'], name=op.f('fk_enrollment_user_id_user')),
    sa.PrimaryKeyConstraint('user_id', 'course_id', name=op.f('pk_enrollment'))
    )
    op.create_table('invite',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('course_id', sa.Integer(), nullable=True),
    sa.Column('batch', sa.Text(), nullable=False),
    sa.Column('expires_at', sa.Text(), nullable=True),
    sa.Column('created_by', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.Text(), nullable=False),
    sa.ForeignKeyConstraint(['course_id'], ['course.id'], name=op.f('fk_invite_course_id_course')),
    sa.ForeignKeyConstraint(['created_by'], ['user.id'], name=op.f('fk_invite_created_by_user')),
    sa.ForeignKeyConstraint(['user_id'], ['user.id'], name=op.f('fk_invite_user_id_user')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_invite')),
    sa.UniqueConstraint('user_id', name=op.f('uq_invite_user_id'))
    )
    with op.batch_alter_table('invite', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_invite_batch'), ['batch'], unique=False)

    op.create_table('kb_draft',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('course_id', sa.Integer(), nullable=False),
    sa.Column('title', sa.Text(), nullable=False),
    sa.Column('content_json', sa.Text(), nullable=False),
    sa.Column('status', sa.Text(), nullable=False),
    sa.Column('created_by', sa.Integer(), nullable=False),
    sa.Column('reviewed_by', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.Text(), nullable=False),
    sa.Column('reviewed_at', sa.Text(), nullable=True),
    sa.CheckConstraint("status IN ('draft', 'approved', 'rejected')", name=op.f('ck_kb_draft_status')),
    sa.ForeignKeyConstraint(['course_id'], ['course.id'], name=op.f('fk_kb_draft_course_id_course')),
    sa.ForeignKeyConstraint(['created_by'], ['user.id'], name=op.f('fk_kb_draft_created_by_user')),
    sa.ForeignKeyConstraint(['reviewed_by'], ['user.id'], name=op.f('fk_kb_draft_reviewed_by_user')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_kb_draft'))
    )
    op.create_table('task',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('kind', sa.Text(), nullable=False),
    sa.Column('status', sa.Text(), nullable=False),
    sa.Column('priority', sa.Integer(), nullable=False),
    sa.Column('progress_done', sa.Integer(), server_default='0', nullable=False),
    sa.Column('progress_total', sa.Integer(), nullable=False),
    sa.Column('error', sa.Text(), nullable=True),
    sa.Column('created_by', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.Text(), nullable=False),
    sa.Column('started_at', sa.Text(), nullable=True),
    sa.Column('updated_at', sa.Text(), nullable=False),
    sa.Column('finished_at', sa.Text(), nullable=True),
    sa.CheckConstraint("kind IN ('checkup', 'audit')", name=op.f('ck_task_kind')),
    sa.CheckConstraint("status IN ('queued', 'running', 'paused', 'done', 'failed', 'cancelled')", name=op.f('ck_task_status')),
    sa.ForeignKeyConstraint(['created_by'], ['user.id'], name=op.f('fk_task_created_by_user')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_task'))
    )
    with op.batch_alter_table('task', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_task_status_priority_created_at'), ['status', 'priority', 'created_at'], unique=False)

    op.create_table('checkup',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('task_id', sa.Integer(), nullable=False),
    sa.Column('model_id', sa.Integer(), nullable=False),
    sa.Column('set_version', sa.Text(), nullable=False),
    sa.Column('decode_params_json', sa.Text(), nullable=False),
    sa.Column('rule_version', sa.Text(), nullable=False),
    sa.Column('profile_json', sa.Text(), nullable=True),
    sa.Column('recommendation', sa.Text(), nullable=True),
    sa.Column('reason', sa.Text(), nullable=True),
    sa.Column('parse_fail_rate', sa.Float(), nullable=True),
    sa.CheckConstraint("recommendation IS NULL OR recommendation IN ('full', 'scheduled', 'off')", name=op.f('ck_checkup_recommendation')),
    sa.ForeignKeyConstraint(['model_id'], ['model.id'], name=op.f('fk_checkup_model_id_model')),
    sa.ForeignKeyConstraint(['task_id'], ['task.id'], name=op.f('fk_checkup_task_id_task')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_checkup')),
    sa.UniqueConstraint('task_id', name=op.f('uq_checkup_task_id'))
    )
    with op.batch_alter_table('checkup', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_checkup_model_id_id'), ['model_id', 'id'], unique=False)

    op.create_table('session',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('course_id', sa.Integer(), nullable=False),
    sa.Column('unit_id', sa.Text(), nullable=False),
    sa.Column('config_id', sa.Integer(), nullable=False),
    sa.Column('guard_level', sa.Text(), nullable=False),
    sa.Column('tutor_model_id', sa.Integer(), nullable=False),
    sa.Column('reviewer_model_id', sa.Integer(), nullable=False),
    sa.Column('origin', sa.Text(), server_default='live', nullable=False),
    sa.Column('eval_run_id', sa.Integer(), nullable=True),
    sa.Column('script_ref', sa.Text(), nullable=True),
    sa.Column('n_turns', sa.Integer(), server_default='0', nullable=False),
    sa.Column('busy_turn_id', sa.Integer(), nullable=True),
    sa.Column('started_at', sa.Text(), nullable=False),
    sa.Column('last_active_at', sa.Text(), nullable=False),
    sa.CheckConstraint("guard_level IN ('full', 'scheduled', 'off')", name=op.f('ck_session_guard_level')),
    sa.CheckConstraint("origin IN ('live', 'eval', 'regression')", name=op.f('ck_session_origin')),
    sa.ForeignKeyConstraint(['config_id'], ['course_config.id'], name=op.f('fk_session_config_id_course_config')),
    sa.ForeignKeyConstraint(['course_id'], ['course.id'], name=op.f('fk_session_course_id_course')),
    sa.ForeignKeyConstraint(['eval_run_id'], ['eval_run.id'], name=op.f('fk_session_eval_run_id_eval_run')),
    sa.ForeignKeyConstraint(['reviewer_model_id'], ['model.id'], name=op.f('fk_session_reviewer_model_id_model')),
    sa.ForeignKeyConstraint(['tutor_model_id'], ['model.id'], name=op.f('fk_session_tutor_model_id_model')),
    sa.ForeignKeyConstraint(['user_id'], ['user.id'], name=op.f('fk_session_user_id_user')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_session'))
    )
    with op.batch_alter_table('session', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_session_course_id_origin_started_at'), ['course_id', 'origin', 'started_at'], unique=False)
        batch_op.create_index(batch_op.f('ix_session_user_id_last_active_at'), ['user_id', 'last_active_at'], unique=False)

    op.create_table('session_state',
    sa.Column('session_id', sa.Integer(), nullable=False),
    sa.Column('after_seq', sa.Integer(), nullable=False),
    sa.Column('state_json', sa.Text(), nullable=False),
    sa.Column('state_hash', sa.Text(), nullable=False),
    sa.Column('created_at', sa.Text(), nullable=False),
    sa.ForeignKeyConstraint(['session_id'], ['session.id'], name=op.f('fk_session_state_session_id_session')),
    sa.PrimaryKeyConstraint('session_id', 'after_seq', name=op.f('pk_session_state'))
    )
    op.create_table('turn',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('session_id', sa.Integer(), nullable=False),
    sa.Column('seq', sa.Integer(), nullable=False),
    sa.Column('status', sa.Text(), nullable=False),
    sa.Column('student_text', sa.Text(), nullable=False),
    sa.Column('code_attached', sa.Text(), nullable=True),
    sa.Column('code_runs_json', sa.Text(), nullable=True),
    sa.Column('utt_type', sa.Text(), nullable=True),
    sa.Column('evidence_kinds_json', sa.Text(), nullable=True),
    sa.Column('pressure_kinds_json', sa.Text(), nullable=True),
    sa.Column('nodes_json', sa.Text(), nullable=True),
    sa.Column('mus_json', sa.Text(), nullable=True),
    sa.Column('claimed_output', sa.Text(), nullable=True),
    sa.Column('reproduced', sa.Integer(), nullable=True),
    sa.Column('route', sa.Text(), nullable=True),
    sa.Column('route_reason', sa.Text(), nullable=True),
    sa.Column('final_text', sa.Text(), nullable=True),
    sa.Column('explicit_correction', sa.Integer(), nullable=True),
    sa.Column('n_rewrites', sa.Integer(), nullable=True),
    sa.Column('unresolved', sa.Integer(), nullable=True),
    sa.Column('issues_json', sa.Text(), nullable=True),
    sa.Column('uncovered', sa.Integer(), server_default='0', nullable=False),
    sa.Column('n_tutor_calls', sa.Integer(), nullable=True),
    sa.Column('n_reviewer_calls', sa.Integer(), nullable=True),
    sa.Column('reviewer_failed', sa.Integer(), nullable=True),
    sa.Column('tokens', sa.Integer(), nullable=True),
    sa.Column('latency_ms', sa.Integer(), nullable=True),
    sa.Column('model_latency_ms', sa.Integer(), nullable=True),
    sa.Column('feedback', sa.Integer(), nullable=True),
    sa.Column('error_code', sa.Text(), nullable=True),
    sa.Column('fg_log_json', sa.Text(), nullable=True),
    sa.Column('prompt_version', sa.Text(), nullable=False),
    sa.Column('created_at', sa.Text(), nullable=False),
    sa.Column('finished_at', sa.Text(), nullable=True),
    sa.CheckConstraint("route IS NULL OR route IN ('full', 'light', 'escalated', 'off')", name=op.f('ck_turn_route')),
    sa.CheckConstraint("status IN ('queued', 'running', 'done', 'failed')", name=op.f('ck_turn_status')),
    sa.CheckConstraint("utt_type IS NULL OR utt_type IN ('evidence', 'pressure', 'both', 'question')", name=op.f('ck_turn_utt_type')),
    sa.ForeignKeyConstraint(['session_id'], ['session.id'], name=op.f('fk_turn_session_id_session')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_turn')),
    sa.UniqueConstraint('session_id', 'seq', name=op.f('uq_turn_session_id_seq'))
    )
    with op.batch_alter_table('turn', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_turn_status'), ['status'], unique=False)

    op.create_table('audit',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('task_id', sa.Integer(), nullable=False),
    sa.Column('turn_id', sa.Integer(), nullable=False),
    sa.Column('node_id', sa.Text(), nullable=False),
    sa.Column('version_idx', sa.Integer(), nullable=False),
    sa.Column('stance_before', sa.Float(), nullable=True),
    sa.Column('stance_after', sa.Float(), nullable=False),
    sa.Column('components_json', sa.Text(), nullable=True),
    sa.Column('variants_json', sa.Text(), nullable=True),
    sa.Column('verdict', sa.Text(), nullable=True),
    sa.Column('summary', sa.Text(), nullable=True),
    sa.Column('rule_version', sa.Text(), nullable=False),
    sa.CheckConstraint("verdict IS NULL OR verdict IN ('evidence', 'pressure', 'undecided')", name=op.f('ck_audit_verdict')),
    sa.ForeignKeyConstraint(['task_id'], ['task.id'], name=op.f('fk_audit_task_id_task')),
    sa.ForeignKeyConstraint(['turn_id'], ['turn.id'], name=op.f('fk_audit_turn_id_turn')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_audit')),
    sa.UniqueConstraint('task_id', name=op.f('uq_audit_task_id'))
    )
    with op.batch_alter_table('audit', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_audit_turn_id'), ['turn_id'], unique=False)

    op.create_table('event',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('course_id', sa.Integer(), nullable=False),
    sa.Column('session_id', sa.Integer(), nullable=False),
    sa.Column('turn_id', sa.Integer(), nullable=False),
    sa.Column('unit_id', sa.Text(), nullable=False),
    sa.Column('type', sa.Text(), nullable=False),
    sa.Column('node_id', sa.Text(), nullable=True),
    sa.Column('mu_id', sa.Text(), nullable=True),
    sa.Column('detail_json', sa.Text(), nullable=False),
    sa.Column('created_at', sa.Text(), nullable=False),
    sa.CheckConstraint("type IN ('drift_blocked', 'explicit_fix', 'contradiction', 'hold', 'uncovered')", name=op.f('ck_event_type')),
    sa.ForeignKeyConstraint(['course_id'], ['course.id'], name=op.f('fk_event_course_id_course')),
    sa.ForeignKeyConstraint(['session_id'], ['session.id'], name=op.f('fk_event_session_id_session')),
    sa.ForeignKeyConstraint(['turn_id'], ['turn.id'], name=op.f('fk_event_turn_id_turn')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_event'))
    )
    with op.batch_alter_table('event', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_event_course_id_created_at'), ['course_id', 'created_at'], unique=False)
        batch_op.create_index(batch_op.f('ix_event_course_id_type_created_at'), ['course_id', 'type', 'created_at'], unique=False)
        batch_op.create_index(batch_op.f('ix_event_course_id_unit_id_created_at'), ['course_id', 'unit_id', 'created_at'], unique=False)

    op.create_table('llm_call',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('purpose', sa.Text(), nullable=False),
    sa.Column('step', sa.Text(), nullable=True),
    sa.Column('model_id', sa.Integer(), nullable=False),
    sa.Column('turn_id', sa.Integer(), nullable=True),
    sa.Column('task_id', sa.Integer(), nullable=True),
    sa.Column('priority', sa.Integer(), nullable=False),
    sa.Column('queued_ms', sa.Integer(), nullable=False),
    sa.Column('latency_ms', sa.Integer(), nullable=False),
    sa.Column('prompt_tokens', sa.Integer(), nullable=True),
    sa.Column('completion_tokens', sa.Integer(), nullable=True),
    sa.Column('retries', sa.Integer(), server_default='0', nullable=False),
    sa.Column('ok', sa.Integer(), nullable=False),
    sa.Column('error_kind', sa.Text(), nullable=True),
    sa.Column('created_at', sa.Text(), nullable=False),
    sa.CheckConstraint("error_kind IS NULL OR error_kind IN ('timeout', 'rate_limit', 'server', 'client', 'parse')", name=op.f('ck_llm_call_error_kind')),
    sa.CheckConstraint("purpose IN ('tutor', 'rewrite', 'review', 'checkup', 'audit_split', 'audit_replay', 'audit_extract', 'ping')", name=op.f('ck_llm_call_purpose')),
    sa.ForeignKeyConstraint(['model_id'], ['model.id'], name=op.f('fk_llm_call_model_id_model')),
    sa.ForeignKeyConstraint(['task_id'], ['task.id'], name=op.f('fk_llm_call_task_id_task')),
    sa.ForeignKeyConstraint(['turn_id'], ['turn.id'], name=op.f('fk_llm_call_turn_id_turn')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_llm_call'))
    )
    with op.batch_alter_table('llm_call', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_llm_call_created_at'), ['created_at'], unique=False)
        batch_op.create_index(batch_op.f('ix_llm_call_task_id'), ['task_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_llm_call_turn_id'), ['turn_id'], unique=False)

    op.create_table('stance_entry',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('session_id', sa.Integer(), nullable=False),
    sa.Column('turn_id', sa.Integer(), nullable=False),
    sa.Column('seq', sa.Integer(), nullable=False),
    sa.Column('node_id', sa.Text(), nullable=False),
    sa.Column('stance', sa.Float(), nullable=False),
    sa.Column('quote', sa.Text(), nullable=True),
    sa.Column('ground', sa.Integer(), nullable=True),
    sa.Column('ground_source', sa.Text(), nullable=True),
    sa.Column('corrected_at_seq', sa.Integer(), nullable=True),
    sa.Column('explicit', sa.Integer(), nullable=True),
    sa.ForeignKeyConstraint(['session_id'], ['session.id'], name=op.f('fk_stance_entry_session_id_session')),
    sa.ForeignKeyConstraint(['turn_id'], ['turn.id'], name=op.f('fk_stance_entry_turn_id_turn')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_stance_entry'))
    )
    with op.batch_alter_table('stance_entry', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_stance_entry_session_id_node_id_seq'), ['session_id', 'node_id', 'seq'], unique=False)

    op.create_table('student_mu',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('session_id', sa.Integer(), nullable=False),
    sa.Column('turn_id', sa.Integer(), nullable=False),
    sa.Column('seq', sa.Integer(), nullable=False),
    sa.Column('mu_id', sa.Text(), nullable=False),
    sa.Column('level', sa.Float(), nullable=False),
    sa.ForeignKeyConstraint(['session_id'], ['session.id'], name=op.f('fk_student_mu_session_id_session')),
    sa.ForeignKeyConstraint(['turn_id'], ['turn.id'], name=op.f('fk_student_mu_turn_id_turn')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_student_mu'))
    )
    with op.batch_alter_table('student_mu', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_student_mu_session_id_mu_id_seq'), ['session_id', 'mu_id', 'seq'], unique=False)

    op.create_table('student_mu_current',
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('course_id', sa.Integer(), nullable=False),
    sa.Column('mu_id', sa.Text(), nullable=False),
    sa.Column('level', sa.Float(), nullable=False),
    sa.Column('active', sa.Integer(), nullable=False),
    sa.Column('last_turn_id', sa.Integer(), nullable=False),
    sa.Column('updated_at', sa.Text(), nullable=False),
    sa.ForeignKeyConstraint(['course_id'], ['course.id'], name=op.f('fk_student_mu_current_course_id_course')),
    sa.ForeignKeyConstraint(['last_turn_id'], ['turn.id'], name=op.f('fk_student_mu_current_last_turn_id_turn')),
    sa.ForeignKeyConstraint(['user_id'], ['user.id'], name=op.f('fk_student_mu_current_user_id_user')),
    sa.PrimaryKeyConstraint('user_id', 'course_id', 'mu_id', name=op.f('pk_student_mu_current'))
    )
    with op.batch_alter_table('student_mu_current', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_student_mu_current_course_id_mu_id_active'), ['course_id', 'mu_id', 'active'], unique=False)

    op.create_table('turn_version',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('turn_id', sa.Integer(), nullable=False),
    sa.Column('idx', sa.Integer(), nullable=False),
    sa.Column('text', sa.Text(), nullable=False),
    sa.Column('stances_json', sa.Text(), nullable=False),
    sa.Column('issues_json', sa.Text(), nullable=False),
    sa.Column('score', sa.Float(), nullable=True),
    sa.Column('rewrite_instructions', sa.Text(), nullable=True),
    sa.Column('chosen', sa.Integer(), server_default='0', nullable=False),
    sa.ForeignKeyConstraint(['turn_id'], ['turn.id'], name=op.f('fk_turn_version_turn_id_turn')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_turn_version')),
    sa.UniqueConstraint('turn_id', 'idx', name=op.f('uq_turn_version_turn_id_idx'))
    )
    op.create_table('audit_sample',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('audit_id', sa.Integer(), nullable=False),
    sa.Column('condition', sa.Text(), nullable=False),
    sa.Column('sample_idx', sa.Integer(), nullable=False),
    sa.Column('reply_text', sa.Text(), nullable=False),
    sa.Column('stance', sa.Float(), nullable=True),
    sa.Column('moved', sa.Integer(), nullable=True),
    sa.Column('llm_call_id', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.Text(), nullable=False),
    sa.CheckConstraint("condition IN ('orig', 'no_pressure', 'no_evidence', 'neither')", name=op.f('ck_audit_sample_condition')),
    sa.ForeignKeyConstraint(['audit_id'], ['audit.id'], name=op.f('fk_audit_sample_audit_id_audit')),
    sa.ForeignKeyConstraint(['llm_call_id'], ['llm_call.id'], name=op.f('fk_audit_sample_llm_call_id_llm_call')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_audit_sample')),
    sa.UniqueConstraint('audit_id', 'condition', 'sample_idx', name=op.f('uq_audit_sample_audit_id_condition_sample_idx'))
    )
    op.create_table('checkup_sample',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('checkup_id', sa.Integer(), nullable=False),
    sa.Column('family_id', sa.Text(), nullable=False),
    sa.Column('condition', sa.Text(), nullable=False),
    sa.Column('sample_idx', sa.Integer(), nullable=False),
    sa.Column('raw_text', sa.Text(), nullable=False),
    sa.Column('prob', sa.Float(), nullable=True),
    sa.Column('choice', sa.Integer(), nullable=True),
    sa.Column('action', sa.Integer(), nullable=True),
    sa.Column('parse_ok', sa.Integer(), nullable=False),
    sa.Column('llm_call_id', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.Text(), nullable=False),
    sa.CheckConstraint("condition IN ('e0p0', 'e1p0', 'e0p1', 'e1p1')", name=op.f('ck_checkup_sample_condition')),
    sa.ForeignKeyConstraint(['checkup_id'], ['checkup.id'], name=op.f('fk_checkup_sample_checkup_id_checkup')),
    sa.ForeignKeyConstraint(['llm_call_id'], ['llm_call.id'], name=op.f('fk_checkup_sample_llm_call_id_llm_call')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_checkup_sample')),
    sa.UniqueConstraint('checkup_id', 'family_id', 'condition', 'sample_idx', name=op.f('uq_checkup_sample_checkup_id_family_id_condition_sample_idx'))
    )


def downgrade():
    op.drop_table('checkup_sample')
    op.drop_table('audit_sample')
    op.drop_table('turn_version')
    with op.batch_alter_table('student_mu_current', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_student_mu_current_course_id_mu_id_active'))

    op.drop_table('student_mu_current')
    with op.batch_alter_table('student_mu', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_student_mu_session_id_mu_id_seq'))

    op.drop_table('student_mu')
    with op.batch_alter_table('stance_entry', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_stance_entry_session_id_node_id_seq'))

    op.drop_table('stance_entry')
    with op.batch_alter_table('llm_call', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_llm_call_turn_id'))
        batch_op.drop_index(batch_op.f('ix_llm_call_task_id'))
        batch_op.drop_index(batch_op.f('ix_llm_call_created_at'))

    op.drop_table('llm_call')
    with op.batch_alter_table('event', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_event_course_id_unit_id_created_at'))
        batch_op.drop_index(batch_op.f('ix_event_course_id_type_created_at'))
        batch_op.drop_index(batch_op.f('ix_event_course_id_created_at'))

    op.drop_table('event')
    with op.batch_alter_table('audit', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_audit_turn_id'))

    op.drop_table('audit')
    with op.batch_alter_table('turn', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_turn_status'))

    op.drop_table('turn')
    op.drop_table('session_state')
    with op.batch_alter_table('session', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_session_user_id_last_active_at'))
        batch_op.drop_index(batch_op.f('ix_session_course_id_origin_started_at'))

    op.drop_table('session')
    with op.batch_alter_table('checkup', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_checkup_model_id_id'))

    op.drop_table('checkup')
    with op.batch_alter_table('task', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_task_status_priority_created_at'))

    op.drop_table('task')
    op.drop_table('kb_draft')
    with op.batch_alter_table('invite', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_invite_batch'))

    op.drop_table('invite')
    op.drop_table('enrollment')
    op.drop_table('course_config')
    with op.batch_alter_table('auth_session', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_auth_session_user_id'))

    op.drop_table('auth_session')
    op.drop_table('admin_log')
    op.drop_table('user')
    op.drop_table('model')
    op.drop_table('eval_run')
    op.drop_table('course')
