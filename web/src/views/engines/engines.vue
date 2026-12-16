<template>
  <div class="engine-manager">
    <header class="engine-head glass">
      <div class="engine-head-copy">
        <p class="eyebrow">// ENGINE MANAGER</p>
        <h1>{{ translateUiText('引擎管理') }}</h1>
        <p class="head-desc">
          {{ translateUiText('选择需要使用的歌声转换引擎。软件只为选中的转换引擎检测运行环境；UVR / PyMSS / AI 歌声增强保持原安装方式。') }}
        </p>
        <p class="stack-line">
          <span class="stack-chip">{{ stackLabel }} · {{ layoutLabel }}</span>
          <span>{{ translateUiText('新安装的引擎依赖会按当前安装版本匹配') }}</span>
        </p>
      </div>
      <div class="engine-summary">
        <div class="summary-num">{{ selectedCount }} / {{ components.length }}</div>
        <div class="summary-label">{{ translateUiText('已选择组件') }}</div>
        <el-button round class="ghost-btn" :loading="loading" @click="load">
          <el-icon class="el-icon--left"><RefreshRight /></el-icon>{{ translateUiText('重新检测') }}
        </el-button>
      </div>
    </header>

    <div class="layout-note glass">
      <el-icon><InfoFilled /></el-icon>
      <span>
        {{ translateUiText('引擎管理只控制 So-VITS-SVC / RVC / SeedVC / DDSP-SVC；取消选择会移除该引擎的源码和权重，重新勾选时从魔搭仓库下载。UVR、PyMSS 与 AI 歌声增强继续按安装包原有方式保留；共享运行环境只要仍被已选引擎或这些组件使用就不会释放。') }}
        {{ translateUiText('未选中的转换引擎不再参与首页环境检测，模型库中的模型仍保留。') }}
        <span v-if="packageRepo" class="repo-line">
          {{ translateUiText('引擎文件和离线依赖来自魔搭仓库') }}：
          <a :href="packageUrl" target="_blank" rel="noopener noreferrer">{{ packageRepo }}</a>
        </span>
        {{ translateUiText('首次启用 RVC / SeedVC / DDSP 时会从该仓库下载引擎文件；共享运行环境缺失时会下载当前硬件栈的离线依赖并重新配置。') }}
      </span>
    </div>

    <section
      v-for="section in sections"
      :key="section.kind"
      class="engine-section"
    >
      <div class="section-head">
        <div>
          <h2>{{ translateUiText(section.title) }}</h2>
          <p>{{ translateUiText(section.desc) }}</p>
        </div>
        <el-button
          v-if="section.kind === 'conversion'"
          text
          class="section-link"
          @click="toggleSection(section.kind)"
        >
          {{ sectionAllSelected(section.kind) ? translateUiText('全部取消') : translateUiText('全部选择') }}
        </el-button>
      </div>

      <div class="engine-list">
        <div
          v-for="item in section.items"
          :key="item.id"
          class="engine-card glass"
          :class="{
            selected: draft.has(item.id),
            disabled: !draft.has(item.id),
            'is-missing': item.selected && item.state === 'missing',
          }"
          @click="!busy && toggle(item.id, !draft.has(item.id))"
        >
          <div class="engine-check" @click.stop>
            <el-checkbox
              :model-value="draft.has(item.id)"
              :disabled="busy"
              @change="(value: unknown) => toggle(item.id, Boolean(value))"
            />
          </div>
          <div class="engine-main">
            <div class="engine-title-row">
              <span class="engine-name">{{ translateUiText(item.name) }}</span>
              <span class="engine-state" :class="stateClass(item)">
                <span class="state-dot"></span>{{ stateText(item) }}
              </span>
            </div>
            <p class="engine-desc">{{ translateUiText(item.description) }}</p>
            <div class="engine-meta">
              <span v-if="item.framework" class="meta-chip">{{ frameworkLabel(item.framework) }}</span>
              <span v-if="sharedNote(item)" class="meta-chip shared">
                <el-icon><Link /></el-icon>{{ sharedNote(item) }}
              </span>
              <span v-if="runtimeSize(item)" class="meta-chip size">{{ runtimeSize(item) }}</span>
            </div>
          </div>
          <div class="engine-side">
            <el-icon class="engine-icon"><Cpu /></el-icon>
          </div>
        </div>
      </div>
    </section>

    <section v-if="runtimeGroups.length" class="engine-section">
      <div class="section-head">
        <div>
          <h2>{{ translateUiText('运行环境') }}</h2>
          <p>{{ translateUiText('这些目录按共享组管理；仍被 UVR / PyMSS / AI 歌声增强使用的环境不会被释放。') }}</p>
        </div>
      </div>
      <div class="runtime-list glass">
        <div v-for="group in runtimeGroups" :key="group.path" class="runtime-row">
          <div class="runtime-main">
            <el-icon><FolderOpened /></el-icon>
            <div class="runtime-copy">
              <code :title="group.path">{{ group.path }}</code>
              <span class="runtime-components">{{ group.componentNames.join(' · ') }}</span>
            </div>
          </div>
          <div class="runtime-meta">
            <span v-if="group.unmanaged_users.length" class="meta-chip shared">
              {{ translateUiText('还被其他组件使用') }}: {{ group.unmanagedNames.join(' · ') }}
            </span>
            <span v-else-if="group.components.length > 1" class="meta-chip shared">
              {{ translateUiText('共享环境') }}
            </span>
            <span class="size-text">{{ formatBytes(group.size_bytes) }}</span>
          </div>
        </div>
      </div>
    </section>

    <section v-if="job" class="job-panel glass" :class="job.status">
      <div class="job-head">
        <div class="job-title">
          <el-icon v-if="job.status === 'running'" class="is-loading"><Loading /></el-icon>
          <el-icon v-else-if="job.status === 'done'"><CircleCheckFilled /></el-icon>
          <el-icon v-else><WarningFilled /></el-icon>
          <span>{{ translateEngineJobMessage(job.message) }}</span>
        </div>
        <span class="job-percent">{{ job.percent }}%</span>
      </div>
      <el-progress
        :percentage="job.percent"
        :stroke-width="8"
        :show-text="false"
        :status="job.status === 'failed' ? 'exception' : job.status === 'done' ? 'success' : undefined"
      />
      <p v-if="job.error" class="job-error">{{ translateUiText(job.error) }}</p>
      <div v-if="job.results.length" class="job-results">
        <div v-for="(result, index) in job.results" :key="index" class="job-result">
          <span class="result-dot" :class="result.ok ? 'ok' : 'fail'"></span>
          <span>{{ resultLabel(result) }}：{{ translateUiText(result.message) }}</span>
        </div>
      </div>
    </section>

    <footer class="engine-footer glass">
      <div class="footer-copy">
        <strong>{{ translateUiText('已选择') }} {{ selectedCount }} {{ translateUiText('个组件') }}</strong>
        <span v-if="changed">{{ translateUiText('有待应用的更改') }}</span>
        <span v-else>{{ translateUiText('当前已是应用后的状态') }}</span>
      </div>
      <div class="footer-actions">
        <el-button round class="ghost-btn" :disabled="busy || !changed" @click="resetDraft">
          {{ translateUiText('放弃更改') }}
        </el-button>
        <el-button
          round
          class="cta-btn"
          :loading="busy"
          :disabled="busy || !changed"
          @click="apply"
        >
          <el-icon v-if="!busy" class="el-icon--left"><Check /></el-icon>
          {{ translateUiText('应用更改') }}
        </el-button>
      </div>
    </footer>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import {
  Check, CircleCheckFilled, Cpu, FolderOpened, InfoFilled, Link, Loading, RefreshRight, WarningFilled,
} from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api } from '@/api'
import type {
  EngineComponentKind, EngineComponentStatus, EngineManagerJob, EngineManagerStatus,
  EngineManagerJobResult,
} from '@/api'
import { useSystemStore } from '@/stores/system'
import { translateUiText } from '@/i18n'

