import { describe, expect, it } from 'vitest'
import type { HubJob } from '@/api'
import {
  formatElapsed,
  pickPluginJob,
  pluginJobElapsed,
  pluginStageLabel,
} from '@/utils/pluginJobs'

function job(overrides: Partial<HubJob> = {}): HubJob {
  return {
    key: 'plugin:one',
    kind: 'download',
    title: '插件 · demo',
    status: 'running',
    pct: 40,
    msg: '下载中',
    phase: 'plugin-download',
    url: 'https://x/demo.xbplugin',
    created_at: '2026-12-11T16:00:00',
    ...overrides,
  }
}

describe('pickPluginJob', () => {
  it('有 key 时只认这条任务（已完成也保留）', () => {
    const finished = job({ status: 'done', pct: 100 })
    expect(pickPluginJob([finished], 'plugin:one', 'https://x/demo.xbplugin')).toBe(finished)
  })

  it('key 对应任务被清理后不回退到历史任务', () => {
    const stale = job({ key: 'plugin:old', status: 'done', pct: 100 })
    expect(pickPluginJob([stale], 'plugin:missing', 'https://x/demo.xbplugin')).toBeUndefined()
  })

  it('无 key 时按地址找回正在运行的任务，并取最新一条', () => {
    const older = job({ key: 'plugin:old', created_at: '2026-12-11T15:00:00' })
    const newer = job({ key: 'plugin:new', created_at: '2026-12-11T16:00:00' })
    expect(pickPluginJob([older, newer], undefined, 'https://x/demo.xbplugin')).toBe(newer)
  })

  it('无 key 时不会把已完成任务当成当前进度', () => {
    const done = job({ status: 'done', pct: 100 })
    expect(pickPluginJob([done], undefined, 'https://x/demo.xbplugin')).toBeUndefined()
  })

  it('忽略其它阶段的任务', () => {
    const other = job({ phase: 'pymss-download' })
    expect(pickPluginJob([other], undefined, 'https://x/demo.xbplugin')).toBeUndefined()
  })
})

describe('pluginStageLabel', () => {
  it('覆盖安装阶段并忽略未知值', () => {
    expect(pluginStageLabel('venv')).toBe('创建虚拟环境')
    expect(pluginStageLabel('dependencies')).toBe('安装依赖')
    expect(pluginStageLabel('unknown')).toBe('')
    expect(pluginStageLabel()).toBe('')
  })
})

describe('elapsed helpers', () => {
  it('按创建时间计算秒数', () => {
    const created = new Date(2026, 11, 11, 16, 0, 0).getTime()
    expect(pluginJobElapsed(job(), created + 65_000)).toBe(65)
  })

  it('无效时间返回 0，并格式化为 mm:ss / h:mm:ss', () => {
    expect(pluginJobElapsed(job({ created_at: '' }), Date.now())).toBe(0)
    expect(formatElapsed(0)).toBe('00:00')
    expect(formatElapsed(65)).toBe('01:05')
    expect(formatElapsed(3909)).toBe('1:05:09')
  })
})
