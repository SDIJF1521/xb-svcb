<template>
  <section class="ai-task-log" :class="{ live, failed: phase === 'error' }" :data-locale="locale">
    <div class="ai-task-log-head">
      <span class="ai-task-live-dot" :class="phase" />
      <b>{{ t('任务') }}</b>
      <span class="ai-task-phase">{{ phaseLabel }}</span>
    </div>
    <div ref="listEl" class="ai-task-list">
      <div v-for="task in tasks" :key="task.id" class="ai-task-row" :class="task.status">
        <button
          class="ai-task-row-main"
          :disabled="!task.output"
          :aria-expanded="task.output ? expanded.has(task.id) : undefined"
          @click="task.output && toggleTask(task.id)"
        >
          <span class="ai-task-dot" />
          <span class="ai-task-copy">
            <b>{{ t(task.title) }}</b>
            <small v-if="task.detail">{{ t(task.detail) }}</small>
          </span>
          <el-icon v-if="task.output" class="ai-task-expand" :class="{ open: expanded.has(task.id) }">
            <ArrowDown />
          </el-icon>
        </button>
        <AiMarkdown
          v-if="task.output && expanded.has(task.id) && isMarkdownTask(task)"
          :content="task.output"
          class="ai-task-markdown"
        />
        <pre v-else-if="task.output && expanded.has(task.id)" class="ai-task-output">{{ task.output }}</pre>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { ArrowDown } from '@element-plus/icons-vue'
import type { AiProgressTask } from '@/api'
import { translateUiText, useI18n } from '@/i18n'
import { AiMarkdownAsync as AiMarkdown } from './aiMarkdownAsync'

const props = withDefaults(
  defineProps<{
    tasks: AiProgressTask[]
    phase?: string
    live?: boolean
  }>(),
  { phase: 'done', live: false },
)

const { locale } = useI18n()
const t = (source: string) => translateUiText(source)
const expanded = ref<Set<string>>(new Set())
const listEl = ref<HTMLElement | null>(null)

const phaseLabel = computed(() => {
  if (props.phase === 'waiting') return t('等待选择')
  if (props.phase === 'done') return t('已完成')
  if (props.phase === 'error') return t('失败')
  if (props.phase === 'cancelled') return t('已停止')
  if (props.phase === 'tool') return t('执行中')
  return t('思考中')
})

function expandThinkingTasks() {
  let changed = false
  const next = new Set(expanded.value)
  for (const task of props.tasks) {
    if (task.output && (task.title === '思考' || task.status === 'failed') && !next.has(task.id)) {
      next.add(task.id)
      changed = true
    }
  }
  if (changed) expanded.value = next
}

function isMarkdownTask(task: AiProgressTask) {
  return task.title === '思考' || task.title === '整理回复'
}

function toggleTask(taskId: string) {
  const next = new Set(expanded.value)
  if (next.has(taskId)) next.delete(taskId)
  else next.add(taskId)
  expanded.value = next
}

function scrollLatest() {
  if (!props.live) return
  void nextTick(() => {
    if (listEl.value) listEl.value.scrollTop = listEl.value.scrollHeight
  })
}

watch(
  () => props.tasks,
  () => {
    expandThinkingTasks()
    scrollLatest()
  },
  { deep: true },
)

watch(locale, () => {
  expandThinkingTasks()
})

onMounted(() => {
  expandThinkingTasks()
  scrollLatest()
})
</script>

