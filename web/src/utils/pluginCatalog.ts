/**
 * 插件中心的列表规则：搜索匹配 + 分页切片（纯函数，便于单测）。
 *
 * 市场索引和已安装列表都在前端做「搜索 + 分页」：索引文件很小，本地过滤即时，
 * 不必为一次搜索再发网络请求。组件只负责渲染，规则都在这里。
 */

import type { PluginInfo, PluginMarketItem } from '@/api'

/** 搜索词归一化：去首尾空白、转小写；空白分隔的多个关键词按「同时命中」处理。 */
export function normalizeQuery(value: unknown): string {
  return String(value ?? '')
    .trim()
    .toLowerCase()
}

/** 关键词是否命中若干字段中的任意一个（多个关键词需全部命中）。 */
export function matchPluginQuery(fields: Array<unknown>, query: string): boolean {
  const needle = normalizeQuery(query)
  if (!needle) return true
  const haystack = fields.map((field) => String(field ?? '').toLowerCase()).join('\n')
  return needle.split(/\s+/).every((token) => haystack.includes(token))
}

/** 市场插件搜索：名称 / ID / 描述 / 作者 / 版本 / 标签都能搜到。 */
export function filterMarketItems(
  items: PluginMarketItem[],
  query: string,
): PluginMarketItem[] {
  return (items || []).filter((item) =>
    matchPluginQuery(
      [
        item.name,
        item.id,
        item.module_name,
        item.description,
        item.author,
        item.version,
        ...(item.tags || []).map((tag) => tag.label),
      ],
      query,
    ),
  )
}

/** 已安装插件搜索：名称 / ID / 版本 / 描述 / 作者。 */
export function filterInstalledPlugins(plugins: PluginInfo[], query: string): PluginInfo[] {
  return (plugins || []).filter((plugin) =>
    matchPluginQuery(
      [plugin.name, plugin.id, plugin.version, plugin.description, plugin.author],
      query,
    ),
  )
}

export interface PageSlice<T> {
  /** 实际生效的页码（越界时自动收敛到最后一页）。 */
  page: number
  pageCount: number
  total: number
  items: T[]
}

/** 按页码切片；页码越界或页大小非法时给出安全结果。 */
export function pageSlice<T>(items: T[], page: number, pageSize: number): PageSlice<T> {
  const list = items || []
  const total = list.length
  const size = Math.max(1, Math.floor(Number(pageSize) || 1))
  const pageCount = Math.max(1, Math.ceil(total / size))
  const requested = Math.floor(Number(page) || 1)
  const current = Math.min(Math.max(1, requested), pageCount)
  const start = (current - 1) * size
  return { page: current, pageCount, total, items: list.slice(start, start + size) }
}