defineOptions({ name: 'EngineManager' })

const systemStore = useSystemStore()

const status = ref<EngineManagerStatus | null>(null)
const loading = ref(false)
const draft = ref<Set<string>>(new Set())
const job = ref<EngineManagerJob | null>(null)
let pollTimer: ReturnType<typeof window.setInterval> | null = null

const stackLabels: Record<string, string> = {
  cpu: 'CPU',
  directml: 'DirectML',
  rocm10: 'ROCm 10',
  cu126: 'CUDA 12.6',
  cu128: 'CUDA 12.8',
}
const stackLabel = computed(() => stackLabels[status.value?.stack || ''] || translateUiText('自动检测'))
const layoutLabel = computed(() => (status.value?.layout === 'isolated'
  ? translateUiText('独立环境')
  : translateUiText('共享环境')))
const packageRepo = computed(() => status.value?.package_repository || '')
const packageUrl = computed(() => (packageRepo.value
  ? `https://www.modelscope.cn/models/${packageRepo.value}`
  : ''))

const components = computed<EngineComponentStatus[]>(() => status.value?.components || [])
const runtimeGroups = computed(() => (status.value?.runtime_groups || []).map((group) => ({
  ...group,
  componentNames: group.components.map((id) => nameOf(id)),
  unmanagedNames: group.unmanaged_users.map((id) => nameOf(id)),
})))
const selectedCount = computed(() => draft.value.size)
const busy = computed(() => job.value?.status === 'running')
const hasDetachedPayload = computed(() => components.value.some(
  (item) => item.payload_present && !draft.value.has(item.id),
))
const changed = computed(() => {
  if (hasDetachedPayload.value) return true
  const applied = new Set(status.value?.selected || [])
  if (applied.size !== draft.value.size) return true
  for (const id of draft.value) if (!applied.has(id)) return true
  return false
})

