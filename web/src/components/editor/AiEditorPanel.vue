<template>
  <aside class="ai-panel" data-guide="ai-panel" data-i18n-skip :data-locale="locale">
    <header class="ai-panel-head">
      <div class="ai-brand">
        <span class="ai-orb"><el-icon><MagicStick /></el-icon></span>
        <div>
          <b>{{ t('AI 音频编辑') }}</b>
          <span :title="connectionLabel">{{ connectionLabel }}<template v-if="model"> · {{ model }}</template></span>
        </div>
      </div>
      <div class="ai-head-actions">
        <button
          class="quota-pill"
          :class="{ warn: quotaWarn, bad: quotaBad }"
          :title="quotaTitle"
          :disabled="quotaLoading || !activeConnection"
          @click="refreshQuota()"
        >
          <el-icon><Coin /></el-icon>
          <span>{{ quotaText }}</span>
        </button>
        <button class="icon-btn" :title="t('模型设置')" @click="openSettings()"><el-icon><Setting /></el-icon></button>
        <button class="icon-btn" :title="t('新对话')" :disabled="busy" @click="newChat"><el-icon><RefreshLeft /></el-icon></button>
        <button
          class="icon-btn"
          :title="maximized ? t('还原面板') : t('最大化面板')"
          @click="emit('toggle-maximize')"
        >
          <el-icon><component :is="maximized ? ScaleToOriginal : FullScreen" /></el-icon>
        </button>
        <button class="icon-btn" :title="t('关闭')" @click="emit('close')"><el-icon><Close /></el-icon></button>
      </div>
    </header>

    <div v-if="!statusReady" class="ai-setup">
      <span class="setup-icon"><el-icon><Key /></el-icon></span>
      <b>{{ t('先配置一个 AI 模型') }}</b>
      <p>{{ t('填写你自己的 API Key。密钥只会加密保存在本机，不会回传到前端或写进工程。') }}</p>
      <el-button round class="cta-btn" @click="openSettings()">{{ t('添加模型连接') }}</el-button>
    </div>

    <template v-else>
      <div class="ai-model-row">
        <el-select
          :model-value="model"
          class="model-select"
          filterable
          default-first-option
          :loading="modelsLoading"
          :disabled="!modelOptions.length || busy || modelsLoading"
          :placeholder="modelsLoading ? t('正在获取模型…') : modelOptions.length ? t('选择模型') : t('暂无模型，请先在设置中获取')"
          @change="onModelChange"
        >
          <el-option v-for="item in modelOptions" :key="item" :label="item" :value="item" />
        </el-select>
        <el-select
          v-model="reasoningEffort"
          class="reasoning-select"
          :title="t('推理等级')"
          :disabled="busy"
          @change="onReasoningChange"
        >
          <el-option v-for="item in reasoningOptions" :key="item.value" :label="item.label" :value="item.value" />
        </el-select>
        <el-dropdown
          v-if="(status?.connections?.length || 0) > 1"
          trigger="click"
          placement="bottom-end"
          popper-class="ai-conn-menu-popper"
          @command="switchConnection"
        >
          <button class="icon-btn conn-switch" :title="t('切换连接')" :disabled="busy">
            <el-icon><SwitchButton /></el-icon>
          </button>
          <template #dropdown>
            <el-dropdown-menu class="ai-conn-menu">
              <el-dropdown-item v-for="item in status?.connections || []" :key="item.id" :command="item.id">
                <div class="conn-menu-item" :class="{ active: item.id === activeConnection?.id }">
                  <b>{{ displayConnectionLabel(item) }}</b>
                  <span>{{ t(item.provider_label || '') }} · {{ item.model || t('未选择模型') }}</span>
                </div>
              </el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>
      </div>

      <div ref="messagesEl" class="ai-messages">
        <div v-if="!messages.length" class="ai-welcome">
          <p>{{ t('描述你想怎么改，AI 会调用编辑器真实能力：片段、音轨、角色、效果器和 VST3。') }}</p>
          <div class="quick-prompts">
            <button v-for="(prompt, index) in quickPrompts" :key="index" @click="usePrompt(prompt)">{{ prompt }}</button>
          </div>
          <div class="welcome-note">{{ t('VST3 会作为可继续调整的效果节点保留，不会烘焙进音频。') }}</div>
        </div>
        <div
          v-for="(item, index) in messages"
          :key="`${index}-${item.at || ''}`"
          class="ai-msg"
          :class="[item.role, { failed: item.error }]"
        >
          <div class="ai-avatar">
            <el-icon><component :is="item.role === 'user' ? User : MagicStick" /></el-icon>
          </div>
          <div class="ai-msg-body">
            <AiTaskLog
              v-if="item.activities?.length"
              :tasks="item.activities"
              :phase="item.activity_phase"
              class="ai-inline-task"
            />
            <div class="ai-bubble">
              <AiMarkdown v-if="item.role === 'assistant'" :content="item.content" :streaming="item.streaming" />
              <template v-else>{{ item.content }}</template>
            </div>
            <div v-if="item.actions?.length" class="ai-actions">
              <span
                v-for="(action, actionIndex) in item.actions"
                :key="`${actionIndex}-${action.tool}`"
                class="ai-action"
                :class="{ failed: !action.ok }"
                :title="action.error || action.summary"
              >
                <el-icon><component :is="action.ok ? CircleCheck : Warning" /></el-icon>
                {{ action.summary }}
                <i v-if="!action.ok && action.error" class="ai-action-reason">{{ action.error }}</i>
              </span>
            </div>
            <div v-if="item.choice" class="ai-choice-card">
              <p class="ai-choice-question">{{ item.choice.question }}</p>
              <div v-if="!item.choice.answered" class="ai-choice-options">
                <button
                  v-for="option in item.choice.options"
                  :key="option.id"
                  class="ai-choice-option"
                  :disabled="busy || item.choice.answered || index !== messages.length - 1"
                  @click="chooseOption(item, option)"
                >
                  <b>{{ option.label }}</b>
                  <small v-if="option.description">{{ option.description }}</small>
                </button>
              </div>
              <p v-else class="ai-choice-answer">
                {{ t('已选择：') }}{{ item.choice.answer }}
              </p>
              <small v-if="item.choice.allow_custom && !item.choice.answered" class="ai-choice-custom">
                {{ t('也可以直接在输入框里回答') }}
              </small>
            </div>
          </div>
        </div>
        <div v-if="busy" class="ai-msg assistant">
          <div class="ai-avatar"><el-icon><MagicStick /></el-icon></div>
          <div class="ai-msg-body">
            <AiTaskLog
              v-if="progress && progress.tasks.length"
              :tasks="progress.tasks"
              :phase="progress.phase"
              live
              class="ai-inline-task"
            />
            <div class="ai-bubble thinking">
              <i /><i /><i />
              <span>{{ stopping ? t('正在停止…') : t('正在读取工程并编辑…') }}</span>
            </div>
          </div>
        </div>
      </div>

      <div class="ai-context">
        <span class="context-chip"><el-icon><Aim /></el-icon>{{ selectionLabel }}</span>
        <span v-if="timeRangeLabel" class="context-chip">{{ timeRangeLabel }}</span>
        <span class="context-hint">{{ t('AI 会优先处理当前目标') }}</span>
      </div>

      <div class="ai-project-note">
        <el-icon><Document /></el-icon>
        <span>{{ t('AI 只修改当前编辑工程，不改原始音频文件；添加的效果器仍可后期调整。') }}</span>
      </div>

      <div class="ai-composer">
        <div class="composer-inner">
          <div class="composer-shell">
            <el-input
              v-model="input"
              class="composer-input"
              type="textarea"
              :autosize="{ minRows: 2, maxRows: 8 }"
              resize="none"
              maxlength="8000"
              :placeholder="t('例如：把当前片段的人声降噪并加一点混响，再挂一个 Pro-Q 3 修掉 3kHz 的齿音…')"
              @keydown.enter.exact.prevent="send()"
            />
            <div class="composer-actions">
              <span class="composer-hint">{{ t('Enter 发送 · Shift+Enter 换行') }}</span>
              <el-button v-if="busy" round class="ghost-btn" @click="stop">{{ stopping ? t('停止中…') : t('停止') }}</el-button>
              <el-button v-else round class="cta-btn composer-send" :disabled="!canSend" @click="send()">
                <el-icon class="el-icon--left"><Promotion /></el-icon>{{ t('发送') }}
              </el-button>
            </div>
          </div>
        </div>
      </div>
    </template>

    <el-dialog
      v-model="settingsOpen"
      class="ai-settings-dialog"
      :title="t('AI 模型与额度')"
      width="760px"
      append-to-body
      destroy-on-close
      :close-on-click-modal="false"
    >
      <div class="ai-settings" :key="locale" data-i18n-skip>
        <aside class="conn-list">
          <button
            v-for="item in status?.connections || []"
            :key="item.id"
            class="conn-item"
            :class="{ active: form.id === item.id }"
            :title="`${displayConnectionLabel(item)} · ${t(item.provider_label || '')} · ${item.model || t('未选择模型')}`"
            @click="editConnection(item)"
          >
            <b>{{ displayConnectionLabel(item) }}</b>
            <span>{{ t(item.provider_label || '') }} · {{ item.model || t('未选择模型') }}</span>
            <em v-if="item.id === activeConnection?.id" class="current">{{ t('当前使用') }}</em>
            <em v-if="item.has_key">{{ t('已配置 Key') }} {{ item.key_hint }}</em>
            <em v-else class="missing">{{ t('未配置 Key') }}</em>
          </button>
          <button class="conn-add" @click="newConnection"><el-icon><Plus /></el-icon>{{ t('新增连接') }}</button>
        </aside>

        <section class="conn-form">
          <div class="form-grid">
            <label>
              <span>{{ t('厂商') }}</span>
              <el-select v-model="form.provider" filterable @change="onProviderChange">
                <el-option v-for="item in status?.providers || []" :key="item.id" :label="t(item.label)" :value="item.id" />
              </el-select>
            </label>
            <label>
              <span>{{ t('显示名称') }}</span>
              <el-input v-model="form.label" :placeholder="t('例如：我的 DeepSeek')" />
            </label>
            <label class="wide">
              <span>{{ t('API Key') }} <em v-if="currentProvider?.key_required">{{ t('（必填）') }}</em></span>
              <el-input
                v-model="form.api_key"
                type="password"
                show-password
                autocomplete="off"
                :placeholder="form.has_key ? `${t('已保存')} ${form.key_hint}${t('，留空表示不修改')}` : t('粘贴厂商控制台的 API Key')"
              />
              <small>{{ t(status?.secrets.message || '') }}</small>
            </label>
            <label class="wide">
              <span>Base URL</span>
              <el-input v-model="form.base_url" :placeholder="currentProvider?.base_url || 'https://example.com/v1'" />
            </label>
            <label>
              <span>{{ t('协议') }}</span>
              <el-select v-model="form.protocol">
                <el-option :label="t('OpenAI 兼容')" value="openai" />
                <el-option :label="t('Anthropic Messages')" value="anthropic" />
                <el-option :label="t('Google Gemini')" value="gemini" />
              </el-select>
            </label>
            <label>
              <span>{{ t('模型') }}</span>
              <el-select
                v-model="form.model"
                filterable
                default-first-option
                :loading="modelsLoading"
                :disabled="modelsLoading"
                :placeholder="modelsLoading ? t('正在获取模型…') : form.models.length ? t('选择模型') : t('暂无模型，请先获取')"
              >
                <el-option v-if="form.model && !form.models.includes(form.model)" :label="form.model" :value="form.model" />
                <el-option v-for="item in form.models" :key="item" :label="item" :value="item" />
              </el-select>
            </label>
          </div>

          <div v-if="currentProvider?.hint" class="provider-hint">
            {{ t(currentProvider.hint) }}
            <button v-if="currentProvider.docs_url" class="link-btn" @click="openDocs">{{ t('打开控制台') }}</button>
          </div>

          <details class="advanced">
            <summary>{{ t('余额查询（可选）') }}</summary>
            <div class="form-grid">
              <label class="wide">
                <span>{{ t('余额地址') }}</span>
                <el-input v-model="form.balance_url" :placeholder="t('留空使用厂商内置接口')" />
              </label>
              <label>
                <span>{{ t('JSON 字段路径') }}</span>
                <el-input v-model="form.balance_path" placeholder="data.remaining" />
              </label>
              <label>
                <span>{{ t('币种') }}</span>
                <el-input v-model="form.balance_currency" placeholder="CNY / USD" />
              </label>
            </div>
            <p class="advanced-note">{{ t('自定义中转站可填写返回 JSON 的余额接口，并用点号路径取数字，例如 data.remaining。') }}</p>
          </details>

          <div class="quota-summary">
            <div>
              <span>{{ quota.supported === false ? t('厂商余额接口') : t('当前额度') }}</span>
              <b :class="{ bad: quotaBad, warn: quotaWarn }">{{ quotaText }}</b>
            </div>
            <div>
              <span>{{ t('本地用量') }}</span>
              <b>{{ usageText }}</b>
            </div>
            <el-button round class="ghost-btn mini" :loading="quotaLoading" @click="refreshFormQuota">{{ t('刷新余额') }}</el-button>
          </div>

          <div class="form-actions">
            <el-button v-if="form.id" round class="danger-btn" @click="deleteConnection">{{ t('删除') }}</el-button>
            <el-button
              v-if="form.id && activeConnection?.id !== form.id"
              round
              class="ghost-btn"
              @click="activateFormConnection"
            >{{ t('设为当前') }}</el-button>
            <span class="spacer" />
            <el-button round class="ghost-btn" :loading="testing" @click="testConnection">{{ t('测试连接') }}</el-button>
            <el-button round class="ghost-btn" :loading="modelsLoading" @click="refreshModels">{{ t('刷新模型') }}</el-button>
            <el-button round class="cta-btn" :loading="saving" @click="saveConnection()">{{ t('保存并获取模型') }}</el-button>
          </div>
        </section>
      </div>
    </el-dialog>
  </aside>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import {
  Aim,
  CircleCheck,
  Close,
  Coin,
  Document,
  FullScreen,
  Key,
  MagicStick,
  Plus,
  Promotion,
  RefreshLeft,
  ScaleToOriginal,
  Setting,
  SwitchButton,
  User,
  Warning,
} from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api } from '@/api'
import { translateUiText, useI18n } from '@/i18n'
import AiTaskLog from './AiTaskLog.vue'
import { AiMarkdownAsync as AiMarkdown } from './aiMarkdownAsync'
import type {
  AiChatMessage,
  AiChatProgress,
  AiChoiceOption,
  AiConnection,
  AiEditorSelectionContext,
  AiEditorStatus,
  AiProviderInfo,
  AiQuota,
  EditorProject,
} from '@/api'

