// 学生端对话（DOC-04 6.2、6.4，变更 C-017）：对话列表、当前对话的消息与处理状态、代码面板与练习作答。
import { defineStore } from 'pinia'
import { api } from '@/api/client'
import type {
  ChunkOut, ConversationPage, ConversationRow, ConversationView, ExerciseView, RunOut, SubmissionAccepted, Suggestion,
  TurnAccepted, TurnView,
} from '@/api/types'
import { openStream } from '@/composables/useEventStream'
import { useAuth } from '@/stores/auth'

// 处理阶段（C-020）：只发布这一轮真正做了的动作，按发生顺序显示
export type Stage = 'queued' | 'retrieving' | 'run_code' | 'exercise' | 'drafting' | 'checking' | 'rewriting'
export interface Pending {
  turn_id: number; text: string; code: string | null; stages: Stage[]; attempt: number; since: number; sections: string[]
  kind: 'message' | 'submission' | 'request'
}
export interface TurnErr { code: string; message: string; retryable: boolean; text: string; code_attached: string | null; kind: Pending['kind'] }

const PANEL_KEY = 'bat.code-panel'
const readPanel = () => { try { return Number(localStorage.getItem(PANEL_KEY)) || 0.42 } catch { return 0.42 } }
// 编辑器草稿按对话存在本机（U4-05）：自己写的代码、各练习的作答、正在作答的练习。刷新或误关标签页后恢复
const DRAFT_KEY = (cid: number) => `bat.draft.${cid}`
interface Draft { code: string; own: string; ex: number | null; exCode: Record<number, string> }
function readDraft(cid: number): Draft | null {
  try {
    const d = JSON.parse(localStorage.getItem(DRAFT_KEY(cid)) || 'null') as Draft | null
    return d && typeof d.code === 'string' ? d : null
  } catch { return null }
}

