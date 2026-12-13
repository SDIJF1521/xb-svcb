<script setup lang="ts">
import { computed, markRaw, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import 'element-plus/es/components/notification/style/css'
import 'element-plus/es/components/message-box/style/css'
import { ElMessageBox, ElNotification } from 'element-plus'
import {
  ArrowRight,
  CircleCheck,
  Cpu,
  Grid,
  Refresh,
  Search,
  Setting,
  Shop,
  Upload,
  WarningFilled,
} from '@element-plus/icons-vue'
import { useRouter } from 'vue-router'
import { api, type HubJob, type PluginInfo, type PluginInstallResult, type PluginMarketItem, type PluginStatus } from '@/api'
import { translateUiText } from '@/i18n'
import { useTransfersStore } from '@/stores/transfers'
import {
  formatElapsed,
  pickPluginJob,
  pluginJobElapsed,
  pluginStageLabel,
} from '@/utils/pluginJobs'
import {
  filterInstalledPlugins,
  filterMarketItems,
  pageSlice,
} from '@/utils/pluginCatalog'

defineOptions({ name: 'PluginsPage' })
const router = useRouter()
const transfers = useTransfersStore()

const status = ref<PluginStatus>({
  enabled: false,
  market_url: '',
  market_default: '',
  market_custom: false,
  mirrors: [],
  development_dir: '',
  environment_dir: '',
  security: '',
})
const enabled = ref(false)
const marketUrl = ref('')
const plugins = ref<PluginInfo[]>([])
const market = ref<PluginMarketItem[]>([])
const saving = ref(false)
const savingMarket = ref(false)
const marketLoading = ref(false)
const localInstalling = ref(false)
const removingPluginId = ref('')
const pluginFileInput = ref<HTMLInputElement | null>(null)

// 市场加载状态：失败时清空列表并留下原因，避免旧数据冒充新结果。
const marketError = ref('')
const marketSource = ref('')
const marketMirrored = ref(false)
const marketFetchedAt = ref('')

// 搜索与分页（市场 / 已安装各一套）。
const marketQuery = ref('')
const marketPage = ref(1)
const marketPageSize = ref(12)
const installedQuery = ref('')
const installedPage = ref(1)
const installedPageSize = ref(12)
const dragActive = ref(false)
const PAGE_SIZES = [12, 24, 48]

// 分页签：一屏只展示一件事（商城 / 已安装 / 插件包），避免整页堆叠。
type PluginTab = 'market' | 'installed' | 'bundle'
const TAB_STORAGE_KEY = 'xb-plugins-tab'
function readStoredTab(): PluginTab {
  try {
    const saved = localStorage.getItem(TAB_STORAGE_KEY)
    if (saved === 'market' || saved === 'installed' || saved === 'bundle') return saved
  } catch {
    /* 隐私模式下 localStorage 可能不可用 */
  }
  return 'market'
}
const activeTab = ref<PluginTab>(readStoredTab())
watch(activeTab, (tab) => {
  try {
    localStorage.setItem(TAB_STORAGE_KEY, tab)
  } catch {
    /* ignore */
  }
})
const tabs = computed(() => [
  { id: 'market' as const, label: '插件商城', icon: markRaw(Shop), count: market.value.length },
  { id: 'installed' as const, label: '已安装插件', icon: markRaw(Grid), count: plugins.value.length },
  { id: 'bundle' as const, label: '插件包安装', icon: markRaw(Upload), count: null as number | null },
])
// 索引地址属于低频设置：默认收起，出错时自动展开提示改地址。
const showMarketSettings = ref(false)
watch(marketError, (error) => {
  if (error) showMarketSettings.value = true
})

const filteredMarket = computed(() => filterMarketItems(market.value, marketQuery.value))
const marketView = computed(() =>
  pageSlice(filteredMarket.value, marketPage.value, marketPageSize.value),
)
const filteredInstalled = computed(() =>
  filterInstalledPlugins(plugins.value, installedQuery.value),
)
const installedView = computed(() =>
  pageSlice(filteredInstalled.value, installedPage.value, installedPageSize.value),
)
const installedIds = computed(() => new Set(plugins.value.map((plugin) => plugin.id)))
const marketFetchedLabel = computed(() => {
  if (!marketFetchedAt.value) return ''
  const date = new Date(marketFetchedAt.value)
  return Number.isNaN(date.getTime())
    ? ''
    : date.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit', second: '2-digit' })
})

watch([marketQuery, marketPageSize], () => {
  marketPage.value = 1
})
watch([installedQuery, installedPageSize], () => {
  installedPage.value = 1
})
// 列表变短后当前页可能越界：跟着切片结果收敛，分页器不会停在空页上。
watch(
  () => marketView.value.page,
  (page) => {
    if (page !== marketPage.value) marketPage.value = page
  },
)
watch(
  () => installedView.value.page,
  (page) => {
    if (page !== installedPage.value) installedPage.value = page
  },
)

function errorMessage(error: unknown, fallback: string) {
  return error instanceof Error ? error.message : String(error || fallback)
}

function notify(type: 'success' | 'warning' | 'info' | 'error', message: string) {
  const titles = { success: '操作完成', warning: '需要注意', info: '提示', error: '操作失败' }
  ElNotification({
    type,
    title: translateUiText(titles[type]),
    message: translateUiText(message),
    position: 'top-right',
    customClass: 'xb-notification-center',
    // 顶部导航高 64px，提示下移避免压住导航。
    offset: 84,
    duration: type === 'error' ? 4200 : 2600,
    showClose: true,
  })
}
const notifySuccess = (message: string) => notify('success', message)
const notifyInfo = (message: string) => notify('info', message)
const notifyError = (message: string) => notify('error', message)

function installSuccessMessage(result: PluginInstallResult) {
  return result.message || (result.plugin?.path ? `插件已安装到：${result.plugin.path}` : '插件已安装')
}

function readFileAsBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onerror = () => reject(reader.error || new Error('无法读取插件包'))
    reader.onload = () => {
      const value = String(reader.result || '')
      resolve(value.includes(',') ? (value.split(',', 2)[1] || '') : value)
    }
    reader.readAsDataURL(file)
  })
}