const { locale } = useI18n()
const t = (source: string) => translateUiText(source)

const props = defineProps<{
  modelValue: boolean
  maximized?: boolean
  project: EditorProject | null
  selection?: AiEditorSelectionContext
  getPlayhead?: () => number
  timeRange?: { start: number; end: number }
  ensureSaved?: () => Promise<void>
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  close: []
  'toggle-maximize': []
  applied: [project: EditorProject]
  started: []
}>()

const status = ref<AiEditorStatus | null>(null)
const messages = ref<AiChatMessage[]>([])
const input = ref('')
const model = ref('')
type ReasoningEffort = 'auto' | 'low' | 'high' | 'max'
const reasoningEffort = ref<ReasoningEffort>('auto')
const sessionId = ref('')
const busy = ref(false)
const stopping = ref(false)
const quotaLoading = ref(false)
const settingsOpen = ref(false)
const saving = ref(false)
const testing = ref(false)
const modelsLoading = ref(false)
const messagesEl = ref<HTMLElement | null>(null)
const progress = ref<AiChatProgress | null>(null)
let progressTimer: ReturnType<typeof setInterval> | null = null
let quotaTimer: ReturnType<typeof setInterval> | null = null
let activeTurnId = ''

const form = reactive({
  id: '',
  provider: 'deepseek',
  label: '',
  protocol: 'openai' as 'openai' | 'anthropic' | 'gemini',
  base_url: '',
  model: '',
  models: [] as string[],
  api_key: '',
  has_key: false,
  key_hint: '',
  balance_url: '',
  balance_path: '',
  balance_currency: '',
})

