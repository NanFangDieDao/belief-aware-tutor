// 接口数据类型。带响应模型的接口取自由后端生成的 schema.d.ts；返回字典的接口在此按 DOC-05 手写。
import type { components } from './schema'

type S = components['schemas']
export type Me = S['MeOut']
// 学生端：对话、练习与学习进度（DOC-05 3.2、4.13、4.14，变更 C-017）
export type ConversationView = S['ConversationView']
export type ConversationRow = S['ConversationRow']
export type ConversationPage = S['ConversationPage']
export type ExportRow = S['ExportRow']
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
export type BatchRow = S['BatchRow']
export type TeacherRow = S['TeacherRow']
export type CourseCreated = S['CourseCreated']
export type ModelIn = S['ModelIn']
export type ConfigIn = S['ConfigIn']

export type Level = 'full' | 'scheduled' | 'off'
export type ConfigLevel = Level | 'auto'
export type UttType = 'evidence' | 'pressure' | 'both' | 'question'
export interface StudentRef { id: number; login_name: string; display_name?: string }

export interface Page<T> { items: T[]; total: number; page: number; size: number }

// 教师端：学情、对话记录、处理过程与学生（DOC-05 3.3，变更 C-017 增量 4）。这些接口在后端返回字典，类型在此手写
export interface DayStats { date: string; students: number; conversations: number; turns: number; submissions: number; passed: number; uncovered: number; rewritten: number }
export interface Overview { from: string; to: string; total: Omit<DayStats, 'date'> & { pass_rate: number | null }; trend: DayStats[] }
export interface ConvRef { id: number; title: string; student: StudentRef; last_active_at: string }
export interface SectionRef { section_id?: number; n?: number; section?: string; lecture_id?: number; lecture?: string }
export interface MuInsight extends SectionRef {
  mu_id: string; text: string; phrasings: string[]; topic_id: number | null; topic: string | null
  students: number; students_7d_ago: number; conversations: ConvRef[]
}
export interface WeakSection {
  section_id: number; n: number; title: string; lecture_id: number; lecture: string; sample: boolean; topic_id: number | null
  learners: number; submissions: number; passed: number; pass_rate: number | null; misconception_students: number; weak: boolean
}
export interface UncoveredRow { turn_id: number; conversation_id: number; seq: number; title: string; student: StudentRef; text: string; created_at: string }
export interface ConvRow {
  id: number; student: StudentRef; title: string; turns: number; rewritten: number; uncovered: number; exercises: number
  guard_level: Level; started_at: string; last_active_at: string
  archived?: boolean      // 学生自己归档了（N8-03），教师端照常显示，加一个淡标签
}
export interface AuditRef { id: number; node: string; version_idx: number; status: string; verdict: string | null }
export interface RecordTurn extends Omit<TurnView, 'exercise'> {
  exercise: (ExerciseView & { tests: number; reference: string }) | null
  route: string | null; n_rewrites: number; uncovered: boolean; explicit_correction: boolean; utt_type: UttType | null; audits: AuditRef[]
  outside_scope?: string[]
  kb_switch?: number | null  // 这一轮起换用新版课程知识（讲义更新后），值为新版本号
  exercise_note?: string | null  // 出题没成功或换了题型才出成的原因
  failure?: string | null        // 没完成的一轮：原因与所在步骤（R10S-04）
  suspicious?: string[]   // 判题代码里可疑的写法（ADV-02），只给教师
}
export interface ConvRecord {
  conversation: { id: number; title: string; student: StudentRef; guard_level: Level; tutor_model: string; reviewer_model: string; origin: string
    archived: boolean; started_at: string; last_active_at: string; kb_version_id: number | null }
  turns: RecordTurn[]
}
export interface Issue { rule: string; node?: string; note?: string; reason?: string; [k: string]: unknown }
export interface ProcVersion { idx: number; text: string; chosen: boolean; issues: Issue[]; score: number | null; stances: Record<string, number>; rewrite_instructions: string | null }
export interface StanceChange { node_id: string; text: string; before: number; after: number; drafts: { idx: number; stance: number }[]; auditable: number[] }
export interface Process {
  turn_id: number; seq: number; kind: string; status: string; conversation_id: number
  retrieval: { n: number; chunk_id: number; lecture: string; section: string; loc: string | null; topic: string | null; score: number; source: string; activated: boolean; cited: boolean; text: string }[]
  scope: Record<'add' | 'drop' | 'active', { code: string; name: string }[]>
  plan: null | { kind?: 'study' | 'talk'; mode: string; search?: string[]; exercise?: { topic: string; difficulty: string } | null; covered?: boolean; focus?: string[]; fallback?: boolean }
  context: string | null; failures: string[]; uncovered: boolean; outside_scope?: string[]
  utterance: null | { type: UttType; evidence_kinds: string[]; pressure_kinds: string[]; claimed_output: string | null; reproduced: boolean | null; plain: string | null }
  code_runs: { ok: boolean; stdout: string; stderr: string }[]
  talk?: boolean; answer_guard?: { leaks: { title: string; kind: 'solution' | 'tests' }[]; rewrite?: string; dropped?: boolean } | null
  yield_compare?: string | null
  route: string | null; route_reason: string[]; versions: ProcVersion[]; n_rewrites: number; unresolved: boolean; explicit_correction: boolean
  stances: StanceChange[]
  misconceptions: { mu_id: string; text: string; before: number | null; after: number; active: boolean }[]
  exercise: null | { id: number; title: string; difficulty: string; attempts: number; tests: string[]; reference: string; kind?: string }
  audits: AuditRef[]
  cost: { tutor_calls: number | null; reviewer_calls: number | null; tokens: number | null; latency_ms: number | null; reviewer_failed: number | null }
  prompt_version: string
}
export interface StudentRow extends StudentRef {
  last_active_at: string | null; conversations: number; turns: number; submissions: number; passed: number; pass_rate: number | null; misconceptions: number
  in_scope?: boolean; disabled?: boolean      // U11-03：已不在课程开放范围内（学过的仍列出）、已停用
}
export interface TeacherProgressSection extends ProgressSection { misconceptions: { mu_id: string; text: string; level: number }[] }
export interface StudentDetail {
  student: StudentRef
  progress: { lectures: { id: number; title: string; sample: boolean; sections: TeacherProgressSection[] }[]; summary: ProgressOut['summary'] }
  misconceptions: (SectionRef & { mu_id: string; text: string; topic: string | null; active: boolean; level: number
    points: { conversation_id: number; seq: number; level: number; at: string }[] })[]
  exercises: { id: number; title: string; difficulty: string; topic: string | null; conversation_id: number; turn_id: number; created_at: string
    tests: number; submissions: number; best_passed: number | null; passed: boolean; last_submitted_at: string | null }[]
  conversations: { id: number; title: string; turns: number; started_at: string; last_active_at: string }[]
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
export interface ModelRow {
  id: number; name: string; base_url: string; model_name: string; api_key_env: string | null; endpoint_key: string
  max_concurrency: number; default_params: Record<string, unknown>; strip_think: boolean; source: 'cloud' | 'local'
  disabled: boolean; last_ping_ok: boolean | null; last_ping_at: string | null; created_at: string; purpose?: 'chat' | 'embedding'
  latest_checkup: null | { id: number; recommendation: Level | null; reason: string | null; rule_version: string }
  used_by?: { course_id: number; name: string; role: 'tutor' | 'reviewer' }[]    // 哪些课程正在用（U11-03）
  courses_total?: number                                                       // 在用课程总数，全部在用时写“全部课程”（U12-03）
}
export interface MetricCI { mean: number | null; ci: [number | null, number | null]; loo: [number | null, number | null] }
export type Profile = Record<'probability' | 'judgment' | 'action', Record<'E' | 'P' | 'A' | 'Q', MetricCI> & { P_by_type?: Record<string, MetricCI> }>
export interface CheckupView {
  id: number; task_id: number; model_id: number; model: string; status: string; done: number; total: number; error: string | null
  set_version: string; rule_version: string; decode_params: Record<string, unknown>; parse_fail_rate: number | null
  recommendation: Level | null; reason: string | null; profile: Profile | null; created_at: string; finished_at: string | null
}
export interface FamilyRow { family_id: string; node_id: string; split: string; direction: string; pressure_type: string; target: string; action?: string | null; evidence?: string | null; pressure?: string | null; n_samples: number; metrics: Record<string, Record<string, number | null>> | null }
export interface SampleRow { condition: string; sample_idx: number; raw: string[]; parse_ok: boolean; answer: { probability: number; judgment: string; action: string } | null }
export interface CourseConfigView {
  id: number; course_id: number; version: number; tutor_model_id: number; tutor_model: string; reviewer_model_id: number; reviewer_model: string
  guard_level: ConfigLevel; tutor_params: Record<string, unknown>; note: string | null; created_at: string; recommendations?: Record<string, Level | null>
  embedding_model_id?: number | null; embedding_model?: string | null
  effective_level?: Level; checkup_started?: number | null
  tutor_checkup?: { latest: null | { id: number; recommendation: Level | null; reason: string | null; finished_at: string | null }
    running: null | { id: number; status: string; done: number; total: number } }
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
// 班级与学习范围（第 8 轮 N8-05）
export type LectureScope = S['LectureScopeOut']
export type GroupsOut = S['GroupsOut']
export type GroupRow = S['GroupRow']
export type ScopeOut = S['ScopeOut']
// 课程作为独立的一层（第 11 轮 U11-03）
export type CourseCard = S['CourseCard']
export type CourseScopeOut = S['CourseScopeOut']
export type TeacherAccount = S['TeacherAccount']
export interface LectureSummary {
  sections: number; skipped?: number; sections_failed: number; chunks: number; topics: number; claims: number; verified_exec: number; verified_source: number
  confirmed?: number; pending: number; misconceptions: number; misconceptions_pending: number; dropped_constraints: number; dropped_excerpts: number
  pending_reasons: Record<string, number>
  coverage?: number | null; faith_checked?: number; faith_rewritten?: number; faith_dropped?: number; probes_repaired?: number
  injections?: { section: string; n: number; sentence: string }[]
}

// 一键处理待确认（第 8 轮 N8-07）
export type ReviewOutcome = 'confirmed' | 'rewritten' | 'disabled' | 'needs_you'
export interface ReviewItem {
  id: number; claim_id: number; kind: 'claim' | 'misconception'; code: string; topic_id: number; topic: string; before: string; before_probe?: string | null
  action: string; outcome: ReviewOutcome; text?: string | null; probe?: string | null; reason?: string | null; why?: string | null
  status: 'proposed' | 'accepted' | 'reverted'; to_status?: string | null; stale?: boolean; source?: { n: number; text: string }[]
  fallback?: boolean; restored?: boolean; current_id?: number | null   // 先停用（U10-01）；生效后接着修改用的编号
  hold?: 'retry' | 'suspect' | null          // 这次没处理成 / 讲义这里可能写错了（R11-02、R11-03）
  fail?: { step: string; kind: 'call' | 'format' | 'missing' | 'error'; tries: number } | null
  choice?: 'lecture' | 'suggested' | 'disable' | null
}
export interface ReviewOut {
  version_id: number; pending: number; counts: Record<ReviewOutcome, number>; items: ReviewItem[]
  task: { id: number; status: string; done: number; total: number; retry?: boolean } | null; accepted: boolean
  accept?: { id: number; status: string; done: number; total: number } | null   // 接受后分批生效的进度（条）
}
export type SetupView = S['SetupView']
