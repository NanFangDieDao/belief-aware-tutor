// 练习提交结果的用词：代码题“通过”，选择“答对”，填空“填对”，简答“答到要点”（N8-01）
const VERB: Record<string, string> = { choice: '答对', fill: '填对', short: '答到要点' }
export const passWord = (kind?: string | null): string => (kind && VERB[kind]) || '通过'