const sections = computed(() => {
  const definitions: Array<{ kind: EngineComponentKind; title: string; desc: string }> = [
    { kind: 'conversion', title: '歌声转换引擎', desc: '用于加载声音模型并执行推理；至少保留一个才能生成翻唱。' },
  ]
  return definitions
    .map((definition) => ({
      ...definition,
      items: components.value.filter((item) => item.kind === definition.kind),
    }))
    .filter((section) => section.items.length)
})

const frameworkLabels: Record<string, string> = {
  'so-vits-svc': 'So-VITS-SVC',
  rvc: 'RVC',
  'seed-vc': 'SeedVC',
  'ddsp-svc': 'DDSP-SVC',
}

// These components are not selectable in Engine Manager, but may still pin a
// shared runtime environment and are shown in the runtime group list.
const externalComponentLabels: Record<string, string> = {
  uvr: 'UVR',
  pymss: 'PyMSS',
  vocal: 'AI Vocal Enhancement',
  hub: 'Model Hub',
  plugins: 'Plugins',
  'rvc-directml': 'RVC DirectML',
}

function frameworkLabel(framework: string): string {
  return frameworkLabels[framework] || framework
}

function nameOf(id: string): string {
  return components.value.find((item) => item.id === id)?.name || externalComponentLabels[id] || id
}

function toggle(id: string, checked: boolean) {
  const next = new Set(draft.value)
  if (checked) next.add(id)
  else next.delete(id)
  draft.value = next
}

function toggleSection(kind: EngineComponentKind) {
  const ids = components.value.filter((item) => item.kind === kind).map((item) => item.id)
  const allSelected = ids.every((id) => draft.value.has(id))
  const next = new Set(draft.value)
  for (const id of ids) {
    if (allSelected) next.delete(id)
    else next.add(id)
  }
  draft.value = next
}

function sectionAllSelected(kind: EngineComponentKind): boolean {
  const ids = components.value.filter((item) => item.kind === kind).map((item) => item.id)
  return ids.length > 0 && ids.every((id) => draft.value.has(id))
}

function stateClass(item: EngineComponentStatus): string {
  if (item.installed && item.selected) return 'ok'
  if (item.installed && !item.selected) return 'muted'
  if (!item.installed && item.selected) return 'warn'
  return 'off'
}

