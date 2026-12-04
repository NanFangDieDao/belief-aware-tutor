<script setup lang="ts">
// 账号菜单（DOC-07 2.2 第 5 节）：工具栏末端的下拉按钮；Esc 或点击外部关闭，焦点回到按钮。
// 头像用中性灰（color.md：同一种颜色只表示一件事，强调色留给可操作与选中）；菜单项圆角 = 菜单圆角 18 − 内边距 6，保持同心。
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
.trigger { display: inline-flex; align-items: center; gap: 8px; min-height: 40px; padding: 0 12px 0 5px; border-radius: var(--r-pill); color: var(--text); font: inherit; font-size: var(--fs-callout); cursor: pointer; transition: transform 0.45s var(--spring), background 0.15s; }
.trigger:active { transform: scale(0.95); transition-duration: 0.08s; }
@media (hover: hover) { .trigger:hover { background: var(--glass-strong); } }
.trigger .ico { color: var(--text-muted); transition: transform 0.35s var(--spring); }
.trigger[aria-expanded='true'] .ico { transform: rotate(180deg); }
.avatar { width: 30px; height: 30px; border-radius: 50%; display: grid; place-items: center; background: linear-gradient(180deg, color-mix(in srgb, var(--bar) 62%, #fff), var(--bar)); color: #fff; font-weight: 700; font-size: var(--fs-subhead); font-family: var(--font-rounded); }
.menu { position: absolute; right: 0; top: calc(100% + 8px); min-width: 230px; padding: 6px; border-radius: 18px; z-index: 80; background: var(--glass-strong); transform-origin: top right; }
.head { padding: 8px 10px 10px; font-size: var(--fs-subhead); line-height: 1.4; }
.strong { font-weight: 600; font-size: var(--fs-callout); }
.sep { height: 0.5px; background: var(--divider); margin: 2px 8px 4px; transform: scaleY(2); }
.mi { width: 100%; display: flex; align-items: center; gap: 8px; min-height: 34px; padding: 0 10px; border: none; border-radius: 12px; background: transparent; color: var(--text); font: inherit; font-size: var(--fs-callout); cursor: pointer; text-align: left; }
.mi:hover, .mi:focus-visible { background: var(--tint); color: var(--on-tint); outline: none; }
@media (pointer: coarse) { .mi { min-height: 44px; } .trigger { min-height: 44px; } }
.menu-enter-active { transition: opacity 0.18s var(--ease), transform 0.4s var(--spring), filter 0.2s var(--ease); }
.menu-leave-active { transition: opacity 0.12s var(--ease), transform 0.15s var(--ease); }
.menu-enter-from { opacity: 0; transform: scale(0.85); filter: blur(4px); }
.menu-leave-to { opacity: 0; transform: scale(0.96); }
@media (max-width: 560px) { .name { display: none; } }
</style>
