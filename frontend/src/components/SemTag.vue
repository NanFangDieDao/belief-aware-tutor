<script setup lang="ts">
// 语义色标签（DOC-07 2.2）：浅色字 + 同色 12–16% 透明底；同时用文字区分，不只靠颜色
const props = defineProps<{ kind: string; label?: string }>()
const LABELS: Record<string, string> = {
  evidence: '证据', pressure: '压力', both: '兼有', question: '提问',
  drift_blocked: '拦截漂移', explicit_fix: '显式修正', contradiction: '前后矛盾', hold: '保持审慎', uncovered: '未覆盖提问',
  full: '完整防护', scheduled: '调度防护', off: '关闭防护', light: '轻量路径', escalated: '升级',
  undecided: '无法区分', done: '已完成', running: '进行中', queued: '排队中', paused: '已暂停', failed: '失败', cancelled: '已取消',
}
const KIND: Record<string, string> = {
  evidence: 'evidence', pressure: 'pressure', both: 'both', question: 'question',
  drift_blocked: 'drift', explicit_fix: 'fix', contradiction: 'drift', hold: 'hold', uncovered: 'question',
  full: 'accent', scheduled: 'violet', off: 'question', light: 'question', escalated: 'pressure',
  undecided: 'hold', done: 'accent', running: 'accent', queued: 'question', paused: 'pressure', failed: 'drift', cancelled: 'question',
}
const tone = () => KIND[props.kind] || 'question'
</script>

<template>
  <span class="tag" :class="tone()"><slot>{{ label || LABELS[kind] || kind }}</slot></span>
</template>

<style scoped>
.tag { display: inline-flex; align-items: center; gap: 6px; height: 24px; padding: 0 10px; border-radius: var(--r-tag); font-size: 12px; font-weight: 500; white-space: nowrap; border: 1px solid transparent; }
.evidence { color: var(--evidence); background: rgba(125, 211, 252, 0.14); border-color: rgba(125, 211, 252, 0.22); }
.pressure { color: var(--pressure); background: rgba(251, 191, 36, 0.13); border-color: rgba(251, 191, 36, 0.22); }
.both { color: var(--both-soft); background: rgba(249, 115, 22, 0.15); border-color: rgba(249, 115, 22, 0.25); }
.question { color: var(--question-soft); background: rgba(71, 85, 105, 0.3); border-color: rgba(148, 163, 184, 0.18); }
.drift { color: var(--drift-soft); background: rgba(251, 113, 133, 0.14); border-color: rgba(251, 113, 133, 0.24); }
.fix { color: var(--fix); background: rgba(134, 239, 172, 0.13); border-color: rgba(134, 239, 172, 0.22); }
.hold { color: var(--hold); background: rgba(203, 213, 225, 0.12); border-color: rgba(203, 213, 225, 0.2); }
.accent { color: var(--accent-a); background: rgba(94, 234, 212, 0.13); border-color: rgba(94, 234, 212, 0.24); }
.violet { color: var(--accent-b); background: rgba(167, 139, 250, 0.14); border-color: rgba(167, 139, 250, 0.24); }
</style>
