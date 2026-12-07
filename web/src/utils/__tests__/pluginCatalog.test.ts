import { describe, expect, it } from 'vitest'
import type { PluginInfo, PluginMarketItem } from '@/api'
import {
  filterInstalledPlugins,
  filterMarketItems,
  matchPluginQuery,
  pageSlice,
} from '@/utils/pluginCatalog'

function marketItem(overrides: Partial<PluginMarketItem> = {}): PluginMarketItem {
  return {
    id: 'com.xbsvcb.demo',
    name: 'Demo',
    version: '1.0.0',
    description: '示例插件',
    author: 'Tester',
    ...overrides,
  }
}

function installed(overrides: Partial<PluginInfo> = {}): PluginInfo {
  return {
    id: 'com.xbsvcb.demo',
    name: 'Demo',
    version: '1.0.0',
    description: '示例插件',
    author: 'Tester',
    runtime: 'frontend',
    permissions: [],
    pages: [],
    actions: [],
    enabled: false,
    installed: true,
    path: '',
    ...overrides,
  }
}

describe('pluginCatalog', () => {
  it('matches空查询时全通过，多关键词需同时命中', () => {
    expect(matchPluginQuery(['歌词提取', 'lyrics'], '')).toBe(true)
    expect(matchPluginQuery(['歌词提取', 'lyrics-extract'], '歌词')).toBe(true)
    expect(matchPluginQuery(['歌词提取', 'lyrics-extract'], 'lyrics 歌词')).toBe(true)
    expect(matchPluginQuery(['歌词提取', 'lyrics-extract'], 'lyrics 视频')).toBe(false)
    expect(matchPluginQuery([''], 'demo')).toBe(false)
  })

  it('搜索市场插件时覆盖 ID、作者、版本与标签', () => {
    const items = [
      marketItem({ id: 'com.xbsvcb.lyrics', name: '歌词提取', author: '3Xkeji' }),
      marketItem({
        id: 'com.xbsvcb.xb_dm',
        name: 'xb_dm',
        version: '2.1.0',
        tags: [{ label: '动漫' }],
      }),
    ]
    expect(filterMarketItems(items, '歌词').map((item) => item.id)).toEqual([
      'com.xbsvcb.lyrics',
    ])
    expect(filterMarketItems(items, '3xkeji').map((item) => item.id)).toEqual([
      'com.xbsvcb.lyrics',
    ])
    expect(filterMarketItems(items, '2.1').map((item) => item.id)).toEqual([
      'com.xbsvcb.xb_dm',
    ])
    expect(filterMarketItems(items, '动漫').map((item) => item.id)).toEqual([
      'com.xbsvcb.xb_dm',
    ])
    expect(filterMarketItems(items, '  ')).toHaveLength(2)
  })

  it('搜索已安装插件时忽略大小写', () => {
    const plugins = [installed({ name: 'Frontend Page' }), installed({ id: 'x.lyrics', name: '歌词提取' })]
    expect(filterInstalledPlugins(plugins, 'frontend')).toHaveLength(1)
    expect(filterInstalledPlugins(plugins, 'LYRICS')).toHaveLength(1)
    expect(filterInstalledPlugins(plugins, 'none')).toHaveLength(0)
  })

  it('分页切片会收敛越界页码并保持总数', () => {
    const items = Array.from({ length: 23 }, (_, index) => index)
    const first = pageSlice(items, 1, 12)
    expect(first.items).toHaveLength(12)
    expect(first.pageCount).toBe(2)
    expect(first.total).toBe(23)
    expect(first.items[0]).toBe(0)

    const last = pageSlice(items, 2, 12)
    expect(last.items).toHaveLength(11)
    expect(last.items[0]).toBe(12)

    // 页码越界 → 最后一页；非法页大小 → 至少 1 条
    expect(pageSlice(items, 99, 12).page).toBe(2)
    expect(pageSlice(items, 0, 0).page).toBe(1)
    expect(pageSlice([], 3, 12)).toEqual({ page: 1, pageCount: 1, total: 0, items: [] })
  })
})