const statusReady = computed(() => !!status.value?.ready && (status.value?.connections?.length || 0) > 0)
const activeConnection = computed<AiConnection | null>(() => {
  const activeId = status.value?.active?.connection_id
  return status.value?.connections?.find((item) => item.id === activeId) || status.value?.connections?.[0] || null
})
function isDefaultProviderLabel(label: string, provider: AiProviderInfo | null | undefined) {
  if (!provider) return false
  return [provider.label, translateUiText(provider.label, 'en-US'), translateUiText(provider.label, 'ja-JP')].includes(label)
}
function displayConnectionLabel(connection: AiConnection) {
  const provider = status.value?.providers.find((item) => item.id === connection.provider)
  return provider && connection.label === provider.label ? t(connection.label) : connection.label
}
const connectionLabel = computed(() =>
  activeConnection.value ? displayConnectionLabel(activeConnection.value) : t('未配置模型'),
)
const currentProvider = computed<AiProviderInfo | null>(() =>
  status.value?.providers?.find((item) => item.id === form.provider) || null,
)
const modelOptions = computed(() => activeConnection.value?.models || [])
function quoteName(value: string) {
  return locale.value === 'en-US' ? `“${value}”` : `「${value}」`
}
const selectionLabel = computed(() => {
  const selection = props.selection
  if (!selection) return t('整个工程')
  if (selection.clip_id) return `${t('片段')}${quoteName(selection.clip_name || selection.clip_id)}`
  if (selection.track_id) return `${t('音轨')}${quoteName(selection.track_name || selection.track_id)}`
  if (selection.role_id) return `${t('角色')}${quoteName(selection.role_name || selection.role_id)}`
  return t('整个工程')
})
const timeRangeLabel = computed(() => {
  const range = props.timeRange
  if (!range || !(range.end > range.start)) return ''
  return `${fmtTime(range.start)} - ${fmtTime(range.end)}`
})
const quota = computed<AiQuota>(() => status.value?.quota || {})
const quotaText = computed(() => {
  const value = quota.value
  if (value.supported === false) return `${t('本地用量')} ${formatTokens(status.value?.usage?.total_tokens || 0)}`
  if (value.remaining === null || value.remaining === undefined) {
    if (value.ok === false) return t('额度查询失败')
    return `${t('本地用量')} ${formatTokens(status.value?.usage?.total_tokens || 0)}`
  }
  const symbol = value.currency === 'USD' ? '$' : value.currency === 'CNY' ? '¥' : ''
  return `${symbol}${Number(value.remaining).toFixed(2)}`
})
const quotaWarn = computed(() => {
  const value = quota.value
  return value.supported !== false && typeof value.remaining === 'number' && value.remaining <= 5
})
const quotaBad = computed(() => {
  const value = quota.value
  return value.ok === false || (typeof value.remaining === 'number' && value.remaining <= 0)
})
const quotaTitle = computed(() => {
  if (quota.value.message) return t(quota.value.message)
  return t('额度会自动刷新')
})
const usageText = computed(() => {
  const usage = status.value?.usage || {}
  return `${formatTokens(usage.total_tokens || 0)} tokens · ${usage.requests || 0} ${t('次请求')}`
})
const canSend = computed(
  () => !!props.project && !!activeConnection.value && !!model.value && !!input.value.trim() && !busy.value && !modelsLoading.value,
)
const reasoningOptions = computed(() => [
  { value: 'auto', label: t('自动') },
  { value: 'low', label: t('低') },
  { value: 'high', label: t('高') },
  { value: 'max', label: t('最高') },
])
const quickPrompts = computed(() =>
  [
    '把当前人声响度标准化到 -14 LUFS',
    '人声出现时自动压低伴奏（避让 6 dB）',
    '给当前人声套用流行风格的润色预设',
    '平衡人声和伴奏的响度',
    '分析当前片段的响度和静音',
    '给当前音轨挂一个 VST3 插件',
  ].map((item) => t(item)),
)

function fmtTime(seconds: number) {
  const value = Math.max(0, Number(seconds) || 0)
  const minutes = Math.floor(value / 60)
  const rest = value % 60
  return `${minutes}:${rest.toFixed(2).padStart(5, '0')}`
}

function formatTokens(count: number) {
  const value = Number(count) || 0
  if (value >= 1_000_000) return `${(value / 1_000_000).toFixed(1)}M`
  if (value >= 1000) return `${(value / 1000).toFixed(1)}k`
  return String(value)
}

function scrollToBottom() {
  void nextTick(() => {
    const el = messagesEl.value
    if (el) el.scrollTop = el.scrollHeight
  })
}

function reasoningStorageKey(connectionId: string) {
  return `xb-ai-reasoning-${connectionId}`
}

function loadReasoningEffort(connectionId: string) {
  if (!connectionId) {
    reasoningEffort.value = 'auto'
    return
  }
  try {
    const saved = localStorage.getItem(reasoningStorageKey(connectionId))
    reasoningEffort.value = saved === 'low' || saved === 'high' || saved === 'max' ? saved : 'auto'
  } catch {
    reasoningEffort.value = 'auto'
  }
}

function onReasoningChange(value: unknown) {
  const next = String(value || 'auto')
  reasoningEffort.value = next === 'low' || next === 'high' || next === 'max' ? next : 'auto'
  const connectionId = activeConnection.value?.id
  if (!connectionId) return
  try {
    localStorage.setItem(reasoningStorageKey(connectionId), reasoningEffort.value)
  } catch {
    // 本地存储不可用时只影响记忆，不影响本轮请求。
  }
}

