import { describe, expect, it } from 'vitest'
import {
  VST3_VISIBLE_PARAMETERS,
  visibleVst3Parameters,
  vst3ParamId,
  vst3ParamLabel,
  vst3ParamText,
  vst3ParamValue,
  withVst3Param,
} from '@/utils/workflowVst3'

describe('workflowVst3', () => {
  it('derives parameter ids from id or index', () => {
    expect(vst3ParamId({ id: 'gain', index: 3 })).toBe('gain')
    expect(vst3ParamId({ index: 3 })).toBe('3')
    expect(vst3ParamId({ id: '  ', index: 0 })).toBe('0')
    expect(vst3ParamId({})).toBe('')
    expect(vst3ParamId(undefined)).toBe('')
  })

  it('labels parameters by name, falling back to id', () => {
    expect(vst3ParamLabel({ id: 'gain', name: 'Gain' })).toBe('Gain')
    expect(vst3ParamLabel({ id: 'gain' })).toBe('gain')
  })

  it('prefers stored values and clamps them to 0..1', () => {
    const param = { id: 'gain', value: 0.25, default: 0.1 }
    expect(vst3ParamValue(undefined, param)).toBe(0.25)
    expect(vst3ParamValue({ gain: 0.8 }, param)).toBe(0.8)
    expect(vst3ParamValue({ gain: 5 }, param)).toBe(1)
    expect(vst3ParamValue({ gain: -2 }, param)).toBe(0)
    expect(vst3ParamValue({}, {})).toBe(0)
  })

  it('shows the closest discrete sample text', () => {
    const param = {
      id: 'shape',
      text: 'Bell',
      samples: [
        { value: 0, text: 'Low Cut' },
        { value: 0.5, text: 'Bell' },
        { value: 1, text: 'High Cut' },
      ],
    }
    expect(vst3ParamText({ shape: 0.52 }, param)).toBe('Bell')
    expect(vst3ParamText({ shape: 0.05 }, param)).toBe('Low Cut')
    expect(vst3ParamText(undefined, { id: 'x', text: '1.5 dB' })).toBe('1.5 dB')
    expect(vst3ParamText(undefined, { id: 'x' })).toBe('0.000')
  })

  it('writes parameters without mutating the input', () => {
    const original = { gain: 0.2 }
    const next = withVst3Param(original, { id: 'gain' }, 0.7)
    expect(next).toEqual({ gain: 0.7 })
    expect(original).toEqual({ gain: 0.2 })
    // 越界值被裁到 0~1；没有 id 的参数直接忽略
    expect(withVst3Param({}, { id: 'gain' }, 2)).toEqual({ gain: 1 })
    expect(withVst3Param({ a: 0.1 }, {}, 0.5)).toEqual({ a: 0.1 })
  })

  it('keeps the visible parameter list bounded and writable', () => {
    const parameters = Array.from({ length: VST3_VISIBLE_PARAMETERS + 10 }, (_, index) => ({
      index,
      name: `P${index}`,
    }))
    parameters.push({ name: '没有 id 也没有 index' } as never)
    const visible = visibleVst3Parameters(parameters)
    expect(visible).toHaveLength(VST3_VISIBLE_PARAMETERS)
    expect(visible.every((param) => !!vst3ParamId(param))).toBe(true)
    expect(visibleVst3Parameters(undefined)).toEqual([])
  })
})
