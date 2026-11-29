/**
 * 时间轴波形柱的几何/路径生成。
 *
 * 主编辑器原来的波形是「一个柱一个 `<i>` 元素」：一个 12 秒片段在默认缩放下就有
 * 数百个节点，20 个片段接近 8000 个。播放线每帧推进都会让整棵时间轴重新渲染，
 * 于是每帧都要 diff 这 8000 个节点，播放/拖拽都会掉帧。
 *
 * 现在把整段波形压成 1~2 条 SVG path（`viewBox` 用柱数宽度），节点数与片段数量
 * 同级，缩放时由浏览器按 CSS 宽度拉伸，不需要重新计算。
 */

/** SVG 视口高度：与 `.clip` 内 `.wave` 区域的高度（52px - 上下各 5px）一致。 */
export const WAVEFORM_VIEW_HEIGHT = 42
/** 相邻柱子的水平间距（柱宽 1px + 间隙 1px，与旧 CSS 的 gap: 1px 对齐）。 */
export const WAVEFORM_BAR_STRIDE = 2
/** 柱宽。 */
export const WAVEFORM_BAR_WIDTH = 1
/** 柱子的最小高度，保证接近静音的片段也能看到一条细线。 */
export const WAVEFORM_MIN_BAR_HEIGHT = 2
/** 低于该振幅的柱子按静音处理（降低不透明度），与旧实现的 0.28 不透明度一致。 */
export const WAVEFORM_SILENT_THRESHOLD = 0.01

export interface WaveformPaths {
  /** 正常振幅的柱子 */
  bars: string
  /** 接近静音的柱子（绘制时降低不透明度） */
  faint: string
}

function normalizePeak(value: unknown): number {
  const peak = Number(value)
  if (!Number.isFinite(peak)) return 0
  if (peak <= 0) return 0
  return peak >= 1 ? 1 : peak
}

function round2(value: number): number {
  return Math.round(value * 100) / 100
}

/**
 * 把峰值数组转成两条 SVG path：正常柱子和静音柱子。
 *
 * 每条柱子是一个 1px 宽、垂直居中的矩形；柱子按峰值线性映射到视口高度。
 */
export function buildWaveformPaths(peaks: readonly number[] | null | undefined): WaveformPaths {
  const count = peaks?.length ?? 0
  if (!count) return { bars: '', faint: '' }
  const center = WAVEFORM_VIEW_HEIGHT / 2
  const bars: string[] = []
  const faint: string[] = []
  for (let index = 0; index < count; index += 1) {
    const peak = normalizePeak(peaks?.[index])
    const height = round2(Math.max(WAVEFORM_MIN_BAR_HEIGHT, peak * WAVEFORM_VIEW_HEIGHT))
    const top = round2(center - height / 2)
    const x = index * WAVEFORM_BAR_STRIDE
    const segment = `M${x} ${top}h${WAVEFORM_BAR_WIDTH}v${height}h-${WAVEFORM_BAR_WIDTH}z`
    if (peak < WAVEFORM_SILENT_THRESHOLD) faint.push(segment)
    else bars.push(segment)
  }
  return { bars: bars.join(''), faint: faint.join('') }
}

/** 与 `peaks` 对应的 `viewBox`，保证每根柱子正好占 `WAVEFORM_BAR_STRIDE` 个用户单位。 */
export function waveformViewBox(peaks: readonly number[] | null | undefined): string {
  const count = Math.max(1, peaks?.length ?? 0)
  return `0 0 ${count * WAVEFORM_BAR_STRIDE} ${WAVEFORM_VIEW_HEIGHT}`
}