async function loadStatus(autoFetchModels = true) {
  try {
    status.value = await api.getAiEditorStatus()
    const connection = activeConnection.value
    if (connection) {
      loadReasoningEffort(connection.id)
      const models = connection.models || []
      model.value = models.includes(status.value?.active?.model || '')
        ? (status.value?.active?.model || '')
        : models[0] || ''
    }
    if (connection?.balance_supported && connection.has_key) {
      void refreshQuota(connection.id, true)
    }
    if (autoFetchModels && connection && !modelsLoading.value) {
      const canFetch = !connection.key_required || connection.has_key
      // 只有来自厂商 /models 的列表才算有效；旧版本内置预设会在打开时自动刷新。
      if (canFetch && (!(connection.models?.length) || connection.models_source !== 'api')) {
        void fetchModelsFor(connection.id, true)
      }
    }
  } catch (error) {
    ElMessage.error(t(error instanceof Error ? error.message : '读取 AI 配置失败'))
  }
}

async function fetchModelsFor(connectionId: string, silent = false): Promise<string[]> {
  if (!connectionId || modelsLoading.value) return []
  modelsLoading.value = true
  try {
    const result = await api.listAiModels(connectionId)
    if (!result.ok) {
      if (!silent) {
        ElMessage.error(t(result.error || '无法自动获取模型，请检查 API Key / Base URL 后重试'))
      }
      return []
    }
    const models = (result.models || []).map((item) => item.id).filter(Boolean)
    if (!models.length) {
      if (!silent) ElMessage.warning(t('该厂商未返回模型列表'))
      return []
    }
    if (form.id === connectionId) {
      form.models = models
      if (!form.model || !models.includes(form.model)) form.model = models[0] || ''
    }
    await loadStatus(false)
    const current = status.value?.connections.find((item) => item.id === connectionId)
    if (current && status.value?.active?.connection_id === connectionId) {
      const preferred = (form.id === connectionId ? form.model : '') || current.model || models[0] || ''
      if (preferred && current.model !== preferred) {
        const active = await api.setActiveAiConnection(connectionId, preferred)
        status.value = active.status
      }
      model.value = status.value?.active?.model || preferred
    }
    if (!silent) ElMessage.success(`${t('已获取')} ${models.length} ${t('个模型')}`)
    return models
  } catch (error) {
    if (!silent) {
      ElMessage.error(t(error instanceof Error ? error.message : '无法自动获取模型，请检查 API Key / Base URL 后重试'))
    }
    return []
  } finally {
    modelsLoading.value = false
  }
}

function localizeAssistantContent(source: string) {
  const match = source.match(/^操作失败[：:]\s*/)
  if (match) {
    return `${t('操作失败：')}${t(source.slice(match[0].length))}`
  }
  return t(source)
}

async function loadHistory(animateLast = false) {
  const projectId = String(props.project?.id || '')
  if (!projectId) {
    messages.value = []
    return
  }
  try {
    const result = await api.getAiChatHistory(projectId, sessionId.value)
    messages.value = (result.messages || []).map((item) => {
      if (item.role !== 'assistant') return item
      return {
        ...item,
        content: localizeAssistantContent(item.content),
        actions: item.actions?.map((action) => ({
          ...action,
          summary: t(action.summary),
          error: action.error ? t(action.error) : '',
        })),
      }
    })
    if (animateLast && messages.value.length) {
      const last = messages.value[messages.value.length - 1]
      const reduceMotion = typeof window !== 'undefined'
        && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
      if (last?.role === 'assistant' && last.content && !reduceMotion) {
        const full = last.content
        last.content = ''
        last.streaming = true
        await nextTick()
        const chunk = Math.max(1, Math.ceil(full.length / 90))
        for (let index = chunk; index < full.length + chunk; index += chunk) {
          last.content = full.slice(0, index)
          scrollToBottom()
          await new Promise((resolve) => setTimeout(resolve, 12))
        }
        last.content = full
        last.streaming = false
      }
    }
    scrollToBottom()
  } catch {
    // 历史读取失败不影响新对话。
  }
}

function sessionKey() {
  return `xb-ai-session-${String(props.project?.id || '')}`
}

function restoreSession() {
  try {
    sessionId.value = sessionStorage.getItem(sessionKey()) || ''
  } catch {
    sessionId.value = ''
  }
}

function rememberSession(value: string) {
  sessionId.value = value
  try {
    if (value) sessionStorage.setItem(sessionKey(), value)
    else sessionStorage.removeItem(sessionKey())
  } catch {
    // ignore
  }
}

onMounted(async () => {
  if (!props.modelValue) return
  restoreSession()
  await loadStatus()
  await loadHistory()
  startQuotaAutoRefresh()
})

watch(
  () => props.modelValue,
  async (visible) => {
    if (!visible) {
      stopQuotaAutoRefresh()
      return
    }
    restoreSession()
    await loadStatus()
    await loadHistory()
    startQuotaAutoRefresh()
  },
)

watch(
  () => props.project?.id,
  async () => {
    if (!props.modelValue) return
    progress.value = null
    stopProgressPolling()
    restoreSession()
    messages.value = []
    await loadHistory()
  },
)

watch(locale, async () => {
  const provider = currentProvider.value
  if (provider && isDefaultProviderLabel(form.label, provider)) form.label = t(provider.label)
  if (!props.modelValue || busy.value) return
  await loadHistory()
})

async function onModelChange(value: unknown) {
  const next = String(value || '')
  model.value = next
  const connection = activeConnection.value
  if (!connection || !next) return
  try {
    const result = await api.setActiveAiConnection(connection.id, next)
    status.value = result.status
  } catch (error) {
    ElMessage.error(t(error instanceof Error ? error.message : '切换模型失败'))
  }
}

async function switchConnection(value: unknown) {
  const connectionId = String(value || '')
  const connection = status.value?.connections.find((item) => item.id === connectionId)
  if (!connection) return
  try {
    let nextModel = connection.models?.includes(connection.model)
      ? connection.model
      : connection.models?.[0] || ''
    if (!connection.models?.length) {
      const fetched = await fetchModelsFor(connectionId, true)
      nextModel = nextModel || fetched[0] || ''
    }
    const result = await api.setActiveAiConnection(connectionId, nextModel)
    status.value = result.status
    model.value = result.status.active?.model || ''
    await loadStatus()
    await loadHistory()
  } catch (error) {
    ElMessage.error(t(error instanceof Error ? error.message : '切换连接失败'))
  }
}

async function refreshQuota(connectionId?: string, silent = false) {
  const connection = status.value?.connections?.find((item) => item.id === connectionId) || activeConnection.value
  if (!connection || quotaLoading.value) return
  quotaLoading.value = true
  try {
    const result = await api.refreshAiQuota(connection.id)
    if (status.value && activeConnection.value?.id === connection.id) status.value.quota = result
    if (!silent && result.ok === false && result.message) ElMessage.warning(t(result.message))
  } catch (error) {
    if (!silent) ElMessage.error(t(error instanceof Error ? error.message : '余额查询失败'))
  } finally {
    quotaLoading.value = false
  }
}

function startQuotaAutoRefresh() {
  stopQuotaAutoRefresh()
  quotaTimer = setInterval(() => void refreshQuota(undefined, true), 60_000)
}

function stopQuotaAutoRefresh() {
  if (quotaTimer) {
    clearInterval(quotaTimer)
    quotaTimer = null
  }
}

