// 练习结果的用词（N8-01、R8-11、R16-01）：选择题“答对了/没选对”，判断题“判对了/判错了”，单空填空“填对了/没填对”，
// 多空填空“填对 x/y”，简答“答到要点 x/y”，代码题“通过 x/y”。与后端 practice.result_text 一致。
const VERB: Record<string, string> = { fill: '填对', short: '答到要点' }

export interface ResultWord { word: string; frac: string | null; ok: boolean }

export const resultWord = (kind: string | null | undefined, passed: number, total: number): ResultWord => {
  const ok = passed >= total
  if (kind === 'choice') return { word: ok ? '答对了' : '没选对', frac: null, ok }
  if (kind === 'judge') return { word: ok ? '判对了' : '判错了', frac: null, ok }
  if (kind === 'fill' && total <= 1) return { word: ok ? '填对了' : '没填对', frac: null, ok }
  return { word: (kind && VERB[kind]) || '通过', frac: `${passed}/${total}`, ok }
}

// 卡片摘要：多项全部对时写“全部答对”，否则同 resultWord
export const resultLabel = (kind: string | null | undefined, passed: number, total: number): string => {
  const r = resultWord(kind, passed, total)
  if (!r.frac) return r.word
  return r.ok ? '全部答对' : `${r.word} ${r.frac}`
}
