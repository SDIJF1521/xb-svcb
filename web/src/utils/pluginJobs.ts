/**
 * 插件中心的后台任务解析规则（纯函数，便于单测）。
 *
 * 传输中心的任务列表是所有下载任务共用的，插件页只关心 phase 为
 * `plugin-download` 的任务。刷新页面后任务 key 映射会丢失，因此还要能
 * 按插件包地址找回「正在执行」的任务；但绝不能把历史已完成任务当成
 * 当前进度，否则卡片会一直停在 100% 且看起来像按钮失灵。
 */

import type { HubJob } from '@/api'

const PLUGIN_STAGE_LABELS: Record<string, string> = {
  download: '下载插件包',
  prepare: '校验插件包',
  venv: '创建虚拟环境',
  dependencies: '安装依赖',
  verify: '校验依赖',
  environment: '配置运行环境',
  done: '已完成',
  failed: '安装失败',
}

/** 把后端阶段名翻译成界面文案；未知阶段返回空串。 */
export function pluginStageLabel(stage?: string): string {
  if (!stage) return ''
  return PLUGIN_STAGE_LABELS[stage] || ''
}

/**
 * 找出某个商城条目对应的任务。
 *
 * - 有 key：只认这条任务（即使已完成，卡片仍显示「已完成」）；任务被清理后
 *   就返回 undefined，而不是用地址回退到某个历史任务。
 * - 无 key（刷新页面后）：按地址只找回仍在运行的任务。
 */
export function pickPluginJob(
  jobs: HubJob[],
  key: string | undefined,
  bundleUrl: string | undefined,
): HubJob | undefined {
  if (key) {
    return jobs.find((job) => job.key === key)
  }
  if (!bundleUrl) return undefined
  let latest: HubJob | undefined
  for (const job of jobs) {
    if (job.phase !== 'plugin-download' || job.url !== bundleUrl) continue
    if (job.status !== 'running') continue
    if (!latest || String(job.created_at || '') >= String(latest.created_at || '')) {
      latest = job
    }
  }
  return latest
}

/** 任务开始至今的秒数（时间戳缺失 / 无效时返回 0）。 */
export function pluginJobElapsed(job: HubJob, now: number): number {
  const raw = String(job.created_at || '')
  const started = raw ? Date.parse(raw) : Number.NaN
  if (!Number.isFinite(started)) return 0
  return Math.max(0, Math.floor((now - started) / 1000))
}

/** 秒数格式化为 05:09 / 1:05:09。 */
export function formatElapsed(totalSeconds: number): string {
  const seconds = Math.max(0, Math.floor(totalSeconds))
  const hours = Math.floor(seconds / 3600)
  const minutes = Math.floor((seconds % 3600) / 60)
  const rest = seconds % 60
  const pad = (value: number) => String(value).padStart(2, '0')
  return hours > 0 ? `${hours}:${pad(minutes)}:${pad(rest)}` : `${pad(minutes)}:${pad(rest)}`
}
