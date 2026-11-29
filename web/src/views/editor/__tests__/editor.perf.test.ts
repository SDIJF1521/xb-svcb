// 主编辑器时间轴渲染基准（默认跳过）。
//
// 用 jsdom 量化「挂载 / 播放线推进 / 拖拽片段」的主线程开销，给性能优化留一个
// 可复现的对照工具。它不是断言型测试（jsdom 的绝对耗时和浏览器不可比），
// 只在需要对比改动前后时手动跑：
//
//   cd web
//   EDITOR_BENCH=1 npx vitest run src/views/editor/__tests__/editor.perf.test.ts
//
// 2026-11 优化前后（同一台机器，20 个片段）：
//   波形节点 7680 → 0（改为每片段 1 个 SVG）
//   总节点数 8310 → 670
//   播放线单次更新 83.55ms → 1.70ms
import { beforeAll, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'

vi.mock('vue-router', () => ({
  useRoute: () => ({ query: { project: 'edt_perf' } }),
  useRouter: () => ({ replace: () => Promise.resolve(undefined), push: () => Promise.resolve(undefined) }),
}))

const CLIP_SECONDS = 12
const TRACKS = 4
const CLIPS_PER_TRACK = 5

function makeClip(id: string, start: number) {
  return {
    id,
    name: `片段 ${id}`,
    start,
    end: start + CLIP_SECONDS,
    offset: 0,
    volume: 1,
    mute: false,
    file: 'C:/music/demo.wav',
    effects: [],
    locked: false,
    fade_in: 0.5,
    fade_out: 0.5,
    channel: 'stereo',
    metadata: {},
  }
}

function makeProject() {
  return {
    id: 'edt_perf',
    title: '性能基准工程',
    duration: TRACKS * 0 + 400,
    sample_rate: 44100,
    waveform_cache: {},
    metadata: { source_path: 'C:/music/demo.wav', mode: 'mock' },
    roles: [{ id: 'role_a', name: '主唱', color: '#4f8cff', pitch: 0, notes: '' }],
    created_at: '2026-01-01T00:00:00.000Z',
    updated_at: '2026-01-01T00:00:00.000Z',
    tracks: Array.from({ length: TRACKS }, (_, t) => ({
      id: `trk_${t}`,
      name: `音轨 ${t}`,
      type: t === 0 ? 'vocal' : 'audio',
      volume: 1,
      mute: false,
      locked: false,
      metadata: t === 0 ? { role_id: 'role_a' } : {},
      effects: [],
      clips: Array.from({ length: CLIPS_PER_TRACK }, (_, c) => makeClip(`clp_${t}_${c}`, c * (CLIP_SECONDS + 4))),
    })),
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

const RUN_BENCHMARK = process.env.EDITOR_BENCH === '1'

describe.skipIf(!RUN_BENCHMARK)('editor timeline render benchmark', () => {
  it('measures mount + playhead update cost', async () => {
    localStorage.setItem('xb-mock-editor-state', JSON.stringify({ projects: [makeProject()], midiNotes: {}, midiSessions: {} }))
    const { whenReady } = await import('@/api/bridge')
    await whenReady(0)
    const Editor = (await import('../editor.vue')).default

    const t0 = performance.now()
    const wrapper = mount(Editor, {
      global: { plugins: [createPinia()], stubs: { RouterLink: { template: '<a><slot /></a>' } } },
      attachTo: document.body,
    })
    const ok = await waitFor(() => wrapper.element.querySelectorAll('.clip').length === TRACKS * CLIPS_PER_TRACK)
    expect(ok).toBe(true)
    await flushPromises()
    const mountMs = performance.now() - t0

    const waveBars = wrapper.element.querySelectorAll('.clip .wave i').length
    const totalNodes = wrapper.element.querySelectorAll('*').length

    const vm = wrapper.vm as unknown as { playhead: number; zoom: number }
    const seekSamples = 120
    const seekStart = performance.now()
    for (let i = 0; i < seekSamples; i += 1) {
      vm.playhead = (i * 0.97) % 300
      await flushPromises()
    }
    const seekMs = performance.now() - seekStart

    const root = wrapper.element as HTMLElement
    const clip = root.querySelector('.clip') as HTMLElement
    clip.dispatchEvent(new MouseEvent('pointerdown', { clientX: 200, clientY: 100, button: 0, bubbles: true }))
    await flushPromises()

    // 高回报率指针会在一帧内连发多个事件：优化前每个事件都渲染一次，
    // 优化后被 rAF 合并成每帧一次（这里测「一整批事件的渲染开销」）。
    const dragSamples = 120
    const burstStart = performance.now()
    for (let i = 0; i < dragSamples; i += 1) {
      window.dispatchEvent(new MouseEvent('pointermove', { clientX: 200 + i * 3, clientY: 100, bubbles: true }))
    }
    await new Promise((resolve) => requestAnimationFrame(() => resolve(null)))
    await flushPromises()
    const dragBurstMs = performance.now() - burstStart

    window.dispatchEvent(new MouseEvent('pointerup', { clientX: 560, clientY: 100, bubbles: true }))
    await flushPromises()

    console.log(JSON.stringify({
      clips: TRACKS * CLIPS_PER_TRACK,
      waveBars,
      totalNodes,
      mountMs: Math.round(mountMs),
      seekCount: seekSamples,
      seekTotalMs: Math.round(seekMs),
      seekPerUpdateMs: Number((seekMs / seekSamples).toFixed(2)),
      dragCount: dragSamples,
      dragBurstMs: Math.round(dragBurstMs),
    }))
    wrapper.unmount()
  }, 300000)
})