export const useConversation = defineStore('conversation', {
  state: () => ({
    list: [] as ConversationRow[],
    listLoaded: false,
    archived: [] as ConversationRow[],
    view: null as ConversationView | null,
    suggestions: [] as Suggestion[],
    pending: null as Pending | null,
    error: null as TurnErr | null,
    closeStream: null as null | (() => void),
    // 代码面板：隐藏时内容保留（file-management.md › Saving work）
    panelOpen: false,
    panelEverOpened: false,
    panelWidth: readPanel(),
    code: '',
    ownCode: '',                                // 作答练习期间，暂存学生自己原来的代码（U4-05）
    exCode: {} as Record<number, string>,       // 各练习的作答，切换练习时保留
    exercise: null as ExerciseView | null,
    run: null as RunOut | null,
    result: null as SubmissionAccepted | null,
    chunks: {} as Record<number, ChunkOut>,
  }),
  getters: {
    busy: (s) => !!s.pending,
    title: (s) => s.view?.title || (s.view && !s.view.turns.length ? '新对话' : '对话'),
  },
  actions: {
    async loadList() {
      const cid = useAuth().course?.id
      if (!cid) { this.list = []; this.listLoaded = true; return }       // 没有可学的课程（U9-09）
      const r = await api.get<ConversationPage>('/conversations', { course: cid, size: 100 })
      this.list = r.items
      this.listLoaded = true
    },
    async loadArchived() {
      const cid = useAuth().course?.id
      if (!cid) { this.archived = []; return }
      this.archived = (await api.get<ConversationPage>('/conversations', { course: cid, size: 100, archived: 'true' })).items
    },
    /** 进入“新对话”：沿用还没有发过消息的对话，没有时新建，避免列表里堆积空对话。 */
    async ensureNew(): Promise<number> {
      if (!this.listLoaded) await this.loadList()
      const empty = this.list.find((x) => x.n_turns === 0)
      if (empty) return empty.id
      const v = await api.post<ConversationView>('/conversations', { course_id: useAuth().course?.id })
      this.list.unshift({ id: v.id, course_id: v.course_id, title: v.title, n_turns: 0, started_at: v.started_at, last_active_at: v.last_active_at })
      this.resetPanel()
      this.view = v
      this.loadDraft(v.id)
      this.suggestions = v.suggestions || []
      return v.id
    },
    async open(cid: number) {
      // 已在这个对话里发出、还在等待的一轮（如从学习进度页发起）继续跟随，不中断
      if (this.view?.id === cid && this.pending) return
      this.stop()
      this.error = null
      if (this.view?.id !== cid) {
        const v = await api.get<ConversationView>(`/conversations/${cid}`)
        // 换对话时一次性换掉面板与草稿，避免把上一个对话的代码存进这个对话
        this.resetPanel()
        this.view = v
        this.loadDraft(cid)
      }
      this.suggestions = []
      if (!this.view.turns.length) {
        this.suggestions = await api.get<Suggestion[]>(`/conversations/${cid}/suggestions`).catch(() => [])
      }
      const busy = this.view.turns.find((t) => t.status === 'queued' || t.status === 'running')
      if (busy) this.follow(busy.turn_id, busy.student_text, busy.code, busy.kind === 'submission' ? 'submission' : 'message')
    },
    resetPanel() {
      this.exercise = null
      this.run = null
      this.result = null
    },
    /** 恢复这个对话的草稿；没有草稿时保留编辑器里现有的代码。 */
    loadDraft(cid: number) {
      const d = readDraft(cid)
      this.ownCode = ''
      this.exCode = {}
      if (!d) return
      this.code = d.code
      this.ownCode = d.own || ''
      this.exCode = d.exCode || {}
      const ex = d.ex ? this.view?.turns.find((t) => t.exercise?.id === d.ex)?.exercise : null
      if (ex) this.exercise = ex
      else if (d.ex) this.code = this.ownCode
      if (this.code.trim()) this.panelEverOpened = true
    },
    saveDraft() {
      if (!this.view) return
      const d: Draft = { code: this.code, own: this.exercise ? this.ownCode : this.code, ex: this.exercise?.id ?? null, exCode: this.exCode }
      try { localStorage.setItem(DRAFT_KEY(this.view.id), JSON.stringify(d)) } catch { /* 存储不可用时草稿只在本页保留 */ }
    },
    async send(text: string, code: string | null) {
      if (!this.view) return
      this.error = null
      const r = await api.post<TurnAccepted>(`/conversations/${this.view.id}/turns`, { text, code })
      this.follow(r.turn_id, text, code, 'message')
    },
    async requestExercise(sectionId: number | null, difficulty: '基础' | '提高' = '基础') {
      if (!this.view) return
      this.error = null
      const r = await api.post<TurnAccepted>(`/conversations/${this.view.id}/exercises`, { section_id: sectionId, difficulty })
      this.follow(r.turn_id, '请给我出一道练习', null, 'request')
    },
    async runCode() {
      if (!this.view || !this.code.trim()) return
      this.run = await api.post<RunOut>(`/conversations/${this.view.id}/run`, { code: this.code })
    },
    /** 开始作答：先把编辑器里原来的代码收好，结束作答时还原（U4-05）；再次打开同一道练习时接着上次的作答。 */
    startExercise(e: ExerciseView) {
      if (this.exercise?.id !== e.id) {
        if (this.exercise) this.exCode[this.exercise.id] = this.code
        else this.ownCode = this.code
        this.exercise = e
        this.result = null
        this.run = null
        this.code = this.exCode[e.id] ?? e.starter_code
      }
      this.openPanel(true)
      this.saveDraft()
    },
    leaveExercise() {
      if (!this.exercise) return
      this.exCode[this.exercise.id] = this.code
      this.code = this.ownCode
      this.exercise = null
      this.result = null
      this.run = null
      this.saveDraft()
    },
    async submit() {
      const e = this.exercise
      if (!e || !this.code.trim() || this.pending) return
      this.error = null
      const r = await api.post<SubmissionAccepted>(`/exercises/${e.id}/submissions`, { code: this.code })
      this.result = r
      const best = e.best
      e.best = { passed: Math.max(best?.passed ?? 0, r.passed), total: r.total, submissions: (best?.submissions ?? 0) + 1 }
      this.follow(r.turn_id, `提交了练习《${e.title}》`, this.code, 'submission')
    },
    /** 选择、填空、简答（N8-01）：在练习卡片里作答，提交后和编程题一样由导师点评。 */
    async submitAnswer(e: ExerciseView, body: { answer?: string; blanks?: string[] }) {
      if (this.pending) return null
      this.error = null
      const r = await api.post<SubmissionAccepted>(`/exercises/${e.id}/submissions`, body)
      const best = e.best
      e.best = { passed: Math.max(best?.passed ?? 0, r.passed), total: r.total, submissions: (best?.submissions ?? 0) + 1 }
      this.follow(r.turn_id, `提交了练习《${e.title}》`, null, 'submission')
      return r
    },
    follow(turn_id: number, text: string, code: string | null, kind: Pending['kind']) {
      this.pending = { turn_id, text, code, stages: ['queued'], attempt: 0, kind, since: Date.now(), sections: [] }
      const h = openStream(`/api/v1/turns/${turn_id}/stream`, {
        types: ['stage', 'final', 'error'],
        terminal: ['final', 'error'],
        onEvent: (e) => {
          const p = this.pending
          if (!p || p.turn_id !== turn_id) return
          if (e.type === 'stage') {
            const d = e.data as { stage: Stage; attempt?: number; sections?: string[] }
            if (!p.stages.includes(d.stage)) p.stages.push(d.stage)
            if (d.attempt) p.attempt = d.attempt
            if (d.sections?.length) p.sections = d.sections
          } else if (e.type === 'final') {
            this.land(e.data as TurnView)
          } else {
            const d = e.data as { code: string; message: string; retryable: boolean }
            this.error = { ...d, text: p.kind === 'message' ? p.text : '', code_attached: p.code, kind: p.kind }
            this.pending = null
          }
        },
      })
      this.closeStream = h.close
    },
    land(t: TurnView) {
      const v = this.view
      this.pending = null
      if (!v) return
      const i = v.turns.findIndex((x) => x.turn_id === t.turn_id)
      if (i >= 0) v.turns[i] = t
      else v.turns.push(t)
      this.suggestions = []
      const row = this.list.find((x) => x.id === v.id)
      if (row) {
        row.n_turns = v.turns.length
        row.last_active_at = t.finished_at || row.last_active_at
        this.list.sort((a, b) => b.last_active_at.localeCompare(a.last_active_at))
      }
      // 首轮之后服务端生成标题：取回对话，更新工具栏与列表
      if (!v.title) {
        api.get<ConversationView>(`/conversations/${v.id}`).then((nv) => {
          if (this.view?.id !== nv.id) return
          v.title = nv.title
          if (row) row.title = nv.title
        }).catch(() => undefined)
      }
    },
    async rename(cid: number, title: string) {
      const v = await api.patch<ConversationView>(`/conversations/${cid}`, { title })
      for (const r of [...this.list, ...this.archived]) if (r.id === cid) r.title = v.title
      if (this.view?.id === cid) this.view.title = v.title
    },
    async archive(cid: number, archived: boolean) {
      await api.patch<ConversationView>(`/conversations/${cid}`, { archived })
      if (archived) {
        const r = this.list.find((x) => x.id === cid)
        this.list = this.list.filter((x) => x.id !== cid)
        if (r) this.archived.unshift(r)
      } else {
        const r = this.archived.find((x) => x.id === cid)
        this.archived = this.archived.filter((x) => x.id !== cid)
        if (r) { this.list.push(r); this.list.sort((a, b) => b.last_active_at.localeCompare(a.last_active_at)) }
      }
    },
    /** 删除对话（N8-03）：服务端一并删除这段对话的数据；本地去掉列表行与草稿，正在看的就停止跟随。 */
    async remove(cid: number) {
      await api.del<void>(`/conversations/${cid}`)
      this.list = this.list.filter((x) => x.id !== cid)
      this.archived = this.archived.filter((x) => x.id !== cid)
      try { localStorage.removeItem(DRAFT_KEY(cid)) } catch { /* 存储不可用时没有草稿 */ }
      if (this.view?.id === cid) {
        this.stop()
        this.error = null
        this.view = null
        this.resetPanel()
      }
    },
    async chunk(id: number): Promise<ChunkOut> {
      if (!this.chunks[id]) this.chunks[id] = await api.get<ChunkOut>(`/chunks/${id}`)
      return this.chunks[id]
    },
    openPanel(v?: boolean) {
      v = v ?? !this.panelOpen
      this.panelOpen = v
      if (v) this.panelEverOpened = true
    },
    setPanelWidth(w: number) {
      this.panelWidth = Math.min(0.6, Math.max(0.32, w))
      try { localStorage.setItem(PANEL_KEY, String(this.panelWidth)) } catch { /* 存储不可用时只在本页生效 */ }
    },
    stop() {
      this.closeStream?.()
      this.closeStream = null
      this.pending = null
    },
  },
})
