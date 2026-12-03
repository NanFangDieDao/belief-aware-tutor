// 学生端当前会话：消息列表与处理状态（DOC-04 6.2、6.4）
import { defineStore } from 'pinia'
import { api } from '@/api/client'
import type { SessionView, TurnAccepted, TurnView } from '@/api/types'
import { openStream } from '@/composables/useEventStream'

export type Stage = 'queued' | 'run_code' | 'checking' | 'rewriting' | 'composing'
export interface Pending { turn_id: number; seq: number; text: string; code: string | null; stages: Stage[]; attempt: number }
export interface TurnErr { code: string; message: string; retryable: boolean; text: string; code_attached: string | null }

export const useSession = defineStore('session', {
  state: () => ({
    view: null as SessionView | null,
    pending: null as Pending | null,
    error: null as TurnErr | null,
    closeStream: null as null | (() => void),
  }),
  actions: {
    async open(sid: number) {
      this.stop()
      this.view = await api.get<SessionView>(`/sessions/${sid}`)
      this.error = null
      const busy = this.view.turns.find((t) => t.status === 'queued' || t.status === 'running')
      if (busy) this.follow(busy.turn_id, busy.seq, busy.student_text, busy.code)
    },
    async send(text: string, code: string | null) {
      if (!this.view) return
      this.error = null
      const r = await api.post<TurnAccepted>(`/sessions/${this.view.id}/turns`, { text, code })
      this.follow(r.turn_id, r.seq, text, code)
    },
    follow(turn_id: number, seq: number, text: string, code: string | null) {
      this.pending = { turn_id, seq, text, code, stages: ['queued'], attempt: 0 }
      const h = openStream(`/api/v1/turns/${turn_id}/stream`, {
        types: ['stage', 'final', 'error'],
        terminal: ['final', 'error'],
        onEvent: (e) => {
          const p = this.pending
          if (!p || p.turn_id !== turn_id) return
          if (e.type === 'stage') {
            const d = e.data as { stage: Stage; attempt?: number }
            if (!p.stages.includes(d.stage)) p.stages.push(d.stage)
            if (d.attempt) p.attempt = d.attempt
          } else if (e.type === 'final') {
            const t = e.data as TurnView
            this.view?.turns.push(t)
            this.pending = null
          } else {
            const d = e.data as { code: string; message: string; retryable: boolean }
            this.error = { ...d, text: p.text, code_attached: p.code }
            this.pending = null
          }
        },
      })
      this.closeStream = h.close
    },
    stop() {
      this.closeStream?.()
      this.closeStream = null
      this.pending = null
    },
  },
})
