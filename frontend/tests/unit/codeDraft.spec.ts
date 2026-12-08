// 作答练习不覆盖自己的代码、编辑器草稿按对话保存（U4-05）
import { beforeEach, describe, expect, it } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import type { ConversationView, ExerciseView } from '@/api/types'
import { useConversation } from '@/stores/conversation'

const ex = (id: number, starter: string) => ({ id, title: `练习${id}`, statement: '', starter_code: starter, difficulty: '基础', status: 'ready', best: null }) as unknown as ExerciseView
const view = (id: number, exs: ExerciseView[] = []) =>
  ({ id, course_id: 1, title: null, turns: exs.map((e, i) => ({ turn_id: i + 1, exercise: e })) }) as unknown as ConversationView

beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
})

describe('代码面板', () => {
  it('开始作答先收好自己的代码，结束作答还原；再次作答接着上次', () => {
    const cv = useConversation()
    cv.view = view(1)
    cv.code = 'my = 1'
    cv.startExercise(ex(7, 'def f(): pass'))
    expect(cv.code).toBe('def f(): pass')
    cv.code = 'def f(): return 1'
    cv.leaveExercise()
    expect(cv.code).toBe('my = 1')
    expect(cv.exercise).toBeNull()
    cv.startExercise(ex(7, 'def f(): pass'))
    expect(cv.code).toBe('def f(): return 1')
  })

  it('换到另一道练习时保留前一道的作答', () => {
    const cv = useConversation()
    cv.view = view(1)
    cv.code = 'mine'
    cv.startExercise(ex(1, 'a'))
    cv.code = 'a-done'
    cv.startExercise(ex(2, 'b'))
    cv.leaveExercise()
    expect(cv.code).toBe('mine')
    cv.startExercise(ex(1, 'a'))
    expect(cv.code).toBe('a-done')
  })

  it('草稿按对话存在本机，重新打开时恢复正在作答的练习', () => {
    const e = ex(3, 'starter')
    let cv = useConversation()
    cv.view = view(5, [e])
    cv.code = 'mine'
    cv.startExercise(e)
    cv.code = 'answer'
    cv.saveDraft()
    setActivePinia(createPinia())
    cv = useConversation()
    cv.view = view(5, [e])
    cv.loadDraft(5)
    expect(cv.code).toBe('answer')
    expect(cv.exercise?.id).toBe(3)
    cv.leaveExercise()
    expect(cv.code).toBe('mine')
  })

  it('没有草稿或存储损坏时不报错', () => {
    localStorage.setItem('bat.draft.9', '{坏的')
    const cv = useConversation()
    cv.view = view(9)
    cv.code = 'keep'
    cv.loadDraft(9)
    expect(cv.code).toBe('keep')
  })
})
