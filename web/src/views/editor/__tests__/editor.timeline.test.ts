// 主编辑器时间轴渲染回归测试。
//
// 背景（2026-11 优化前）：
// * 每个片段用「一根柱子一个 <i>」画波形，20 个片段 ≈ 7680 个节点；
// * 播放线位置绑在模板上，播放/拖动播放头时整棵时间轴每帧重新渲染。
//   实测（jsdom）一次播放线更新就要 ~84ms，混音播放必然掉帧。
//
// 现在的约束（本文件锁定）：
// 1. 一个片段只渲染 1 个 <svg>（最多 2 条 path），不再有逐柱节点；
// 2. 播放线移动只写 transform / textContent，不触发组件重新渲染；
// 3. 播放线推进后，时间码与播放线位置仍然正确（不能为了性能丢功能）。
import { beforeAll, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'

// 渲染次数探针：模板里每个音轨/片段都会调用 translateUiText，
// 组件一旦重新渲染，调用次数就会增加。用它判断「有没有发生重新渲染」。
const translateSpy = vi.hoisted(() => vi.fn((text: string) => text))

vi.mock('@/i18n', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/i18n')>()
  return {
    ...actual,
    translateUiText: (text: string, locale?: Parameters<typeof actual.translateUiText>[1]) => {
      translateSpy(text)
      return actual.translateUiText(text, locale)
    },
  }
})

vi.mock('vue-router', () => ({
  useRoute: () => ({ query: { project: 'edt_timeline' } }),
  useRouter: () => ({ replace: () => Promise.resolve(undefined), push: () => Promise.resolve(undefined) }),
}))

const PROJECT_ID = 'edt_timeline'

function makeClip(id: string, start: number, end: number) {
  return {
    id,
    name: id,
    start,
    end,
    offset: 0,
    volume: 1,
    mute: false,
    file: 'C:/music/demo.wav',
    effects: [],
    locked: false,
    fade_in: 0,
    fade_out: 0,
    channel: 'stereo',
    metadata: {},
  }
}

function makeProject() {
  return {
    id: PROJECT_ID,
    title: '时间轴渲染回归工程',
    duration: 120,
    sample_rate: 44100,
    waveform_cache: {},
    metadata: { source_path: 'C:/music/demo.wav', mode: 'mock' },
    roles: [{ id: 'role_a', name: '主唱', color: '#4f8cff', pitch: 0, notes: '' }],
    created_at: '2026-01-01T00:00:00.000Z',
    updated_at: '2026-01-01T00:00:00.000Z',
    // 片段都落在首屏可见区（jsdom 没有布局，编辑器按 960px 兜底），
    // 这样波形会一次性请求完，不会再有 1.8s 后的延迟加载干扰渲染计数。
    tracks: [
      {
        id: 'trk_a',
        name: '人声轨',
        type: 'vocal',
        volume: 1,
        mute: false,
        locked: false,
        clips: [makeClip('clp_a1', 0, 4), makeClip('clp_a2', 4, 8)],
      },
      {
        id: 'trk_b',
        name: 'BGM 轨',
        type: 'bgm',
        volume: 1,
        mute: false,
        locked: false,
        clips: [makeClip('clp_b1', 0, 10)],
      },
    ],
  }
}

async function waitFor(condition: () => boolean, timeout = 60000) {
  const start = Date.now()
  while (Date.now() - start < timeout) {
    if (condition()) return true
    await new Promise((resolve) => setTimeout(resolve, 30))
    await flushPromises()
  }
  return condition()
}

/** 等到连续两次采样都没有新的渲染，说明异步的波形加载已经全部落地。 */
async function settleRenders() {
  let last = -1
  for (let attempt = 0; attempt < 20; attempt += 1) {
    const current = translateSpy.mock.calls.length
    if (current === last) return
    last = current
    await flushPromises()
    await new Promise((resolve) => setTimeout(resolve, 100))
  }
}

