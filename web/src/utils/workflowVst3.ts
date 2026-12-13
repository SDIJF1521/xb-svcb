/**
 * 自定义工作流「VST3 插件」节点：插件参数（0~1 归一化）的读写与展示。
 *
 * 与编辑器效果链保持同一套语义：参数 id 优先用插件返回的 ``id``，没有则退回
 * ``index``；值统一 clamp 到 0~1；显示文本优先用插件给出的离散采样点。
 * 纯函数，方便单测（画布组件只负责渲染）。
 */

/** 插件 inspect 返回的单条参数（与编辑器 EditorPluginParameterInfo 对齐）。 */
export interface Vst3ParameterInfo {
  id?: string
  index?: number
  name?: string
  label?: string
  value?: number
  default?: number
  text?: string
  min_text?: string
  max_text?: string
  discrete?: boolean
  boolean?: boolean
  samples?: Array<{ value?: number; text?: string }>
}

/** 节点上保存的参数表：参数 id → 0~1 归一化值。 */
export type Vst3ParameterValues = Record<string, number>

/** 画布默认展示的参数条数（Pro-Q 这类插件动辄上百个参数）。 */
export const VST3_VISIBLE_PARAMETERS = 24

/** 参数 id：优先插件给的 id，其次 index，最后空串（不可编辑）。 */
export function vst3ParamId(param: Vst3ParameterInfo | null | undefined): string {
  if (!param) return ''
  const id = String(param.id || '').trim()
  if (id) return id
  return param.index === undefined || param.index === null ? '' : String(param.index)
}

/** 参数显示名。 */
export function vst3ParamLabel(param: Vst3ParameterInfo | null | undefined): string {
  if (!param) return ''
  return String(param.name || param.label || vst3ParamId(param) || '')
}

function clamp01(value: number): number {
  return Math.min(1, Math.max(0, value))
}

/** 当前参数值：节点上存的值优先，其次插件当前值 / 默认值。 */
export function vst3ParamValue(
  values: Vst3ParameterValues | undefined,
  param: Vst3ParameterInfo | null | undefined,
): number {
  if (!param) return 0
  const id = vst3ParamId(param)
  const stored = values ? values[id] : undefined
  const raw = stored ?? param.value ?? param.default ?? 0
  const value = Number(raw)
  return Number.isFinite(value) ? clamp01(value) : 0
}

/** 参数值对应的可读文本：优先匹配最近的离散采样点，其次插件文本。 */
export function vst3ParamText(
  values: Vst3ParameterValues | undefined,
  param: Vst3ParameterInfo | null | undefined,
): string {
  const value = vst3ParamValue(values, param)
  let closest = ''
  let distance = Number.POSITIVE_INFINITY
  for (const sample of param?.samples || []) {
    const sampleValue = Number(sample?.value)
    if (!Number.isFinite(sampleValue)) continue
    const next = Math.abs(sampleValue - value)
    if (next < distance) {
      distance = next
      closest = String(sample?.text || '')
    }
  }
  if (closest) return closest
  const text = String(param?.text || '').trim()
  return text || value.toFixed(3)
}

/** 写入一条参数（返回新的参数表，不改原对象）。 */
export function withVst3Param(
  values: Vst3ParameterValues | undefined,
  param: Vst3ParameterInfo | null | undefined,
  raw: number,
): Vst3ParameterValues {
  const id = vst3ParamId(param)
  const next = { ...(values || {}) }
  if (!id || !Number.isFinite(raw)) return next
  next[id] = clamp01(raw)
  return next
}

/** 画布上要展示的参数子集：跳过没有 id 的（无法写回）并截断。 */
export function visibleVst3Parameters(
  parameters: Vst3ParameterInfo[] | undefined,
  limit = VST3_VISIBLE_PARAMETERS,
): Vst3ParameterInfo[] {
  return (parameters || []).filter((param) => !!vst3ParamId(param)).slice(0, Math.max(0, limit))
}
