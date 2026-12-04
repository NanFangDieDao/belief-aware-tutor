<script setup lang="ts">
// 账号菜单（DOC-07 2.0 第 5 节）：工具栏末端的下拉按钮；Esc 或点击外部关闭，焦点回到按钮
import { nextTick, onBeforeUnmount, ref } from 'vue'
import { useRouter } from 'vue-router'
import Icon from './Icon.vue'
import { useAuth } from '@/stores/auth'

const auth = useAuth()
const router = useRouter()
const open = ref(false)
const btn = ref<HTMLButtonElement>()
const menu = ref<HTMLElement>()
const ROLE: Record<string, string> = { student: '学生', teacher: '教师', admin: '管理员' }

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
    <button ref="btn" class="trigger" type="button" aria-haspopup="menu" :aria-expanded="open" :aria-label="`账号 ${auth.me?.user.login_name || ''}`" @click="toggle">
      <span class="avatar" aria-hidden="true">{{ (auth.me?.user.login_name || '?').slice(0, 1) }}</span>
      <span class="name num">{{ auth.me?.user.login_name }}</span>
      <Icon name="chevron-down" :size="14" />
    </button>
    <Transition name="menu">
      <div v-if="open" ref="menu" class="menu" role="menu" aria-label="账号">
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
.trigger { display: inline-flex; align-items: center; gap: 8px; min-height: var(--ctl-h); padding: 0 10px 0 4px; border-radius: var(--r-pill); border: none; background: transparent; color: var(--text); font: inherit; font-size: var(--fs-callout); cursor: pointer; }
.trigger:hover, .trigger[aria-expanded='true'] { background: var(--fill); }
.trigger .ico { color: var(--text-muted); }
.avatar { width: 28px; height: 28px; border-radius: 50%; display: grid; place-items: center; background: var(--fill-strong); color: var(--text); font-weight: 600; font-size: var(--fs-subhead); }
.menu {
  position: absolute; right: 0; top: calc(100% + 6px); min-width: 220px; padding: 6px; border-radius: 14px; z-index: 80;
  background: var(--surface-raised); backdrop-filter: var(--surface-blur); -webkit-backdrop-filter: var(--surface-blur);
  border: 0.5px solid var(--surface-edge); box-shadow: var(--shadow-float);
}
.head { padding: 6px 10px 8px; font-size: var(--fs-subhead); line-height: 1.4; }
.strong { font-weight: 600; font-size: var(--fs-callout); }
.sep { height: 1px; background: var(--divider); margin: 2px 6px 4px; }
.mi { width: 100%; display: flex; align-items: center; gap: 8px; min-height: 32px; padding: 0 10px; border: none; border-radius: 8px; background: transparent; color: var(--text); font: inherit; font-size: var(--fs-callout); cursor: pointer; text-align: left; }
.mi:hover, .mi:focus-visible { background: var(--tint); color: var(--on-tint); outline: none; }
@media (pointer: coarse) { .mi { min-height: 44px; } }
.menu-enter-active { transition: opacity 0.14s var(--ease), transform 0.14s var(--ease); }
.menu-leave-active { transition: opacity 0.1s; }
.menu-enter-from { opacity: 0; transform: scale(0.96) translateY(-4px); transform-origin: top right; }
.menu-leave-to { opacity: 0; }
@media (max-width: 560px) { .name { display: none; } }
</style>