function refreshFormQuota() {
  void refreshQuota(form.id || activeConnection.value?.id)
}

function usePrompt(prompt: string) {
  input.value = prompt
}

async function ensureProjectSaved() {
  if (!props.project) return false
  try {
    const snapshot = JSON.parse(JSON.stringify(props.project)) as EditorProject
    const saved = await api.saveEditorProject(snapshot)
    return !!saved
  } catch {
    return false
  }
}

function makeTurnId() {
  return `turn_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 8)}`
}

function makeSessionId() {
  // 先在前端生成会话 ID：首轮请求返回前用户也可能点「停止」，后端必须能按这个 ID 定位本轮。
  return `ais_${Date.now().toString(36)}${Math.random().toString(36).slice(2, 10)}`
}

async function refreshProgress(turnId: string) {
  try {
    const next = await api.getAiChatProgress(turnId)
    if (next && activeTurnId === turnId) progress.value = next
  } catch {
    // 进度轮询失败不阻断主请求。
  }
}

function startProgressPolling(turnId: string) {
  stopProgressPolling()
  activeTurnId = turnId
  progress.value = {
    turn_id: turnId,
    phase: 'thinking',
    tasks: [{ id: 'local_prepare', title: '准备中', status: 'running' }],
  }
  void refreshProgress(turnId)
  progressTimer = setInterval(() => void refreshProgress(turnId), 450)
}

function stopProgressPolling() {
  if (progressTimer) {
    clearInterval(progressTimer)
    progressTimer = null
  }
  activeTurnId = ''
}

onUnmounted(() => {
  stopProgressPolling()
  stopQuotaAutoRefresh()
})

function chooseOption(message: AiChatMessage, option: AiChoiceOption) {
  if (busy.value || !message.choice || message.choice.answered) return
  message.choice.answered = true
  message.choice.answer = option.label
  void send(option.label)
}

async function send(textOverride?: string) {
  const text = (textOverride ?? input.value).trim()
  if (
    !props.project
    || !activeConnection.value
    || !model.value
    || !text
    || busy.value
    || modelsLoading.value
  ) return
  const targetProjectId = String(props.project.id || '')
  if (textOverride === undefined) input.value = ''
  const activeSessionId = sessionId.value || makeSessionId()
  if (!sessionId.value) rememberSession(activeSessionId)
  busy.value = true
  stopping.value = false
  const turnId = makeTurnId()
  messages.value = [...messages.value, { role: 'user', content: text }]
  scrollToBottom()
  try {
    if (props.ensureSaved) {
      await props.ensureSaved()
    } else if (!(await ensureProjectSaved())) {
      throw new Error(t('工程保存失败，请先手动保存一次再让 AI 编辑'))
    }
    emit('started')
    startProgressPolling(turnId)
    const result = await api.aiEditorChat({
      project_id: targetProjectId,
      message: text,
      session_id: activeSessionId,
      connection_id: activeConnection.value?.id || '',
      model: model.value,
      turn_id: turnId,
      reasoning_effort: reasoningEffort.value === 'auto' ? '' : reasoningEffort.value,
      context: {
        selection: props.selection || {},
        playhead: props.getPlayhead?.() ?? 0,
        time_range: props.timeRange,
      },
    })
    if (result.session_id) rememberSession(result.session_id)
    if (result.project && String(props.project?.id || '') === targetProjectId) {
      emit('applied', result.project)
    } else if (result.project) {
      ElMessage.warning(t('AI 已完成原工程的修改，当前工程已切换，请回到原工程查看。'))
    }
    if (result.cancelled) {
      // 停止是用户主动操作，不是失败：只提示已停止，不弹错误。
      ElMessage.info(t('已停止本轮 AI 操作'))
    } else if (!result.ok && result.error) {
      ElMessage.error(t(result.error))
    }
    if (!result.session_id) {
      messages.value = [
        ...messages.value,
        { role: 'assistant', content: `${t('操作失败：')}${t(result.error || '未知错误')}`, error: true },
      ]
      return
    }
    if (result.quota) {
      if (status.value) status.value.quota = result.quota
    }
    await refreshProgress(turnId)
    stopProgressPolling()
    progress.value = null
    if (String(props.project?.id || '') === targetProjectId) {
      await loadHistory(true)
      await loadStatus()
    }
  } catch (error) {
    await refreshProgress(turnId)
    stopProgressPolling()
    const message = t(error instanceof Error ? error.message : 'AI 请求失败')
    messages.value = [...messages.value, { role: 'assistant', content: message, error: true }]
    ElMessage.error(message)
  } finally {
    stopProgressPolling()
    busy.value = false
    stopping.value = false
    scrollToBottom()
  }
}

async function stop() {
  if (stopping.value) return
  stopping.value = true
  const activeSessionId = sessionId.value
  if (!activeSessionId) {
    stopping.value = false
    return
  }
  try {
    await api.cancelAiChat(activeSessionId)
  } catch {
    // 即使取消失败，当前请求返回后也会结束。
  }
}

async function newChat() {
  if (busy.value) return
  try {
    await api.resetAiChat(String(props.project?.id || ''), sessionId.value)
  } catch {
    // ignore
  }
  rememberSession('')
  messages.value = []
  input.value = ''
  progress.value = null
  stopProgressPolling()
}

function resetForm(providerId = 'deepseek') {
  const provider = status.value?.providers.find((item) => item.id === providerId) || status.value?.providers[0]
  Object.assign(form, {
    id: '',
    provider: provider?.id || 'deepseek',
    label: provider ? t(provider.label) : '',
    protocol: provider?.protocol || 'openai',
    base_url: provider?.base_url || '',
    model: '',
    models: [],
    api_key: '',
    has_key: false,
    key_hint: '',
    balance_url: '',
    balance_path: '',
    balance_currency: provider?.balance_currency || '',
  })
}

function onProviderChange(value: unknown) {
  const provider = status.value?.providers.find((item) => item.id === String(value || ''))
  if (!provider) return
  form.protocol = provider.protocol
  form.base_url = provider.base_url
  form.model = ''
  form.models = []
  form.balance_currency = provider.balance_currency
  form.balance_url = ''
  form.balance_path = ''
  if (!form.label || isDefaultProviderLabel(form.label, provider)) {
    form.label = t(provider.label)
  }
}

function editConnection(connection: AiConnection) {
  const provider = status.value?.providers.find((item) => item.id === connection.provider)
  Object.assign(form, {
    id: connection.id,
    provider: connection.provider,
    label: provider && connection.label === provider.label ? t(connection.label) : connection.label,
    protocol: connection.protocol,
    base_url: connection.base_url,
    model: connection.models?.includes(connection.model) ? connection.model : '',
    models: [...(connection.models || [])],
    api_key: '',
    has_key: connection.has_key,
    key_hint: connection.key_hint,
    balance_url: connection.balance_url || '',
    balance_path: connection.balance_path || '',
    balance_currency: connection.balance_currency || '',
  })
}

function newConnection() {
  resetForm()
}

function openSettings(connection?: AiConnection) {
  if (connection) editConnection(connection)
  else if (activeConnection.value) editConnection(activeConnection.value)
  else resetForm()
  settingsOpen.value = true
}