async function load() {
  try {
    status.value = await api.getPluginStatus()
    enabled.value = status.value.enabled
    marketUrl.value = status.value.market_url || status.value.market_default || ''
    plugins.value = await api.listPlugins()
  } catch (error) {
    notifyError(errorMessage(error, '加载插件中心失败'))
  }
}

async function saveEnabled() {
  const previous = status.value.enabled
  saving.value = true
  try {
    const next = await api.configurePlugins({ enabled: enabled.value })
    if (next.ok === false) {
      enabled.value = previous
      notifyError(next.error || '保存失败')
      return
    }
    status.value = next
  } catch (error) {
    enabled.value = previous
    notifyError(errorMessage(error, '保存插件设置失败'))
  } finally {
    saving.value = false
  }
}

async function saveMarket(): Promise<boolean> {
  if (savingMarket.value) return false
  savingMarket.value = true
  try {
    const next = await api.configurePlugins({ market_url: marketUrl.value.trim() })
    if (next.ok === false) {
      notifyError(next.error || '商城地址无效')
      return false
    }
    status.value = next
    marketUrl.value = next.market_url || marketUrl.value
    return true
  } catch (error) {
    notifyError(errorMessage(error, '保存商城地址失败'))
    return false
  } finally {
    savingMarket.value = false
  }
}

async function reloadMarket(useSaved = false) {
  if (marketLoading.value) return
  if (!useSaved && !(await saveMarket())) return
  marketLoading.value = true
  marketError.value = ''
  try {
    const result = await api.fetchPluginMarket()
    if (!result.ok) {
      // 刷新失败就清空：宁可显示错误，也不要让上一次的列表冒充新结果。
      market.value = []
      marketError.value = result.error || '商城加载失败'
      notifyError(marketError.value)
      return
    }
    market.value = result.items || []
    marketSource.value = result.source_url || marketUrl.value
    marketMirrored.value = Boolean(result.mirrored)
    marketFetchedAt.value = new Date().toISOString()
    marketPage.value = 1
    if (!market.value.length) notifyInfo('商城中没有可安装的插件')
  } catch (error) {
    market.value = []
    marketError.value = errorMessage(error, '商城加载失败')
    notifyError(marketError.value)
  } finally {
    marketLoading.value = false
  }
}

async function resetMarketUrl() {
  marketUrl.value = status.value.market_default || ''
  await reloadMarket()
}

async function installFile(file: File | undefined | null) {
  if (!file || localInstalling.value) return
  if (file.size > 20 * 1024 * 1024) {
    notifyError('插件包超过 20 MB 限制')
    return
  }
  localInstalling.value = true
  try {
    const data = await readFileAsBase64(file)
    const result = await api.installPluginBundleData(file.name, data)
    if (!result.ok) {
      notifyError(result.error || '安装失败')
      return
    }
    notifySuccess(installSuccessMessage(result))
    await load()
  } catch (error) {
    notifyError(errorMessage(error, '安装本地插件包失败'))
  } finally {
    localInstalling.value = false
  }
}

function installLocal() {
  if (localInstalling.value) return
  const input = pluginFileInput.value
  if (!input) {
    notifyError('插件包选择器未就绪')
    return
  }
  input.value = ''
  input.click()
}

function installSelectedLocal(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  void installFile(file)
}

function onDrop(event: DragEvent) {
  dragActive.value = false
  void installFile(event.dataTransfer?.files?.[0])
}

function marketSubtitle(item: PluginMarketItem) {
  const parts: string[] = []
  if (item.module_name && item.module_name !== item.id) parts.push(item.module_name)
  if (item.version) parts.push(`v${item.version}`)
  if (item.author) parts.push(item.author)
  return parts.join(' · ') || item.id
}

// 商城插件下载走后台任务：卡片上显示进度条，传输中心（顶栏）也能看到同一条任务。
const installKeys = ref<Record<string, string>>({})
// 点击「安装」到后端返回任务 key 之间的短暂时段：立刻进入 loading，
// 避免用户以为按钮没反应而反复点击（后端会因此重复下载同一个插件包）。
const startingIds = ref<Set<string>>(new Set())
const handledPluginJobs = new Set<string>()
// 运行中的任务每秒刷新一次「已等待时长」，让「配置虚拟环境」阶段看起来仍在工作。
const nowTick = ref(Date.now())
let elapsedClock: ReturnType<typeof setInterval> | null = null

// 一次性把「商城条目 → 任务」算好。模板里不再对每张卡片反复遍历整个
// 任务列表：任务积累多时，那正是插件页卡顿 / 点击无响应的主要来源。
const pluginJobs = computed(() => {
  const map = new Map<string, HubJob>()
  for (const item of market.value) {
    const job = pickPluginJob(transfers.jobs, installKeys.value[item.id], item.bundle_url)
    if (job) map.set(item.id, job)
  }
  return map
})

function pluginJob(item: PluginMarketItem): HubJob | undefined {
  return pluginJobs.value.get(item.id)
}

function pluginJobRunning(item: PluginMarketItem): boolean {
  return pluginJob(item)?.status === 'running'
}

function pluginBusy(item: PluginMarketItem): boolean {
  return pluginJobRunning(item) || startingIds.value.has(item.id)
}