<style scoped>
.ai-task-log {
  display: grid;
  gap: 2px;
  width: 100%;
  min-width: 0;
  padding: 8px 10px;
  border: 1px solid var(--xb-border);
  border-radius: 10px;
  background: rgba(var(--xb-fill-rgb), 0.035);
}
.ai-task-log.failed {
  border-color: color-mix(in srgb, var(--el-color-danger) 35%, var(--xb-border));
}
.ai-task-log-head {
  display: flex;
  align-items: center;
  gap: 7px;
  color: var(--xb-text);
  font-size: 11px;
}
.ai-task-log-head b {
  font-size: 11px;
  font-weight: 800;
}
.ai-task-phase {
  margin-left: auto;
  color: var(--xb-muted);
  font-size: 10px;
}
.ai-task-live-dot {
  width: 7px;
  height: 7px;
  flex: 0 0 7px;
  border-radius: 50%;
  background: var(--xb-primary);
  box-shadow: 0 0 0 0 rgba(var(--xb-primary-rgb), 0.4);
  animation: ai-task-pulse 1.4s ease-out infinite;
}
.ai-task-live-dot.done {
  background: var(--xb-success);
  animation: none;
}
.ai-task-live-dot.error {
  background: var(--el-color-danger);
  animation: none;
}
.ai-task-live-dot.waiting {
  background: var(--el-color-warning);
}
.ai-task-live-dot.cancelled {
  background: var(--xb-muted);
  animation: none;
}
.ai-task-list {
  display: grid;
  gap: 5px;
  max-height: 190px;
  overflow-y: auto;
  scrollbar-width: thin;
  scrollbar-color: rgba(var(--xb-primary-rgb), 0.38) transparent;
}
.ai-task-row {
  display: grid;
  gap: 3px;
  min-width: 0;
}
.ai-task-row-main {
  display: flex;
  align-items: flex-start;
  gap: 7px;
  width: 100%;
  min-width: 0;
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--xb-text);
  font: inherit;
  text-align: left;
  cursor: pointer;
}
.ai-task-row-main:disabled {
  cursor: default;
}
.ai-task-dot {
  width: 6px;
  height: 6px;
  flex: 0 0 6px;
  margin-top: 5px;
  border: 1px solid var(--xb-border);
  border-radius: 50%;
  background: transparent;
}
.ai-task-row.running .ai-task-dot {
  border-color: var(--xb-primary);
  background: var(--xb-primary);
  box-shadow: 0 0 0 3px rgba(var(--xb-primary-rgb), 0.12);
}
.ai-task-row.done .ai-task-dot {
  border-color: var(--xb-success);
  background: var(--xb-success);
}
.ai-task-row.failed .ai-task-dot {
  border-color: var(--el-color-danger);
  background: var(--el-color-danger);
}
.ai-task-copy {
  display: grid;
  gap: 1px;
  min-width: 0;
}
.ai-task-copy b {
  overflow: hidden;
  color: var(--xb-text);
  font-size: 10.5px;
  font-weight: 650;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.ai-task-copy small {
  display: -webkit-box;
  overflow: hidden;
  color: var(--xb-muted);
  font-size: 9.5px;
  line-height: 1.35;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}
.ai-task-expand {
  flex: 0 0 auto;
  margin-top: 2px;
  margin-left: auto;
  color: var(--xb-muted);
  transition: transform 0.2s ease;
}
.ai-task-expand.open {
  transform: rotate(180deg);
}
.ai-task-markdown {
  margin: 1px 0 2px 13px;
  font-size: 10px;
}
.ai-task-output {
  max-height: 180px;
  margin: 1px 0 2px 13px;
  padding: 6px 8px;
  overflow: auto;
  border: 1px solid var(--xb-border);
  border-radius: 6px;
  background: rgba(var(--xb-fill-rgb), 0.035);
  color: var(--xb-muted);
  font-family: ui-monospace, 'SFMono-Regular', Menlo, monospace;
  font-size: 9px;
  line-height: 1.45;
  white-space: pre-wrap;
  word-break: break-word;
}
@keyframes ai-task-pulse {
  0% { box-shadow: 0 0 0 0 rgba(var(--xb-primary-rgb), 0.38); }
  70% { box-shadow: 0 0 0 5px rgba(var(--xb-primary-rgb), 0); }
  100% { box-shadow: 0 0 0 0 rgba(var(--xb-primary-rgb), 0); }
}
@media (prefers-reduced-motion: reduce) {
  .ai-task-live-dot {
    animation: none;
  }
}
</style>
