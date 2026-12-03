<script setup lang="ts">
// 代码编辑器（ADR-010 Monaco）：夜航配色；Ctrl+Enter 运行，Ctrl+Shift+Enter 附代码发送（DOC-04 6.4）
import 'monaco-editor/esm/vs/basic-languages/python/python.contribution'
import 'monaco-editor/esm/vs/editor/contrib/find/browser/findController'
import * as monaco from 'monaco-editor/esm/vs/editor/editor.api'
import EditorWorker from 'monaco-editor/esm/vs/editor/editor.worker?worker'
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'

const props = defineProps<{ modelValue: string; readonly?: boolean; height?: string }>()
const emit = defineEmits<{ 'update:modelValue': [string]; run: []; send: [] }>()
const el = ref<HTMLDivElement>()
let ed: monaco.editor.IStandaloneCodeEditor | null = null

;(self as unknown as { MonacoEnvironment: unknown }).MonacoEnvironment = { getWorker: () => new EditorWorker() }
monaco.editor.defineTheme('night-voyage', {
  base: 'vs-dark', inherit: true,
  rules: [
    { token: 'keyword', foreground: 'A78BFA' }, { token: 'string', foreground: '86EFAC' }, { token: 'number', foreground: 'FBBF24' },
    { token: 'comment', foreground: '6B7590', fontStyle: 'italic' }, { token: 'identifier', foreground: 'E8EBF4' },
    { token: 'type', foreground: '7DD3FC' }, { token: 'delimiter', foreground: '9AA4BA' },
  ],
  colors: {
    'editor.background': '#060a16', 'editor.foreground': '#E8EBF4', 'editorLineNumber.foreground': '#3c4560',
    'editorLineNumber.activeForeground': '#9AA4BA', 'editor.lineHighlightBackground': '#ffffff08', 'editorCursor.foreground': '#5EEAD4',
    'editor.selectionBackground': '#5EEAD433', 'editorIndentGuide.background1': '#ffffff0d', 'scrollbarSlider.background': '#ffffff14',
    'editorWidget.background': '#111729',
  },
})

onMounted(() => {
  ed = monaco.editor.create(el.value!, {
    value: props.modelValue, language: 'python', theme: 'night-voyage', readOnly: props.readonly,
    fontFamily: "'JetBrains Mono', monospace", fontSize: 14, lineHeight: 24, minimap: { enabled: false },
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
