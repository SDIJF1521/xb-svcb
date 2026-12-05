import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { api, type PluginInfo } from '@/api'
import { useThemeStore, type ThemeName } from '@/stores/theme'
import PluginPage from '../page.vue'

vi.mock('@/api', () => ({
  api: {
    getPluginStatus: vi.fn(),
    listPlugins: vi.fn(),
    getPluginFrontendDocument: vi.fn(),
  },
}))

vi.mock('vue-router', () => ({
  useRoute: () => ({ params: { pluginId: 'com.xbsvcb.xb_dm', pageId: 'home' } }),
  useRouter: () => ({ push: vi.fn() }),
}))

type PluginMessage = {
  type: string
  id?: string
  ok?: boolean
  name?: string
  payload?: { name?: string; variables?: Record<string, string> }
  result?: {
    theme?: ThemeName
    themeVariables?: Record<string, string>
    plugin?: { id?: string }
    page?: { id?: string }
  }
}

const plugin: PluginInfo = {
  id: 'com.xbsvcb.xb_dm',
  name: 'xb_dm',
  version: '1.0.0',
  description: '动漫观看',
  author: 'XB Test',
  runtime: 'hybrid',
  frontend: { entry: 'dist/frontend/index.html' },
  permissions: ['python.execute', 'network'],
  pages: [{ id: 'home', title: '动漫观看', fields: [] }],
  actions: [],
  enabled: true,
  installed: true,
  path: 'C:/plugins/com.xbsvcb.xb_dm',
}

describe('plugin page theme bridge', () => {
  let wrapper: VueWrapper
  let postMessage: ReturnType<typeof vi.fn>

  beforeEach(async () => {
    localStorage.clear()
    localStorage.setItem('xb-theme', 'brand')
    document.documentElement.removeAttribute('style')
    vi.stubGlobal('matchMedia', vi.fn(() => ({ matches: true })))
    setActivePinia(createPinia())
    vi.mocked(api.getPluginStatus).mockResolvedValue({
      enabled: true,
      market_url: '',
      development_dir: '',
      environment_dir: '',
      security: '',
    })
    vi.mocked(api.listPlugins).mockResolvedValue([plugin])
    vi.mocked(api.getPluginFrontendDocument).mockResolvedValue({
      ok: true,
      entry: 'dist/frontend/index.html',
      html: '<!doctype html><html><head></head><body><h1>xb_dm</h1></body></html>',
    })
    wrapper = mount(PluginPage)
    await vi.waitFor(() => expect(wrapper.find('iframe[title="插件沙箱页面"]').exists()).toBe(true))
    document.documentElement.style.setProperty('--xb-bg', '#070711')
    document.documentElement.style.setProperty('--xb-primary', '#ff4faf')
    document.documentElement.style.setProperty('--xb-custom-bg-image', 'url("data:image/png;base64,private")')
    postMessage = vi.fn()
    const frameWindow = { postMessage }
    Object.defineProperty(wrapper.get('iframe[title="插件沙箱页面"]').element, 'contentWindow', {
      configurable: true,
      value: frameWindow,
    })
  })

  afterEach(() => {
    wrapper.unmount()
    document.documentElement.removeAttribute('style')
    delete document.documentElement.dataset.theme
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  function send(method: string, id: string) {
    const iframe = wrapper.get('iframe[title="插件沙箱页面"]').element as HTMLIFrameElement
    const match = /window\.__XB_SVCB_PLUGIN__=(\{.*?\});<\/script>/.exec(iframe.srcdoc)
    expect(match).not.toBeNull()
    const { token } = JSON.parse(match![1]!)
    window.dispatchEvent(new MessageEvent('message', {
      source: iframe.contentWindow,
      data: { channel: 'xb-svcb-plugin', type: 'request', token, id, method, payload: {} },
    }))
  }

  function sentMessage(predicate: (message: PluginMessage) => boolean) {
    return postMessage.mock.calls.map(([message]) => message as PluginMessage).find(predicate)
  }

  it('returns the initial palette and posts every theme and custom color change', async () => {
    send('getContext', 'initial-context')
    await vi.waitFor(() => expect(postMessage).toHaveBeenCalledOnce())

    const response = sentMessage((message) => message.id === 'initial-context')
    expect(response).toMatchObject({
      type: 'response',
      ok: true,
      result: {
        plugin: { id: plugin.id },
        page: { id: 'home' },
        theme: 'brand',
        themeVariables: { '--xb-bg': '#070711', '--xb-primary': '#ff4faf' },
      },
    })
    expect(response?.result?.themeVariables).not.toHaveProperty('--xb-custom-bg-image')

    const store = useThemeStore()
    for (const [name, primary] of [['cyber', '#00f0ff'], ['anime', '#5b9cff']] as const) {
      store.setTheme(name)
      document.documentElement.style.setProperty('--xb-primary', primary)
      await flushPromises()
      await vi.waitFor(() => {
        const event = sentMessage((message) => message.name === 'themeChanged' && message.payload?.name === name)
        expect(event?.payload?.variables?.['--xb-primary']).toBe(primary)
      })
    }

    store.saveCustomTheme({
      ...store.customTheme,
      bg: '#fafbfd',
      primary: '#123456',
      bgImage: 'data:image/png;base64,private',
    })
    await flushPromises()
    await vi.waitFor(() => {
      const event = sentMessage((message) => message.name === 'themeChanged' && message.payload?.name === 'custom')
      expect(event?.payload?.variables?.['--xb-bg']).toBe('#fafbfd')
      expect(event?.payload?.variables?.['--xb-primary']).toBe('#123456')
      expect(event?.payload?.variables).not.toHaveProperty('--xb-custom-bg-image')
    })
  })
})