// 只有在有安装任务运行时才每秒刷新等待时长，空闲时不产生额外重渲染。
const hasRunningInstall = computed(() =>
  [...pluginJobs.value.values()].some((job) => job.status === 'running'),
)
function startElapsedClock() {
  if (elapsedClock) return
  elapsedClock = setInterval(() => {
    nowTick.value = Date.now()
  }, 1000)
}
function stopElapsedClock() {
  if (elapsedClock) clearInterval(elapsedClock)
  elapsedClock = null
}
watch(
  hasRunningInstall,
  (running) => {
    if (running) startElapsedClock()
    else stopElapsedClock()
  },
  { immediate: true },
)

function progressStatus(job: HubJob | undefined): '' | 'success' | 'exception' {
  if (!job) return ''
  if (job.status === 'failed') return 'exception'
  if (job.status === 'done') return 'success'
  return ''
}

function cardStageLabel(job: HubJob | undefined): string {
  if (!job) return ''
  const label = pluginStageLabel(job.stage) || (job.status === 'running' ? '安装中' : '')
  return label ? translateUiText(label) : ''
}

function cardElapsed(job: HubJob | undefined): string {
  return job ? formatElapsed(pluginJobElapsed(job, nowTick.value)) : ''
}

function cardJobMessage(job: HubJob | undefined): string {
  if (!job) return ''
  if (job.status === 'failed') return translateUiText(job.error || '下载失败')
  if (job.msg) return translateUiText(job.msg)
  return translateUiText(job.status === 'done' ? '插件已安装' : '')
}

async function installMarket(item: PluginMarketItem) {
  const url = item.bundle_url || ''
  if (!url) {
    notifyInfo('该商城条目没有提供可安装的插件包')
    return
  }
  if (pluginBusy(item)) return
  startingIds.value = new Set(startingIds.value).add(item.id)
  try {
    const result = await api.startPluginMarketInstall(url, item.name)
    if (!result.ok || !result.key) {
      notifyError(result.error || '安装商城插件失败')
      return
    }
    installKeys.value = { ...installKeys.value, [item.id]: result.key }
    handledPluginJobs.delete(result.key)
    // 传输中心负责轮询，这里只需要确保它在跑。
    transfers.start()
    await transfers.refresh()
  } catch (error) {
    notifyError(errorMessage(error, '安装商城插件失败'))
  } finally {
    const next = new Set(startingIds.value)
    next.delete(item.id)
    startingIds.value = next
  }
}

// 任务结束（完成 / 失败）时提示一次并刷新已安装列表。保留 installKeys，
// 让卡片继续显示「已完成」，直到任务被清理或用户重新安装。
watch(
  () => transfers.jobs.filter((job) => job.phase === 'plugin-download').map((job) => `${job.key}:${job.status}`).join('|'),
  () => {
    const alive = new Set(transfers.jobs.map((job) => job.key))
    for (const key of handledPluginJobs) {
      if (!alive.has(key)) handledPluginJobs.delete(key)
    }
    for (const job of transfers.jobs) {
      if (job.phase !== 'plugin-download') continue
      if (job.status === 'running' || handledPluginJobs.has(job.key)) continue
      handledPluginJobs.add(job.key)
      if (job.status === 'done') {
        notifySuccess(job.msg || '插件已安装')
        void load()
      } else {
        notifyError(job.error || '插件下载失败')
      }
    }
  },
)

async function togglePlugin(plugin: PluginInfo, value: string | number | boolean) {
  const next = Boolean(value)
  if (next && plugin.runtime !== 'frontend') {
    try {
      await ElMessageBox.confirm(
        translateUiText('此插件包含 Python 代码，将以当前用户权限运行，可能访问文件、网络或启动进程。请仅启用你信任且已检查来源的插件。'),
        translateUiText('启用 Python 插件'),
        { type: 'warning', confirmButtonText: translateUiText('我信任并启用'), cancelButtonText: translateUiText('取消') },
      )
    } catch { return }
  }
  try {
    if (await api.setPluginEnabled(plugin.id, next)) {
      plugin.enabled = next
      plugin.last_error = ''
    } else {
      await load()
      const current = plugins.value.find((item) => item.id === plugin.id)
      notifyError(current?.last_error || (next ? '插件入口加载失败，未启用。请检查 Python 版本和插件日志。' : '更新插件状态失败'))
    }
  } catch (error) {
    notifyError(errorMessage(error, next ? '启用插件失败' : '禁用插件失败'))
  }
}

function runtimeLabel(runtime: PluginInfo['runtime']) {
  return ({ frontend: '纯前端', python: '纯 Python', hybrid: '前端 + Python' })[runtime]
}
function permissionSummary(permissions: string[]) {
  return permissions.includes('python.execute') ? '包含可执行代码' : `${permissions.length} 项权限`
}
function environmentLabel(plugin: PluginInfo) {
  const runtime = plugin.runtime_status
  if (!runtime?.ready) return '独立环境未就绪'
  const version = runtime.python_version ? ` · Python ${runtime.python_version}` : ''
  return `${runtime.mode === 'bundled' ? '独立环境 · 离线依赖' : '独立环境'}${version}`
}
function pluginError(plugin: PluginInfo) {
  return plugin.last_error || (plugin.runtime_status?.ready === false ? plugin.runtime_status.error : '')
}
function openPlugin(plugin: PluginInfo) {
  const page = plugin.pages[0]
  if (page) router.push(`/plugins/${plugin.id}/${page.id}`)
  else if (plugin.frontend?.entry) router.push(`/plugins/${plugin.id}/app`)
}
async function removePlugin(id: string) {
  if (removingPluginId.value) return
  const hasEnvironment = Boolean(plugins.value.find((item) => item.id === id)?.runtime_status?.managed)
  const prompt = hasEnvironment
    ? '卸载会删除此插件的文件、数据和独立虚拟环境，且不会影响其他插件。是否继续？'
    : '卸载会删除此插件的文件和数据，是否继续？'
  try {
    await ElMessageBox.confirm(translateUiText(prompt), translateUiText('卸载插件'), { type: 'warning' })
  } catch { return }
  removingPluginId.value = id
  try {
    if (await api.uninstallPlugin(id)) {
      notifySuccess(hasEnvironment ? '插件及其独立环境已卸载' : '插件已卸载')
      await load()
    } else {
      await load()
      const current = plugins.value.find((item) => item.id === id)
      notifyError(current?.last_error || '卸载插件失败，请检查是否有文件正被占用')
    }
  } catch (error) {
    notifyError(errorMessage(error, '卸载插件失败'))
  } finally {
    removingPluginId.value = ''
  }
}