function stateText(item: EngineComponentStatus): string {
  if (item.state === 'installed') return translateUiText('已安装并启用')
  if (item.state === 'disabled') return translateUiText('已停用（引擎文件待清理）')
  if (item.state === 'missing') return translateUiText('未安装')
  return translateUiText('未安装')
}

function sharedNote(item: EngineComponentStatus): string {
  if (!item.shared_with?.length) return ''
  const names = item.shared_with.map(nameOf).join(' / ')
  return `${translateUiText('共享运行环境')}: ${names}`
}

function runtimeSize(item: EngineComponentStatus): string {
  const group = item.runtime_groups?.find((entry) => entry.components.includes(item.id))
  if (!group) return ''
  return `${translateUiText('运行环境')} ${formatBytes(group.size_bytes)}`
}

function formatBytes(value: number | undefined): string {
  const bytes = Number(value || 0)
  if (!bytes) return ''
  if (bytes >= 1024 ** 3) return `${(bytes / 1024 ** 3).toFixed(1)} GB`
  if (bytes >= 1024 ** 2) return `${(bytes / 1024 ** 2).toFixed(0)} MB`
  return `${bytes} B`
}

function resultLabel(result: EngineManagerJobResult): string {
  if (!result.component) return translateUiText('运行环境')
  const name = nameOf(result.component)
  const action = result.action === 'install'
    ? translateUiText('安装')
    : result.action === 'uninstall'
      ? translateUiText('移除')
      : translateUiText('清理')
  return `${action} ${name}`
}

function translateEngineJobMessage(message: string): string {
  if (!message) return ''
  // Job text often combines a phase label and a nested progress label, e.g.
  // “安装 So-VITS-SVC：安装运行环境：准备安装 svc 的运行环境…”. Translate each
  // segment so both the phase and the progress message are localized.
  return message
    .split('：')
    .map((part) => translateUiText(part))
    .join('：')
}

function resetDraft() {
  draft.value = new Set(status.value?.selected || [])
}

function stopPoll() {
  if (pollTimer) {
    window.clearInterval(pollTimer)
    pollTimer = null
  }
}

async function load() {
  loading.value = true
  try {
    const result = await api.getEngineManagerStatus()
    status.value = result
    if (!job.value || job.value.status !== 'running') {
      draft.value = new Set(result.selected || [])
      job.value = result.job || null
    }
    if (result.job?.status === 'running') {
      job.value = result.job
      startPoll()
    }
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : translateUiText('读取引擎状态失败'))
  } finally {
    loading.value = false
  }
}

function startPoll() {
  stopPoll()
  pollTimer = window.setInterval(async () => {
    if (!job.value) {
      stopPoll()
      return
    }
    try {
      const next = await api.getEngineManagerJob(job.value.id)
      if (next) {
        job.value = next
        if (next.status !== 'running') {
          stopPoll()
          if (next.status === 'done') {
            ElMessage.success(translateUiText('引擎更改完成'))
            await Promise.all([load(), systemStore.load()])
          } else {
            ElMessage.error(next.error || translateUiText('引擎更改失败'))
            await Promise.all([load(), systemStore.load()])
          }
        }
      }
    } catch {
      /* 轮询偶发失败下一次继续 */
    }
  }, 1000)
}

async function apply() {
  const selected = [...draft.value]
  const current = new Set(status.value?.selected || [])
  const removing = [...current].filter((id) => !draft.value.has(id))
  const adding = selected.filter((id) => !current.has(id))
  if (!removing.length && !adding.length) return
  try {
    const lines: string[] = []
    if (adding.length) lines.push(`${translateUiText('将安装')}: ${adding.map(nameOf).join('、')}`)
    if (removing.length) lines.push(`${translateUiText('将停用')}: ${removing.map(nameOf).join('、')}`)
    lines.push(translateUiText('共享运行环境只有在其组件全部停用后才会释放。继续吗？'))
    await ElMessageBox.confirm(lines.join('\n'), translateUiText('应用引擎更改'), {
      confirmButtonText: translateUiText('开始'),
      cancelButtonText: translateUiText('取消'),
      type: 'warning',
    })
  } catch {
    return
  }
  try {
    const result = await api.applyEngineSelection(selected)
    if (!result.ok || !result.job) {
      ElMessage.error(result.error || translateUiText('无法开始引擎更改'))
      return
    }
    job.value = result.job
    status.value = { ...(status.value as EngineManagerStatus), selected }
    if (result.job.status === 'running') startPoll()
    else await Promise.all([load(), systemStore.load()])
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : translateUiText('应用引擎更改失败'))
  }
}

