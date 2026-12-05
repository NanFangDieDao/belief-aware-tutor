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
// 单一主题（DOC-07 5.0 第 9 节）：关键字墨蓝、字符串松绿、数字赭石、注释冷灰，与界面同一套颜色
monaco.editor.defineTheme('bat', {
  base: 'vs', inherit: true,
  rules: [
    { token: 'keyword', foreground: '1F3A93', fontStyle: 'bold' }, { token: 'string', foreground: '1E6B46' },
    { token: 'number', foreground: '9A4A0C' }, { token: 'comment', foreground: '6E788C', fontStyle: 'italic' },
    { token: 'identifier', foreground: '111A2E' }, { token: 'type', foreground: '1D5F8F' },
    { token: 'delimiter', foreground: '5A6579' },
  ],
  colors: {
    'editor.background': '#F3F5F9', 'editor.foreground': '#111A2E', 'editorLineNumber.foreground': '#A9B1BF',
    'editorLineNumber.activeForeground': '#1F3A93', 'editor.lineHighlightBackground': '#1F3A930A', 'editor.lineHighlightBorder': '#00000000',
    'editorCursor.foreground': '#1F3A93', 'editor.selectionBackground': '#1F3A9326', 'editorIndentGuide.background1': '#111A2E12',
    'scrollbarSlider.background': '#111A2E18', 'editorWidget.background': '#FBFCFD',
  },
})

onMounted(() => {
  ed = monaco.editor.create(el.value!, {
    value: props.modelValue, language: 'python', theme: 'bat', readOnly: props.readonly,
    fontFamily: "'SF Mono', ui-monospace, 'JetBrains Mono', Menlo, monospace", fontSize: 14, lineHeight: 24, minimap: { enabled: false },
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
