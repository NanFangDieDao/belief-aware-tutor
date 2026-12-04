<script setup lang="ts">
// 代码编辑器（ADR-010 Monaco）：浅色与深色两套配色；Ctrl+Enter 运行，Ctrl+Shift+Enter 附代码发送（DOC-04 6.4）
import 'monaco-editor/esm/vs/basic-languages/python/python.contribution'
import 'monaco-editor/esm/vs/editor/contrib/find/browser/findController'
import * as monaco from 'monaco-editor/esm/vs/editor/editor.api'
import EditorWorker from 'monaco-editor/esm/vs/editor/editor.worker?worker'
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { scheme } from '@/composables/useTheme'

const props = defineProps<{ modelValue: string; readonly?: boolean; height?: string }>()
const emit = defineEmits<{ 'update:modelValue': [string]; run: []; send: [] }>()
const el = ref<HTMLDivElement>()
let ed: monaco.editor.IStandaloneCodeEditor | null = null

;(self as unknown as { MonacoEnvironment: unknown }).MonacoEnvironment = { getWorker: () => new EditorWorker() }
// 两套主题随系统外观切换（DOC-07 2.0 第 9 节）；关键字、字符串、数字取语义色
const RULES = (d: boolean) => [
  { token: 'keyword', foreground: d ? 'C4B5FD' : '7C3AED' }, { token: 'string', foreground: d ? '86EFAC' : '137A3B' },
  { token: 'number', foreground: d ? 'FBBF24' : 'A15C07' }, { token: 'comment', foreground: d ? '76767C' : '86868B', fontStyle: 'italic' },
  { token: 'identifier', foreground: d ? 'F5F5F7' : '1D1D1F' }, { token: 'type', foreground: d ? '7DD3FC' : '0369A1' },
  { token: 'delimiter', foreground: d ? '98989D' : '6E6E73' },
]
monaco.editor.defineTheme('bat-light', {
  base: 'vs', inherit: true, rules: RULES(false),
  colors: {
    'editor.background': '#F7F7F9', 'editor.foreground': '#1D1D1F', 'editorLineNumber.foreground': '#C7C7CC',
    'editorLineNumber.activeForeground': '#6E6E73', 'editor.lineHighlightBackground': '#0000000A', 'editor.lineHighlightBorder': '#00000000',
    'editorCursor.foreground': '#0F766E', 'editor.selectionBackground': '#0F766E2E', 'editorIndentGuide.background1': '#0000000F',
    'scrollbarSlider.background': '#00000014', 'editorWidget.background': '#FFFFFF',
  },
})
monaco.editor.defineTheme('bat-dark', {
  base: 'vs-dark', inherit: true, rules: RULES(true),
  colors: {
    'editor.background': '#111216', 'editor.foreground': '#F5F5F7', 'editorLineNumber.foreground': '#48484E',
    'editorLineNumber.activeForeground': '#98989D', 'editor.lineHighlightBackground': '#FFFFFF08', 'editor.lineHighlightBorder': '#00000000',
    'editorCursor.foreground': '#5EEAD4', 'editor.selectionBackground': '#5EEAD433', 'editorIndentGuide.background1': '#FFFFFF0D',
    'scrollbarSlider.background': '#FFFFFF14', 'editorWidget.background': '#24252B',
  },
})
const themeName = () => (scheme.value === 'dark' ? 'bat-dark' : 'bat-light')
watch(scheme, () => monaco.editor.setTheme(themeName()))

onMounted(() => {
  ed = monaco.editor.create(el.value!, {
    value: props.modelValue, language: 'python', theme: themeName(), readOnly: props.readonly,
    fontFamily: "ui-monospace, 'SF Mono', 'JetBrains Mono', Menlo, monospace", fontSize: 14, lineHeight: 24, minimap: { enabled: false },
    scrollBeyondLastLine: false, automaticLayout: true, padding: { top: 14, bottom: 14 }, tabSize: 4,
    renderLineHighlight: 'line', smoothScrolling: true, cursorSmoothCaretAnimation: 'on', roundedSelection: true,
    ariaLabel: '代码编辑器，Ctrl+Enter 运行，Ctrl+Shift+Enter 附代码发送',
  })
  ed.onDidChangeModelContent(() => emit('update:modelValue', ed!.getValue()))
  ed.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.Enter, () => emit('run'))
  ed.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyMod.Shift | monaco.KeyCode.Enter, () => emit('send'))
})
watch(() => props.modelValue, (v) => { if (ed && v !== ed.getValue()) ed.setValue(v) })
onBeforeUnmount(() => ed?.dispose())
</script>

<template>
  <div ref="el" class="editor" :style="{ height: height || '100%' }" />
</template>

<style scoped>
.editor { width: 100%; min-height: 240px; border-radius: var(--r-card); overflow: hidden; }
</style>