beforeAll(() => {
  const global = globalThis as unknown as Record<string, unknown>
  if (!global.ResizeObserver) {
    global.ResizeObserver = class {
      observe() {}
      unobserve() {}
      disconnect() {}
    }
  }
  if (!window.matchMedia) {
    window.matchMedia = () => ({
      matches: false,
      media: '',
      onchange: null,
      addListener() {},
      removeListener() {},
      addEventListener() {},
      removeEventListener() {},
      dispatchEvent: () => false,
    }) as unknown as MediaQueryList
  }
})

describe('音频编辑页时间轴渲染', () => {
  it('波形用单个 SVG 承载，播放线移动不触发重新渲染', async () => {
    localStorage.setItem(
      'xb-mock-editor-state',
      JSON.stringify({ projects: [makeProject()], midiNotes: {}, midiSessions: {} }),
    )
    const { whenReady } = await import('@/api/bridge')
    await whenReady(0)
    const Editor = (await import('../editor.vue')).default
    const wrapper = mount(Editor, {
      global: {
        plugins: [createPinia()],
        stubs: { RouterLink: { template: '<a><slot /></a>' } },
      },
      attachTo: document.body,
    })

    expect(await waitFor(() => wrapper.element.querySelectorAll('.clip').length === 3)).toBe(true)
    // 等首屏波形请求全部落地（它们会写 waveformMap，进而触发一次渲染）。
    // 等到连续两次采样渲染次数不变，避免慢机器上把波形渲染算进播放线开销。
    await settleRenders()

    const root = wrapper.element as HTMLElement
    // 1) 每个片段只有一个波形 SVG，且不再有逐柱 <i> 节点。
    expect(root.querySelectorAll('.clip .wave i').length).toBe(0)
    expect(root.querySelectorAll('.clip .wave svg').length).toBe(3)
    for (const svg of root.querySelectorAll('.clip .wave svg')) {
      expect(svg.querySelectorAll('path').length).toBeLessThanOrEqual(2)
      expect(svg.getAttribute('viewBox')).toMatch(/^0 0 \d+ 42$/)
      expect(svg.getAttribute('preserveAspectRatio')).toBe('none')
      // 宽高必须显式 100%：SVG 是替换元素，缺省尺寸会按 viewBox 宽高比推导，
      // 长片段（柱数被 4096 截断）会被推高到溢出片段，波形看起来被上下裁掉。
      expect(svg.getAttribute('width')).toBe('100%')
      expect(svg.getAttribute('height')).toBe('100%')
    }

    const playheadEl = root.querySelector<HTMLElement>('.playhead')
    const clockEl = root.querySelector<HTMLElement>('.transport-clock')
    expect(playheadEl).not.toBeNull()
    expect(clockEl).not.toBeNull()
    // 播放线不能再用 left 定位（left 会把整条时间轴拽进每帧重排）。
    expect(playheadEl!.style.left).toBe('')

    const vm = wrapper.vm as unknown as { playhead: number }
    translateSpy.mockClear()
    vm.playhead = 12.5
    await flushPromises()
    await new Promise((resolve) => setTimeout(resolve, 0))

    // 2) 播放线位置与时间码都已经更新。
    expect(playheadEl!.style.transform).toBe(`translate3d(${12.5 * 64}px, 0, 0)`)
    expect(clockEl!.textContent).toBe('0:12')

    // 3) 关键约束：更新播放线不重新渲染组件（否则模板里的文本会被再次翻译）。
    expect(translateSpy).not.toHaveBeenCalled()

    // 4) 缩放变化后播放线仍然按新的像素密度跟随。
    ;(vm as unknown as { zoom: number }).zoom = 32
    await flushPromises()
    expect(playheadEl!.style.transform).toBe(`translate3d(${12.5 * 32}px, 0, 0)`)

    wrapper.unmount()
  }, 180000)
})