onMounted(() => {
  void load()
})

onUnmounted(() => {
  stopPoll()
})
</script>

<style scoped>
.engine-manager {
  max-width: var(--xb-page-max, 1320px);
  margin: 0 auto;
  padding: 28px var(--xb-page-gutter, 24px) 90px;
}
.glass {
  background: var(--xb-panel);
  border: 1px solid var(--xb-border);
}
.engine-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 24px;
  padding: 28px 30px;
  border-radius: 12px;
  box-shadow: 0 0 40px rgba(var(--xb-primary-rgb), 0.06);
}
.eyebrow {
  margin: 0 0 8px;
  color: var(--xb-primary);
  font-family: ui-monospace, 'SFMono-Regular', Menlo, monospace;
  font-size: 13px;
}
.engine-head h1 { margin: 0 0 10px; font-size: 30px; font-weight: 800; }
.head-desc { margin: 0; max-width: 760px; color: var(--xb-muted); line-height: 1.75; font-size: 14px; }
.stack-line { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; margin: 12px 0 0; color: var(--xb-muted); font-size: 12px; }
.stack-chip {
  display: inline-flex;
  align-items: center;
  padding: 3px 9px;
  border-radius: 999px;
  color: var(--xb-primary);
  background: rgba(var(--xb-primary-rgb), 0.1);
  border: 1px solid rgba(var(--xb-primary-rgb), 0.25);
  font-weight: 650;
}
.engine-summary { flex: 0 0 auto; text-align: right; }
.summary-num { font-size: 30px; font-weight: 800; line-height: 1.1; }
.summary-label { color: var(--xb-muted); font-size: 12.5px; margin: 4px 0 12px; }
.layout-note {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  margin-top: 16px;
  padding: 14px 18px;
  border-radius: 10px;
  color: var(--xb-muted);
  font-size: 13px;
  line-height: 1.6;
}
.repo-line { display: inline-block; margin-left: 4px; }
.repo-line a { color: var(--xb-primary); text-decoration: none; }
.repo-line a:hover { text-decoration: underline; }
.engine-section { margin-top: 30px; }
.section-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 20px;
  margin-bottom: 12px;
}
.section-head h2 { margin: 0 0 4px; font-size: 20px; font-weight: 800; }
.section-head p { margin: 0; font-size: 12.5px; color: var(--xb-muted); }
.section-link { color: var(--xb-primary); }
.engine-list { display: grid; gap: 10px; }
.engine-card {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 16px 18px;
  border-radius: 10px;
  cursor: pointer;
  transition: border-color 0.2s, opacity 0.2s, background 0.2s;
}
.engine-card:hover { border-color: rgba(var(--xb-primary-rgb), 0.42); }
.engine-card.selected { background: rgba(var(--xb-primary-rgb), 0.045); }
.engine-card.disabled { opacity: 0.68; }
.engine-card.is-missing { border-color: rgba(var(--xb-warn-rgb), 0.45); }
.engine-check { display: flex; align-items: center; }
.engine-main { min-width: 0; flex: 1; }
.engine-title-row { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; }
.engine-name { font-weight: 750; font-size: 15px; }
.engine-state {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 11.5px;
  font-weight: 650;
  padding: 3px 8px;
  border-radius: 999px;
}
.engine-state.ok { color: var(--xb-success); background: rgba(var(--xb-success-rgb), 0.12); }
.engine-state.muted { color: var(--xb-muted); background: rgba(var(--xb-fill-rgb), 0.08); }
.engine-state.warn { color: var(--xb-warn); background: rgba(var(--xb-warn-rgb), 0.12); }
.engine-state.off { color: var(--xb-muted); background: rgba(var(--xb-fill-rgb), 0.05); }
.state-dot { width: 6px; height: 6px; border-radius: 50%; background: currentColor; }
.engine-desc { margin: 6px 0 8px; color: var(--xb-muted); font-size: 12.5px; line-height: 1.5; }
.engine-meta { display: flex; align-items: center; flex-wrap: wrap; gap: 7px; }
.meta-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 11px;
  color: var(--xb-muted);
  padding: 3px 8px;
  border-radius: 6px;
  background: rgba(var(--xb-fill-rgb), 0.06);
}
.meta-chip.shared { color: var(--xb-primary); background: rgba(var(--xb-primary-rgb), 0.08); }
.meta-chip.size { font-family: ui-monospace, 'SFMono-Regular', Menlo, monospace; }
.engine-side { flex: 0 0 auto; color: var(--xb-muted); font-size: 22px; }
.engine-card.selected .engine-side { color: var(--xb-primary); }
.runtime-list { border-radius: 10px; padding: 4px 18px; }
.runtime-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 18px;
  padding: 14px 0;
}
.runtime-row + .runtime-row { border-top: 1px solid var(--xb-border); }
.runtime-main { display: flex; align-items: center; gap: 10px; min-width: 0; }
.runtime-main .el-icon { color: var(--xb-primary); font-size: 18px; flex: 0 0 auto; }
.runtime-copy { min-width: 0; display: grid; gap: 4px; }
.runtime-copy code {
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--xb-text);
  font-size: 12px;
}
.runtime-components { color: var(--xb-muted); font-size: 12px; }
.runtime-meta { display: flex; align-items: center; flex-wrap: wrap; justify-content: flex-end; gap: 8px; flex: 0 0 auto; }
.size-text { color: var(--xb-muted); font-size: 12px; font-family: ui-monospace, 'SFMono-Regular', Menlo, monospace; }
.job-panel { margin-top: 24px; padding: 18px 20px; border-radius: 10px; }
.job-head { display: flex; align-items: center; justify-content: space-between; gap: 16px; margin-bottom: 10px; }
.job-title { display: flex; align-items: center; gap: 8px; font-weight: 650; }
.job-percent { color: var(--xb-muted); font-size: 12px; font-family: ui-monospace, 'SFMono-Regular', Menlo, monospace; }
.job-error { margin: 10px 0 0; color: var(--xb-warn); font-size: 12.5px; white-space: pre-wrap; }
.job-results { margin-top: 12px; display: grid; gap: 6px; }
.job-result { display: flex; align-items: flex-start; gap: 8px; font-size: 12.5px; color: var(--xb-muted); line-height: 1.5; }
.result-dot { width: 6px; height: 6px; border-radius: 50%; margin-top: 6px; flex: 0 0 auto; }
.result-dot.ok { background: var(--xb-success); }
.result-dot.fail { background: var(--xb-warn); }
.engine-footer {
  position: sticky;
  bottom: 18px;
  margin-top: 28px;
  padding: 14px 20px;
  border-radius: 12px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 18px;
  box-shadow: 0 16px 44px rgba(0, 0, 0, 0.22);
  backdrop-filter: blur(18px);
  z-index: 5;
}
.footer-copy { display: flex; align-items: baseline; gap: 12px; flex-wrap: wrap; }
.footer-copy span { color: var(--xb-muted); font-size: 12.5px; }
.footer-actions { display: flex; align-items: center; gap: 10px; }
.cta-btn {
  background: linear-gradient(135deg, var(--xb-primary), var(--xb-primary-2)) !important;
  border: none !important;
  color: var(--xb-on-primary) !important;
  font-weight: 700;
}
.ghost-btn {
  background: rgba(var(--xb-primary-rgb), 0.06) !important;
  border: 1px solid var(--xb-border) !important;
  color: var(--xb-text) !important;
}
@media (max-width: 720px) {
  .engine-head { flex-direction: column; align-items: stretch; }
  .engine-summary { text-align: left; }
  .engine-footer { flex-direction: column; align-items: stretch; }
  .footer-actions { justify-content: flex-end; }
}
</style>