onMounted(async () => {
  await load()
  // 默认商城开箱可用：进页面就拉一次索引（失败会在市场区显示原因）。
  await reloadMarket(true)
})

onBeforeUnmount(() => {
  stopElapsedClock()
})
</script>

<template>
  <div class="page">
    <header class="page-head">
      <div class="heading-wrap">
        <div class="heading-icon"><el-icon><Grid /></el-icon></div>
        <div>
          <p class="eyebrow">EXTENSIONS</p>
          <h1>{{ translateUiText('插件中心') }}</h1>
          <p class="page-sub">{{ translateUiText('管理本机插件、浏览商城并安装插件包') }}</p>
        </div>
      </div>
      <div class="master-control" :class="{ active: enabled }">
        <span class="master-state"><i></i>{{ translateUiText(enabled ? '插件功能已开启' : '插件功能已关闭') }}</span>
        <el-switch v-model="enabled" :loading="saving" @change="saveEnabled" />
      </div>
    </header>

    <div class="status-banner" :class="{ active: enabled }">
      <el-icon class="status-mark"><CircleCheck v-if="enabled" /><WarningFilled v-else /></el-icon>
      <div class="status-copy">
        <strong>{{ translateUiText(enabled ? '插件运行时已启用' : '插件运行时处于关闭状态') }}</strong>
        <span>{{ translateUiText(status.security) }}</span>
      </div>
      <span class="status-count">{{ translateUiText(`${plugins.length} 个已安装`) }}</span>
    </div>

    <!-- 分页签：商城 / 已安装 / 插件包，一屏只展示一件事 -->
    <nav class="tabs" role="tablist">
      <button
        v-for="tab in tabs"
        :key="tab.id"
        type="button"
        role="tab"
        class="tab"
        :class="{ active: activeTab === tab.id }"
        :aria-selected="activeTab === tab.id"
        @click="activeTab = tab.id"
      >
        <el-icon class="tab-icon"><component :is="tab.icon" /></el-icon>
        <span>{{ translateUiText(tab.label) }}</span>
        <span v-if="tab.count !== null" class="tab-count">{{ tab.count }}</span>
      </button>
    </nav>

    <!-- 商城：索引设置 + 搜索 / 分页 -->
    <div v-show="activeTab === 'market'" class="tab-panel" role="tabpanel">
      <div class="glass market-config">
        <div class="market-config-head">
          <p v-if="marketError" class="market-error">
            <el-icon><WarningFilled /></el-icon>
            <span>{{ translateUiText(marketError) }}</span>
          </p>
          <p v-else-if="marketFetchedAt" class="market-meta">
            <b>{{ translateUiText(`${market.length} 个商城插件`) }}</b>
            · {{ marketMirrored ? translateUiText('镜像加速') : translateUiText('直连') }}
            · {{ translateUiText(`更新于 ${marketFetchedLabel}`) }}
            <span v-if="marketSource" class="market-source" :title="marketSource">{{ marketSource }}</span>
          </p>
          <p v-else class="market-meta">{{ translateUiText('尚未读取商城索引') }}</p>
          <div class="market-config-actions">
            <el-button size="small" @click="showMarketSettings = !showMarketSettings">
              <el-icon class="el-icon--left"><Setting /></el-icon>{{ translateUiText('商城设置') }}
            </el-button>
            <el-button type="primary" size="small" :loading="marketLoading" @click="reloadMarket()">
              <el-icon class="el-icon--left"><Refresh /></el-icon>{{ translateUiText('刷新商城') }}
            </el-button>
          </div>
        </div>
        <div v-show="showMarketSettings" class="market-config-body">
          <div class="market-row">
            <label for="market-url">{{ translateUiText('商城索引') }}</label>
            <el-input
              id="market-url"
              v-model="marketUrl"
              clearable
              :placeholder="status.market_default || 'https://raw.githubusercontent.com/<owner>/<repo>/<branch>/market.json'"
              @keyup.enter="reloadMarket()"
            />
          </div>
          <div class="market-actions">
            <el-button size="small" :loading="savingMarket" @click="saveMarket">{{ translateUiText('保存地址') }}</el-button>
            <el-button size="small" :disabled="!status.market_custom" @click="resetMarketUrl">{{ translateUiText('恢复默认商城') }}</el-button>
            <span class="hint">{{ translateUiText('默认商城') }}：<code>{{ status.market_default }}</code></span>
          </div>
          <p class="mirror-note">
            {{ translateUiText('部分网络访问 GitHub 会被 DNS 污染；拉取索引与下载插件包都会自动按「直连 → 镜像 → jsDelivr」重试。') }}
          </p>
        </div>
      </div>

      <div class="list-toolbar">
        <el-input v-model="marketQuery" class="search" clearable :placeholder="translateUiText('搜索插件：名称 / ID / 作者 / 标签')">
          <template #prefix><el-icon><Search /></el-icon></template>
        </el-input>
        <el-select v-model="marketPageSize" class="size-select" size="default">
          <el-option v-for="size in PAGE_SIZES" :key="size" :label="translateUiText(`${size} / 页`)" :value="size" />
        </el-select>
      </div>
      <div v-if="marketLoading" class="empty glass">
        <el-icon class="empty-icon spin"><Refresh /></el-icon>
        <p class="empty-title">{{ translateUiText('正在读取商城…') }}</p>
      </div>
      <div v-else-if="marketView.items.length" class="plugin-grid">
        <article v-for="item in marketView.items" :key="item.id" class="plugin-card glass">
          <div class="plugin-title">
            <div class="plugin-identity">
              <div class="plugin-avatar market"><el-icon><Grid /></el-icon></div>
              <div>
                <h3>{{ item.name }}</h3>
                <span>{{ marketSubtitle(item) }}</span>
              </div>
            </div>
            <span class="tag">{{ translateUiText(item.is_official ? '官方' : '商城') }}</span>
          </div>
          <p>{{ item.description || translateUiText('暂无说明') }}</p>
          <div v-if="item.tags?.length" class="market-tags">
            <el-tag v-for="tag in item.tags" :key="tag.label" size="small" effect="plain">{{ tag.label }}</el-tag>
          </div>
          <!-- 安装进度：与传输中心是同一条任务，下载完成后继续显示虚拟环境 / 依赖阶段 -->
          <div v-if="pluginJob(item)" class="install-progress">
            <div class="install-progress-head">
              <span class="install-stage" :class="pluginJob(item)?.status">{{ cardStageLabel(pluginJob(item)) }}</span>
              <span v-if="pluginJobRunning(item)" class="install-elapsed">{{ cardElapsed(pluginJob(item)) }}</span>
            </div>
            <el-progress
              :percentage="Math.round(pluginJob(item)?.pct || 0)"
              :stroke-width="5"
              :show-text="false"
              :status="progressStatus(pluginJob(item))"
              :indeterminate="pluginJobRunning(item) && !(pluginJob(item)?.pct || 0)"
              striped
              :striped-flow="pluginJobRunning(item)"
            />
            <span class="install-progress-msg" :class="pluginJob(item)?.status">
              {{ cardJobMessage(pluginJob(item)) }}
            </span>
          </div>
          <footer>
            <span class="author">{{ item.author || item.project_link || translateUiText('未知作者') }}</span>
            <span class="card-actions">
              <el-tag v-if="installedIds.has(item.id)" size="small" type="success" effect="plain">{{ translateUiText('已安装') }}</el-tag>
              <el-button
                size="small"
                :disabled="!item.bundle_url || pluginBusy(item)"
                :loading="pluginBusy(item)"
                @click="installMarket(item)"
              >
                {{ translateUiText(!item.bundle_url ? '仅索引' : installedIds.has(item.id) ? '重新安装' : '安装') }}
                <el-icon><ArrowRight /></el-icon>
              </el-button>
            </span>
          </footer>
        </article>
      </div>
      <div v-else class="empty glass">
        <el-icon class="empty-icon"><Search /></el-icon>
        <p class="empty-title">{{ translateUiText(marketQuery ? '没有匹配的商城插件' : '商城中还没有插件') }}</p>
        <p class="empty-sub">{{ translateUiText(marketQuery ? '换个关键词试试，或清空搜索框。' : '展开「商城设置」检查索引地址，或到「插件包安装」用本地文件安装。') }}</p>
      </div>
      <div v-if="filteredMarket.length > marketPageSize" class="pager">
        <span class="pager-total">
          {{ translateUiText(`第 ${marketView.page} / ${marketView.pageCount} 页 · 共 ${filteredMarket.length} 个`) }}
        </span>
        <el-pagination
          background
          :total="filteredMarket.length"
          :page-size="marketPageSize"
          :current-page="marketView.page"
          :pager-count="7"
          layout="prev, pager, next, jumper"
          @current-change="(page: number) => (marketPage = page)"
        />
      </div>
    </div>

    <!-- 已安装：搜索 / 分页 / 管理 -->
    <div v-show="activeTab === 'installed'" class="tab-panel" role="tabpanel">
      <p class="panel-hint">{{ translateUiText('每个插件都需要单独授权后才能运行；卸载会删除插件文件与独立环境。') }}</p>
      <div class="list-toolbar">
        <el-input v-model="installedQuery" class="search" clearable :placeholder="translateUiText('搜索已安装：名称 / ID / 作者')">
          <template #prefix><el-icon><Search /></el-icon></template>
        </el-input>
        <el-select v-model="installedPageSize" class="size-select" size="default">
          <el-option v-for="size in PAGE_SIZES" :key="size" :label="translateUiText(`${size} / 页`)" :value="size" />
        </el-select>
      </div>
      <div v-if="installedView.items.length" class="plugin-grid">
        <article v-for="plugin in installedView.items" :key="plugin.id" class="plugin-card glass">
          <div class="plugin-title">
            <div class="plugin-identity">
              <div class="plugin-avatar" :class="plugin.runtime">
                <el-icon><component :is="plugin.runtime === 'frontend' ? Grid : Cpu" /></el-icon>
              </div>
              <div>
                <h3>{{ plugin.name }}</h3>
                <span>{{ plugin.id }} · v{{ plugin.version }}</span>
              </div>
            </div>
            <el-switch
              :model-value="plugin.enabled"
              :disabled="plugin.runtime_status?.ready === false && !plugin.enabled"
              inline-prompt
              :active-text="translateUiText('开')"
              :inactive-text="translateUiText('关')"
              @change="togglePlugin(plugin, $event)"
            />
          </div>
          <div class="runtime-row">
            <span class="runtime-tag" :class="plugin.runtime">{{ translateUiText(runtimeLabel(plugin.runtime)) }}</span>
            <span
              v-if="plugin.runtime_status?.managed"
              class="environment-tag"
              :class="{ ready: plugin.runtime_status.ready }"
              :title="plugin.runtime_status.path"
            >{{ translateUiText(environmentLabel(plugin)) }}</span>
            <span v-if="plugin.permissions.length" class="permission-text">{{ translateUiText(permissionSummary(plugin.permissions)) }}</span>
          </div>
          <div v-if="pluginError(plugin)" class="plugin-error" :title="pluginError(plugin)">
            <el-icon><WarningFilled /></el-icon><span>{{ pluginError(plugin) }}</span>
          </div>
          <p>{{ plugin.description || translateUiText('暂无说明') }}</p>
          <footer>
            <span class="author">{{ plugin.author || translateUiText('未知作者') }}</span>
            <span class="card-actions">
              <el-button
                v-if="plugin.pages.length || plugin.frontend?.entry"
                size="small"
                :disabled="!enabled || !plugin.enabled"
                @click="openPlugin(plugin)"
              >{{ translateUiText('打开') }}</el-button>
              <el-button
                size="small"
                type="danger"
                plain
                :loading="removingPluginId === plugin.id"
                :disabled="Boolean(removingPluginId)"
                @click="removePlugin(plugin.id)"
              >{{ translateUiText('卸载') }}</el-button>
            </span>
          </footer>
        </article>
      </div>
      <div v-else class="empty glass">
        <el-icon class="empty-icon"><Grid /></el-icon>
        <p class="empty-title">{{ translateUiText(installedQuery ? '没有匹配的已安装插件' : '尚未安装任何插件') }}</p>
        <p class="empty-sub">{{ translateUiText(installedQuery ? '清空搜索框查看全部。' : '到「插件商城」安装，或用「插件包安装」导入本地文件。') }}</p>
      </div>
      <div v-if="filteredInstalled.length > installedPageSize" class="pager">
        <span class="pager-total">
          {{ translateUiText(`第 ${installedView.page} / ${installedView.pageCount} 页 · 共 ${filteredInstalled.length} 个`) }}
        </span>
        <el-pagination
          background
          :total="filteredInstalled.length"
          :page-size="installedPageSize"
          :current-page="installedView.page"
          :pager-count="7"
          layout="prev, pager, next, jumper"
          @current-change="(page: number) => (installedPage = page)"
        />
      </div>
    </div>

    <!-- 插件包安装 -->
    <div v-show="activeTab === 'bundle'" class="tab-panel" role="tabpanel">
      <div
        class="dropzone glass"
        :class="{ 'is-dragover': dragActive }"
        @dragenter.prevent="dragActive = true"
        @dragover.prevent="dragActive = true"
        @dragleave.prevent="dragActive = false"
        @drop.prevent="onDrop"
      >
        <el-icon class="dz-icon"><Upload /></el-icon>
        <p class="dz-main">
          {{ translateUiText('把插件包拖到这里，或') }}
          <button class="link-btn" :disabled="localInstalling" @click="installLocal">{{ translateUiText('选择文件') }}</button>
        </p>
        <p class="dz-sub">{{ translateUiText('单包最大 20 MB；Python / 混合插件会在数据目录创建独立虚拟环境。') }}</p>
        <input
          ref="pluginFileInput"
          class="plugin-file-input"
          type="file"
          accept=".xbplugin,.zip,application/zip"
          @change="installSelectedLocal"
        />
      </div>
      <p class="environment-note">
        {{ translateUiText('插件目录') }}：<code>{{ status.development_dir || translateUiText('加载中…') }}</code>
        <br>
        {{ translateUiText('运行环境目录') }}：<code>{{ status.environment_dir }}</code>
      </p>
    </div>
  </div>
