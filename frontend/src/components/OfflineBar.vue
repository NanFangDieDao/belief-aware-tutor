<script setup lang="ts">
// 断网提示（R16-08）：浏览器报告离线时顶部出现一条赭色小条，恢复后换成“网络已恢复”停留两秒再收起。
import { onBeforeUnmount, onMounted, ref } from 'vue'

const state = ref<'online' | 'offline' | 'back'>(typeof navigator !== 'undefined' && navigator.onLine === false ? 'offline' : 'online')
let timer: ReturnType<typeof setTimeout> | undefined
const off = () => { clearTimeout(timer); state.value = 'offline' }
const on = () => {
  if (state.value !== 'offline') return
  state.value = 'back'
  timer = setTimeout(() => { state.value = 'online' }, 2000)
}
onMounted(() => { window.addEventListener('offline', off); window.addEventListener('online', on) })
onBeforeUnmount(() => { window.removeEventListener('offline', off); window.removeEventListener('online', on); clearTimeout(timer) })
</script>

<template>
  <Transition name="ob">
    <div v-if="state !== 'online'" class="ob" :class="state" role="status" aria-live="polite">
      <span class="dot" aria-hidden="true" />
      {{ state === 'offline' ? '网络已断开，恢复后再继续操作' : '网络已恢复' }}
    </div>
  </Transition>
</template>

<style scoped>
.ob {
  position: fixed; top: 22px; left: 50%; transform: translateX(-50%); z-index: 3000;
  display: inline-flex; align-items: center; gap: 8px; padding: 7px 14px; border-radius: 999px;
  font-size: 13px; font-weight: 500; white-space: nowrap;
  background: var(--ochre-soft); color: var(--ochre-text);
  box-shadow: 0 0 0 1px color-mix(in srgb, var(--ochre) 22%, transparent), var(--shadow-sm);
}
.ob.back { background: var(--surface); color: var(--text); box-shadow: 0 0 0 1px var(--border), var(--shadow-sm); }
.dot { width: 6px; height: 6px; border-radius: 50%; background: var(--ochre); }
.ob.back .dot { background: var(--tint); }
.ob-enter-active, .ob-leave-active { transition: opacity .22s ease, transform .22s cubic-bezier(.2, .8, .2, 1); }
.ob-enter-from, .ob-leave-to { opacity: 0; transform: translate(-50%, -8px); }
@media (prefers-reduced-motion: reduce) { .ob-enter-active, .ob-leave-active { transition: opacity .01ms; } }
</style>