async function saveConnection(autoFetch = true) {
  if (saving.value) return
  saving.value = true
  try {
    const provider = status.value?.providers.find((item) => item.id === form.provider)
    const label = isDefaultProviderLabel(form.label, provider) ? provider?.label || form.label : form.label
    const result = await api.saveAiConnection({
      id: form.id || undefined,
      provider: form.provider,
      label,
      protocol: form.protocol,
      base_url: form.base_url,
      model: form.model,
      models: form.models,
      api_key: form.api_key || undefined,
      balance_url: form.balance_url || undefined,
      balance_path: form.balance_path || undefined,
      balance_currency: form.balance_currency || undefined,
      activate: !form.id,
    })
    if (!result.ok) throw new Error(t('保存失败'))
    ElMessage.success(t(form.id ? '连接已更新' : '连接已添加'))
    await loadStatus(false)
    editConnection(result.connection)
    if (autoFetch !== false) {
      if (provider?.key_required && !form.has_key) {
        ElMessage.warning(t('该厂商需要 API Key，请填写后保存并获取模型'))
      } else {
        // 保存立即完成；模型列表在后台拉取，避免 /models 较慢时让“保存”看起来卡住。
        void fetchModelsFor(result.connection.id)
      }
    }
  } catch (error) {
    ElMessage.error(t(error instanceof Error ? error.message : '保存连接失败'))
  } finally {
    saving.value = false
  }
}

async function testConnection() {
  if (testing.value) return
  if (!form.id) {
    await saveConnection(false)
    if (!form.id) return
  }
  testing.value = true
  try {
    const result = await api.testAiConnection(form.id, { api_key: form.api_key || undefined })
    if (result.ok) {
      ElMessage.success(
        `${t(result.message || '连接成功')}${result.latency_ms ? ` · ${result.latency_ms}ms` : ''}`,
      )
      if (result.connection) editConnection(result.connection)
      await loadStatus(false)
      if (result.models?.length) {
        form.models = result.models.map((item) => item.id)
        if (!form.model || !form.models.includes(form.model)) form.model = form.models[0] || ''
        model.value = status.value?.active?.model || form.model
      } else {
        await fetchModelsFor(form.id)
      }
    } else {
      ElMessage.error(t(result.error || result.message || '连接失败'))
    }
  } catch (error) {
    ElMessage.error(t(error instanceof Error ? error.message : '连接测试失败'))
  } finally {
    testing.value = false
  }
}

async function refreshModels() {
  if (modelsLoading.value) return
  if (!form.id) {
    await saveConnection()
    return
  }
  await fetchModelsFor(form.id)
}

async function activateFormConnection() {
  if (!form.id || activeConnection.value?.id === form.id) return
  try {
    let nextModel = form.model || form.models[0] || ''
    if (!form.models.length) {
      const models = await fetchModelsFor(form.id, true)
      nextModel = nextModel || models[0] || ''
    }
    const result = await api.setActiveAiConnection(form.id, nextModel)
    status.value = result.status
    model.value = result.status.active?.model || nextModel
    await loadStatus()
    await loadHistory()
    ElMessage.success(t('已设为当前连接'))
  } catch (error) {
    ElMessage.error(t(error instanceof Error ? error.message : '切换连接失败'))
  }
}

async function deleteConnection() {
  if (!form.id) return
  try {
    await ElMessageBox.confirm(
      t('删除这个连接会同时移除本机保存的 API Key，是否继续？'),
      t('删除 AI 连接'),
      {
        confirmButtonText: t('删除'),
        cancelButtonText: t('取消'),
        type: 'warning',
        showClose: false,
      },
    )
  } catch {
    return
  }
  try {
    const result = await api.deleteAiConnection(form.id)
    status.value = result.status
    ElMessage.success(t('连接已删除'))
    await loadStatus(false)
    if (activeConnection.value) editConnection(activeConnection.value)
    else resetForm()
  } catch (error) {
    ElMessage.error(t(error instanceof Error ? error.message : '删除连接失败'))
  }
}

function openDocs() {
  const url = currentProvider.value?.docs_url
  if (url) void api.openPath(url).catch(() => undefined)
}
</script>

