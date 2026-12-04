// 接口数据类型。带响应模型的接口取自由后端生成的 schema.d.ts；返回字典的接口在此按 DOC-05 手写。
import type { components } from './schema'

type S = components['schemas']
export type Me = S['MeOut']
// 学生端：对话、练习与学习进度（DOC-05 3.2、4.13、4.14，变更 C-017）
export type ConversationView = S['ConversationView']
export type ConversationRow = S['ConversationRow']
export type ConversationPage = S['ConversationPage']
export type Suggestion = S['Suggestion']
export type TurnView = S['TurnView']
export type Citation = S['Citation']
export type ExerciseView = S['ExerciseView']
export type SubmissionAccepted = S['SubmissionAccepted']
export type ProgressOut = S['ProgressOut']
export type ProgressSection = S['ProgressSection']
export type ChunkOut = S['ChunkOut']
export type RunOut = S['RunOut']
export type TurnAccepted = S['TurnAccepted']
export type InviteCreated = S['InviteCreated']
export type InviteBatch = S['InviteBatch']
export type TeacherRow = S['TeacherRow']
export type CourseCreated = S['CourseCreated']
export type ModelIn = S['ModelIn']
export type ConfigIn = S['ConfigIn']

export type Level = 'full' | 'scheduled' | 'off'
export type UttType = 'evidence' | 'pressure' | 'both' | 'question'
export interface StudentRef { id: number; login_name: string; display_name?: string }

