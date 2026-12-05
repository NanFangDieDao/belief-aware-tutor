<script setup lang="ts">
// 练习卡片（DOC-07 3.0 第 5.3 节）：导师气泡下方的内容卡片。左侧代码图标方块，标题、难度、两行题面，末端着色按钮；
// 作答中显示“作答中”与“继续”；提交后显示通过数（全部通过为 ok 色实心勾，否则为数字）。
import { computed } from 'vue'
import Icon from '@/components/Icon.vue'
import type { ExerciseView } from '@/api/types'

const props = defineProps<{ ex: ExerciseView; active: boolean }>()
defineEmits<{ start: [] }>()
const best = computed(() => props.ex.best)
const allPassed = computed(() => !!best.value && best.value.passed === best.value.total)
</script>

<template>
  <article class="ex surface" :aria-label="`练习：${ex.title}`">
    <span class="tile" aria-hidden="true"><Icon name="code" :size="20" /></span>
    <div class="main">
      <div class="head">
        <h3>{{ ex.title }}</h3>
        <span class="diff" :class="{ hard: ex.difficulty === '提高' }">{{ ex.difficulty }}</span>
      </div>
      <p class="stmt">{{ ex.statement }}</p>
      <div v-if="best" class="score" :class="{ ok: allPassed }">
        <span v-if="allPassed" class="okmark" aria-hidden="true"><Icon name="check" :size="11" /></span>
        <span class="num">{{ allPassed ? '全部通过' : `通过 ${best.passed}/${best.total}` }}</span>
        <span class="dim">· 提交 {{ best.submissions }} 次</span>
      </div>
    </div>
    <div class="end">
      <span v-if="active" class="doing">作答中</span>
      <button v-if="ex.status !== 'closed'" class="btn btn-tinted btn-sm" type="button" @click="$emit('start')">
        {{ active ? '继续' : best ? '再做一次' : '开始作答' }}
      </button>
      <span v-else class="dim">已结束</span>
    </div>
  </article>
</template>

<style scoped>
.ex { position: relative; overflow: hidden; display: flex; gap: 12px; align-items: flex-start; padding: 14px 14px 14px 16px; max-width: 540px; margin-top: 12px; border-radius: var(--r-card); animation: stagger-in 0.4s var(--spring) 0.15s backwards; }
.ex::before { content: ''; position: absolute; left: 0; top: 0; bottom: 0; width: 3px; background: var(--brand-grad); }
.tile { width: 38px; height: 38px; border-radius: 10px; display: grid; place-items: center; flex-shrink: 0; color: var(--tint); background: var(--tint-soft); }
.main { flex: 1; min-width: 0; }
.head { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
h3 { font-size: var(--fs-callout); font-weight: 600; letter-spacing: 0; }
.diff { font-size: var(--fs-caption); font-weight: 600; padding: 1px 8px; border-radius: 6px; color: var(--accent-text); background: color-mix(in srgb, var(--cta) 12%, var(--surface)); }
.diff.hard { color: var(--violet); background: color-mix(in srgb, var(--violet) 14%, transparent); }
.stmt { margin: 4px 0 0; font-size: var(--fs-subhead); color: var(--text-2); display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.score { display: flex; align-items: center; gap: 6px; margin-top: 6px; font-size: var(--fs-footnote); font-weight: 600; color: var(--text-2); }
.score.ok { color: var(--fix); }
.okmark { width: 16px; height: 16px; border-radius: 50%; display: grid; place-items: center; background: var(--fix); color: #fff; }
.end { display: grid; justify-items: end; gap: 6px; align-self: center; }
.doing { font-size: var(--fs-caption); font-weight: 600; color: var(--tint); }
</style>
