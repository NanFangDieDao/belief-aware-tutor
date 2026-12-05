<script setup lang="ts">
// 代码编辑器（ADR-010 Monaco）：单一配色；Ctrl+Enter 运行，Ctrl+Shift+Enter 附代码发送（DOC-04 6.4）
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
// 单一主题（DOC-07 4.0 第 9 节）：关键字紫、字符串绿、数字琥珀、类型蓝，与界面同一套颜色
monaco.editor.defineTheme('bat', {
  base: 'vs', inherit: true,
  rules: [
    { token: 'keyword', foreground: '7C3AED' }, { token: 'string', foreground: '137036' },
    { token: 'number', foreground: 'A34A06' }, { token: 'comment', foreground: '7D8599', fontStyle: 'italic' },
    { token: 'identifier', foreground: '1E1B4B' }, { token: 'type', foreground: '0369A1' },
    { token: 'delimiter', foreground: '5F6B7E' },
  ],
  colors: {
    'editor.background': '#F7F6FD', 'editor.foreground': '#1E1B4B', 'editorLineNumber.foreground': '#B9B3D9',
    'editorLineNumber.activeForeground': '#7C3AED', 'editor.lineHighlightBackground': '#7C3AED0A', 'editor.lineHighlightBorder': '#00000000',
    'editorCursor.foreground': '#7C3AED', 'editor.selectionBackground': '#7C3AED2B', 'editorIndentGuide.background1': '#1E1B4B12',
    'scrollbarSlider.background': '#1E1B4B18', 'editorWidget.background': '#FFFFFF',
  },
})

onMounted(() => {
  ed = monaco.editor.create(el.value!, {
    value: props.modelValue, language: 'python', theme: 'bat', readOnly: props.readonly,
    fontFamily: "'JetBrains Mono', ui-monospace, 'SF Mono', Menlo, monospace", fontSize: 14, lineHeight: 24, minimap: { enabled: false },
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