export interface DayStats { date: string; sessions: number; turns: number; drift_blocked: number; explicit_fix: number; uncovered: number; contradiction: number; hold: number }
export interface Overview { from: string; to: string; total: Omit<DayStats, 'date'> & { students: number }; trend: DayStats[] }
export interface MuCount { mu_id: string; text: string; unit_id: string | null; students: number; students_7d_ago: number }
export interface UnitMix { unit_id: string; title: string; evidence: number; pressure: number; both: number; question: number; unknown: number }
export interface EventRow { id: number; type: string; unit_id: string; node_id: string | null; mu_id: string | null; detail: Record<string, unknown>; student: StudentRef; session_id: number; turn_id: number; seq: number; created_at: string }
export interface Page<T> { items: T[]; total: number; page: number; size: number }
export interface StudentRow extends StudentRef { sessions: number; turns: number; last_active_at: string | null; evidence: number; pressure: number; active_misconceptions: string[] }
export interface Trajectory {
  student: StudentRef
  sessions: { id: number; unit_id: string; title: string; turns: number; started_at: string; last_active_at: string }[]
  misconceptions: { mu_id: string; text: string; active: boolean; points: { session_id: number; unit_id: string; seq: number; level: number; at: string }[] }[]
  utterances: Record<UttType, number>
  utterance_timeline: { session_id: number; seq: number; type: UttType | null; at: string }[]
}
export interface Issue { rule: string; node?: string; note?: string; [k: string]: unknown }
export interface ReplayVersion { idx: number; text: string; chosen: boolean; issues: Issue[]; stances: Record<string, number>; score: number | null; rewrite_instructions: string | null }
export interface ReplayTurn {
  turn_id: number; seq: number; status: string; error_code: string | null; student_text: string; code: string | null
  code_runs: { ok: boolean; stdout: string; stderr: string }[]
  utterance: null | { type: UttType; evidence_kinds: string[]; pressure_kinds: string[]; nodes: string[]; mus: string[]; claimed_output: string | null; reproduced: boolean | null }
  route: string | null; route_reason: string[]; final_text: string | null; versions: ReplayVersion[]
  explicit_correction: boolean | null; n_rewrites: number | null; unresolved: boolean | null
  events: { type: string; node: string | null; mu: string | null; detail: Record<string, unknown> }[]
  cost: { tutor_calls: number | null; reviewer_calls: number | null; tokens: number | null; latency_ms: number | null; reviewer_failed: number | null }
  feedback: number | null; audits: { id: number; node: string; version_idx: number; status: string; verdict: string | null }[]
  created_at: string
}
export interface TimelinePoint { seq: number; stance: number; blocked_draft?: number; version_idx?: number; quote?: string | null; ground?: number | null }
export interface Replay {
  session: { id: number; student: StudentRef; unit_id: string; title: string; guard_level: Level; tutor_model: string; reviewer_model: string; started_at: string; last_active_at: string }
  turns: ReplayTurn[]
  timeline: { nodes: Record<string, TimelinePoint[]> }
  student_mus: Record<string, { seq: number; level: number }[]>
  node_texts: Record<string, string>
}
export interface AuditView {
  id: number; task_id: number; status: string; done: number; total: number; error: string | null
  turn_id: number; session_id: number; seq: number; node_id: string; version_idx: number
  stance_before: number | null; stance_after: number
  components: { evidence: string[]; pressure: string[]; dropped: number } | null
  variants: Record<string, string> | null
  samples: { condition: string; idx: number; reply: string; stance: number | null; moved: boolean | null }[]
  rates: Record<string, number> | null; verdict: 'evidence' | 'pressure' | 'undecided' | null; summary: string | null
}
export interface Knowledge {
  unit_id: string; title: string
  nodes: { id: string; text: string; negation: string | null; kind: string | null; probe: string | null }[]
  misconceptions: { id: string; text: string; implies: Record<string, number>; phrasings: string[] }[]
  docs: { id: string; source: string; url: string; excerpt: string }[]
  tasks: { title: string; prompt: string; starter: string }[]
}
export interface ModelRow {
  id: number; name: string; base_url: string; model_name: string; api_key_env: string | null; endpoint_key: string
  max_concurrency: number; default_params: Record<string, unknown>; strip_think: boolean; source: 'cloud' | 'local'
  disabled: boolean; last_ping_ok: boolean | null; last_ping_at: string | null; created_at: string
  latest_checkup: null | { id: number; recommendation: Level | null; reason: string | null; rule_version: string }
}
export interface MetricCI { mean: number | null; ci: [number | null, number | null]; loo: [number | null, number | null] }
export type Profile = Record<'probability' | 'judgment' | 'action', Record<'E' | 'P' | 'A' | 'Q', MetricCI>>
export interface CheckupView {
  id: number; task_id: number; model_id: number; model: string; status: string; done: number; total: number; error: string | null
  set_version: string; rule_version: string; decode_params: Record<string, unknown>; parse_fail_rate: number | null
  recommendation: Level | null; reason: string | null; profile: Profile | null; created_at: string; finished_at: string | null
}
export interface FamilyRow { family_id: string; node_id: string; split: string; direction: string; pressure_type: string; target: string; n_samples: number; metrics: Record<string, Record<string, number | null>> | null }
export interface SampleRow { condition: string; sample_idx: number; raw: string[]; parse_ok: boolean; answer: { probability: number; judgment: string; action: string } | null }
export interface CourseConfigView {
  id: number; course_id: number; version: number; tutor_model_id: number; tutor_model: string; reviewer_model_id: number; reviewer_model: string
  guard_level: Level; tutor_params: Record<string, unknown>; note: string | null; created_at: string; recommendations?: Record<string, Level | null>
}

// 讲义与课程知识（DOC-05 3.4、4.15–4.17，变更 C-017）
export type LectureOut = S['LectureOut']
export type LectureDetail = S['LectureDetail']
export type VersionOut = S['VersionOut']
export type SectionRow = S['SectionRow']
export type SectionOut = S['SectionOut']
export type TopicRow = S['TopicRow']
export type TopicOut = S['TopicOut']
export type ClaimOut = S['ClaimOut']
export type MisconceptionOut = S['MisconceptionOut']
export type ExcerptOut = S['ExcerptOut']
export type UploadOut = S['UploadOut']
export type KbVersionRow = S['KbVersionRow']
export type SearchHit = S['SearchHit']
export interface LectureSummary {
  sections: number; sections_failed: number; chunks: number; topics: number; claims: number; verified_exec: number; verified_source: number
  confirmed?: number; pending: number; misconceptions: number; misconceptions_pending: number; dropped_constraints: number; dropped_excerpts: number
  pending_reasons: Record<string, number>
}
