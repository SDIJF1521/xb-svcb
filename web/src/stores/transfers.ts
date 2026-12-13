import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { api, type HubJob, type HubUploadOptions } from '@/api'
import { useModelsStore } from './models'

/**
 * 后台传输任务中心：模型、PyMSS、音乐、工作流与插件下载统一展示。
 *
 * - 通过各服务启动后台任务；hub_list_jobs 返回统一任务结构。
 * - 一个全局轮询循环（在布局挂载时 start）拉取所有任务进度，
 *   因此切换页面也不会丢失进度，可在顶栏「传输」面板随时查看。
 * - 任务由后端内存维护（进程重启即清空），前端只负责展示与触发。
 *
 * 性能约定：轮询结果没有实际变化时不替换 `jobs` 数组，避免每 800ms
 * 触发整页重渲染；没有运行中任务时降低轮询频率。插件中心长时间停留
 * 后按钮失灵，很大一部分原因就是任务列表和重渲染次数随时间线性增长。
 */
export const useTransfersStore = defineStore('transfers', () => {
  const jobs = ref<HubJob[]>([])
  const polling = ref(false)
  const POLL_ACTIVE_MS = 700
  const POLL_IDLE_MS = 4000
  let timer: ReturnType<typeof setTimeout> | null = null
  let refreshPromise: Promise<void> | null = null
  let started = false
  let lastSignature = ''
  // 已提示过完成的任务 key，避免重复刷新本地模型 / 重复提示
  const settled = new Set<string>()

  const activeCount = computed(
    () => jobs.value.filter((j) => j.status === 'running').length,
  )
  const hasJobs = computed(() => jobs.value.length > 0)

  function signatureOf(list: HubJob[]): string {
    return list
      .map(
        (job) =>
          `${job.key}|${job.status}|${Math.round(job.pct || 0)}|${job.stage || ''}|${job.msg || ''}|${job.error || ''}`,
      )
      .join('\n')
  }

  /** 拉取一次全部任务进度。 */
  function refresh(): Promise<void> {
    if (refreshPromise) return refreshPromise
    refreshPromise = (async () => {
      try {
        const list = await api.hubListJobs()
        const next = Array.isArray(list) ? list : []
        const signature = signatureOf(next)
        // 内容完全相同就保留旧对象：模板依赖 jobs，全量替换会让插件卡片 /
        // 传输列表在没有任何变化时也重渲染。
        if (signature === lastSignature) return
        lastSignature = signature
        jobs.value = next
        const alive = new Set(next.map((job) => job.key))
        for (const key of [...settled]) {
          if (!alive.has(key)) settled.delete(key)
        }
        for (const job of next) {
          if (job.status === 'running') settled.delete(job.key)
          if (job.status === 'done' && !settled.has(job.key)) {
            // 只有模型下载完成才需要刷新本地模型列表；插件包等任务跳过。
            if (job.kind === 'download' && job.phase !== 'plugin-download') {
              await useModelsStore().load()
            }
            settled.add(job.key)
          }
          if (job.status === 'failed') settled.add(job.key)
        }
      } catch {
        /* 单次轮询失败忽略，下一轮继续 */
      }
    })().finally(() => {
      refreshPromise = null
    })
    return refreshPromise
  }

  function schedule() {
    if (!started || timer) return
    const delay = jobs.value.some((job) => job.status === 'running')
      ? POLL_ACTIVE_MS
      : POLL_IDLE_MS
    timer = setTimeout(() => {
      timer = null
      void tick()
    }, delay)
  }

  async function tick() {
    await refresh()
    schedule()
  }

  /** 启动全局轮询（重复调用安全）。 */
  function start() {
    if (started) {
      schedule()
      return
    }
    started = true
    polling.value = true
    void tick()
  }

  function stop() {
    started = false
    if (timer) {
      clearTimeout(timer)
      timer = null
    }
    polling.value = false
  }

  /** 后台下载并导入模型，返回任务 key（失败返回 null）。 */
  async function startDownload(repoId: string): Promise<string | null> {
    const res = await api.hubStartDownload(repoId)
    if (!res.ok) return null
    if (res.key) settled.delete(res.key)
    start()
    await refresh()
    return res.key || null
  }

  /** 后台上传本地模型，返回任务 key（失败返回 null）。 */
  async function startUpload(
    modelId: string,
    name?: string,
    framework?: string,
    options?: HubUploadOptions,
  ): Promise<string | null> {
    const res = await api.hubStartUpload(modelId, name, framework, options)
    if (!res.ok) return null
    start()
    await refresh()
    return res.key || null
  }

  /** 按 key 读取某个任务（用于在模型页内联显示对应进度）。 */
  function jobByKey(key: string): HubJob | undefined {
    return jobs.value.find((job) => job.key === key)
  }

  async function clear(key: string) {
    await api.hubClearJob(key)
    settled.delete(key)
    jobs.value = jobs.value.filter((job) => job.key !== key)
    lastSignature = signatureOf(jobs.value)
  }

  /** 清理所有已完成 / 失败的任务。 */
  async function clearFinished() {
    const finished = jobs.value.filter((job) => job.status !== 'running')
    for (const job of finished) await api.hubClearJob(job.key)
    for (const job of finished) settled.delete(job.key)
    jobs.value = jobs.value.filter((job) => job.status === 'running')
    lastSignature = signatureOf(jobs.value)
  }

  return {
    jobs,
    polling,
    activeCount,
    hasJobs,
    refresh,
    start,
    stop,
    startDownload,
    startUpload,
    jobByKey,
    clear,
    clearFinished,
  }
})