<style scoped>
.ai-panel {
  position: relative;
  width: 100%;
  height: 100%;
  min-height: 0;
  display: flex;
  flex-direction: column;
  border-radius: 0;
  border: 0;
  background: transparent;
  overflow: hidden;
}
.ai-panel-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 14px 14px 12px;
  border-bottom: 1px solid var(--xb-border);
}
.ai-brand,
.ai-head-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}
.ai-brand > div {
  display: grid;
  gap: 2px;
  min-width: 0;
}
.ai-brand b {
  font-size: 14px;
  letter-spacing: 0.02em;
}
.ai-brand span:not(.ai-orb) {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--xb-muted);
  font-size: 11px;
}
.ai-orb {
  width: 34px;
  height: 34px;
  flex: 0 0 34px;
  display: grid;
  place-items: center;
  border-radius: 12px;
  background: linear-gradient(135deg, var(--xb-primary), var(--xb-primary-2));
  color: var(--xb-on-primary);
  box-shadow: 0 8px 22px rgba(var(--xb-primary-rgb), 0.35);
}
.ai-head-actions {
  gap: 6px;
}
.quota-pill,
.icon-btn {
  border: 1px solid var(--xb-border);
  background: rgba(var(--xb-fill-rgb), 0.05);
  color: var(--xb-text);
  height: 30px;
  border-radius: 10px;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 5px;
  padding: 0 9px;
  font-size: 11px;
  white-space: nowrap;
}
.quota-pill.warn {
  color: var(--el-color-warning);
  border-color: color-mix(in srgb, var(--el-color-warning) 45%, transparent);
}
.quota-pill span {
  max-width: 92px;
  overflow: hidden;
  text-overflow: ellipsis;
}
.quota-pill.bad {
  color: var(--el-color-danger);
  border-color: color-mix(in srgb, var(--el-color-danger) 45%, transparent);
}
.icon-btn {
  width: 30px;
  padding: 0;
}
.quota-pill:disabled,
.icon-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
.ai-setup {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 10px;
  padding: 28px;
  text-align: center;
}
.setup-icon {
  width: 52px;
  height: 52px;
  border-radius: 16px;
  display: grid;
  place-items: center;
  font-size: 22px;
  color: var(--xb-primary);
  background: rgba(var(--xb-primary-rgb), 0.1);
  border: 1px solid rgba(var(--xb-primary-rgb), 0.3);
}
.ai-setup p {
  margin: 0;
  max-width: 300px;
  color: var(--xb-muted);
  font-size: 12px;
  line-height: 1.7;
}
.ai-model-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 92px auto;
  gap: 8px;
  padding: 10px 14px;
  border-bottom: 1px solid var(--xb-border);
}
.reasoning-select {
  width: 92px;
}
.model-select {
  min-width: 0;
}
.conn-switch {
  width: 34px;
  height: 32px;
  flex: 0 0 34px;
}
:global(.ai-conn-menu-popper) {
  min-width: 236px;
}
:global(.ai-conn-menu) {
  max-height: 340px;
  overflow-y: auto;
}
:global(.ai-conn-menu .conn-menu-item) {
  display: grid;
  gap: 2px;
  min-width: 0;
  padding: 2px 0;
}
:global(.ai-conn-menu .conn-menu-item b) {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 12px;
}
:global(.ai-conn-menu .conn-menu-item span) {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--xb-muted);
  font-size: 10px;
}
:global(.ai-conn-menu .conn-menu-item.active b) {
  color: var(--xb-primary);
}
.ai-model-row :deep(.el-select__wrapper) {
  min-height: 32px;
  border-radius: 10px;
}
.ai-task-panel {
  flex: 0 0 auto;
  margin: 0 12px 8px;
  border: 1px solid var(--xb-border);
  border-radius: 10px;
  background: rgba(var(--xb-fill-rgb), 0.035);
  overflow: hidden;
}
.ai-task-head {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 7px;
  padding: 7px 10px;
  border: 0;
  background: transparent;
  color: var(--xb-text);
  font: inherit;
  font-size: 11px;
  cursor: pointer;
}
.ai-task-head b {
  font-size: 11px;
  font-weight: 800;
}
.ai-task-phase {
  margin-left: auto;
  color: var(--xb-muted);
  font-size: 10px;
}
.ai-task-pulse {
  width: 7px;
  height: 7px;
  flex: 0 0 7px;
  border-radius: 50%;
  background: var(--xb-primary);
  box-shadow: 0 0 0 0 rgba(var(--xb-primary-rgb), 0.4);
  animation: ai-task-pulse 1.4s ease-out infinite;
}
.ai-task-pulse.done {
  background: var(--xb-success);
  animation: none;
}
.ai-task-pulse.error {
  background: var(--el-color-danger);
  animation: none;
}
.ai-task-pulse.waiting {
  background: var(--el-color-warning);
}
.ai-task-caret {
  color: var(--xb-muted);
  transition: transform 0.2s ease;
}
.ai-task-caret.open {
  transform: rotate(180deg);
}
.ai-task-list {
  display: grid;
  gap: 5px;
  max-height: 158px;
  padding: 0 10px 8px;
  overflow-y: auto;
  scrollbar-width: thin;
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
.ai-task-expand {
  flex: 0 0 auto;
  margin-top: 2px;
  color: var(--xb-muted);
  transition: transform 0.2s ease;
}
.ai-task-expand.open {
  transform: rotate(180deg);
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
@keyframes ai-task-pulse {
  0% { box-shadow: 0 0 0 0 rgba(var(--xb-primary-rgb), 0.38); }
  70% { box-shadow: 0 0 0 5px rgba(var(--xb-primary-rgb), 0); }
  100% { box-shadow: 0 0 0 0 rgba(var(--xb-primary-rgb), 0); }
}
.ai-inline-task {
  margin-top: 8px;
  margin-bottom: 8px;
}
.ai-choice-card {
  display: grid;
  gap: 8px;
  margin-top: 8px;
  padding: 10px;
  border: 1px solid var(--xb-border);
  border-radius: 10px;
  background: rgba(var(--xb-fill-rgb), 0.04);
}
.ai-choice-question {
  margin: 0;
  color: var(--xb-text);
  font-size: 11px;
  line-height: 1.5;
}
.ai-choice-options {
  display: grid;
  gap: 6px;
}
.ai-choice-option {
  display: grid;
  gap: 2px;
  width: 100%;
  padding: 7px 9px;
  border: 1px solid var(--xb-border);
  border-radius: 8px;
  background: rgba(var(--xb-fill-rgb), 0.035);
  color: var(--xb-text);
  font: inherit;
  text-align: left;
  cursor: pointer;
  transition: border-color 0.15s ease, background 0.15s ease;
}
.ai-choice-option:hover:not(:disabled) {
  border-color: rgba(var(--xb-primary-rgb), 0.5);
  background: rgba(var(--xb-primary-rgb), 0.08);
}
.ai-choice-option:disabled {
  cursor: default;
  opacity: 0.55;
}
.ai-choice-option b {
  font-size: 11px;
}
.ai-choice-option small {
  color: var(--xb-muted);
  font-size: 9.5px;
  line-height: 1.35;
}
.ai-choice-answer {
  margin: 0;
  color: var(--xb-success);
  font-size: 10.5px;
}
.ai-choice-custom {
  display: block;
  color: var(--xb-muted);
  font-size: 9.5px;
}

.ai-messages {
  flex: 1;
  overflow-y: auto;
  padding: 14px;
  display: flex;
  flex-direction: column;
  gap: 14px;
  scrollbar-width: thin;
}
.ai-welcome {
  display: grid;
  gap: 12px;
  padding: 8px 2px;
  color: var(--xb-muted);
  font-size: 12px;
  line-height: 1.7;
}
.ai-welcome p {
  margin: 0;
  color: var(--xb-text);
}
.quick-prompts {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.quick-prompts button {
  border: 1px solid var(--xb-border);
  background: rgba(var(--xb-primary-rgb), 0.06);
  color: var(--xb-text);
  border-radius: 999px;
  padding: 6px 10px;
  font-size: 11px;
  cursor: pointer;
}
.quick-prompts button:hover {
  border-color: rgba(var(--xb-primary-rgb), 0.5);
}
.welcome-note {
  color: var(--xb-muted);
  font-size: 11px;
  opacity: 0.8;
}
.ai-msg {
  display: flex;
  gap: 8px;
  align-items: flex-start;
}
.ai-msg.user {
  flex-direction: row-reverse;
}
.ai-avatar {
  width: 26px;
  height: 26px;
  flex: 0 0 26px;
  border-radius: 9px;
  display: grid;
  place-items: center;
  font-size: 14px;
  color: var(--xb-primary);
  background: rgba(var(--xb-primary-rgb), 0.1);
  border: 1px solid rgba(var(--xb-primary-rgb), 0.22);
}
.ai-msg.user .ai-avatar {
  color: var(--xb-on-primary);
  background: var(--xb-primary);
  border-color: transparent;
}
.ai-msg-body {
  display: grid;
  gap: 6px;
  min-width: 0;
  max-width: calc(100% - 38px);
}
.ai-msg.user .ai-msg-body {
  justify-items: end;
}
.ai-bubble {
  border-radius: 12px;
  padding: 9px 11px;
  font-size: 12px;
  line-height: 1.7;
  white-space: pre-wrap;
  word-break: break-word;
  background: rgba(var(--xb-fill-rgb), 0.06);
  border: 1px solid var(--xb-border);
}
.ai-msg.user .ai-bubble {
  background: rgba(var(--xb-primary-rgb), 0.16);
  border-color: rgba(var(--xb-primary-rgb), 0.32);
}
.ai-msg.failed .ai-bubble {
  border-color: color-mix(in srgb, var(--el-color-danger) 45%, transparent);
  color: var(--el-color-danger);
}
.ai-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
}
.ai-action {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 3px 7px;
  border-radius: 7px;
  font-size: 10px;
  color: var(--xb-muted);
  border: 1px solid var(--xb-border);
  background: rgba(var(--xb-fill-rgb), 0.04);
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.ai-action :deep(svg) {
  color: var(--el-color-success);
}
.ai-action.failed {
  color: var(--el-color-danger);
  border-color: color-mix(in srgb, var(--el-color-danger) 42%, transparent);
}
.ai-action.failed :deep(svg) {
  color: var(--el-color-danger);
}
/* 失败动作直接带上原因，避免只看到「…失败」却不知道哪里失败。 */
.ai-action-reason {
  display: inline-block;
  max-width: 320px;
  margin-left: 2px;
  overflow: hidden;
  color: color-mix(in srgb, var(--el-color-danger) 72%, var(--xb-muted));
  font-size: 9.5px;
  font-style: normal;
  text-overflow: ellipsis;
  vertical-align: bottom;
  white-space: nowrap;
}
.thinking {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  color: var(--xb-muted);
}
.thinking i {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: var(--xb-primary);
  animation: ai-blink 1.1s infinite ease-in-out;
}
.thinking i:nth-child(2) {
  animation-delay: 0.16s;
}
.thinking i:nth-child(3) {
  animation-delay: 0.32s;
}
.thinking span {
  margin-left: 5px;
  font-size: 11px;
}
@keyframes ai-blink {
  0%, 80%, 100% { opacity: 0.25; transform: translateY(0); }
  40% { opacity: 1; transform: translateY(-2px); }
}
.ai-context {
  display: flex;
  align-items: center;
  gap: 6px;
  width: 100%;
  max-width: 900px;
  margin: 0 auto;
  padding: 8px 14px 0;
  flex-wrap: wrap;
}
.context-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 3px 7px;
  border-radius: 7px;
  font-size: 10px;
  color: var(--xb-muted);
  background: rgba(var(--xb-primary-rgb), 0.06);
  border: 1px solid rgba(var(--xb-primary-rgb), 0.18);
}
.context-hint {
  font-size: 10px;
  color: var(--xb-muted);
  opacity: 0.7;
}
.ai-project-note {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  width: 100%;
  max-width: 900px;
  margin: 0 auto 8px;
  padding: 0 14px;
  color: var(--xb-muted);
  font-size: 9.5px;
  line-height: 1.45;
}
.ai-project-note .el-icon {
  flex: 0 0 auto;
  margin-top: 2px;
  color: var(--xb-primary);
}

.ai-composer {
  padding: 10px 14px 14px;
  display: grid;
  gap: 0;
  border-top: 1px solid var(--xb-border);
}
.composer-inner {
  width: 100%;
  max-width: 900px;
  margin: 0 auto;
}
.composer-shell {
  display: grid;
  gap: 4px;
  padding: 7px 8px 6px;
  border: 1px solid var(--xb-border);
  border-radius: 15px;
  background: rgba(var(--xb-fill-rgb), 0.04);
  transition: border-color 0.16s ease, box-shadow 0.16s ease, background 0.16s ease;
}
.composer-shell:focus-within {
  border-color: rgba(var(--xb-primary-rgb), 0.55);
  background: rgba(var(--xb-fill-rgb), 0.055);
  box-shadow: 0 0 0 3px rgba(var(--xb-primary-rgb), 0.08);
}
.composer-input :deep(.el-textarea__inner) {
  min-height: 44px;
  padding: 4px 6px;
  border: 0;
  border-radius: 10px;
  background: transparent;
  color: var(--xb-text);
  box-shadow: none;
  font-size: 13px;
  line-height: 1.6;
}
.composer-input :deep(.el-textarea__inner:focus) {
  box-shadow: none;
}
.composer-actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 2px 4px 1px;
}
.composer-hint {
  color: var(--xb-muted);
  font-size: 10px;
}
.composer-send {
  height: 32px;
  padding: 0 14px;
}
.ai-messages {
  width: 100%;
  max-width: 980px;
  margin-inline: auto;
}
.ghost-btn,
.cta-btn {
  font-weight: 600;
}
.ghost-btn {
  background: rgba(var(--xb-fill-rgb), 0.04) !important;
  border: 1px solid var(--xb-border) !important;
  color: var(--xb-text) !important;
}
.cta-btn {
  background: linear-gradient(135deg, var(--xb-primary), var(--xb-primary-2)) !important;
  border: none !important;
  color: var(--xb-on-primary) !important;
}
.ai-settings {
  display: grid;
  grid-template-columns: 200px minmax(0, 1fr);
  gap: 16px;
  min-height: 400px;
}
:global(.ai-settings-dialog) {
  max-width: calc(100vw - 24px);
}
:global(.ai-settings-dialog .el-dialog__body) {
  max-height: min(72vh, 720px);
  overflow-y: auto;
}
.conn-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
  max-height: min(500px, 60vh);
  overflow-y: auto;
  padding-right: 4px;
}
.conn-item,
.conn-add {
  text-align: left;
  border: 1px solid var(--xb-border);
  background: rgba(var(--xb-fill-rgb), 0.04);
  color: var(--xb-text);
  border-radius: 10px;
  padding: 8px 10px;
  cursor: pointer;
  display: grid;
  gap: 2px;
}
.conn-item.active {
  border-color: rgba(var(--xb-primary-rgb), 0.55);
  background: rgba(var(--xb-primary-rgb), 0.1);
}
.conn-item b {
  font-size: 12px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.conn-item span,
.conn-item em {
  font-size: 10px;
  color: var(--xb-muted);
  font-style: normal;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.conn-item em.missing {
  color: var(--el-color-warning);
}
.conn-item em.current {
  color: var(--xb-primary);
}
.conn-add {
  display: flex;
  align-items: center;
  gap: 5px;
  color: var(--xb-primary);
  font-size: 11px;
}
.conn-form {
  display: grid;
  gap: 12px;
  align-content: start;
}
.form-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 10px;
}
.form-grid label {
  display: grid;
  gap: 5px;
  min-width: 0;
  font-size: 11px;
  color: var(--xb-muted);
}
.form-grid label.wide {
  grid-column: 1 / -1;
}
.form-grid label em {
  font-style: normal;
  color: var(--el-color-warning);
}
.form-grid label small {
  font-size: 10px;
  color: var(--xb-muted);
  opacity: 0.8;
}
.provider-hint {
  padding: 8px 10px;
  border-radius: 9px;
  border: 1px dashed var(--xb-border);
  color: var(--xb-muted);
  font-size: 11px;
  line-height: 1.6;
}
.link-btn {
  border: none;
  background: none;
  color: var(--xb-primary);
  font-size: 11px;
  cursor: pointer;
  padding: 0 4px;
}
.advanced {
  border: 1px solid var(--xb-border);
  border-radius: 9px;
  padding: 8px 10px;
}
.advanced summary {
  cursor: pointer;
  font-size: 11px;
  color: var(--xb-muted);
}
.advanced[open] summary {
  margin-bottom: 8px;
}
.advanced-note {
  margin: 6px 0 0;
  font-size: 10px;
  color: var(--xb-muted);
  line-height: 1.6;
}
.quota-summary {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr) auto;
  gap: 8px;
  align-items: end;
  padding: 9px 10px;
  border-radius: 10px;
  background: rgba(var(--xb-primary-rgb), 0.06);
  border: 1px solid rgba(var(--xb-primary-rgb), 0.18);
}
.quota-summary div {
  display: grid;
  gap: 3px;
}
.quota-summary span {
  font-size: 10px;
  color: var(--xb-muted);
}
.quota-summary b {
  font-size: 12px;
}
.quota-summary b.warn {
  color: var(--el-color-warning);
}
.quota-summary b.bad {
  color: var(--el-color-danger);
}
.form-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.form-actions .spacer {
  flex: 1;
}
.ghost-btn.mini {
  height: 28px;
  padding: 0 10px;
  font-size: 10px;
}
@media (max-width: 760px) {
  .ai-settings {
    grid-template-columns: 1fr;
  }
  .conn-list {
    max-height: 180px;
  }
  .form-grid {
    grid-template-columns: 1fr;
  }
}
@media (max-width: 520px) {
  .quota-pill span {
    display: none;
  }
  .quota-pill {
    width: 30px;
    padding: 0;
  }
}
</style>