</template>

<style scoped>
.page { max-width: var(--xb-page-max, 1240px); margin: 0 auto; padding: 34px var(--xb-page-gutter, 28px) 70px; }
.page-head, .market-row, .market-actions, .plugin-title, footer { display: flex; align-items: center; justify-content: space-between; gap: 18px; }
.page-head { margin-bottom: 18px; }
.heading-wrap { display: flex; align-items: center; gap: 15px; }
.heading-icon { width: 48px; height: 48px; display: grid; place-items: center; color: var(--xb-on-primary); font-size: 23px; border-radius: 12px; background: linear-gradient(135deg, var(--xb-primary), var(--xb-primary-2)); box-shadow: 0 0 24px rgba(var(--xb-primary-rgb), .25); }
.eyebrow { color: var(--xb-primary); font-family: ui-monospace, SFMono-Regular, Menlo, monospace; margin: 0 0 7px; font-size: 11px; letter-spacing: .08em; }
.page-head h1 { margin-bottom: 6px; font-size: 30px; letter-spacing: .01em; }
.page-sub, .plugin-card p { color: var(--xb-muted); margin-bottom: 0; }
.plugin-error { color: var(--xb-warn); }
.master-control { display: flex; align-items: center; gap: 13px; padding: 10px 13px 10px 15px; border: 1px solid var(--xb-border); border-radius: 10px; background: rgba(var(--xb-fill-rgb), .035); }
.master-control.active { border-color: rgba(var(--xb-success-rgb), .4); background: rgba(var(--xb-success-rgb), .07); }
.master-state { display: inline-flex; align-items: center; gap: 8px; color: var(--xb-muted); font-size: 12px; white-space: nowrap; }
.master-control.active .master-state { color: var(--xb-success); }
.master-state i { width: 7px; height: 7px; border-radius: 50%; background: currentColor; box-shadow: 0 0 10px currentColor; }
.status-banner { display: flex; align-items: center; gap: 13px; min-height: 62px; margin-bottom: 25px; padding: 13px 16px; border: 1px solid rgba(var(--xb-warn-rgb), .28); border-left: 3px solid var(--xb-warn); border-radius: 8px; background: rgba(var(--xb-warn-rgb), .065); }
.status-banner.active { border-color: rgba(var(--xb-success-rgb), .3); border-left-color: var(--xb-success); background: rgba(var(--xb-success-rgb), .065); }
.status-mark { width: 32px; height: 32px; display: grid; place-items: center; flex-shrink: 0; color: var(--xb-warn); font-size: 19px; }
.status-banner.active .status-mark { color: var(--xb-success); }
.status-copy { display: grid; gap: 4px; flex: 1; }
.status-copy strong { color: var(--xb-text); font-size: 13px; }
.status-copy span { color: var(--xb-muted); font-size: 12px; }
.status-count, .section-note { color: var(--xb-muted); font: 10px ui-monospace, SFMono-Regular, Menlo, monospace; letter-spacing: .06em; white-space: nowrap; }
/* 分页签：商城 / 已安装 / 插件包 */
.tabs { display: flex; gap: 6px; margin-bottom: 18px; padding: 5px; border: 1px solid var(--xb-border); border-radius: 12px; background: rgba(var(--xb-fill-rgb), .035); overflow-x: auto; }
.tab { display: inline-flex; align-items: center; gap: 8px; padding: 9px 16px; border: 0; border-radius: 9px; background: transparent; color: var(--xb-muted); font-size: 13px; font-weight: 600; white-space: nowrap; cursor: pointer; transition: color .15s ease, background .15s ease; }
.tab:hover { color: var(--xb-text); background: rgba(var(--xb-fill-rgb), .07); }
.tab.active { color: var(--xb-text); background: rgba(var(--xb-primary-rgb), .16); box-shadow: inset 0 0 0 1px rgba(var(--xb-primary-rgb), .35); }
.tab-icon { font-size: 15px; }
.tab.active .tab-icon { color: var(--xb-primary); }
.tab-count { min-width: 20px; padding: 1px 7px; border-radius: 999px; background: rgba(var(--xb-fill-rgb), .12); font-size: 10.5px; font-weight: 600; text-align: center; }
.tab.active .tab-count { color: var(--xb-primary); background: rgba(var(--xb-primary-rgb), .25); }
.tab-panel { animation: xb-tab-in .18s ease; }
@keyframes xb-tab-in { from { opacity: 0; transform: translateY(4px); } to { opacity: 1; transform: none; } }
.panel-hint { margin: 0 0 12px; color: var(--xb-muted); font-size: 12px; }
/* 商城状态条 + 可收起的索引设置 */
.market-config { margin-bottom: 15px; padding: 13px 18px; }
.market-config-head { display: flex; align-items: center; justify-content: space-between; gap: 14px; flex-wrap: wrap; }
.market-config-head .market-meta, .market-config-head .market-error { margin: 0; }
.market-config-actions { display: inline-flex; align-items: center; gap: 8px; flex-shrink: 0; }
.market-config-body { margin-top: 13px; padding-top: 13px; border-top: 1px solid var(--xb-border); }
.glass { background: var(--xb-panel); border: 1px solid var(--xb-border); border-radius: 8px; backdrop-filter: blur(15px); }
.market-row { gap: 12px; }
.market-row label { min-width: 72px; color: var(--xb-text); font-size: 12px; font-weight: 650; }
.market-row :deep(.el-input) { flex: 1; }
.market-row :deep(.el-input__wrapper) { min-height: 40px; background: rgba(var(--xb-fill-rgb), .045); box-shadow: 0 0 0 1px var(--xb-border) inset; }
.market-actions { justify-content: flex-start; gap: 10px; margin-top: 12px; flex-wrap: wrap; }
.market-actions .hint { color: var(--xb-muted); font-size: 11px; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.market-actions code, .environment-note code { color: var(--xb-primary); overflow-wrap: anywhere; }
.market-error { display: flex; align-items: flex-start; gap: 8px; margin: 12px 0 0; padding: 9px 12px; color: var(--xb-warn); border-left: 3px solid var(--xb-warn); border-radius: 6px; background: rgba(var(--xb-warn-rgb), .08); font-size: 12px; line-height: 1.5; overflow-wrap: anywhere; }
.market-meta { display: flex; align-items: center; flex-wrap: wrap; gap: 6px; margin: 12px 0 0; color: var(--xb-muted); font-size: 11.5px; }
.market-meta b { color: var(--xb-text); }
.market-source { max-width: 520px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; opacity: .75; }
.mirror-note { margin: 10px 0 0; color: var(--xb-muted); font-size: 11px; line-height: 1.6; }
.list-toolbar { display: flex; align-items: center; gap: 12px; margin-bottom: 15px; flex-wrap: wrap; }
.list-toolbar .search { flex: 1; min-width: 220px; }
.list-toolbar .size-select { width: 128px; flex-shrink: 0; }
.plugin-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 15px; }
.plugin-card { position: relative; min-height: 188px; padding: 19px; display: flex; flex-direction: column; gap: 15px; overflow: hidden; transition: border-color .2s ease, transform .2s ease, box-shadow .2s ease; }
.plugin-card::before { content: ''; position: absolute; inset: 0 0 auto; height: 2px; background: linear-gradient(90deg, var(--xb-primary), transparent); opacity: .55; }
.plugin-card:hover { border-color: rgba(var(--xb-primary-rgb), .45); transform: translateY(-2px); box-shadow: 0 12px 30px rgba(0, 0, 0, .22); }
.plugin-card h3 { font-size: 16px; margin-bottom: 4px; }
.plugin-identity { display: flex; align-items: center; gap: 12px; min-width: 0; }
.plugin-avatar { width: 38px; height: 38px; display: grid; place-items: center; flex-shrink: 0; color: var(--xb-primary); border: 1px solid rgba(var(--xb-primary-rgb), .3); border-radius: 10px; background: rgba(var(--xb-primary-rgb), .1); font-size: 18px; }
.plugin-avatar.python, .plugin-avatar.hybrid { color: var(--xb-warn); border-color: rgba(var(--xb-warn-rgb), .3); background: rgba(var(--xb-warn-rgb), .1); }
.plugin-identity > div:last-child { min-width: 0; }
.plugin-identity span { display: block; color: var(--xb-muted); font-size: 11px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tag { flex-shrink: 0; padding: 2px 8px; border: 1px solid var(--xb-border); border-radius: 999px; color: var(--xb-muted); font-size: 10px; }
.market-tags { display: flex; flex-wrap: wrap; gap: 6px; margin-top: -4px; }
/* 卡片内联安装进度（下载 → 校验 → 虚拟环境 → 依赖） */
.install-progress { display: grid; gap: 5px; margin-top: -6px; }
.install-progress-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.install-stage { min-width: 0; padding: 1px 7px; border: 1px solid rgba(var(--xb-primary-rgb), .3); border-radius: 999px; color: var(--xb-primary); background: rgba(var(--xb-primary-rgb), .08); font-size: 10px; font-weight: 650; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.install-stage.done { color: var(--xb-success); border-color: rgba(var(--xb-success-rgb), .32); background: rgba(var(--xb-success-rgb), .08); }
.install-stage.failed { color: var(--xb-warn); border-color: rgba(var(--xb-warn-rgb), .32); background: rgba(var(--xb-warn-rgb), .08); }
.install-elapsed { flex-shrink: 0; color: var(--xb-muted); font: 10px ui-monospace, SFMono-Regular, Menlo, monospace; }
.install-progress-msg { color: var(--xb-muted); font-size: 11px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.install-progress-msg.failed { color: var(--xb-warn); }
.install-progress-msg.done { color: var(--xb-success); }
.plugin-card footer { margin-top: auto; font-size: 11px; color: var(--xb-muted); }
.card-actions { display: inline-flex; align-items: center; gap: 8px; flex-shrink: 0; }
.runtime-row { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; margin-top: -5px; }
.runtime-tag, .environment-tag { padding: 3px 7px; border: 1px solid var(--xb-border); border-radius: 5px; color: var(--xb-muted); background: rgba(var(--xb-fill-rgb), .045); font-size: 10px; }
.environment-tag.ready { color: var(--xb-success); border-color: rgba(var(--xb-success-rgb), .3); background: rgba(var(--xb-success-rgb), .07); }
.runtime-tag.python, .runtime-tag.hybrid { color: var(--xb-warn); border-color: rgba(var(--xb-warn-rgb), .32); background: rgba(var(--xb-warn-rgb), .08); }
.permission-text { color: var(--xb-muted); font-size: 10px; }
.plugin-error { display: flex; align-items: flex-start; gap: 7px; margin-top: -4px; padding: 8px 10px; border-left: 3px solid var(--xb-warn); background: rgba(var(--xb-warn-rgb), .08); font-size: 11px; line-height: 1.45; }
.plugin-error .el-icon { margin-top: 2px; flex-shrink: 0; }
.plugin-error span { display: -webkit-box; overflow: hidden; overflow-wrap: anywhere; -webkit-box-orient: vertical; -webkit-line-clamp: 2; }
.pager { display: flex; align-items: center; justify-content: space-between; gap: 15px; margin-top: 18px; padding: 10px 14px; border: 1px solid var(--xb-border); border-radius: 8px; background: rgba(var(--xb-fill-rgb), .03); flex-wrap: wrap; }
.pager-total { color: var(--xb-muted); font-size: 12px; }
.empty { padding: 34px 22px; text-align: center; }
.empty-icon { font-size: 30px; color: var(--xb-muted); opacity: .7; }
.empty-title { margin: 10px 0 4px; color: var(--xb-text); font-size: 14px; }
.empty-sub { color: var(--xb-muted); font-size: 12px; margin: 0; }
.dropzone { display: grid; place-items: center; gap: 6px; padding: 30px 22px; text-align: center; border-style: dashed; border-width: 1px; transition: border-color .2s ease, background .2s ease; }
.dropzone.is-dragover { border-color: var(--xb-primary); background: rgba(var(--xb-primary-rgb), .08); }
.dz-icon { font-size: 26px; color: var(--xb-primary); }
.dz-main { margin: 0; color: var(--xb-text); font-size: 13px; }
.dz-sub { margin: 0; color: var(--xb-muted); font-size: 11.5px; }
.link-btn { padding: 0; border: 0; background: none; color: var(--xb-primary); font-size: 13px; text-decoration: underline; cursor: pointer; }
.link-btn:disabled { color: var(--xb-muted); cursor: default; }
.plugin-file-input { display: none; }
.environment-note { margin: 14px 0 0; color: var(--xb-muted); font-size: 11px; line-height: 1.7; }
.spin { animation: xb-spin 1.1s linear infinite; }
@keyframes xb-spin { to { transform: rotate(360deg); } }
@media (max-width: 720px) {
  .page { padding: 24px 15px 52px; }
  .page-head, .market-row, .market-actions { align-items: stretch; flex-direction: column; }
  .master-control { justify-content: space-between; }
  .status-banner { align-items: flex-start; }
  .status-count, .section-note { display: none; }
  .market-actions .hint { white-space: normal; }
  .list-toolbar .size-select { width: 100%; }
}
</style>
