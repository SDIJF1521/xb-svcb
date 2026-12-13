import { describe, expect, it } from 'vitest'
import {
  WAVEFORM_BAR_STRIDE,
  WAVEFORM_BAR_WIDTH,
  WAVEFORM_MIN_BAR_HEIGHT,
  WAVEFORM_VIEW_HEIGHT,
  buildWaveformPaths,
  waveformViewBox,
} from '../waveformPath'

function segments(path: string): string[] {
  return path.match(/M[^M]*/g) ?? []
}

describe('buildWaveformPaths', () => {
  it('空数组不产生路径', () => {
    expect(buildWaveformPaths([])).toEqual({ bars: '', faint: '' })
    expect(buildWaveformPaths(null)).toEqual({ bars: '', faint: '' })
  })

  it('每根柱子 1 条矩形子路径，水平方向按固定间距排列', () => {
    const { bars, faint } = buildWaveformPaths([0.5, 0.5, 0.5])
    expect(faint).toBe('')
    const parts = segments(bars)
    expect(parts).toHaveLength(3)
    expect(parts[0]!.startsWith('M0 ')).toBe(true)
    expect(parts[1]!.startsWith(`M${WAVEFORM_BAR_STRIDE} `)).toBe(true)
    expect(parts[2]!.startsWith(`M${WAVEFORM_BAR_STRIDE * 2} `)).toBe(true)
    parts.forEach((part) => {
      expect(part).toContain(`h${WAVEFORM_BAR_WIDTH}`)
      expect(part).toContain(`h-${WAVEFORM_BAR_WIDTH}`)
      expect(part.endsWith('z')).toBe(true)
    })
  })

  it('柱子垂直居中，高度按振幅线性映射', () => {
    const [part] = segments(buildWaveformPaths([1]).bars)
    // peak=1 → 高度等于视口高度，top=0
    expect(part).toBe(`M0 0h${WAVEFORM_BAR_WIDTH}v${WAVEFORM_VIEW_HEIGHT}h-${WAVEFORM_BAR_WIDTH}z`)
    const [half] = segments(buildWaveformPaths([0.5]).bars)
    const height = WAVEFORM_VIEW_HEIGHT / 2
    const top = WAVEFORM_VIEW_HEIGHT / 2 - height / 2
    expect(half).toContain(`v${height}`)
    expect(half!.startsWith(`M0 ${top}`)).toBe(true)
  })

  it('接近静音的柱子单独成路径，并保留最小高度', () => {
    const { bars, faint } = buildWaveformPaths([0, 0.005, 0.8])
    expect(segments(faint)).toHaveLength(2)
    expect(segments(bars)).toHaveLength(1)
    expect(faint).toContain(`v${WAVEFORM_MIN_BAR_HEIGHT}`)
  })

  it('越界与非法值被归一化，不会产生 NaN 路径', () => {
    const { bars, faint } = buildWaveformPaths([
      -5,
      Number.NaN,
      Number.POSITIVE_INFINITY,
      42,
    ] as unknown as number[])
    expect(bars).not.toContain('NaN')
    expect(faint).not.toContain('NaN')
    // 负数 / NaN / Infinity 一律按静音处理；超过 1 的振幅夹到满幅。
    expect(segments(faint)).toHaveLength(3)
    expect(segments(bars)).toHaveLength(1)
    expect(bars).toContain(`v${WAVEFORM_VIEW_HEIGHT}`)
  })

  it('波形总宽度 = 柱数 × 间距', () => {
    expect(waveformViewBox([0.2, 0.4, 0.6])).toBe(`0 0 ${3 * WAVEFORM_BAR_STRIDE} ${WAVEFORM_VIEW_HEIGHT}`)
    expect(waveformViewBox([])).toBe(`0 0 ${WAVEFORM_BAR_STRIDE} ${WAVEFORM_VIEW_HEIGHT}`)
  })
})
