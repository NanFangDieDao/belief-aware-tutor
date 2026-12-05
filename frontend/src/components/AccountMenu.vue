<script setup lang="ts">
// 账号菜单（DOC-07 4.0 第 5.1 节）：工具栏末端的下拉按钮；Esc 或点击外部关闭，焦点回到按钮。
import { nextTick, onBeforeUnmount, ref } from 'vue'
import { useRouter } from 'vue-router'
import Icon from './Icon.vue'
import { useAuth } from '@/stores/auth'

const auth = useAuth()
const router = useRouter()
const open = ref(false)
const btn = ref<HTMLButtonElement>()
const menu = ref<HTMLElement>()
const ROLE: Record<string, string> = { student: '学生', teacher: '教师' }

function onDoc(e: MouseEvent) { if (!menu.value?.contains(e.target as Node) && !btn.value?.contains(e.target as Node)) close() }
async function toggle() {
  open.value = !open.value
  if (open.value) {
    document.addEventListener('mousedown', onDoc)
    await nextTick()
    menu.value?.querySelector<HTMLElement>('[role="menuitem"]')?.focus()
  } else close()
}
function close(refocus = false) {
  open.value = false
  document.removeEventListener('mousedown', onDoc)
  if (refocus) btn.value?.focus()
}
onBeforeUnmount(() => document.removeEventListener('mousedown', onDoc))
async function logout() {
  close()
  await auth.logout()
  router.push('/login')
}
</script>

<template>
  <div class="acct" @keydown.esc="close(true)">
    <button ref="btn" class="trigger glass" type="button" aria-haspopup="menu" :aria-expanded="open" :aria-label="`账号 ${auth.me?.user.login_name || ''}`" @click="toggle">
      <span class="avatar" aria-hidden="true">{{ (auth.me?.user.login_name || '?').slice(0, 1) }}</span>
      <span class="name num">{{ auth.me?.user.login_name }}</span>
      <Icon name="chevron-down" :size="14" />
    </button>
    <Transition name="menu">
      <div v-if="open" ref="menu" class="menu glass" role="menu" aria-label="账号">
        <div class="head" role="presentation">
          <div class="num strong">{{ auth.me?.user.login_name }}</div>
          <div class="muted">{{ ROLE[auth.role || ''] }} · {{ auth.course?.name }}</div>
        </div>
        <div class="sep" role="separator" />
        <button class="mi" role="menuitem" type="button" @click="logout"><Icon name="logout" :size="16" />退出登录</button>
      </div>
    </Transition>
  </div>
</template>

<style scoped>
.acct { position: relative; }
.trigger { display: inline-flex; align-items: center; gap: 8px; min-height: 38px; padding: 0 10px 0 4px; border-radius: 10px; color: var(--text); font: inherit; font-size: var(--fs-subhead); font-weight: 500; cursor: pointer; background: var(--surface); box-shadow: var(--shadow-sm); transition: background var(--dur-fast), border-color var(--dur-fast); }
@media (hover: hover) { .trigger:hover { border-color: var(--border-strong); } }
.trigger .ico { color: var(--text-muted); transition: transform var(--dur) var(--ease); }
.trigger[aria-expanded='true'] .ico { transform: rotate(180deg); }
/* 头像：紫色淡底 + 紫色字母 */
.avatar { width: 30px; height: 30px; border-radius: 7px; display: grid; place-items: center; background: var(--tint-soft); color: var(--tint); font-weight: 700; font-size: var(--fs-subhead); font-family: var(--font-display); }
.menu { position: absolute; right: 0; top: calc(100% + 8px); min-width: 232px; padding: 4px; border-radius: 12px; z-index: 80; background: var(--surface); box-shadow: var(--shadow-float); transform-origin: top right; }
.head { padding: 10px 12px; font-size: var(--fs-subhead); line-height: 1.45; }
.strong { font-weight: 600; font-size: var(--fs-callout); font-family: var(--font-display); }
.sep { height: 1px; background: var(--divider); margin: 2px 8px 4px; }
.mi { width: 100%; display: flex; align-items: center; gap: 8px; min-height: 38px; padding: 0 12px; border: none; border-radius: 8px; background: transparent; color: var(--text); font: inherit; font-size: var(--fs-subhead); cursor: pointer; text-align: left; transition: background var(--dur-fast), color var(--dur-fast); }
.mi:hover, .mi:focus-visible { background: var(--tint-soft); color: var(--tint); outline: none; }
@media (pointer: coarse) { .mi { min-height: 44px; } .trigger { min-height: 44px; } }
.menu-enter-active { transition: opacity var(--dur) var(--ease), transform var(--dur) var(--ease-out); }
.menu-leave-active { transition: opacity 0.12s var(--ease), transform 0.12s var(--ease); }
.menu-enter-from { opacity: 0; transform: translateY(-4px) scale(0.97); }
.menu-leave-to { opacity: 0; transform: scale(0.98); }
@media (max-width: 560px) { .name { display: none; } }
</style>
