// 浏览器开发环境下的 mock 后端：内存态数据 + 模拟转换进度。
// 仅在未运行于 pywebview 时生效。

import type {
  CreateWorkflow,
  CreateWorkPayload,
  ImportModelPayload,
  ModelLibraryOverview,
  ModelDTO,
  SystemStatus,
  EngineManagerStatus,
  EngineManagerJob,
  HttpApiScope,
  HttpApiStatus,
  HttpApiTestResult,
  HttpApiKey,
  HttpApiKeyResult,
  InferenceDeviceRuntime,
  WorkDTO,
  WorkAudioExportFormat,
  PipelineStep,
  MusicSearchResult,
  MusicSongResult,
  MusicDownloadResult,
  MusicPreviewResult,
  AudioStreamInfo,
  DownloadedMusic,
  MusicSource,
  LyricsResult,
  LyricsFileResult,
  HubTokenResult,
  HubSearchResult,
  HubDownloadResult,
  HubUploadResult,
  HubUploadOptions,
  HubModelDetailResult,
  HubAssetDataResult,
  HubModelUpdateResult,
  HubModelItem,
  HubProgress,
  HubStartResult,
  HubJob,
  ModelFramework,
  ModelInspectResult,
  InferencePreset,
  InferenceHistoryItem,
  InferenceParams,
  InferenceQueueStatus,
  CreateBatchWorkPayload,
  EditorClip,
  EditorClipMergeResult,
  EditorClipMidi,
  EditorClipMidiApplyResult,
  EditorClipMidiSaveResult,
  EditorMidiNote,
  EditorMidiDrumPiece,
  EditorMidiRenderOptions,
  EditorMidiRenderJob,
  EditorMidiSession,
  EditorMidiSessionResult,
  EditorMidiImportResult,
  EditorAudioCopyResult,
  EditorAudioPasteResult,
  EditorPluginHostStatus,
  EditorPluginInspectResult,
  EditorPluginWindowResult,
  EditorPluginCloseResult,
  EditorPluginTransport,
  WorkflowPluginWindowResult,
  EditorProject,
  EditorProjectSummary,
  EditorProjectTransferResult,
  EditorWorkImportResult,
  EditorTrack,
  RealtimeCoverPayload,
  RealtimeCoverStatus,
  RealtimeCoverChunk,
  SystemAudioDevice,
  PymssModel,
  PymssStatus,
  EditorWaveform,
  EditorRerunResult,
  EditorSeparationOptions,
  EditorSilenceSplitOptions,
  EditorSilenceSplitResult,
  EditorTrackMutationResult,
  EditorSeparationResult,
  EditorLyricSplitOptions,
  EditorLyricSplitResult,
  EditorLyricLine,
  AiEditorStatus,
  AiConnection,
  AiConnectionSavePayload,
  AiChatPayload,
  AiChatResult,
  AiChatHistory,
  AiChatMessage,
  AiChatProgress,
  AiQuota,
  AiUsage,
  AiModelListResult,
  AiConnectionTestResult,
  AiProviderInfo,
  DataDirSwitchResult,
  DataMigrationResult,
  DataMigrationProgress,
  DataMigrationStartResult,
  DataStorageStatus,
  ThemeMediaPickResult,
  PluginStatus,
  PluginInfo,
  PluginMarketItem,
  PluginMarketResult,
  PluginInstallResult,
  PluginInstallStartResult,
  PluginActionResult,
  CoverWorkflow,
  WorkflowGraph,
  WorkflowFileExportResult,
  WorkflowFileImportResult,
  WorkflowHubItem,
  WorkflowHubSearchResult,
  WorkflowHubDetailResult,
  WorkflowHubUploadOptions,
} from './types'

const now = () => new Date().toISOString()
const rid = (p: string) => p + Math.random().toString(36).slice(2, 12)
const fileName = (p: string) => p.split(/[/\\]/).pop() || p

/**
 * 浏览器开发环境没有真实作品音频：现场生成一段 8 秒静音 WAV（4 kHz / 8 bit），
 * 让播放器状态机、队列与切歌逻辑可以在 npm run dev 里完整走一遍。
 */
function mockSilentWav(seconds = 8): string {
  const rate = 4000
  const samples = Math.max(1, Math.floor(rate * seconds))
  const buffer = new ArrayBuffer(44 + samples)
  const view = new DataView(buffer)
  const writeText = (offset: number, value: string) => {
    for (let i = 0; i < value.length; i += 1) view.setUint8(offset + i, value.charCodeAt(i))
  }
  writeText(0, 'RIFF')
  view.setUint32(4, 36 + samples, true)
  writeText(8, 'WAVE')
  writeText(12, 'fmt ')
  view.setUint32(16, 16, true)
  view.setUint16(20, 1, true)
  view.setUint16(22, 1, true)
  view.setUint32(24, rate, true)
  view.setUint32(28, rate, true)
  view.setUint16(32, 1, true)
  view.setUint16(34, 8, true)
  writeText(36, 'data')
  view.setUint32(40, samples, true)
  new Uint8Array(buffer, 44).fill(128)
  const bytes = new Uint8Array(buffer)
  let binary = ''
  for (let offset = 0; offset < bytes.length; offset += 0x8000) {
    binary += String.fromCharCode(...bytes.subarray(offset, offset + 0x8000))
  }
  return `data:audio/wav;base64,${btoa(binary)}`
}

const MOCK_SILENT_AUDIO = mockSilentWav()

const editorFormat = (fmt = 'wav') => {
  const value = fmt.trim().toLowerCase().replace(/^\./, '')
  return ['wav', 'mp3', 'flac'].includes(value) ? value : 'wav'
}

const isMockKeyExpired = (expiresAt?: string | null) => Boolean(expiresAt && new Date(expiresAt).getTime() <= Date.now())
const publicMockKey = (item: HttpApiKey): HttpApiKey => ({ ...item, expired: isMockKeyExpired(item.expires_at) })
const publicMockKeys = () => mockHttpApi.api_keys.map(publicMockKey)

const mockKeys: HttpApiKey[] = [
  { id: 'key_mock_default', name: 'Default API Key', secret: 'XB-SVCB-mock_api_key_0123456789abcdef', enabled: true, expires_at: null, created_at: '2026-01-01T00:00:00Z', expired: false },
  { id: 'key_mock_disabled', name: 'Test client', secret: 'XB-SVCB-mock_test_key_0123456789abcdef', enabled: false, expires_at: null, created_at: '2026-01-02T00:00:00Z', expired: false },
]

let mockHttpApi: HttpApiStatus = {
  running: false,
  scope: 'local',
  host: '127.0.0.1',
  port: 8760,
  domain: '',
  domain_url: '',
  api_key: mockKeys[0]!.secret,
  api_keys: mockKeys,
  base_urls: ['http://127.0.0.1:8760'],
  docs_url: 'http://127.0.0.1:8760/docs',
  redoc_url: 'http://127.0.0.1:8760/redoc',
}

const MOCK_MARKET_DEFAULT =
  'https://raw.githubusercontent.com/SDIJF1521/xb-svcb-mall-index/master/market.json'
let mockPluginStatus: PluginStatus = {
  enabled: false,
  market_url: MOCK_MARKET_DEFAULT,
  market_default: MOCK_MARKET_DEFAULT,
  market_custom: false,
  mirrors: ['https://ghproxy.net/', 'https://gh-proxy.com/', 'https://ghfast.top/'],
  development_dir: 'C:/Users/example/.xb_svcb/plugins',
  environment_dir: 'C:/Users/example/.xb_svcb/plugin-environments',
  security: '纯前端插件使用受限声明式能力；Python/混合插件会以当前用户权限执行代码，仅应启用可信来源。',
}
const mockPlugins: PluginInfo[] = []
/** 浏览器调试用的假商城：够演示搜索与分页（12 条/页）。 */
const mockMarketItems: PluginMarketItem[] = [
  {
    id: 'com.xbsvcb.xb_dm',
    name: 'xb_dm',
    version: '1.0.0',
    description: '使用妖狐影视 API 搜索动漫、读取剧集并播放。',
    author: 'SDIJF1521',
    bundle_url: 'https://github.com/SDIJF1521/xb_dm/releases/download/v1.0.0/xb_dm.xbplugin',
    homepage: 'https://github.com/SDIJF1521/xb_dm',
    tags: [{ label: '示例' }],
  },
  {
    id: 'com.xbsvcb.lyrics-extract',
    name: '歌词提取',
    version: '1.6.0',
    description: '从歌曲/人声里识别歌词，输出带时间轴的 LRC、TXT、SRT。',
    author: '3Xkeji',
    bundle_url:
      'https://github.com/3Xkeji/xb-svcb-lyrics-extract/releases/download/v1.6.0/xb-svcb-lyrics-extract.xbplugin',
    homepage: 'https://github.com/3Xkeji/xb-svcb-lyrics-extract',
  },
  ...Array.from({ length: 22 }, (_, index) => ({
    id: `com.xbsvcb.demo-${index + 1}`,
    name: `示例插件 ${index + 1}`,
    version: '1.0.0',
    description: '浏览器调试模式下的占位商城条目，用于验证搜索与分页。',
    author: 'Demo Author',
    bundle_url: `https://github.com/example/demo/releases/download/v1.0.0/demo-${index + 1}.xbplugin`,
  })),
]

function updateMockHttpApi(scope: HttpApiScope, port: number, domain = mockHttpApi.domain): HttpApiStatus {
  const local = `http://127.0.0.1:${port}`
  const normalizedDomain = scope === 'lan' ? domain.trim().replace(/^https?:\/\//i, '').replace(/\/$/, '') : ''
  const domainUrl = normalizedDomain ? `http://${normalizedDomain}:${port}` : ''
  mockHttpApi = {
    ...mockHttpApi,
    scope,
    host: scope === 'lan' ? '0.0.0.0' : '127.0.0.1',
    port,
    domain: normalizedDomain,
    domain_url: domainUrl,
    base_urls: scope === 'lan' ? [local, `http://192.168.1.20:${port}`, ...(domainUrl ? [domainUrl] : [])] : [local],
    docs_url: `${domainUrl || local}/docs`,
    redoc_url: `${domainUrl || local}/redoc`,
  }
  return { ...mockHttpApi }
}

// 浏览器环境下用真实的系统文件选择框（无法拿到完整本地路径，仅用于开发预览）。
function browserPickFile(accept: string): Promise<string | null> {
  return new Promise((resolve) => {
    const input = document.createElement('input')
    input.type = 'file'
    input.accept = accept
    input.style.display = 'none'
    let done = false
    const finish = (val: string | null) => {
      if (done) return
      done = true
      input.remove()
      resolve(val)
    }
    input.onchange = () => finish(input.files?.[0]?.name ?? null)
    // 取消选择时通过窗口重新聚焦兜底
    window.addEventListener(
      'focus',
      () => setTimeout(() => finish(input.files?.[0]?.name ?? null), 400),
      { once: true },
    )
    document.body.appendChild(input)
    input.click()
  })
}

function browserPickThemeMedia(): Promise<ThemeMediaPickResult> {
  return new Promise((resolve) => {
    const input = document.createElement('input')
    input.type = 'file'
    input.accept = 'image/*,video/mp4'
    input.style.display = 'none'
    let done = false
    const finish = (res: ThemeMediaPickResult) => {
      if (done) return
      done = true
      input.remove()
      resolve(res)
    }
    input.onchange = () => {
      const file = input.files?.[0]
      if (!file) {
        finish({ ok: false, cancelled: true })
        return
      }
      const kind = file.type === 'video/mp4' || file.name.toLowerCase().endsWith('.mp4') ? 'video' : 'image'
      const reader = new FileReader()
      reader.onload = () => {
        finish({
          ok: true,
          path: String(reader.result || ''),
          kind,
          mime: file.type || (kind === 'video' ? 'video/mp4' : 'image/png'),
          name: file.name,
        })
      }
      reader.onerror = () => finish({ ok: false, error: '无法读取媒体文件' })
      reader.readAsDataURL(file)
    }
    window.addEventListener(
      'focus',
      () => setTimeout(() => {
        if (!input.files?.length) finish({ ok: false, cancelled: true })
      }, 400),
      { once: true },
    )
    document.body.appendChild(input)
    input.click()
  })
}

function browserPickTextFile(accept: string): Promise<LyricsFileResult> {
  return new Promise((resolve) => {
    const input = document.createElement('input')
    input.type = 'file'
    input.accept = accept
    input.style.display = 'none'
    let done = false
    const finish = (val: LyricsFileResult) => {
      if (done) return
      done = true
      input.remove()
      resolve(val)
    }
    input.onchange = async () => {
      const file = input.files?.[0]
      if (!file) {
        finish({ ok: false, cancelled: true })
        return
      }
      try {
        finish({ ok: true, name: file.name, path: file.name, text: await file.text() })
      } catch {
        finish({ ok: false, error: '无法读取歌词文件' })
      }
    }
    window.addEventListener(
      'focus',
      () => setTimeout(() => {
        if (!input.files?.length) finish({ ok: false, cancelled: true })
      }, 400),
      { once: true },
    )
    document.body.appendChild(input)
    input.click()
  })
}

const mockModels: ModelDTO[] = [
  {
    id: 'm1', name: '我的音色 v2', type: 'So-VITS', sample_rate: '44.1kHz', size: '418 MB', imported_at: '06-10',
    main_model: { name: 'G_30000.pth', path: '' }, main_config: { name: 'config.json', path: '' },
    speakers: ['主唱', '和声'],
    diffusion_model: { name: 'diffusion.pt', path: '' }, diffusion_config: { name: 'diffusion.yaml', path: '' },
  },
  {
    id: 'm2', name: '星野', type: 'So-VITS', sample_rate: '44.1kHz', size: '396 MB', imported_at: '06-08',
    main_model: { name: 'Hoshino_G.pth', path: '' }, main_config: { name: 'config.json', path: '' },
    speakers: ['星野'],
    diffusion_model: { name: 'model_diff.pt', path: '' }, diffusion_config: { name: 'diff.yaml', path: '' },
  },
  {
    id: 'm3', name: 'Reze RVC v2', type: 'RVC', framework: 'rvc', sample_rate: '40kHz', size: '92 MB', imported_at: '07-24',
    main_model: { name: 'reze_v2.pth', path: '' }, main_config: { name: '—', path: '' },
    index_file: { name: 'added_IVF.index', path: '' },
  },
  {
    id: 'm4', name: 'SeedVC 示例音色', type: 'SeedVC', framework: 'seed-vc', sample_rate: '44.1kHz', size: '428 MB', imported_at: '07-18',
    main_model: { name: 'seed_v2.pth', path: '' }, main_config: { name: 'config.yml', path: '' },
  },
]
let defaultModelId = 'm1'
let mockInferencePresets: InferencePreset[] = []
let mockCoverWorkflows: CoverWorkflow[] = []
const mockAudioImports = new Map<string, string>()

// 音乐资源获取的模拟状态（仅浏览器开发环境）
let mockMusicKey = ''
let mockMusicSource = 'wy'
let mockMusicCookie = ''
const mockMusicSources: MusicSource[] = [
  { id: 'wy', name: '网易云音乐', cookie: false },
  { id: 'qq', name: 'QQ音乐', cookie: true },
  { id: 'kuwo', name: '酷我音乐', cookie: false },
]
const mockDownloaded: DownloadedMusic[] = []

// 模型站（ModelScope）模拟状态
let mockHubToken = ''
const mockFrameworks: ModelFramework[] = [
  { id: 'so-vits-svc', name: 'So-VITS-SVC' },
  { id: 'rvc', name: 'RVC' },
  { id: 'seed-vc', name: 'SeedVC' },
  { id: 'ddsp-svc', name: 'DDSP-SVC' },
  { id: 'other', name: '其他' },
]
const mockHubModels: HubModelItem[] = [
  {
    repo_id: 'demo-user/xb-svcb-luotianyi-a1b2c3',
    name: '洛天依（社区）',
    type: 'So-VITS',
    framework: 'so-vits-svc',
    framework_label: 'So-VITS-SVC',
    sample_rate: '44.1kHz',
    author: 'demo-user',
    has_diffusion: true,
    url: '#',
    description: '明亮、贴脸的中文歌声音色，适合流行和二次元曲风。',
    tags: ['中文', '女声', '扩散'],
    version: '1.3.0',
    uploaded_at: '2026-07-20T12:00:00',
    screenshots: [{ path: 'screenshot_1_demo.png', name: 'screenshot_1_demo.png', kind: 'image', mime: 'image/png' }],
    preview_audio: { path: 'preview_demo.mp3', name: 'preview_demo.mp3', kind: 'audio', mime: 'audio/mpeg' },
    dependency_ok: true,
    dependencies: [],
    versions: [{ version: '1.3.0', uploaded_at: '2026-07-20T12:00:00', current: true }],
    score: 110,
  },
  {
    repo_id: 'demo-user/xb-svcb-reze-d4e5f6',
    name: 'Reze（社区）',
    type: 'RVC',
    framework: 'rvc',
    framework_label: 'RVC',
    sample_rate: '44.1kHz',
    author: 'demo-user',
    has_diffusion: false,
    url: '#',
    description: 'RVC v2 音色，带 index，适合摇滚和快歌。',
    tags: ['RVC', '女声', 'index'],
    version: '2.1.0',
    uploaded_at: '2026-07-24T16:20:00',
    screenshots: [],
    preview_audio: { path: 'preview_reze.mp3', name: 'preview_reze.mp3', kind: 'audio', mime: 'audio/mpeg' },
    dependency_ok: true,
    dependencies: [],
    versions: [{ version: '2.1.0', uploaded_at: '2026-07-24T16:20:00', current: true }],
    score: 118,
  },
  {
    repo_id: 'demo-user/xb-svcb-seedvc-demo-a7b8c9',
    name: 'SeedVC 示例音色',
    type: 'SeedVC',
    framework: 'seed-vc',
    framework_label: 'SeedVC',
    sample_rate: '44.1kHz',
    author: 'demo-user',
    has_diffusion: false,
    url: '#',
    description: '少样本迁移示例 checkpoint，推理时需要选择目标参考音频。',
    tags: ['SeedVC', 'zero-shot'],
    version: '1.0.0',
    uploaded_at: '2026-07-18T08:00:00',
    screenshots: [],
    preview_audio: null,
    dependency_ok: false,
    dependencies: [],
    versions: [{ version: '1.0.0', uploaded_at: '2026-07-18T08:00:00', current: true }],
    score: 82,
  },
]
const mockPymssDownloaded = new Set<string>(['bs_roformer_voc_hyperacev2.ckpt'])

// ---- 工作流商城（ModelScope）模拟数据 ----
function mockWorkflowGraph(
  engine: 'uvr' | 'pymss',
  pymssModel: string,
  withDereverb: boolean,
): WorkflowGraph {
  const nodes: WorkflowGraph['nodes'] = [
    { id: 'n1', type: 'input', x: 40, y: 190, params: {} },
    { id: 'n2', type: 'separate', x: 250, y: 140, params: { engine, model: pymssModel, device: 'auto' } },
  ]
  if (withDereverb) {
    nodes.push({ id: 'n3', type: 'dereverb', x: 450, y: 320, params: { engine: 'pymss', model: 'UVR-DeEcho-DeReverb.pth' } })
  }
  nodes.push(
    { id: 'n4', type: 'convert', x: 650, y: 60, params: { model_id: '', device: 'auto', auto_high_pitch_guard: true } },
    { id: 'n5', type: 'enhance', x: 650, y: 320, params: { level: 'basic' } },
    { id: 'n6', type: 'mix', x: 920, y: 190, params: { enhanced: true } },
    { id: 'n7', type: 'output', x: 1160, y: 190, params: { file_template: '%filename%_%stem%_%model%' } },
  )
  const edges: WorkflowGraph['edges'] = withDereverb
    ? [
        { id: 'e1', from: { node: 'n1', port: 'audio' }, to: { node: 'n2', port: 'audio' } },
        { id: 'e2', from: { node: 'n2', port: 'vocals' }, to: { node: 'n3', port: 'audio' } },
        { id: 'e3', from: { node: 'n3', port: 'audio' }, to: { node: 'n4', port: 'audio' } },
        { id: 'e4', from: { node: 'n4', port: 'audio' }, to: { node: 'n5', port: 'audio' } },
        { id: 'e5', from: { node: 'n2', port: 'instrumental' }, to: { node: 'n6', port: 'instrumental' } },
        { id: 'e6', from: { node: 'n5', port: 'audio' }, to: { node: 'n6', port: 'vocals' } },
        { id: 'e7', from: { node: 'n6', port: 'audio' }, to: { node: 'n7', port: 'audio' } },
      ]
    : [
        { id: 'e1', from: { node: 'n1', port: 'audio' }, to: { node: 'n2', port: 'audio' } },
        { id: 'e2', from: { node: 'n2', port: 'vocals' }, to: { node: 'n4', port: 'audio' } },
        { id: 'e3', from: { node: 'n4', port: 'audio' }, to: { node: 'n5', port: 'audio' } },
        { id: 'e4', from: { node: 'n2', port: 'instrumental' }, to: { node: 'n6', port: 'instrumental' } },
        { id: 'e5', from: { node: 'n5', port: 'audio' }, to: { node: 'n6', port: 'vocals' } },
        { id: 'e6', from: { node: 'n6', port: 'audio' }, to: { node: 'n7', port: 'audio' } },
      ]
  return { id: '', name: '', updated_at: '', nodes, edges }
}

const mockWorkflowSeeds = [
  {
    name: '女声流行标准翻唱',
    description: 'PyMSS 人声分离 + 去混响，适合大多数流行女声；转换节点请选择你自己的声音模型。',
    tags: ['女声', '流行', 'PyMSS'],
    author: 'demo-user',
    engine: 'pymss' as const,
    pymss: [
      { name: 'bs_roformer_voc_hyperacev2.ckpt', purpose: 'vocal_separation', purpose_label: '人声分离' },
      { name: 'UVR-DeEcho-DeReverb.pth', purpose: 'dereverb', purpose_label: '去混响 / 人声净化' },
    ],
    dereverb: true,
  },
  {
    name: '男声摇滚高音保护',
    description: '针对男声高音做了保护轮次预设，伴奏保留原始动态，适合摇滚与现场曲目。',
    tags: ['男声', '摇滚', '高音保护'],
    author: 'community-a',
    engine: 'pymss' as const,
    pymss: [{ name: 'bs_roformer_voc_hyperacev2.ckpt', purpose: 'vocal_separation', purpose_label: '人声分离' }],
    dereverb: false,
  },
  {
    name: '二次元电子柔化',
    description: '轻量 AI 增强 + 混音，保留高频空气感，适合电子与二次元曲风。',
    tags: ['二次元', '电子', 'AI 增强'],
    author: 'demo-user',
    engine: 'uvr' as const,
    pymss: [],
    dereverb: false,
  },
  {
    name: '说唱人声净化',
    description: '先做去混响再转换，减少齿音与房间反射，说唱与念白都能用。',
    tags: ['说唱', '去混响', '净化'],
    author: 'community-b',
    engine: 'pymss' as const,
    pymss: [
      { name: 'UVR-DeEcho-DeReverb.pth', purpose: 'dereverb', purpose_label: '去混响 / 人声净化' },
      { name: 'bs_roformer_voc_hyperacev2.ckpt', purpose: 'vocal_separation', purpose_label: '人声分离' },
    ],
    dereverb: true,
  },
  {
    name: '老歌修复工作流',
    description: '人声修复 + 响度归一化，处理低码率老录音的噪声与音量不齐。',
    tags: ['修复', '老歌', '响度'],
    author: 'demo-user',
    engine: 'uvr' as const,
    pymss: [],
    dereverb: false,
  },
  {
    name: '日语女声柔化',
    description: '偏柔和的增强参数，适合日语流行与抒情歌，转换后自动进入混音。',
    tags: ['日语', '女声', '抒情'],
    author: 'community-a',
    engine: 'pymss' as const,
    pymss: [{ name: 'bs_roformer_voc_hyperacev2.ckpt', purpose: 'vocal_separation', purpose_label: '人声分离' }],
    dereverb: true,
  },
]

let mockWorkflowHubItems: WorkflowHubItem[] = Array.from({ length: 15 }, (_, index) => {
  const seed = mockWorkflowSeeds[index % mockWorkflowSeeds.length]!
  const round = Math.floor(index / mockWorkflowSeeds.length) + 1
  const name = round === 1 ? seed.name : `${seed.name} · ${round}`
  const graph = mockWorkflowGraph(seed.engine, seed.pymss[0]?.name || 'bs_roformer_voc_hyperacev2.ckpt', seed.dereverb)
  return {
    repo_id: `demo-user/xb-cover-workflow-demo-${index + 1}-a${index}b`,
    name,
    description: seed.description,
    author: seed.author,
    version: `1.${round}.0`,
    uploaded_at: new Date(Date.UTC(2026, 6, 28 - index)).toISOString(),
    tags: seed.tags,
    url: '#',
    node_count: graph.nodes.length,
    edge_count: graph.edges.length,
    pymss_models: seed.pymss.map((item) => ({
      ...item,
      downloaded: mockPymssDownloaded.has(item.name),
    })),
    downloaded: false,
    preview_graph: {
      nodes: graph.nodes.map((node) => ({ id: node.id, type: node.type, x: node.x, y: node.y })),
      edges: graph.edges,
    },
    graph,
  }
})

/** 工作流商城下载完成后：写入「已保存工作流」并标记 PyMSS 依赖已安装。 */
function mockCompleteWorkflowDownload(key: string): CoverWorkflow | undefined {
  const repoId = key.startsWith('wfdl:') ? key.slice(5) : ''
  const item = mockWorkflowHubItems.find((row) => row.repo_id === repoId)
  if (!item) return undefined
  for (const model of item.pymss_models || []) {
    if (!model.downloaded) {
      model.downloaded = true
      mockPymssDownloaded.add(model.name)
    }
  }
  item.downloaded = true
  const existing = mockCoverWorkflows.find((w) => w.source?.repo_id === repoId)
  if (existing) {
    item.local_workflow_id = existing.id
    return existing
  }
  const workflow: CoverWorkflow = {
    id: rid('wf_'),
    name: item.name,
    updated_at: now(),
    nodes: item.graph?.nodes || [],
    edges: item.graph?.edges || [],
    source: {
      origin: 'downloaded',
      repo_id: item.repo_id,
      version: item.version,
      uploaded_at: item.uploaded_at || '',
      author: item.author,
    },
  }
  mockCoverWorkflows = [workflow, ...mockCoverWorkflows].slice(0, 50)
  item.local_workflow_id = workflow.id
  return workflow
}

let mockMigrationTimer: ReturnType<typeof setInterval> | null = null
let mockDataDir = 'D:/XB-SVCB-Data'
let mockMigrationStatus: DataMigrationProgress = {
  status: 'idle',
  phase: 'idle',
  message: '未开始迁移。',
  target_dir: '',
  copied_bytes: 0,
  copied: '0 B',
  total_bytes: 0,
  total: '0 B',
  percent: 0,
}

function formatMockSize(bytes: number): string {
  if (bytes >= 1024 ** 3) return `${(bytes / 1024 ** 3).toFixed(1)} GB`
  if (bytes >= 1024 ** 2) return `${(bytes / 1024 ** 2).toFixed(1)} MB`
  if (bytes >= 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${bytes} B`
}

function mockModelOverview(): ModelLibraryOverview {
  const rows = mockFrameworks.map((f) => ({
    id: f.id,
    name: f.name,
    count: 0,
    size_bytes: 0,
    size: '0 B',
    default_model_id: null as string | null,
    default_model_name: '',
    supported: ['so-vits-svc', 'rvc', 'seed-vc', 'ddsp-svc'].includes(f.id),
  }))
  const byId = new Map(rows.map((r) => [r.id, r]))
  for (const m of mockModels) {
    const fw = m.framework || 'so-vits-svc'
    const row = byId.get(fw) || byId.get('so-vits-svc')!
    row.count += 1
    row.size_bytes += 0
    if (m.id === defaultModelId) {
      row.default_model_id = m.id
      row.default_model_name = m.name
    }
  }
  rows.sort((a, b) => (b.count - a.count) || a.name.localeCompare(b.name))
  return {
    total: mockModels.length,
    total_size_bytes: 0,
    total_size: '—',
    default_model_id: defaultModelId || null,
    frameworks: rows,
  }
}

const baseSteps = (enhancement = false, preprocess = true): PipelineStep[] => [
  ...(preprocess ? [
    { key: 'separate', label: '前期人声分离', status: 'wait' as const },
    { key: 'repair_input', label: '分离人声修复', status: 'wait' as const },
  ] : []),
  { key: 'f0', label: 'F0 提取', status: 'wait' },
  { key: 'infer', label: '模型推理', status: 'wait' },
  { key: 'repair_output', label: '输出人声修复', status: 'wait' },
  ...(enhancement ? [{ key: 'enhance', label: 'AI 歌声增强', status: 'wait' as const }] : []),
  { key: 'mix', label: '混音合成', status: 'wait' },
]

const multiSteps = (enhancement = false, preprocess = true): PipelineStep[] => [
  ...(preprocess ? [
    { key: 'separate', label: '前期人声分离', status: 'wait' as const },
    { key: 'repair_input', label: '分离人声修复', status: 'wait' as const },
  ] : []),
  { key: 'split', label: '歌词分割', status: 'wait' },
  { key: 'infer', label: '逐段推理', status: 'wait' },
  { key: 'merge', label: '人声合并', status: 'wait' },
  { key: 'repair_output', label: '输出人声修复', status: 'wait' },
  ...(enhancement ? [{ key: 'enhance', label: 'AI 歌声增强', status: 'wait' as const }] : []),
  { key: 'mix', label: '混音合成', status: 'wait' },
]

const enhancementSteps = (): PipelineStep[] => [
  { key: 'reference', label: '原曲人声与伴奏分析', status: 'wait' },
  { key: 'cover_vocal', label: '翻唱人声准备', status: 'wait' },
  { key: 'enhance', label: 'AI 歌声增强', status: 'wait' },
  { key: 'mix', label: '增强成品混音', status: 'wait' },
]

const mockWorks: WorkDTO[] = [
  { id: 'w1', title: '星辰大海 (AI 翻唱)', model: 'MyVoice_v2.pth', model_id: 'm1', status: 'done', progress: 100, duration: '03:42', format: 'WAV', size: '38 MB', created_at: now(), time: '今天 14:20', steps: baseSteps().map((s) => ({ ...s, status: 'done' })), output: 'demo.wav' },
  { id: 'w2', title: '夜空中最亮的星 (AI 翻唱)', model: 'Hoshino_so-vits.pth', model_id: 'm2', status: 'done', progress: 100, duration: '04:05', format: 'FLAC', size: '42 MB', created_at: now(), time: '今天 13:08', steps: baseSteps().map((s) => ({ ...s, status: 'done' })), output: 'demo.flac' },
  { id: 'w4', title: '起风了 (AI 翻唱)', model: 'Ethereal_so-vits.pth', model_id: 'm5', status: 'done', progress: 100, duration: '05:11', format: 'MP3', size: '11 MB', created_at: now(), time: '昨天', steps: baseSteps().map((s) => ({ ...s, status: 'done' })), output: 'demo.mp3' },
]

const cloneProject = (p: EditorProject): EditorProject => JSON.parse(JSON.stringify(p)) as EditorProject

// 浏览器 mock 的音频编辑器状态（工程 / MIDI 音符 / 编曲会话）持久化到 localStorage：
// 否则刷新页面后内存全部清空，会表现为「刷新后变成暂无编辑工程」。
const MOCK_EDITOR_STATE_KEY = 'xb-mock-editor-state'

interface MockEditorState {
  projects: EditorProject[]
  midiNotes: Record<string, EditorMidiNote[]>
  midiSessions: Record<string, EditorMidiSession>
}

function loadMockEditorState(): MockEditorState {
  const empty: MockEditorState = { projects: [], midiNotes: {}, midiSessions: {} }
  try {
    const raw = localStorage.getItem(MOCK_EDITOR_STATE_KEY)
    if (!raw) return empty
    const parsed = JSON.parse(raw) as Partial<MockEditorState>
    return {
      projects: Array.isArray(parsed.projects) ? parsed.projects : [],
      midiNotes: parsed.midiNotes && typeof parsed.midiNotes === 'object' ? parsed.midiNotes : {},
      midiSessions: parsed.midiSessions && typeof parsed.midiSessions === 'object' ? parsed.midiSessions : {},
    }
  } catch {
    return empty
  }
}

const mockEditorState = loadMockEditorState()
const mockEditorProjects: EditorProject[] = mockEditorState.projects
const mockRerunJobs: Record<string, EditorRerunResult & { log?: string }> = {}
const mockMidiNotes: Record<string, EditorMidiNote[]> = mockEditorState.midiNotes
/** MIDI 编曲：浏览器 mock 下的会话存储（键为 `projectId:trackId`）。 */
const mockMidiSessions: Record<string, EditorMidiSession> = mockEditorState.midiSessions
const mockMidiRenderJobs: Record<string, EditorMidiRenderJob> = {}

/** 把当前编辑器 mock 状态写回 localStorage，刷新后仍能恢复。 */
function persistMockEditorState() {
  try {
    localStorage.setItem(
      MOCK_EDITOR_STATE_KEY,
      JSON.stringify({
        projects: mockEditorProjects,
        midiNotes: mockMidiNotes,
        midiSessions: mockMidiSessions,
      }),
    )
  } catch {
    /* localStorage 不可用或超限时忽略，mock 退化为纯内存存储 */
  }
}
/** 浏览器 mock 下的鼓件表（真名由后端下发，这里只放常用的几件）。 */
const mockDrumKit: EditorMidiDrumPiece[] = [
  { pitch: 35, name_zh: '底鼓 2', name_en: 'Acoustic Bass Drum', group: 'kick', group_zh: '底鼓' },
  { pitch: 36, name_zh: '底鼓 1', name_en: 'Bass Drum 1', group: 'kick', group_zh: '底鼓' },
  { pitch: 37, name_zh: '军鼓边击', name_en: 'Side Stick', group: 'rim', group_zh: '边击' },
  { pitch: 38, name_zh: '军鼓 1', name_en: 'Acoustic Snare', group: 'snare', group_zh: '军鼓' },
  { pitch: 39, name_zh: '拍手', name_en: 'Hand Clap', group: 'clap', group_zh: '拍手' },
  { pitch: 40, name_zh: '军鼓 2', name_en: 'Electric Snare', group: 'snare', group_zh: '军鼓' },
  { pitch: 41, name_zh: '落地嗵鼓（低）', name_en: 'Low Floor Tom', group: 'tom', group_zh: '通鼓' },
  { pitch: 42, name_zh: '闭合踩镲', name_en: 'Closed Hi-Hat', group: 'hat', group_zh: '踩镲' },
  { pitch: 43, name_zh: '落地嗵鼓（高）', name_en: 'High Floor Tom', group: 'tom', group_zh: '通鼓' },
  { pitch: 44, name_zh: '踩镲踏板', name_en: 'Pedal Hi-Hat', group: 'hat', group_zh: '踩镲' },
  { pitch: 45, name_zh: '低音通鼓', name_en: 'Low Tom', group: 'tom', group_zh: '通鼓' },
  { pitch: 46, name_zh: '开音踩镲', name_en: 'Open Hi-Hat', group: 'hat_open', group_zh: '开镲' },
  { pitch: 47, name_zh: '中低通鼓', name_en: 'Low-Mid Tom', group: 'tom', group_zh: '通鼓' },
  { pitch: 48, name_zh: '中高通鼓', name_en: 'Hi-Mid Tom', group: 'tom', group_zh: '通鼓' },
  { pitch: 49, name_zh: '吊镲 1', name_en: 'Crash Cymbal 1', group: 'crash', group_zh: '吊镲' },
  { pitch: 50, name_zh: '高音通鼓', name_en: 'High Tom', group: 'tom', group_zh: '通鼓' },
  { pitch: 51, name_zh: '叮叮镲 1', name_en: 'Ride Cymbal 1', group: 'ride', group_zh: '叮叮镲' },
  { pitch: 54, name_zh: '铃鼓', name_en: 'Tambourine', group: 'perc', group_zh: '小打' },
  { pitch: 56, name_zh: '牛铃', name_en: 'Cowbell', group: 'perc', group_zh: '小打' },
  { pitch: 70, name_zh: '沙铃', name_en: 'Maracas', group: 'perc', group_zh: '小打' },
]

function findMockMidiClip(
  projectId: string,
  clipId: string,
): { project: EditorProject; track: EditorProject['tracks'][number]; clip: EditorClip } | null {
  const project = mockEditorProjects.find((item) => item.id === projectId)
  if (!project) return null
  for (const track of project.tracks || []) {
    const clip = (track.clips || []).find((item) => item.id === clipId)
    if (clip) return { project, track, clip }
  }
  return null
}

/** 生成一小段可编辑的旋律，方便浏览器开发环境直接体验 MIDI 编辑器。 */
function buildMockMidiNotes(duration: number): EditorMidiNote[] {
  const pattern = [57, 60, 62, 64, 62, 60, 59, 57]
  const notes: EditorMidiNote[] = []
  const step = Math.max(0.25, Math.min(0.6, duration / 8))
  for (let index = 0; index < pattern.length; index += 1) {
    const start = index * step
    if (start >= duration) break
    notes.push({
      id: `mock_midi_${index + 1}`,
      start: Math.round(start * 1000) / 1000,
      end: Math.round(Math.min(duration, start + step * 0.8) * 1000) / 1000,
      pitch: pattern[index]!,
      detune: 0,
    })
  }
  return notes
}

function findMockMidiTrack(
  projectId: string,
  trackId: string,
): { project: EditorProject; track: EditorProject['tracks'][number] } | null {
  const project = mockEditorProjects.find((item) => item.id === projectId)
  if (!project) return null
  const track = (project.tracks || []).find((item) => item.id === trackId)
  return track ? { project, track } : null
}

function mockTrackDuration(project: EditorProject, track: EditorProject['tracks'][number]): number {
  const end = (track.clips || []).reduce(
    (value, clip) => Math.max(value, Number(clip.end) || 0),
    0,
  )
  return Math.max(0.3, end || Number(project.duration) || 30)
}

const mockEditorHistory: Record<string, EditorProject[]> = {}
const mockEditorFuture: Record<string, EditorProject[]> = {}
const mockMinRerunClipSeconds = 1
// ---- AI 助手（浏览器开发环境）----
const mockAiProviders: AiProviderInfo[] = [
  {
    id: 'deepseek',
    label: 'DeepSeek 深度求索',
    protocol: 'openai',
    base_url: 'https://api.deepseek.com/v1',
    docs_url: 'https://platform.deepseek.com/api_keys',
    key_required: true,
    models: ['deepseek-chat', 'deepseek-reasoner'],
    balance_supported: true,
    balance_currency: 'CNY',
    hint: '余额接口可查；支持工具调用。',
  },
  {
    id: 'openai',
    label: 'OpenAI',
    protocol: 'openai',
    base_url: 'https://api.openai.com/v1',
    docs_url: 'https://platform.openai.com/api-keys',
    key_required: true,
    models: ['gpt-4.1', 'gpt-4o', 'o4-mini'],
    balance_supported: false,
    balance_currency: '',
    hint: '官方未提供普通 Key 的余额接口。',
  },
  {
    id: 'anthropic',
    label: 'Anthropic Claude',
    protocol: 'anthropic',
    base_url: 'https://api.anthropic.com/v1',
    docs_url: 'https://console.anthropic.com/settings/keys',
    key_required: true,
    models: ['claude-sonnet-4-5', 'claude-haiku-4-5'],
    balance_supported: false,
    balance_currency: '',
    hint: '官方未提供余额接口。',
  },
  {
    id: 'custom',
    label: '自定义 / 中转站',
    protocol: 'openai',
    base_url: '',
    docs_url: '',
    key_required: true,
    models: [],
    balance_supported: false,
    balance_currency: '',
    hint: '任意 OpenAI 兼容地址。',
  },
]
let mockAiConnections: AiConnection[] = [
  {
    id: 'aic_mock',
    provider: 'deepseek',
    provider_label: 'DeepSeek 深度求索',
    label: 'DeepSeek 深度求索',
    protocol: 'openai',
    base_url: 'https://api.deepseek.com/v1',
    model: 'deepseek-chat',
    models: ['deepseek-chat', 'deepseek-reasoner'],
    models_source: 'api',
    has_key: true,
    key_hint: 'sk-d…demo',
    key_required: true,
    balance_supported: true,
  },
]
let mockAiActiveId = 'aic_mock'
let mockAiQuota: AiQuota = {
  ok: true,
  supported: true,
  remaining: 42.5,
  currency: 'CNY',
  message: '',
  fetched_at: now(),
}
let mockAiUsage: AiUsage = {
  input_tokens: 1820,
  output_tokens: 460,
  total_tokens: 2280,
  requests: 3,
  last_at: now(),
}
let mockAiMessages: AiChatMessage[] = []
let mockAiSessionId = ''
let mockAiProgress: Record<string, AiChatProgress> = {}

const mockWorkflowKeys: CreateWorkflow[] = [
  'auto_mix',
  'auto_vocal_merge',
  'manual_vocal_merge',
  'auto_then_editor',
  'full_manual_editor',
  'ai_enhancement',
]
const mockVocalMergeWorkflows: CreateWorkflow[] = ['auto_vocal_merge', 'manual_vocal_merge']

function normalizeMockWorkflow(value: unknown, isMulti: boolean): CreateWorkflow {
  const workflow = mockWorkflowKeys.includes(value as CreateWorkflow)
    ? value as CreateWorkflow
    : 'auto_mix'
  return !isMulti && mockVocalMergeWorkflows.includes(workflow) ? 'auto_mix' : workflow
}

function projectDuration(project: EditorProject): number {
  return Math.max(0.05, ...project.tracks.flatMap((t) => t.clips.map((c) => c.end || 0)))
}

function parseMockLyrics(lyrics: string | EditorLyricLine[]): EditorLyricLine[] {
  if (Array.isArray(lyrics)) {
    return lyrics
      .map((line) => ({ time: Number(line.time || 0), text: String(line.text || '') }))
      .filter((line) => Number.isFinite(line.time) && line.time >= 0)
      .sort((a, b) => a.time - b.time)
  }
  const lines: EditorLyricLine[] = []
  const stampRe = /\[(\d{1,3}):(\d{1,2})(?:[.:](\d{1,3}))?\]/g
  for (const raw of String(lyrics || '').split(/\r?\n/)) {
    const matches = [...raw.matchAll(stampRe)]
    if (!matches.length) continue
    const text = raw.replace(stampRe, '').trim()
    for (const match of matches) {
      const minute = Number(match[1] || 0)
      const second = Number(match[2] || 0)
      const fractionRaw = match[3] || '0'
      const fraction = Number(fractionRaw) / (10 ** fractionRaw.length)
      lines.push({ time: Number((minute * 60 + second + fraction).toFixed(3)), text })
    }
  }
  return lines.sort((a, b) => a.time - b.time)
}

function parseMockPlainLyrics(lyrics: string | EditorLyricLine[]): string[] {
  const values = Array.isArray(lyrics)
    ? lyrics.map((line) => String(line.text || ''))
    : String(lyrics || '').split(/\r?\n/)
  return values
    .flatMap((value) => value.trim().split(/(?<=[。！？!?；;])\s*/))
    .map((value) => value.trim())
    .filter((value) => value && !/^\[(?:ar|ti|al|by|offset|length|re|ve):/i.test(value))
}

function autoTimeMockLyrics(texts: string[], duration: number): EditorLyricLine[] {
  const weights = texts.map((text) => Math.max(1, text.replace(/[\s，。！？!?；;、,.]/g, '').length))
  const total = Math.max(1, weights.reduce((sum, value) => sum + value, 0))
  let cumulative = 0
  return texts.map((text, index) => {
    const time = duration * cumulative / total
    cumulative += weights[index] || 1
    return { time: Number(time.toFixed(3)), text }
  })
}

function makeEditorProject(title: string, source = 'C:/music/demo.wav'): EditorProject {
  const id = rid('edt_')
  const created = now()
  const leadRoleId = rid('role_')
  const harmonyRoleId = rid('role_')
  return {
    id,
    title,
    duration: 160,
    sample_rate: 44100,
    waveform_cache: {},
    metadata: { source_path: source, mode: 'mock' },
    roles: [
      { id: leadRoleId, name: '主唱', color: '#4f8cff', model_id: mockModels[0]?.id, pitch: 0, notes: '主旋律' },
      { id: harmonyRoleId, name: '和声', color: '#2fc7a1', model_id: mockModels[1]?.id, pitch: 3, notes: '副歌叠加' },
    ],
    created_at: created,
    updated_at: created,
    tracks: [
      {
        id: rid('trk_'),
        name: '人声轨',
        type: 'vocal',
        volume: 1,
        mute: false,
        locked: false,
        clips: [
          { id: rid('clp_'), name: 'verse vocal', start: 8, end: 42, offset: 0, volume: 1, mute: false, file: source, effects: [], locked: false, fade_in: 0.08, fade_out: 0.08, channel: 'stereo', metadata: { role_id: leadRoleId } },
          { id: rid('clp_'), name: 'chorus vocal', start: 48, end: 84, offset: 0, volume: 1, mute: false, file: source, effects: [], locked: false, fade_in: 0.08, fade_out: 0.08, channel: 'stereo', metadata: { role_id: leadRoleId } },
        ],
      },
      {
        id: rid('trk_'),
        name: 'BGM 轨',
        type: 'bgm',
        volume: 0.86,
        mute: false,
        locked: false,
        clips: [
          { id: rid('clp_'), name: 'instrumental', start: 0, end: 160, offset: 0, volume: 1, mute: false, file: source, effects: [], locked: true, fade_in: 0, fade_out: 0, channel: 'stereo', metadata: {} },
        ],
      },
      {
        id: rid('trk_'),
        name: 'AI 转换轨',
        type: 'ai',
        volume: 1,
        mute: false,
        locked: false,
        metadata: { role_id: harmonyRoleId },
        clips: [
          { id: rid('clp_'), name: 'AI take', start: 88, end: 126, offset: 0, volume: 1, mute: false, file: source, effects: [], locked: false, fade_in: 0.06, fade_out: 0.06, channel: 'stereo', metadata: { role_id: harmonyRoleId } },
        ],
      },
    ],
  }
}

function advance(work: WorkDTO) {
  const total = work.steps.length
  let i = 0
  work.status = 'running'
  const tick = () => {
    const prev = work.steps[i - 1]
    if (prev) prev.status = 'done'
    if (i >= total) {
      work.status = 'done'
      work.progress = 100
      work.duration = '03:30'
      work.format = 'WAV'
      work.size = '36 MB'
      work.output = 'output.wav'
      return
    }
    const cur = work.steps[i]
    if (cur) cur.status = 'active'
    work.progress = Math.round((i / total) * 100)
    i += 1
    setTimeout(tick, 900)
  }
  tick()
}

const mockRealtimeSessions = new Map<string, RealtimeCoverStatus>()

const mockEngineComponents: Array<{
  id: string
  kind: 'conversion' | 'separation' | 'enhancement'
  name: string
  description: string
  framework?: string
  ui_key?: string
  installed: boolean
}> = [
  { id: 'svc', kind: 'conversion', name: 'So-VITS-SVC', description: '加载用户 So-VITS-SVC 模型进行歌声转换推理', framework: 'so-vits-svc', ui_key: 'svc', installed: true },
  { id: 'rvc', kind: 'conversion', name: 'RVC', description: '加载用户 RVC 模型（.pth + 可选 .index）进行歌声转换推理', framework: 'rvc', ui_key: 'rvc', installed: true },
  { id: 'seedvc', kind: 'conversion', name: 'SeedVC', description: '加载 SeedVC checkpoint + 目标参考音频进行 zero-shot 歌声转换', framework: 'seed-vc', ui_key: 'seedvc', installed: true },
  { id: 'ddsp', kind: 'conversion', name: 'DDSP-SVC', description: '加载 DDSP-SVC Rectified Flow 模型进行歌声转换', framework: 'ddsp-svc', ui_key: 'ddsp', installed: true },
]
const mockEngineSelected = new Set(mockEngineComponents.map((item) => item.id))
let mockEngineJob: EngineManagerJob | null = null

function mockEngineStatus(): EngineManagerStatus {
  const selected = [...mockEngineSelected]
  return {
    layout: 'isolated',
    stack: 'cpu',
    package_repository: 'lkpp233/xb_svcb_engine',
    selected,
    components: mockEngineComponents.map((item) => {
      const isSelected = mockEngineSelected.has(item.id)
      return {
        ...item,
        selected: isSelected,
        state: item.installed ? (isSelected ? 'installed' : 'disabled') : (isSelected ? 'missing' : 'not_installed'),
        payload_present: item.installed,
        env_shared: false,
        shared_with: [],
        runtime_groups: [],
      }
    }),
    runtime_groups: [
      {
        path: 'C:/mock/runtimes/core-cu128',
        components: ['seedvc', 'ddsp'],
        unmanaged_users: ['uvr'],
        size_bytes: 6 * 1024 ** 3,
        shared: true,
      },
      {
        path: 'C:/mock/runtimes/svc-cu128',
        components: ['svc', 'rvc'],
        unmanaged_users: ['vocal'],
        size_bytes: 7 * 1024 ** 3,
        shared: true,
      },
    ],
    job: mockEngineJob,
  }
}

export const mock = {
  toggleWindowFullscreen: () => ({ ok: true }),
  getPluginStatus: (): PluginStatus => ({ ...mockPluginStatus }),
  configurePlugins: (payload: { enabled?: boolean; market_url?: string }): PluginStatus => {
    const nextUrl = typeof payload.market_url === 'string' ? payload.market_url.trim() : undefined
    mockPluginStatus = {
      ...mockPluginStatus,
      ...payload,
      ...(nextUrl === undefined
        ? {}
        : {
            market_url: nextUrl || MOCK_MARKET_DEFAULT,
            market_custom: Boolean(nextUrl && nextUrl !== MOCK_MARKET_DEFAULT),
          }),
      ok: true,
    }
    return { ...mockPluginStatus }
  },
  listPlugins: (): PluginInfo[] => mockPlugins.map((item) => ({ ...item })),
  setPluginEnabled: (id: string, enabled: boolean) => {
    const plugin = mockPlugins.find((item) => item.id === id)
    if (!plugin) return false
    plugin.enabled = enabled
    return true
  },
  pickPluginBundle: () => null,
  installPluginBundle: (_path: string): PluginInstallResult => ({ ok: false, error: '浏览器预览不支持安装本地插件包。' }),
  installPluginBundleData: (_name: string, _data: string): PluginInstallResult => ({ ok: false, error: '浏览器预览不支持安装本地插件包。' }),
  installPluginFromMarket: (_url: string): PluginInstallResult => ({ ok: false, error: '浏览器预览不支持下载插件包。' }),
  startPluginMarketInstall: (url: string, title = ''): PluginInstallStartResult => {
    if (!url) return { ok: false, error: '该商城条目没有提供可安装的插件包' }
    const key = `plugin:${rid('demo_')}`
    const name = (title || url.split('/').pop() || '插件包').replace(/\.(xbplugin|zip)$/i, '')
    mockJobs[key] = {
      key,
      kind: 'download',
      title: `插件 · ${name}`,
      status: 'running',
      error: '',
      result: null,
      created_at: new Date().toISOString(),
      pct: 0,
      msg: '准备下载…',
      phase: 'plugin-download',
      stage: 'download',
      updated_at: Date.now() / 1000,
    }
    mockProgress[key] = 0
    return { ok: true, key }
  },
  uninstallPlugin: (id: string) => {
    const index = mockPlugins.findIndex((item) => item.id === id)
    if (index < 0) return false
    mockPlugins.splice(index, 1)
    return true
  },
  fetchPluginMarket: (): PluginMarketResult => ({
    ok: true,
    items: mockMarketItems.map((item) => ({ ...item })),
    total: mockMarketItems.length,
    source_url: mockPluginStatus.market_url,
    mirrored: false,
    attempts: [],
  }),
  runPluginAction: (_pluginId: string, _actionId: string, _values: Record<string, unknown>): PluginActionResult => ({ ok: true, type: 'message', message: '插件动作已完成。' }),
  getPluginFrontendDocument: (_pluginId: string) => ({
    ok: true,
    entry: 'frontend/index.html',
    html: '<!doctype html><html><body><main style="font-family: sans-serif; padding: 24px"><h1>浏览器预览插件页</h1><button onclick="XBSVCB.notify(\'来自插件页面的消息\')">发送消息</button></main></body></html>',
  }),
  getPluginFrontendAssetData: (_pluginId: string, _assetPath: string) => ({
    ok: false,
    error: '浏览器预览没有插件资源目录。',
  }),
  getSystemStatus(): SystemStatus {
    const tools = [
      { key: 'uvr', name: 'Ultimate Vocal Remover', desc: '人声 / 伴奏分离引擎，自动提取翻唱所需干声', version: 'v5.6', status: '已就绪', ok: true },
      { key: 'ffmpeg', name: 'ffmpeg', desc: '音频转码 / 重采样 / 剪辑，统一格式与采样率', version: 'v6.1', status: '已就绪', ok: true },
      { key: 'pymss', name: 'PyMSS 人声分离', desc: '可选 PyMSS 音乐源分离引擎，模型可从模型站下载', version: '2.0', status: '已就绪', ok: true },
      { key: 'svc', name: 'So-VITS-SVC 推理引擎', desc: '加载用户 So-VITS-SVC 模型进行歌声转换推理', version: 'torch', status: 'cuda', ok: true },
      { key: 'rvc', name: 'RVC 推理引擎', desc: '加载用户 RVC 模型（.pth + 可选 .index）进行歌声转换推理', version: 'RVC 官方推理栈', status: 'cuda', ok: true },
      { key: 'seedvc', name: 'SeedVC 推理引擎', desc: '加载 SeedVC checkpoint + 参考音频进行 zero-shot 歌声转换', version: 'Seed-VC', status: 'cuda', ok: true },
      { key: 'ddsp', name: 'DDSP-SVC 推理引擎', desc: '加载 DDSP-SVC Rectified Flow 模型进行歌声转换', version: 'DDSP-SVC', status: 'cuda', ok: true },
      { key: 'vocal-enhancement', name: 'AI Vocal Enhancement', desc: '原曲参考对齐与 AI 歌声增强', version: 'Natural Voice', status: '已就绪', ok: true },
    ].filter((tool) => (
      !['svc', 'rvc', 'seedvc', 'ddsp'].includes(tool.key)
      || mockEngineSelected.has(tool.key)
    ))
    const frameworks = ['uvr', 'pymss', 'so-vits-svc', 'rvc', 'seed-vc', 'ddsp-svc'].filter((framework) => {
      const item = mockEngineComponents.find((component) => component.framework === framework)
      return !item || mockEngineSelected.has(item.id)
    })
    return {
      ready: tools.some((tool) => ['svc', 'rvc', 'seedvc', 'ddsp'].includes(tool.key)),
      tools,
      selected_components: [...mockEngineSelected],
      selected_conversion_engines: ['svc', 'rvc', 'seedvc', 'ddsp'].filter((id) => mockEngineSelected.has(id)),
      inference_devices: {
        preferred: 'cuda',
        options: [
          { value: 'auto', label: '自动选择', backend: 'auto', frameworks },
          { value: 'cuda', label: 'NVIDIA GPU (CUDA)', backend: 'cuda', name: 'Mock GPU', frameworks },
          { value: 'cpu', label: 'CPU', backend: 'cpu', frameworks },
        ],
        frameworks: Object.fromEntries(
          frameworks.map((framework): [string, InferenceDeviceRuntime] => [framework, {
            ok: true,
            torch_version: '2.5.1',
            backends: ['cuda', 'cpu'],
            devices: [{ backend: 'cuda', name: 'Mock GPU', index: 0 }],
            preferred: 'cuda',
          }]),
        ),
      },
    }
  },
  getEngineManagerStatus(): EngineManagerStatus {
    return mockEngineStatus()
  },
  applyEngineSelection(payload: { selected?: string[] }): { ok: boolean; job: EngineManagerJob } {
    const selected = Array.isArray(payload?.selected) ? payload.selected : []
    mockEngineSelected.clear()
    for (const id of selected) mockEngineSelected.add(id)
    for (const item of mockEngineComponents) {
      item.installed = mockEngineSelected.has(item.id)
    }
    mockEngineJob = {
      id: `mock-engine-${Date.now()}`,
      status: 'done',
      phase: 'done',
      message: '引擎选择已更新（浏览器预览为模拟结果）',
      percent: 100,
      current: '',
      started_at: Date.now() / 1000,
      finished_at: Date.now() / 1000,
      error: '',
      log_path: '',
      results: [],
      selected,
      install: [],
      disable: [],
    }
    return { ok: true, job: mockEngineJob }
  },
  getEngineManagerJob(_jobId = ''): EngineManagerJob | null {
    return mockEngineJob
  },

  getHttpApiStatus(): HttpApiStatus {
    return { ...mockHttpApi, api_keys: publicMockKeys(), base_urls: [...mockHttpApi.base_urls] }
  },
  configureHttpApi(payload: { scope: HttpApiScope; port: number; domain: string }): HttpApiStatus {
    return { ...updateMockHttpApi(payload.scope, payload.port, payload.domain), ok: true }
  },
  regenerateHttpApiKey(): HttpApiStatus {
    const next = `XB-SVCB-${Math.random().toString(36).slice(2)}_${Date.now()}`
    mockHttpApi.api_key = next
    const first = mockHttpApi.api_keys[0]
    if (first) first.secret = next
    return { ...mockHttpApi, api_keys: publicMockKeys(), ok: true }
  },
  listHttpApiKeys(): HttpApiKeyResult {
    return { ok: true, items: publicMockKeys() }
  },
  createHttpApiKey(payload: { name?: string; expires_at?: string | null; enabled?: boolean }): HttpApiKeyResult {
    const key: HttpApiKey = {
      id: rid('key_'),
      name: payload.name?.trim() || `API Key ${mockHttpApi.api_keys.length + 1}`,
      secret: `XB-SVCB-${Math.random().toString(36).slice(2)}_${Date.now()}`,
      enabled: payload.enabled !== false,
      expires_at: payload.expires_at || null,
      created_at: now(),
      expired: false,
    }
    mockHttpApi.api_keys.push(key)
    return { ok: true, key: publicMockKey(key), items: publicMockKeys() }
  },
  updateHttpApiKey(keyId: string, payload: { name?: string; expires_at?: string | null; enabled?: boolean }): HttpApiKeyResult {
    const key = mockHttpApi.api_keys.find((item) => item.id === keyId)
    if (!key) return { ok: false, error: 'API Key not found' }
    if (payload.name !== undefined) key.name = payload.name.trim() || key.name
    if (payload.expires_at !== undefined) key.expires_at = payload.expires_at || null
    if (payload.enabled !== undefined) key.enabled = payload.enabled
    return { ok: true, key: publicMockKey(key), items: publicMockKeys() }
  },
  deleteHttpApiKey(keyId: string): HttpApiKeyResult {
    if (mockHttpApi.api_keys.length <= 1) return { ok: false, error: 'At least one API Key must remain' }
    const index = mockHttpApi.api_keys.findIndex((item) => item.id === keyId)
    if (index < 0) return { ok: false, error: 'API Key not found' }
    mockHttpApi.api_keys.splice(index, 1)
    mockHttpApi.api_key = mockHttpApi.api_keys[0]!.secret
    return { ok: true, items: publicMockKeys() }
  },
  startHttpApi(payload: { scope: HttpApiScope; port: number; domain: string }): HttpApiStatus {
    updateMockHttpApi(payload.scope, payload.port, payload.domain)
    mockHttpApi.running = true
    return { ...mockHttpApi, api_keys: publicMockKeys(), ok: true, message: 'API started' }
  },
  stopHttpApi(): HttpApiStatus {
    mockHttpApi.running = false
    return { ...mockHttpApi, api_keys: publicMockKeys(), ok: true, message: 'API stopped' }
  },
  testHttpApi(): HttpApiTestResult {
    return mockHttpApi.running
      ? { ok: true, latency_ms: 8.4, model_count: mockModels.length, message: 'API 鉴权与模型接口调用正常' }
      : { ok: false, error: '请先启动 API 服务' }
  },
  openHttpApiDocs(_kind: 'docs' | 'redoc'): boolean {
    return mockHttpApi.running
  },
  pickThemeMediaFile(): Promise<ThemeMediaPickResult> {
    return browserPickThemeMedia()
  },
  getThemeMediaData(path: string): string {
    return path
  },
  deleteThemeMediaFile(_path: string): boolean {
    return true
  },
  getDataStorageStatus(): DataStorageStatus {
    return {
      data_dir: mockDataDir,
      used_bytes: 8_420_000_000,
      used: '7.8 GB',
      free_bytes: 118_000_000_000,
      free: '109.9 GB',
      total_bytes: 512_000_000_000,
      total: '476.8 GB',
      pointer_file: 'C:/Program Files/XB-SVCB/data_home.json',
    }
  },
  pickDataDir(): string {
    return 'E:/XB-SVCB-Data'
  },
  setDataDir(targetDir: string): DataDirSwitchResult {
    const dataDir = targetDir || mockDataDir
    mockDataDir = dataDir
    return {
      ...this.getDataStorageStatus(),
      ok: true,
      data_dir: dataDir,
      message: '数据目录已切换。建议重启软件。',
      restart_required: true,
    }
  },
  migrateDataDir(targetDir: string): DataMigrationResult {
    const base = this.getDataStorageStatus()
    mockDataDir = targetDir || base.data_dir
    return {
      ...base,
      ok: true,
      data_dir: mockDataDir,
      old_data_dir: base.data_dir,
      message: '数据目录已迁移。请重启软件。',
      restart_required: true,
    }
  },
  startDataMigration(targetDir: string): DataMigrationStartResult {
    if (mockMigrationStatus.status === 'running') {
      return {
        ...mockMigrationStatus,
        ok: false,
        error: '数据目录迁移正在进行中，请等待当前迁移完成。',
      }
    }
    if (mockMigrationTimer) {
      clearInterval(mockMigrationTimer)
      mockMigrationTimer = null
    }
    const base = this.getDataStorageStatus()
    const total = base.used_bytes
    mockMigrationStatus = {
      status: 'running',
      phase: 'copying',
      message: '正在复制数据...',
      target_dir: targetDir,
      copied_bytes: 0,
      copied: '0 B',
      total_bytes: total,
      total: base.used,
      percent: 0,
    }
    mockMigrationTimer = setInterval(() => {
      const nextPercent = Math.min(100, mockMigrationStatus.percent + 8)
      const copied = Math.round(total * (nextPercent / 100))
      mockMigrationStatus = {
        ...mockMigrationStatus,
        copied_bytes: copied,
        copied: formatMockSize(copied),
        percent: nextPercent,
      }
      if (nextPercent >= 100) {
        if (mockMigrationTimer) clearInterval(mockMigrationTimer)
        mockMigrationTimer = null
        mockDataDir = targetDir || base.data_dir
        const result: DataMigrationResult = {
          ...base,
          ok: true,
          data_dir: mockDataDir,
          old_data_dir: base.data_dir,
          message: '数据目录已迁移。请重启软件。',
          restart_required: true,
        }
        mockMigrationStatus = {
          ...mockMigrationStatus,
          status: 'done',
          phase: 'done',
          message: result.message || '数据目录已迁移。请重启软件。',
          result,
        }
      }
    }, 500)
    return { ...mockMigrationStatus, ok: true, started: true }
  },
  getDataMigrationStatus(): DataMigrationProgress {
    return { ...mockMigrationStatus }
  },
  listModels(): ModelDTO[] {
    return [...mockModels]
  },
  getModelLibraryOverview(): ModelLibraryOverview {
    return mockModelOverview()
  },
  getDefaultModel(): string | null {
    return defaultModelId
  },
  pickModelFile(): Promise<string | null> {
    return browserPickFile('.pth,.pt,.onnx,.ckpt')
  },
  pickConfigFile(): Promise<string | null> {
    return browserPickFile('.json,.yaml,.yml')
  },
  pickIndexFile(): Promise<string | null> {
    return browserPickFile('.index')
  },
  importModel(payload: ImportModelPayload): ModelDTO | null {
    if (!payload.main_model) return null
    const framework = payload.framework || 'so-vits-svc'
    const isRvc = framework === 'rvc'
    const isSeedVc = framework === 'seed-vc'
    const isDdsp = framework === 'ddsp-svc'
    if (!isRvc && !payload.main_config) return null
    const m: ModelDTO = {
      id: rid('mdl_'),
      name: payload.name || fileName(payload.main_model).replace(/\.[^.]+$/, ''),
      type: isRvc ? 'RVC' : isSeedVc ? 'SeedVC' : isDdsp ? 'DDSP-SVC' : 'So-VITS',
      framework,
      sample_rate: '44.1kHz',
      size: '400 MB',
      imported_at: new Date().toISOString().slice(5, 10),
      main_model: { name: fileName(payload.main_model), path: payload.main_model },
      main_config: payload.main_config
        ? { name: fileName(payload.main_config), path: payload.main_config }
        : { name: '', path: '' },
      diffusion_model: payload.diffusion_model
        ? { name: fileName(payload.diffusion_model), path: payload.diffusion_model }
        : null,
      diffusion_config: payload.diffusion_config
        ? { name: fileName(payload.diffusion_config), path: payload.diffusion_config }
        : null,
      index_file: payload.index_file
        ? { name: fileName(payload.index_file), path: payload.index_file }
        : null,
      favorite: false,
      tags: [framework],
      metadata: { schema: 'xb-svcb.model.v1', framework, valid: true },
    }
    mockModels.unshift(m)
    return m
  },
  setDefaultModel(id: string): boolean {
    if (mockModels.some((m) => m.id === id)) {
      defaultModelId = id
      return true
    }
    return false
  },
  deleteModel(id: string): boolean {
    const idx = mockModels.findIndex((m) => m.id === id)
    if (idx >= 0) {
      mockModels.splice(idx, 1)
      if (defaultModelId === id) defaultModelId = mockModels[0]?.id ?? ''
      return true
    }
    return false
  },
  inspectModel(id: string, repair = false): ModelInspectResult {
    const m = mockModels.find((x) => x.id === id)
    if (!m) return { ok: false, error: '模型不存在', issues: [] }
    if (repair) {
      m.metadata = { ...(m.metadata || {}), schema: 'xb-svcb.model.v1', framework: m.framework || 'so-vits-svc', valid: true }
      m.tags = Array.from(new Set([...(m.tags || []), m.framework || 'so-vits-svc']))
    }
    return { ok: true, model: { ...m }, issues: [], fixed: repair ? ['metadata'] : [] }
  },
  toggleModelFavorite(id: string): ModelDTO | null {
    const m = mockModels.find((x) => x.id === id)
    if (!m) return null
    m.favorite = !m.favorite
    return { ...m }
  },
  renameModel(id: string, name: string): boolean {
    const model = mockModels.find((item) => item.id === id)
    const normalized = String(name || '').trim().replace(/\s+/g, ' ')
    if (!model || !normalized || normalized.length > 120) return false
    model.name = normalized
    return true
  },
  pickAudioFile(): string | null {
    return `C:/music/示例歌曲_${Date.now()}.mp3`
  },
  pickAudioFiles(): string[] {
    return [
      `C:/music/批量歌曲_A_${Date.now()}.mp3`,
      `C:/music/批量歌曲_B_${Date.now()}.mp3`,
    ]
  },
  importAudioData(name: string, _data = ''): string {
    return `C:/music/${fileName(name)}`
  },
  startAudioImport(name: string): string {
    const token = rid('drop_')
    mockAudioImports.set(token, name)
    return token
  },
  appendAudioImport(token: string, _data = ''): boolean {
    return mockAudioImports.has(token)
  },
  finishAudioImport(token: string): string | null {
    const name = mockAudioImports.get(token)
    if (!name) return null
    mockAudioImports.delete(token)
    return `C:/music/${fileName(name)}`
  },
  cancelAudioImport(token: string): boolean {
    return mockAudioImports.delete(token)
  },
  pickLyricsFile(): Promise<LyricsFileResult> {
    return browserPickTextFile('.lrc,.txt')
  },
  pickEffectPluginFile(): Promise<string | null> {
    return browserPickFile('.vst3,.dll,.component')
  },

  pickEffectPluginDirectory(): Promise<string | null> {
    return Promise.resolve(null)
  },

  scanEffectPluginDirectory(_directory: string) {
    return [] as Array<{ name: string; path: string; collection: string }>
  },

  autoScanEffectPlugins() {
    return [] as Array<{ name: string; path: string; collection: string }>
  },
  listWorks(): WorkDTO[] {
    return mockWorks.map((w) => ({ ...w, steps: w.steps.map((s) => ({ ...s })) }))
  },
  getWork(id: string): WorkDTO | null {
    const w = mockWorks.find((x) => x.id === id)
    return w ? { ...w, steps: w.steps.map((s) => ({ ...s })) } : null
  },
  createWork(payload: CreateWorkPayload): WorkDTO {
    const isMulti = payload.mode === 'multi'
    const isWorkflow = payload.mode === 'workflow'
    const workflow = normalizeMockWorkflow(payload.workflow, isMulti)
    const isEnhancement = workflow === 'ai_enhancement'
    const enhancement = Boolean(
      payload.vocal_enhancement?.enabled && workflow !== 'manual_vocal_merge',
    )
    const preprocess = {
      enabled: payload.preprocess?.enabled !== false,
      engine: payload.preprocess?.engine === 'pymss' ? 'pymss' as const : 'uvr' as const,
      pymss_model: payload.preprocess?.pymss_model || 'bs_roformer_voc_hyperacev2',
      harmony_removal_enabled: Boolean(payload.preprocess?.harmony_removal_enabled),
      harmony_model: payload.preprocess?.harmony_model || 'UVR-DeEcho-DeReverb.pth',
    }
    const model = mockModels.find((m) => m.id === (payload.model_id || defaultModelId))
    const rawTitle = payload.title || (payload.source_path ? payload.source_path.split(/[/\\]/).pop()?.replace(/\.[^.]+$/, '') : '') || '未命名翻唱'
    const parent = isEnhancement ? mockWorks.find((item) => item.id === payload.target_work_id) : undefined
    const work: WorkDTO = {
      id: rid('wrk_'),
      title: `${rawTitle} (${isEnhancement ? 'AI 增强' : isWorkflow ? '自定义工作流' : isMulti ? '混合翻唱' : 'AI 翻唱'})`,
      model: isEnhancement ? `${parent?.model || '翻唱作品'} · AI 增强` : isWorkflow ? `自定义工作流 · ${payload.workflow_graph?.name || '未命名'}` : isMulti ? `多模型混合（${payload.models?.length || 0} 个）` : (model?.name || '默认模型'),
      model_id: isEnhancement ? (parent?.model_id || '') : payload.models?.[0]?.model_id || model?.id || '',
      status: 'queue',
      progress: 0,
      duration: '—',
      format: '—',
      size: '—',
      created_at: now(),
      time: '刚刚',
      source_path: payload.original_audio_path || payload.source_path,
      params: payload.params,
      workflow,
      vocal_enhancement: {
        enabled: enhancement,
        level: payload.vocal_enhancement?.level === 'advanced' ? 'advanced' : 'basic',
        pitch_correction: Math.max(0, Math.min(1, payload.vocal_enhancement?.pitch_correction ?? 0.45)),
        timing_alignment: Math.max(0, Math.min(1, payload.vocal_enhancement?.timing_alignment ?? 0.45)),
        timbre_focus: Math.max(0, Math.min(1, payload.vocal_enhancement?.timbre_focus ?? 0.60)),
        ai_eq: Math.max(0, Math.min(1, payload.vocal_enhancement?.ai_eq ?? 0.55)),
        ai_compressor: Math.max(0, Math.min(1, payload.vocal_enhancement?.ai_compressor ?? 0.45)),
        ai_exciter: Math.max(0, Math.min(1, payload.vocal_enhancement?.ai_exciter ?? 0.25)),
        stereo_width: Math.max(0, Math.min(1, payload.vocal_enhancement?.stereo_width ?? 0.30)),
        loudness_envelope: Math.max(0, Math.min(1, payload.vocal_enhancement?.loudness_envelope ?? 0.58)),
      },
      preprocess,
      mode: isWorkflow ? 'workflow' : isMulti ? 'multi' : 'single',
      segments: payload.segments,
      steps: isEnhancement
        ? enhancementSteps()
        : isWorkflow
          ? (payload.workflow_graph?.nodes || []).map((n) => ({ key: n.id, label: n.type, status: 'wait' as const }))
          : isMulti
            ? multiSteps(enhancement, preprocess.enabled)
            : baseSteps(enhancement, preprocess.enabled),
    }
    mockWorks.unshift(work)
    advance(work)
    return { ...work, steps: work.steps.map((s) => ({ ...s })) }
  },
  createBatchWork(payload: CreateBatchWorkPayload): WorkDTO[] {
    return (payload.source_paths || []).map((path) => this.createWork({ ...payload, source_path: path }))
  },
  startRealtimeCover(payload: RealtimeCoverPayload): RealtimeCoverStatus {
    const id = rid('live_')
    const status: RealtimeCoverStatus = {
      id,
      status: 'buffering',
      message: '浏览器预览正在模拟实时缓冲',
      duration: 210,
      chunk_seconds: payload.chunk_seconds,
      buffer_seconds: payload.buffer_seconds,
      ready_seconds: 0,
      processed_seconds: 0,
      ready_chunks: 0,
      total_chunks: Math.ceil(210 / payload.chunk_seconds),
      mode: payload.mode,
    }
    mockRealtimeSessions.set(id, status)
    return { ...status }
  },
  listSystemAudioDevices(): SystemAudioDevice[] {
    return [
      { id: 'Virtual Mic Input', name: 'Virtual Mic Input（示例）', kind: 'input', loopback: false, system_mix: false },
      { id: 'Virtual Music Loopback', name: 'QQ 音乐混合回环（示例）', kind: 'input', loopback: true, system_mix: true },
      { id: 'Default Speaker', name: '系统默认扬声器（示例）', kind: 'output' },
    ]
  },
  startSystemAudioRealtime(payload: RealtimeCoverPayload): RealtimeCoverStatus {
    const id = rid('system_')
    const status: RealtimeCoverStatus = {
      id,
      input_mode: 'system',
      status: 'ready',
      message: '浏览器预览：系统音频变声已就绪',
      duration: 0,
      chunk_seconds: payload.chunk_seconds,
      buffer_seconds: payload.buffer_seconds,
      prebuffer_blocks: payload.prebuffer_blocks ?? 1,
      vocal_mode: payload.vocal_mode ?? 'separate',
      separator_engine: payload.separator_engine ?? 'uvr',
      separator_model: payload.separator_engine === 'pymss' ? payload.pymss_model : payload.uvr_model,
      separator_device: 'auto',
      latency_mode: payload.latency_mode ?? 'live',
      latency_ms: 0,
      block_ms: null,
      infer_ms: null,
      dropped_seconds: 0,
      ready_seconds: 0,
      processed_seconds: 0,
      ready_chunks: 0,
      total_chunks: 0,
      mode: 'single',
    }
    mockRealtimeSessions.set(id, status)
    return { ...status }
  },
  getRealtimeCoverStatus(id: string): RealtimeCoverStatus {
    const status = mockRealtimeSessions.get(id)
    if (!status) return { id, status: 'missing', error: '实时会话不存在' }
    if (status.status === 'buffering') {
      const ready = Math.min(210, (status.ready_seconds || 0) + (status.chunk_seconds || 8))
      status.ready_seconds = ready
      status.processed_seconds = ready
      status.ready_chunks = Math.ceil(ready / (status.chunk_seconds || 8))
      if (ready >= (status.buffer_seconds || 20)) {
        status.status = 'ready'
        status.message = '模拟缓冲已完成（桌面端使用真实模型音频）'
      }
    }
    return { ...status }
  },
  getRealtimeCoverChunk(_id: string, _index: number): RealtimeCoverChunk {
    return { ok: false, pending: true }
  },
  stopRealtimeCover(id: string): RealtimeCoverStatus {
    const status = mockRealtimeSessions.get(id) || { id, status: 'missing' as const }
    if (status.status !== 'missing') status.status = 'stopped'
    return { ...status }
  },
  cleanupRealtimeCover(id: string): boolean {
    return mockRealtimeSessions.delete(id)
  },
  exportRealtimeCover(_id: string): string {
    return 'C:/music/实时翻唱.wav'
  },
  getInferenceQueue(): InferenceQueueStatus {
    const pending = mockWorks.filter((w) => w.status === 'queue').map((w) => w.id)
    return { running: mockWorks.some((w) => w.status === 'running'), pending, size: pending.length }
  },
  listInferenceHistory(limit = 50): InferenceHistoryItem[] {
    return mockWorks
      .filter((w) => w.status === 'done' || w.status === 'failed')
      .slice(0, limit)
      .map((w) => ({
        work_id: w.id,
        title: w.title,
        model: w.model,
        workflow: w.workflow,
        status: w.status,
        progress: w.progress,
        output_path: w.output_path,
        error: w.error,
        finished_at: w.created_at,
      }))
  },
  listInferencePresets(): InferencePreset[] {
    return [...mockInferencePresets]
  },
  saveInferencePreset(name: string, params: Record<string, unknown>): InferencePreset {
    const preset = { id: rid('pre_'), name: name || '未命名预设', params, updated_at: now() } as InferencePreset
    mockInferencePresets = [preset, ...mockInferencePresets.filter((p) => p.name !== preset.name)].slice(0, 30)
    return preset
  },
  deleteInferencePreset(id: string): boolean {
    const before = mockInferencePresets.length
    mockInferencePresets = mockInferencePresets.filter((p) => p.id !== id)
    return mockInferencePresets.length !== before
  },
  listCoverWorkflows(): CoverWorkflow[] {
    return [...mockCoverWorkflows]
  },
  saveCoverWorkflow(name: string, graph: WorkflowGraph): CoverWorkflow {
    const existingId = String(graph.id || '').trim()
    let displayName = (name || graph.name || '未命名工作流').trim() || '未命名工作流'
    // 与后端一致：新建保存时重名自动加序号，避免列表里出现两条同名工作流。
    const others = mockCoverWorkflows.filter((w) => w.id !== existingId)
    const names = new Set(others.map((w) => w.name))
    if (names.has(displayName)) {
      let index = 2
      while (names.has(`${displayName} (${index})`)) index += 1
      displayName = `${displayName} (${index})`
    }
    const existing = mockCoverWorkflows.find((w) => w.id === existingId)
    const workflow: CoverWorkflow = {
      id: existingId || rid('wf_'),
      name: displayName,
      updated_at: now(),
      nodes: graph.nodes,
      edges: graph.edges,
      ...(existing?.source ? { source: existing.source } : {}),
    }
    mockCoverWorkflows = [
      workflow,
      ...mockCoverWorkflows.filter((w) => w.id !== workflow.id),
    ].slice(0, 50)
    return workflow
  },
  deleteCoverWorkflow(id: string): boolean {
    const before = mockCoverWorkflows.length
    mockCoverWorkflows = mockCoverWorkflows.filter((w) => w.id !== id)
    return mockCoverWorkflows.length !== before
  },
  exportCoverWorkflowFile(graph: WorkflowGraph): WorkflowFileExportResult {
    const name = (graph.name || '未命名工作流').replace(/[\\/:*?"<>|]/g, '_')
    return { ok: true, path: `C:/exports/${name}.xbworkflow.json` }
  },
  importCoverWorkflowFile(): WorkflowFileImportResult {
    const source = mockCoverWorkflows[0]
    if (!source) return { ok: false, cancelled: true }
    return {
      ok: true,
      path: 'C:/exports/imported.xbworkflow.json',
      graph: {
        id: '',
        name: `${source.name}（导入）`,
        updated_at: '',
        nodes: source.nodes,
        edges: source.edges,
      },
    }
  },
  retryWork(id: string): boolean {
    const w = mockWorks.find((x) => x.id === id)
    if (!w) return false
    w.steps = w.workflow === 'ai_enhancement'
      ? enhancementSteps()
      : w.mode === 'multi' ? multiSteps() : baseSteps()
    w.progress = 0
    advance(w)
    return true
  },
  renameWork(id: string, title: string): boolean {
    const w = mockWorks.find((x) => x.id === id)
    if (!w || !title.trim()) return false
    w.title = title.trim()
    return true
  },
  deleteWork(id: string): boolean {
    const idx = mockWorks.findIndex((w) => w.id === id)
    if (idx >= 0) {
      mockWorks.splice(idx, 1)
      return true
    }
    return false
  },
  openWorkLog(id: string): boolean {
    console.info('[mock] openWorkLog', id)
    return false
  },
  getWorkLog(id: string, tail = 300): string {
    void id
    void tail
    return ''
  },
  openPath(path: string): boolean {
    console.info('[mock] openPath', path)
    return false
  },
  getWorkAudio(id: string): string {
    console.info('[mock] getWorkAudio', id)
    return ''
  },
  getStemAudio(id: string, kind: string): string {
    console.info('[mock] getStemAudio', id, kind)
    return ''
  },
  getWorkStream(id: string, kind: string): AudioStreamInfo {
    console.info('[mock] getWorkStream', id, kind)
    // 浏览器开发环境没有真实作品音频：返回一小段静音 WAV，让播放器状态机可调试。
    return {
      ok: true,
      url: MOCK_SILENT_AUDIO,
      format: 'wav',
      sample_rate: 44100,
      channels: 2,
      bit_depth: 16,
      duration: 1,
      lossless: true,
    }
  },
  getMusicStream(path: string): AudioStreamInfo {
    console.info('[mock] getMusicStream', path)
    return {
      ok: true,
      url: MOCK_SILENT_AUDIO,
      format: 'wav',
      sample_rate: 44100,
      channels: 2,
      bit_depth: 16,
      duration: 1,
      lossless: true,
    }
  },
  streamMusicOnline(msg: string, n: number, _source?: string, _songId?: string): AudioStreamInfo {
    void msg
    void n
    void _source
    void _songId
    return {
      ok: true,
      url: MOCK_SILENT_AUDIO,
      format: 'wav',
      quality: '模拟音质',
      sample_rate: 44100,
      channels: 2,
      bit_depth: 16,
      duration: 1,
      lossless: false,
    }
  },
  exportWork(id: string, fmt: WorkAudioExportFormat = 'wav'): string {
    console.info('[mock] exportWork', id, fmt)
    return `C:/exports/${id}.${fmt}`
  },

  // ---- 音乐资源获取（浏览器开发环境模拟）----
  getMusicApiKey(): string {
    return mockMusicKey
  },
  setMusicApiKey(key: string): boolean {
    mockMusicKey = key.trim()
    return true
  },
  listMusicSources(): MusicSource[] {
    return [...mockMusicSources]
  },
  getMusicSource(): string {
    return mockMusicSource
  },
  setMusicSource(source: string): boolean {
    if (mockMusicSources.some((s) => s.id === source)) {
      mockMusicSource = source
      return true
    }
    return false
  },
  getMusicCookie(): string {
    return mockMusicCookie
  },
  setMusicCookie(cookie: string): boolean {
    mockMusicCookie = cookie.trim()
    return true
  },
  searchMusic(msg: string, source = mockMusicSource): MusicSearchResult {
    if (!mockMusicKey) return { ok: false, error: '未配置 API Key，请先在「API 设置」中填写' }
    if (!msg.trim()) return { ok: false, error: '请输入搜索关键词' }
    const total = source === 'qq' ? 10 : source === 'kuwo' ? 15 : 13
    const songs = Array.from({ length: total }, (_, i) => ({
      n: i + 1,
      name: `${msg}${i === 0 ? '' : `（版本 ${i + 1}）`}`,
      singer: ['洛天依', '国风堂', '云梦', 'Reze'][i % 4] as string,
      album: msg,
      pay: source === 'qq' && i % 3 === 0 ? '[收费]' : '',
      rid: source === 'kuwo' ? String(100000 + i) : '',
      subtitle: source === 'kuwo' ? '酷我模拟数据' : '',
    }))
    return { ok: true, keyword: msg, source, songs }
  },
  getMusicSong(msg: string, n: number, _source = mockMusicSource, _songId?: string): MusicSongResult {
    void _source
    void _songId
    if (!mockMusicKey) return { ok: false, error: '未配置 API Key' }
    return {
      ok: true,
      song: {
        name: `${msg}`,
        singer: '示例歌手',
        album: msg,
        title: `${msg} — 示例歌手`,
        picture: '',
        url: '',
        musicurl: '',
        vipmusicurl: _source === 'kuwo' ? 'https://example.com/demo.mp3' : '',
        rid: _source === 'kuwo' ? String(100000 + n - 1) : '',
        quality: _source === 'kuwo' ? '无损音质' : '',
        format: _source === 'kuwo' ? 'mp3' : '',
        lrc: `[00:00.00]${msg}（第 ${n} 首）\n[00:03.00]浏览器开发环境为模拟数据`,
      },
    }
  },
  downloadMusic(msg: string, n: number, _source = mockMusicSource, _songId?: string): MusicDownloadResult {
    void _source
    void _songId
    if (!mockMusicKey) return { ok: false, error: '未配置 API Key' }
    const name = `${msg} - 示例歌手${n > 1 ? ` (${n})` : ''}`
    const item: DownloadedMusic = { name, path: `C:/music/${name}.mp3`, size: '8.2 MB' }
    mockDownloaded.unshift(item)
    return { ok: true, path: item.path, name: item.name, size: item.size }
  },
  previewMusic(msg: string, n: number, _source = mockMusicSource, _songId?: string): MusicPreviewResult {
    void _source
    void _songId
    void msg
    void n
    if (!mockMusicKey) return { ok: false, error: '未配置 API Key' }
    return { ok: true, src: '' }
  },
  listMusic(): DownloadedMusic[] {
    return [...mockDownloaded]
  },
  deleteMusic(path: string): boolean {
    const idx = mockDownloaded.findIndex((m) => m.path === path)
    if (idx >= 0) {
      mockDownloaded.splice(idx, 1)
      return true
    }
    return false
  },
  getMusicLyrics(msg: string, n: number, _source = mockMusicSource, _songId?: string): LyricsResult {
    void n
    void _source
    void _songId
    if (!mockMusicKey) return { ok: false, error: '未配置 API Key' }
    const lines = Array.from({ length: 12 }, (_, i) => ({
      time: 8 + i * 12.5,
      text: `${msg} 第 ${i + 1} 句歌词（模拟）`,
    }))
    return { ok: true, lines, name: msg, singer: '示例歌手' }
  },
  getAudioDuration(path: string): number {
    void path
    return 165
  },

  // ---- 模型站（浏览器开发环境模拟）----
  getModelscopeToken(): string {
    return mockHubToken
  },
  setModelscopeToken(token: string): boolean {
    mockHubToken = token.trim()
    return true
  },
  verifyModelscopeToken(token?: string): HubTokenResult {
    const t = (token ?? mockHubToken).trim()
    if (!t) return { ok: false, error: '未填写 ModelScope 访问令牌' }
    return { ok: true, username: 'demo-user', email: 'demo@example.com' }
  },
  modelhubUploadReady(): boolean {
    return true
  },
  listModelFrameworks(): ModelFramework[] {
    return [...mockFrameworks]
  },
  pymssStatus(model = 'bs_roformer_voc_hyperacev2'): PymssStatus {
    const downloaded = mockPymssDownloaded.has(model) || mockPymssDownloaded.has(`${model}.ckpt`)
    return { ok: downloaded, environment: true, model, status: downloaded ? '已就绪' : '模型未下载', version: '2.0' }
  },
  pymssModels(purpose?: 'vocal_separation' | 'dereverb' | 'harmony_removal', includeAll = false): PymssModel[] {
    const items: PymssModel[] = [
      { name: 'bs_roformer_voc_hyperacev2.ckpt', architecture: 'bs_roformer', supported: true, category: 'vocal/vocal_extraction', category_label: '人声 / 人声提取', primary_category: 'vocal', primary_category_label: '人声', secondary_category: 'vocal_extraction', secondary_category_label: '人声提取', purpose: 'vocal_separation', purpose_label: '人声分离', target_stem: 'vocals', downloaded: mockPymssDownloaded.has('bs_roformer_voc_hyperacev2.ckpt') },
      { name: 'UVR-DeEcho-DeReverb.pth', architecture: 'vr_deecho_dereverb', supported: true, category: 'legacy_vr/vr_deecho_dereverb', category_label: '传统 VR / 去回声与混响', primary_category: 'legacy_vr', primary_category_label: '传统 VR', secondary_category: 'vr_deecho_dereverb', secondary_category_label: '去回声与混响', purpose: 'dereverb', purpose_label: '去混响 / 人声净化', target_stem: 'vocals', downloaded: mockPymssDownloaded.has('UVR-DeEcho-DeReverb.pth') },
      { name: 'HTDemucs4_6stems.th', architecture: 'demucs', supported: true, category: 'music_stems/six_stem', category_label: '音乐分轨 / 六轨分离', primary_category: 'music_stems', primary_category_label: '音乐分轨', secondary_category: 'six_stem', secondary_category_label: '六轨分离', target_stem: '', downloaded: mockPymssDownloaded.has('HTDemucs4_6stems.th') },
      { name: 'Apollo_LQ_MP3_restoration.ckpt', architecture: 'apollo', supported: true, category: 'cleanup/audio_restoration', category_label: '音频清理/修复 / 音频/人声修复', primary_category: 'cleanup', primary_category_label: '音频清理/修复', secondary_category: 'audio_restoration', secondary_category_label: '音频/人声修复', target_stem: 'restored', downloaded: mockPymssDownloaded.has('Apollo_LQ_MP3_restoration.ckpt') },
    ]
    if (purpose) return items.filter((item) => item.purpose === purpose)
    return includeAll ? items : items.filter((item) => item.purpose)
  },
  pymssDownloadModel(model: string): { ok: boolean; model?: string; key?: string; error?: string } {
    if (!model) return { ok: false, error: '未指定 PyMSS 模型' }
    const key = `pymss:${model.replace(/[^a-z0-9]+/gi, '_').toLowerCase()}`
    mockJobs[key] = {
      key,
      kind: 'download',
      title: `PyMSS · ${model}`,
      status: 'running',
      pct: 0,
      msg: '排队中…',
      phase: 'pymss-download',
      created_at: new Date().toISOString(),
    }
    mockProgress[key] = 0
    return { ok: true, model, key }
  },
  deletePymssModel(model: string): boolean {
    if (!model) return false
    const exact = fileName(model.trim())
    const stem = fileName(exact).replace(/\.[^.]+$/, '')
    for (const key of Object.keys(mockJobs)) {
      const job = mockJobs[key]
      if (!job || !key.startsWith('pymss:') || job.status !== 'running') continue
      const jobModel = job.title.replace(/^PyMSS · /, '')
      const jobStem = fileName(jobModel).replace(/\.[^.]+$/, '')
      if (jobModel === exact || jobStem === stem) {
        return false
      }
    }
    let removed = false
    for (const candidate of [exact, stem, `${stem}.ckpt`, `${stem}.pth`, `${stem}.pt`, `${stem}.safetensors`]) {
      if (mockPymssDownloaded.delete(candidate)) removed = true
    }
    for (const key of Object.keys(mockJobs)) {
      const job = mockJobs[key]
      if (!job || !key.startsWith('pymss:')) continue
      const jobModel = job.title.replace(/^PyMSS · /, '')
      const jobStem = fileName(jobModel).replace(/\.[^.]+$/, '')
      if (jobModel === exact || jobStem === stem) {
        delete mockJobs[key]
        delete mockProgress[key]
      }
    }
    return removed
  },
  pickModelhubPreviewAudioFile(): Promise<string | null> {
    return browserPickFile('.mp3,.wav,.flac,.m4a,.ogg,.aac,audio/*')
  },
  async pickModelhubScreenshotFiles(): Promise<string[]> {
    const picked = await browserPickFile('.jpg,.jpeg,.png,.webp,.gif,image/*')
    return picked ? [picked] : []
  },
  hubSearchModels(query = '', page = 1, framework?: string, pageSize = 12): HubSearchResult {
    const tokens = query.trim().toLowerCase().split(/\s+/).filter(Boolean)
    const fw = (framework || '').trim().toLowerCase()
    const all = mockHubModels.filter((m) => {
      const hay = `${m.name} ${m.repo_id} ${(m.tags || []).join(' ')}`.toLowerCase()
      const hit = tokens.every((t) => hay.includes(t))
      return hit && (!fw || m.framework === fw)
    })
    const startIdx = (page - 1) * pageSize
    const items = all.slice(startIdx, startIdx + pageSize)
    return {
      ok: true,
      items,
      page,
      page_size: pageSize,
      total: all.length,
      has_more: startIdx + pageSize < all.length,
    }
  },
  hubDownloadModel(repoId: string): HubDownloadResult {
    const hit = mockHubModels.find((m) => m.repo_id === repoId)
    if (!hit) return { ok: false, error: '未找到该模型' }
    const m: ModelDTO = {
      id: rid('mdl_'),
      name: hit.name,
      type: hit.type,
      sample_rate: hit.sample_rate,
      size: '400 MB',
      imported_at: new Date().toISOString().slice(5, 10),
      main_model: { name: 'G_30000.pth', path: '' },
      main_config: { name: 'config.json', path: '' },
      diffusion_model: hit.has_diffusion ? { name: 'diffusion.pt', path: '' } : null,
      diffusion_config: hit.has_diffusion ? { name: 'diffusion.yaml', path: '' } : null,
      framework: hit.framework,
      metadata: {
        schema: 'xb-svcb.model.v1',
        framework: hit.framework,
        valid: true,
        source_repo_id: repoId,
        source_version: hit.version || '1.0.0',
        source_uploaded_at: hit.uploaded_at || '',
      },
    }
    mockModels.unshift(m)
    return { ok: true, model: m }
  },
  hubUploadModel(modelId: string, name?: string, framework?: string, options?: HubUploadOptions): HubUploadResult {
    if (!mockHubToken) return { ok: false, error: '未填写 ModelScope 访问令牌' }
    const model = mockModels.find((m) => m.id === modelId)
    if (!model) return { ok: false, error: '本地模型不存在' }
    const repo = `demo-user/xb-svcb-${(name || model.name).toLowerCase().replace(/[^a-z0-9]+/g, '-')}-${Math.random().toString(36).slice(2, 8)}`
    const fw = framework || model.framework || 'so-vits-svc'
    const version = options?.version || '1.0.0'
    const uploadedAt = new Date().toISOString()
    mockHubModels.unshift({
      repo_id: repo,
      name: name || model.name,
      type: model.type,
      framework: fw,
      framework_label: mockFrameworks.find((f) => f.id === fw)?.name || fw,
      sample_rate: model.sample_rate,
      author: 'demo-user',
      has_diffusion: !!model.diffusion_model,
      url: '#',
      description: options?.description || '',
      tags: options?.tags || [],
      version,
      uploaded_at: uploadedAt,
      screenshots: (options?.screenshots || []).map((path) => ({
        path,
        name: fileName(path),
        kind: 'image',
        mime: 'image/png',
      })),
      preview_audio: options?.preview_audio
        ? { path: options.preview_audio, name: fileName(options.preview_audio), kind: 'audio', mime: 'audio/mpeg' }
        : null,
      dependency_ok: true,
      dependencies: [],
      versions: [{ version, uploaded_at: uploadedAt, current: true }],
      score: 20,
    })
    return { ok: true, url: '#', repo_id: repo }
  },

  hubModelDetail(repoId: string): HubModelDetailResult {
    const hit = mockHubModels.find((m) => m.repo_id === repoId)
    if (!hit) return { ok: false, error: '未找到该模型' }
    return {
      ok: true,
      item: {
        ...hit,
        dependencies: [
          { id: 'ffmpeg', name: 'ffmpeg', required: true, kind: 'runtime', ok: true, message: '已就绪' },
          { id: 'uvr', name: 'UVR 人声分离', required: true, kind: 'runtime', ok: true, message: '已就绪' },
          {
            id: hit.framework,
            name: hit.framework_label,
            required: true,
            kind: 'runtime',
            ok: hit.dependency_ok !== false,
            message: hit.dependency_ok === false ? '缺失' : '已就绪',
          },
        ],
        update: {
          installed: false,
          available: false,
          latest_version: hit.version,
        },
      },
    }
  },

  hubAssetData(repoId: string, path: string): HubAssetDataResult {
    const hit = mockHubModels.find((m) => m.repo_id === repoId)
    if (!hit) return { ok: false, error: '未找到该模型' }
    const allowed = [...(hit.screenshots || []), ...(hit.preview_audio ? [hit.preview_audio] : [])]
    const asset = allowed.find((x) => x.path === path)
    if (!asset) return { ok: false, error: '该素材不存在' }
    const isImage = asset.kind === 'image'
    return {
      ok: true,
      name: asset.name,
      mime: asset.mime,
      data: isImage
        ? 'data:image/svg+xml;utf8,<svg xmlns="http://www.w3.org/2000/svg" width="640" height="360"><rect width="100%" height="100%" fill="%23202a3a"/><text x="50%" y="50%" fill="%23ffffff" text-anchor="middle" font-size="28">XB-SVCB Preview</text></svg>'
        : MOCK_SILENT_AUDIO,
    }
  },

  hubCheckUpdates(): HubModelUpdateResult {
    const items = mockModels
      .filter((m) => m.metadata?.source_repo_id)
      .slice(0, 1)
      .map((m) => ({
        model_id: m.id,
        model_name: m.name,
        repo_id: String(m.metadata?.source_repo_id),
        installed_version: String(m.metadata?.source_version || '1.0.0'),
        latest_version: '1.1.0',
        uploaded_at: new Date().toISOString(),
        framework: m.framework || 'so-vits-svc',
      }))
    return { ok: true, items }
  },

  hubStartUpgrade(modelId: string): HubStartResult {
    const m = mockModels.find((item) => item.id === modelId)
    const repoId = String(m?.metadata?.source_repo_id || '')
    if (!repoId) return { ok: false, error: '该模型没有来源仓库' }
    return this.hubStartDownload(repoId)
  },

  hubProgress(key: string): HubProgress {
    const cur = (mockProgress[key] ?? 0) + 20
    mockProgress[key] = cur
    const pct = Math.min(100, cur)
    return {
      phase: pct >= 100 ? 'done' : 'upload',
      pct,
      msg: pct >= 100 ? '完成' : `处理中 ${pct}%`,
      done: pct,
      total: 100,
    }
  },

  hubStartDownload(repoId: string): HubStartResult {
    const key = `dl:${repoId}`
    mockProgress[key] = 0
    mockJobs[key] = {
      key,
      kind: 'download',
      title: repoId,
      status: 'running',
      pct: 0,
      msg: '排队中…',
      phase: 'start',
      created_at: new Date().toISOString(),
    }
    return { ok: true, key }
  },
  hubStartUpload(modelId: string, name?: string, framework?: string, options?: HubUploadOptions): HubStartResult {
    if (!mockHubToken) return { ok: false, error: '未填写 ModelScope 访问令牌' }
    const model = mockModels.find((m) => m.id === modelId)
    const key = `ul:${modelId}`
    if (model) this.hubUploadModel(modelId, name, framework, options)
    mockProgress[key] = 0
    mockJobs[key] = {
      key,
      kind: 'upload',
      title: name || model?.name || modelId,
      status: 'running',
      pct: 0,
      msg: '排队中…',
      phase: 'start',
      created_at: new Date().toISOString(),
    }
    return { ok: true, key }
  },
  hubListJobs(): HubJob[] {
    // 每次轮询推进进度，到 100% 标记完成（下载完成时模拟导入一条本地模型）
    for (const key of Object.keys(mockJobs)) {
      const job = mockJobs[key]!
      if (job.status !== 'running') continue
      // 插件包下载：真实后端按字节回报进度，这里按固定步长模拟。
      const step = job.phase === 'plugin-download' ? 25 : 20
      const cur = Math.min(100, (mockProgress[key] ?? 0) + step)
      mockProgress[key] = cur
      job.pct = cur
      if (job.phase === 'plugin-download') {
        job.updated_at = Date.now() / 1000
        if (cur < 70) {
          job.stage = 'download'
          job.msg = `下载中 ${cur}%`
        } else if (cur < 86) {
          job.stage = 'venv'
          job.msg = '创建独立虚拟环境…'
        } else if (cur < 100) {
          job.stage = 'dependencies'
          job.msg = '安装依赖：Collecting demo'
        } else {
          job.stage = 'done'
          job.msg = '插件已安装'
          job.status = 'done'
          job.result = { plugin_id: job.title }
        }
        continue
      }
      job.msg = cur >= 100 ? '完成' : `处理中 ${cur}%`
      job.phase = cur >= 100 ? 'done' : job.kind
      if (cur >= 100) {
        job.status = 'done'
        if (job.kind === 'download') {
          if (key.startsWith('pymss:')) {
            mockPymssDownloaded.add(job.title.replace(/^PyMSS · /, ''))
            continue
          }
          if (key.startsWith('wfdl:')) {
            const workflow = mockCompleteWorkflowDownload(key)
            job.result = { repo_id: key.slice(5), workflow }
            continue
          }
          const repoId = key.startsWith('dl:') ? key.slice(3) : ''
          const hit = mockHubModels.find((item) => item.repo_id === repoId)
          const m: ModelDTO = {
            id: rid('mdl_'),
            name: job.title.split('/').pop() || job.title,
            type: 'So-VITS',
            sample_rate: '44.1kHz',
            size: '400 MB',
            imported_at: new Date().toISOString().slice(5, 10),
            main_model: { name: 'G_30000.pth', path: '' },
            main_config: { name: 'config.json', path: '' },
            diffusion_model: null,
            diffusion_config: null,
            framework: hit?.framework || 'so-vits-svc',
            metadata: {
              schema: 'xb-svcb.model.v1',
              framework: hit?.framework || 'so-vits-svc',
              valid: true,
              source_repo_id: repoId,
              source_version: hit?.version || '1.0.0',
              source_uploaded_at: hit?.uploaded_at || '',
            },
          }
          mockModels.unshift(m)
          job.result = { model: m }
        }
      }
    }
    return Object.values(mockJobs).sort((a, b) =>
      String(b.created_at).localeCompare(String(a.created_at)),
    )
  },
  hubClearJob(key: string): boolean {
    delete mockJobs[key]
    delete mockProgress[key]
    return true
  },

  // ---- 工作流商城（浏览器开发环境模拟）----
  workflowHubSearch(
    query = '',
    page = 1,
    pageSize = 12,
    mineOnly = false,
  ): WorkflowHubSearchResult {
    const tokens = query.trim().toLowerCase().split(/\s+/).filter(Boolean)
    let rows = mockWorkflowHubItems.filter((row) => {
      const hay = `${row.name} ${row.description || ''} ${(row.tags || []).join(' ')}`.toLowerCase()
      return tokens.every((token) => hay.includes(token))
    })
    if (mineOnly) rows = rows.filter((row) => row.author === 'demo-user')
    rows = rows.map((row) => {
      const local = mockCoverWorkflows.find((w) => w.source?.repo_id === row.repo_id)
      return { ...row, downloaded: !!local, local_workflow_id: local?.id || '' }
    })
    const total = rows.length
    const start = Math.max(0, (page - 1) * pageSize)
    return {
      ok: true,
      items: rows.slice(start, start + pageSize),
      page,
      page_size: pageSize,
      total,
      has_more: start + pageSize < total,
      viewer: mockHubToken ? 'demo-user' : '',
      mine_only: mineOnly,
    }
  },
  workflowHubDetail(repoId: string): WorkflowHubDetailResult {
    const row = mockWorkflowHubItems.find((item) => item.repo_id === repoId)
    if (!row) return { ok: false, error: '未找到该工作流' }
    const local = mockCoverWorkflows.find((w) => w.source?.repo_id === repoId)
    return {
      ok: true,
      item: {
        ...row,
        downloaded: !!local,
        local_workflow_id: local?.id || '',
        pymss_models: (row.pymss_models || []).map((model) => ({
          ...model,
          downloaded: mockPymssDownloaded.has(model.name),
        })),
      },
    }
  },
  workflowHubStartDownload(repoId: string): HubStartResult {
    const row = mockWorkflowHubItems.find((item) => item.repo_id === repoId)
    if (!row) return { ok: false, error: '未找到该工作流' }
    const key = `wfdl:${repoId}`
    if (mockJobs[key]?.status === 'running') return { ok: true, key, already: true }
    mockProgress[key] = 0
    mockJobs[key] = {
      key,
      kind: 'download',
      title: `工作流 · ${row.name}`,
      status: 'running',
      pct: 0,
      msg: '排队中…',
      phase: 'start',
      created_at: now(),
    }
    return { ok: true, key }
  },
  workflowHubStartUpload(
    workflowId: string,
    options?: WorkflowHubUploadOptions,
  ): HubStartResult {
    if (!mockHubToken) return { ok: false, error: '未填写 ModelScope 访问令牌' }
    const workflow = mockCoverWorkflows.find((item) => item.id === workflowId)
    if (!workflow) return { ok: false, error: '本地工作流不存在，请先保存工作流' }
    const name = (options?.name || workflow.name || '工作流').trim() || '工作流'
    const pymssNames = Array.from(
      new Set(
        workflow.nodes
          .filter((node) => (node.type === 'separate' || node.type === 'dereverb')
            && String(node.params?.engine || '').toLowerCase() === 'pymss')
          .map((node) => String(node.params?.model || '').trim())
          .filter(Boolean),
      ),
    )
    const repoId = `demo-user/xb-cover-workflow-${name.toLowerCase().replace(/[^a-z0-9]+/g, '-').slice(0, 30)}-${Math.random().toString(36).slice(2, 8)}`
    mockWorkflowHubItems.unshift({
      repo_id: repoId,
      name,
      description: options?.description || '',
      author: 'demo-user',
      version: options?.version || '1.0.0',
      uploaded_at: now(),
      tags: options?.tags || [],
      url: '#',
      node_count: workflow.nodes.length,
      edge_count: workflow.edges.length,
      pymss_models: pymssNames.map((model) => ({
        name: model,
        purpose: model.toLowerCase().includes('dereverb') ? 'dereverb' : 'vocal_separation',
        purpose_label: model.toLowerCase().includes('dereverb') ? '去混响 / 人声净化' : '人声分离',
        downloaded: mockPymssDownloaded.has(model),
      })),
      downloaded: true,
      local_workflow_id: workflow.id,
      preview_graph: {
        nodes: workflow.nodes.map((node) => ({ id: node.id, type: node.type, x: node.x, y: node.y })),
        edges: workflow.edges,
      },
      graph: { id: '', name, updated_at: '', nodes: workflow.nodes, edges: workflow.edges },
    })
    workflow.source = {
      origin: 'uploaded',
      repo_id: repoId,
      version: options?.version || '1.0.0',
      uploaded_at: now(),
      author: 'demo-user',
    }
    const key = `wful:${workflowId}`
    mockProgress[key] = 0
    mockJobs[key] = {
      key,
      kind: 'upload',
      title: `工作流 · ${name}`,
      status: 'running',
      pct: 0,
      msg: '排队中…',
      phase: 'start',
      created_at: now(),
    }
    return { ok: true, key }
  },
  workflowHubProgress(key: string): HubProgress {
    const cur = Math.min(100, (mockProgress[key] ?? 0) + 20)
    mockProgress[key] = cur
    return {
      phase: cur >= 100 ? 'done' : 'upload',
      pct: cur,
      msg: cur >= 100 ? '完成' : `处理中 ${cur}%`,
      done: cur,
      total: 100,
    }
  },
  workflowHubListJobs(): HubJob[] {
    return Object.values(mockJobs)
      .filter((job) => job.key.startsWith('wfdl:') || job.key.startsWith('wful:'))
      .sort((a, b) => String(b.created_at).localeCompare(String(a.created_at)))
  },
  workflowHubClearJob(key: string): boolean {
    delete mockJobs[key]
    delete mockProgress[key]
    return true
  },

  // ---- AI 音频编辑助手（浏览器开发环境模拟）----
  getAiEditorStatus(): AiEditorStatus {
    const active = mockAiConnections.find((item) => item.id === mockAiActiveId) || mockAiConnections[0] || null
    return {
      ok: true,
      ready: mockAiConnections.length > 0,
      providers: mockAiProviders,
      connections: mockAiConnections,
      active: active ? { connection_id: active.id, model: active.model } : null,
      quota: mockAiQuota,
      usage: mockAiUsage,
      secrets: {
        available: true,
        scheme: 'mock',
        message: '浏览器开发环境不会保存真实 API Key',
      },
      limits: { max_steps: 16, max_commands: 60, rerun_timeout_seconds: 900 },
      vst3_host: { ok: false, ready: false, host_path: '', protocol: 1, schema: '', message: '浏览器环境未连接 JUCE Host' },
    }
  },
  saveAiConnection(payload: AiConnectionSavePayload): { ok: boolean; connection: AiConnection } {
    const provider = mockAiProviders.find((item) => item.id === payload.provider) || mockAiProviders[0]!
    const existing = payload.id ? mockAiConnections.find((item) => item.id === payload.id) : undefined
    const next: AiConnection = {
      id: existing?.id || rid('aic_'),
      provider: provider.id,
      provider_label: provider.label,
      label: payload.label || existing?.label || provider.label,
      protocol: payload.protocol || provider.protocol,
      base_url: payload.base_url || existing?.base_url || provider.base_url,
      model: payload.model || existing?.model || '',
      models: payload.models?.length ? payload.models : (existing?.models?.length ? existing.models : []),
      models_source: existing?.models_source || '',
      balance_url: payload.balance_url || existing?.balance_url,
      balance_path: payload.balance_path || existing?.balance_path,
      balance_currency: payload.balance_currency || existing?.balance_currency || provider.balance_currency,
      has_key: payload.clear_key ? false : (!!payload.api_key || !!existing?.has_key),
      key_hint: payload.api_key ? `${payload.api_key.slice(0, 4)}…${payload.api_key.slice(-4)}` : (existing?.key_hint || ''),
      key_required: provider.key_required,
      balance_supported: provider.balance_supported,
    }
    if (existing) {
      mockAiConnections = mockAiConnections.map((item) => (item.id === next.id ? next : item))
    } else {
      mockAiConnections = [...mockAiConnections, next]
    }
    if (payload.activate || !mockAiActiveId) mockAiActiveId = next.id
    if (mockAiActiveId === next.id) mockAiQuota = { ...mockAiQuota, fetched_at: now() }
    return { ok: true, connection: next }
  },
  deleteAiConnection(connectionId: string): { ok: boolean; status: AiEditorStatus } {
    mockAiConnections = mockAiConnections.filter((item) => item.id !== connectionId)
    if (mockAiActiveId === connectionId) mockAiActiveId = mockAiConnections[0]?.id || ''
    return { ok: true, status: this.getAiEditorStatus() }
  },
  setActiveAiConnection(connectionId: string, model = ''): { ok: boolean; status: AiEditorStatus } {
    mockAiActiveId = connectionId
    mockAiConnections = mockAiConnections.map((item) =>
      item.id === connectionId ? { ...item, model: model || item.model } : item,
    )
    return { ok: true, status: this.getAiEditorStatus() }
  },
  listAiModels(connectionId = '', _payload: Record<string, unknown> = {}): AiModelListResult {
    const connection = mockAiConnections.find((item) => item.id === (connectionId || mockAiActiveId))
    const provider = mockAiProviders.find((item) => item.id === connection?.provider)
    const models = (provider?.models || []).map((id) => ({ id, label: id }))
    if (connection) {
      connection.models = models.map((item) => item.id)
      connection.models_source = 'api'
      if (!connection.models.includes(connection.model)) connection.model = connection.models[0] || ''
    }
    return { ok: true, models, connection }
  },
  testAiConnection(connectionId = '', _payload: Record<string, unknown> = {}): AiConnectionTestResult {
    const connection = mockAiConnections.find((item) => item.id === (connectionId || mockAiActiveId))
    return {
      ok: true,
      latency_ms: 320,
      message: '连接成功（浏览器模拟）',
      models: (connection?.models || []).map((id) => ({ id, label: id })),
      connection,
    }
  },
  refreshAiQuota(_connectionId = ''): AiQuota {
    mockAiQuota = { ...mockAiQuota, remaining: Math.max(0, Number(mockAiQuota.remaining || 0) - 0.02), fetched_at: now() }
    return mockAiQuota
  },
  aiEditorChat(payload: AiChatPayload): AiChatResult {
    const text = String(payload.message || '').trim()
    if (!text) return { ok: false, error: '请输入指令', code: 'empty_message' }
    if (!mockAiSessionId) mockAiSessionId = rid('ais_')
    const turnId = String(payload.turn_id || rid('turn_'))
    mockAiProgress[turnId] = {
      turn_id: turnId,
      phase: 'done',
      tasks: [
        { id: 'task_1', title: '理解需求', status: 'done' },
        { id: 'task_2', title: '规划编辑', status: 'done' },
        { id: 'task_3', title: '整理回复', status: 'done' },
      ],
      text: '这是浏览器开发环境的模拟回复。桌面版会读取工程、调用编辑命令，并在完成后把工程回传。',
      updated_at: now(),
    }
    mockAiMessages = [
      ...mockAiMessages,
      { role: 'user', content: text, at: now() },
      {
        role: 'assistant',
        content: '这是浏览器开发环境的模拟回复。桌面版会读取工程、调用编辑命令，并在完成后把工程回传。',
        actions: [
          {
            tool: 'get_editor_state',
            ok: true,
            summary: '读取工程状态',
            at: now(),
          },
        ],
        at: now(),
      },
    ]
    mockAiUsage = {
      ...mockAiUsage,
      input_tokens: Number(mockAiUsage.input_tokens || 0) + 120,
      output_tokens: Number(mockAiUsage.output_tokens || 0) + 40,
      total_tokens: Number(mockAiUsage.total_tokens || 0) + 160,
      requests: Number(mockAiUsage.requests || 0) + 1,
      last_at: now(),
    }
    return {
      ok: true,
      session_id: mockAiSessionId,
      message: mockAiMessages[mockAiMessages.length - 1]?.content,
      actions: mockAiMessages[mockAiMessages.length - 1]?.actions,
      usage: { input_tokens: 120, output_tokens: 40, total_tokens: 160 },
      quota: mockAiQuota,
      turn_id: turnId,
    }
  },
  getAiChatProgress(turnId: string): AiChatProgress | null {
    return mockAiProgress[turnId] || null
  },
  getAiChatHistory(_projectId = '', sessionId = ''): AiChatHistory {
    return {
      ok: true,
      session_id: sessionId || mockAiSessionId,
      messages: [...mockAiMessages],
    }
  },
  resetAiChat(_projectId = '', _sessionId = ''): AiChatHistory {
    mockAiMessages = []
    mockAiSessionId = ''
    mockAiProgress = {}
    return { ok: true, session_id: '', messages: [] }
  },
  cancelAiChat(_sessionId: string): { ok: boolean } {
    return { ok: true }
  },

  // ---- 音频编辑器（浏览器开发环境模拟）----
  listEditorProjects(): EditorProjectSummary[] {
    return mockEditorProjects.map((p) => ({
      id: p.id,
      title: p.title,
      duration: p.duration,
      tracks: p.tracks.length,
      updated_at: p.updated_at,
    }))
  },
  getEditorProject(projectId: string): EditorProject | null {
    const p = mockEditorProjects.find((x) => x.id === projectId)
    return p ? cloneProject(p) : null
  },
  deleteEditorProject(projectId: string): boolean {
    const idx = mockEditorProjects.findIndex((p) => p.id === projectId)
    if (idx < 0) return false
    mockEditorProjects.splice(idx, 1)
    delete mockEditorHistory[projectId]
    delete mockEditorFuture[projectId]
    persistMockEditorState()
    return true
  },
  createEditorProjectFromAudio(path: string, title?: string): EditorProject | null {
    if (!path) return null
    const project = makeEditorProject(title || fileName(path).replace(/\.[^.]+$/, ''), path)
    mockEditorProjects.unshift(project)
    mockEditorHistory[project.id] = []
    mockEditorFuture[project.id] = []
    persistMockEditorState()
    return cloneProject(project)
  },
  exportEditorProjectBundle(projectId: string): EditorProjectTransferResult {
    const project = mockEditorProjects.find((item) => item.id === projectId)
    return project
      ? { ok: true, path: `C:/exports/${projectId}.xbproject` }
      : { ok: false, error: '工程不存在' }
  },
  importEditorProjectBundle(): EditorProjectTransferResult {
    const project = makeEditorProject('导入的音频工程')
    mockEditorProjects.unshift(project)
    mockEditorHistory[project.id] = []
    mockEditorFuture[project.id] = []
    persistMockEditorState()
    return { ok: true, path: 'C:/imports/demo.xbproject', project: cloneProject(project) }
  },
  createEditorProjectBlank(title?: string): EditorProject | null {
    const created = now()
    const project: EditorProject = {
      id: rid('edt_'),
      title: title || '空白工程',
      duration: 0,
      sample_rate: 44100,
      waveform_cache: {},
      metadata: { mode: 'blank' },
      created_at: created,
      updated_at: created,
      tracks: [
        {
          id: rid('trk_'),
          name: '音轨 1',
          type: 'audio',
          volume: 1,
          mute: false,
          locked: false,
          clips: [],
        },
      ],
    }
    mockEditorProjects.unshift(project)
    mockEditorHistory[project.id] = []
    mockEditorFuture[project.id] = []
    persistMockEditorState()
    return cloneProject(project)
  },
  createEditorProjectFromWork(workId: string): EditorProject | null {
    const work = mockWorks.find((w) => w.id === workId)
    if (!work) return null
    let project: EditorProject
    if (work.mode === 'multi' && work.segments?.length) {
      const created = now()
      const source = work.source_path || work.output || 'demo.wav'
      const duration = Math.max(160, ...work.segments.map((s) => s.end || 0))
      const vocalExport = work.workflow === 'manual_vocal_merge'
      const orderedSegments = [...work.segments].sort((a, b) => (a.start || 0) - (b.start || 0))
      const segmentCrossfade = 0.06
      const segmentHalfCrossfade = segmentCrossfade / 2
      const modelIds: string[] = []
      for (const seg of orderedSegments) {
        for (const id of seg.model_ids || [seg.model_id]) {
          if (id && !modelIds.includes(id)) modelIds.push(id)
        }
      }
      project = {
        id: rid('edt_'),
        title: `${work.title} · 编辑`,
        duration,
        sample_rate: 44100,
        waveform_cache: {},
        metadata: {
          work_id: workId,
          mode: 'from_work',
          workflow: work.workflow || 'auto_mix',
          export_mode: vocalExport ? 'vocal' : 'mix',
        },
        created_at: created,
        updated_at: created,
        tracks: [
          {
            id: rid('trk_'),
            name: '原始音频',
            type: 'source',
            volume: 1,
            mute: true,
            locked: true,
            clips: [
              { id: rid('clp_'), name: 'source', start: 0, end: duration, offset: 0, volume: 1, mute: false, file: source, effects: [], locked: true, fade_in: 0, fade_out: 0, channel: 'stereo', metadata: { work_id: workId, stem: 'source' } },
            ],
          },
          {
            id: rid('trk_'),
            name: 'BGM 轨',
            type: 'bgm',
            volume: 0.86,
            mute: vocalExport,
            locked: false,
            clips: [
              { id: rid('clp_'), name: 'instrumental', start: 0, end: duration, offset: 0, volume: 1, mute: false, file: source, effects: [], locked: false, fade_in: 0, fade_out: 0, channel: 'stereo', metadata: { work_id: workId, stem: 'bgm' } },
            ],
          },
          ...modelIds.map((modelId) => {
            const model = mockModels.find((m) => m.id === modelId)
            return {
              id: rid('trk_'),
              name: `AI · ${model?.name || modelId}`,
              type: 'ai',
              volume: 1,
              mute: false,
              locked: false,
              clips: orderedSegments
                .filter((seg) => (seg.model_ids || [seg.model_id]).includes(modelId))
                .map((seg) => {
                  const idx = orderedSegments.indexOf(seg)
                  const hasPrev = idx > 0 && (orderedSegments[idx - 1]?.model_ids || [orderedSegments[idx - 1]?.model_id]).some(Boolean)
                  const hasNext = idx >= 0 && idx + 1 < orderedSegments.length && (orderedSegments[idx + 1]?.model_ids || [orderedSegments[idx + 1]?.model_id]).some(Boolean)
                  const start = Math.max(0, (seg.start || 0) - (hasPrev ? segmentHalfCrossfade : 0))
                  const end = Math.min(duration, (seg.end || 0) + (hasNext ? segmentHalfCrossfade : 0))
                  return {
                    id: rid('clp_'),
                    name: `${model?.name || modelId} ${Math.floor((seg.start || 0) / 60)}:${String(Math.floor(seg.start || 0) % 60).padStart(2, '0')}`,
                    start,
                    end,
                    offset: 0,
                    volume: 1,
                    mute: false,
                    file: `C:/mock/editor-segments/${workId}/${modelId}/seg_${Math.round(start * 1000)}_${Math.round(end * 1000)}.wav`,
                    effects: [],
                    locked: false,
                    fade_in: hasPrev ? segmentCrossfade : 0,
                    fade_out: hasNext ? segmentCrossfade : 0,
                    channel: 'stereo' as const,
                    metadata: {
                      work_id: workId,
                      stem: 'ai_model_segment',
                      model_id: modelId,
                      source_start: seg.start,
                      source_end: seg.end,
                    },
                  }
                }),
            }
          }),
        ],
      }
    } else {
      project = makeEditorProject(`${work.title} · 编辑`, work.output || 'demo.wav')
    }
    project.metadata.work_id = workId
    mockEditorProjects.unshift(project)
    mockEditorHistory[project.id] = []
    mockEditorFuture[project.id] = []
    persistMockEditorState()
    return cloneProject(project)
  },
  addEditorTrack(projectId: string, name?: string, kind = 'audio'): EditorTrackMutationResult {
    const project = mockEditorProjects.find((p) => p.id === projectId)
    if (!project) return { ok: false, error: '工程不存在' }
    const track = {
      id: rid('trk_'),
      name: name?.trim() || `音轨 ${project.tracks.length + 1}`,
      type: kind || 'audio',
      volume: 1,
      mute: false,
      locked: false,
      clips: [],
    }
    mockEditorHistory[projectId] = [...(mockEditorHistory[projectId] || []), cloneProject(project)]
    mockEditorFuture[projectId] = []
    project.tracks.push(track)
    project.updated_at = now()
    return { ok: true, project: cloneProject(project), track }
  },
  deleteEditorTrack(projectId: string, trackId: string): EditorTrackMutationResult {
    const project = mockEditorProjects.find((p) => p.id === projectId)
    if (!project) return { ok: false, error: '工程不存在' }
    const idx = project.tracks.findIndex((track) => track.id === trackId)
    if (idx < 0) return { ok: false, error: '音轨不存在' }
    if (project.tracks[idx]?.locked) return { ok: false, error: '音轨已锁定，不能删除' }
    mockEditorHistory[projectId] = [...(mockEditorHistory[projectId] || []), cloneProject(project)]
    mockEditorFuture[projectId] = []
    project.tracks.splice(idx, 1)
    project.waveform_cache = {}
    project.duration = projectDuration(project)
    project.updated_at = now()
    return { ok: true, project: cloneProject(project), removed_track_id: trackId }
  },
  importAudioToEditorTrack(
    projectId: string,
    path: string,
    trackId?: string | null,
    start = 0,
  ): EditorTrackMutationResult {
    const project = mockEditorProjects.find((p) => p.id === projectId)
    if (!project) return { ok: false, error: '工程不存在' }
    const track = project.tracks.find((t) => t.id === trackId) || {
      id: rid('trk_'),
      name: `音轨 ${project.tracks.length + 1}`,
      type: 'audio',
      volume: 1,
      mute: false,
      locked: false,
      clips: [],
    }
    if (!project.tracks.some((t) => t.id === track.id)) project.tracks.push(track)
    const clip: EditorClip = {
      id: rid('clp_'),
      name: fileName(path).replace(/\.[^.]+$/, ''),
      start: Math.max(0, Number(start || 0)),
      end: Math.max(0, Number(start || 0)) + 48,
      offset: 0,
      volume: 1,
      mute: false,
      file: path,
      effects: [],
      locked: false,
      fade_in: 0,
      fade_out: 0,
      channel: 'stereo',
      metadata: { source: 'import' },
    }
    mockEditorHistory[projectId] = [...(mockEditorHistory[projectId] || []), cloneProject(project)]
    mockEditorFuture[projectId] = []
    track.clips.push(clip)
    track.clips.sort((a, b) => Number(a.start || 0) - Number(b.start || 0))
    project.duration = projectDuration(project)
    project.updated_at = now()
    return { ok: true, project: cloneProject(project), track, clip }
  },
  pasteAudioToEditorTrack(
    projectId: string,
    trackId?: string | null,
    start = 0,
  ): EditorAudioPasteResult {
    const path = 'C:/clipboard/pasted-audio.wav'
    const res = this.importAudioToEditorTrack(projectId, path, trackId, start)
    return {
      ...res,
      clips: res.clip ? [res.clip] : [],
      paths: res.ok ? [path] : [],
    }
  },
  saveEditorProject(project: EditorProject): EditorProject | null {
    const idx = mockEditorProjects.findIndex((p) => p.id === project.id)
    const next = cloneProject(project)
    next.duration = projectDuration(next)
    next.updated_at = now()
    if (idx >= 0) {
      mockEditorHistory[next.id] = [...(mockEditorHistory[next.id] || []), cloneProject(mockEditorProjects[idx]!)]
      mockEditorFuture[next.id] = []
      mockEditorProjects[idx] = next
    } else {
      mockEditorProjects.unshift(next)
      mockEditorHistory[next.id] = []
      mockEditorFuture[next.id] = []
    }
    persistMockEditorState()
    return cloneProject(next)
  },
  undoEditorProject(projectId: string): EditorProject | null {
    const idx = mockEditorProjects.findIndex((p) => p.id === projectId)
    const hist = mockEditorHistory[projectId] || []
    if (idx < 0 || !hist.length) return idx >= 0 ? cloneProject(mockEditorProjects[idx]!) : null
    const current = mockEditorProjects[idx]!
    const prev = hist.pop()!
    mockEditorFuture[projectId] = [...(mockEditorFuture[projectId] || []), cloneProject(current)]
    mockEditorProjects[idx] = cloneProject(prev)
    persistMockEditorState()
    return cloneProject(prev)
  },
  redoEditorProject(projectId: string): EditorProject | null {
    const idx = mockEditorProjects.findIndex((p) => p.id === projectId)
    const future = mockEditorFuture[projectId] || []
    if (idx < 0 || !future.length) return idx >= 0 ? cloneProject(mockEditorProjects[idx]!) : null
    const current = mockEditorProjects[idx]!
    const next = future.pop()!
    mockEditorHistory[projectId] = [...(mockEditorHistory[projectId] || []), cloneProject(current)]
    mockEditorProjects[idx] = cloneProject(next)
    persistMockEditorState()
    return cloneProject(next)
  },
  getEditorClipAudio(projectId: string, clipId: string): string {
    console.info('[mock] getEditorClipAudio', projectId, clipId)
    return ''
  },
  getEditorPluginHostStatus(): EditorPluginHostStatus {
    return {
      ok: true,
      ready: true,
      host_path: 'C:/mock/engines/juce-vst3-host/xb-juce-vst3-host.exe',
      protocol: 1,
      schema: 'xb-svcb.juce-vst3-host.v1',
      message: 'JUCE VST3 Host 已就绪',
    }
  },
  inspectEditorEffectPlugin(path: string): EditorPluginInspectResult {
    return {
      ...this.getEditorPluginHostStatus(),
      plugin: {
        name: fileName(path).replace(/\.[^.]+$/, ''),
        format: 'VST3',
        parameters: [],
      },
    }
  },
  openEditorEffectPlugin(
    projectId: string,
    trackId: string,
    clipId: string,
    effectId: string,
    parentWindow = '',
    effectScope: 'clip' | 'track' | 'role' = 'clip',
    roleId = '',
  ): EditorPluginWindowResult {
    console.info('[mock] openEditorEffectPlugin', projectId, trackId, clipId, effectId, parentWindow, effectScope, roleId)
    return {
      ...this.getEditorPluginHostStatus(),
      session_id: rid('juce_'),
      realtime_ready: true,
      monitor: {
        ready: true,
        realtime_ready: true,
        audio_output_ready: true,
        device_name: 'Mock Audio Device',
        sample_rate: 44100,
        block_size: 128,
        latency_ms: 5.8,
      },
    }
  },
  closeEditorEffectPlugin(sessionId: string): EditorPluginCloseResult {
    console.info('[mock] closeEditorEffectPlugin', sessionId)
    return {
      ...this.getEditorPluginHostStatus(),
      closed: true,
      plugin: {
        parameter_values: {},
      },
    }
  },
  syncEditorEffectPlugin(sessionId: string, transport: EditorPluginTransport): EditorPluginCloseResult {
    console.info('[mock] syncEditorEffectPlugin', sessionId, transport)
    return {
      ...this.getEditorPluginHostStatus(),
      closed: false,
      monitor_ready: true,
      realtime_ready: true,
      monitor: {
        ready: true,
        realtime_ready: true,
        audio_output_ready: true,
        playing: transport.playing,
        position_seconds: transport.position_seconds,
        device_name: 'Mock Audio Device',
        sample_rate: 44100,
        block_size: 128,
        latency_ms: 5.8,
      },
    }
  },
  openWorkflowPluginWindow(params: Record<string, unknown>, parentWindow = ''): WorkflowPluginWindowResult {
    console.info('[mock] openWorkflowPluginWindow', params, parentWindow)
    const path = String(params?.path || params?.plugin_path || '')
    if (!path) return { ...this.getEditorPluginHostStatus(), ok: false, error: '还没选择插件' }
    return {
      ...this.getEditorPluginHostStatus(),
      ok: true,
      session_id: rid('wfplugin_'),
      state_path: 'mock/path',
      plugin_name: fileName(path).replace(/\.[^.]+$/, ''),
    }
  },
  syncWorkflowPluginWindow(sessionId: string): WorkflowPluginWindowResult {
    console.info('[mock] syncWorkflowPluginWindow', sessionId)
    return { ...this.getEditorPluginHostStatus(), ok: true, closed: false }
  },
  closeWorkflowPluginWindow(sessionId: string): WorkflowPluginWindowResult {
    console.info('[mock] closeWorkflowPluginWindow', sessionId)
    return {
      ...this.getEditorPluginHostStatus(),
      ok: true,
      closed: true,
      state: 'mock-state',
      parameters: { 0: 0.5 },
    }
  },
  copyEditorClipAudio(projectId: string, clipId: string, fmt = 'wav'): EditorAudioCopyResult {
    return {
      ok: true,
      path: `C:/exports/${clipId}.${editorFormat(fmt)}`,
      clipboard: true,
    }
  },
  copyEditorTrackAudio(projectId: string, trackId: string, fmt = 'wav'): EditorAudioCopyResult {
    return {
      ok: true,
      path: `C:/exports/${projectId}_${trackId}.${editorFormat(fmt)}`,
      clipboard: true,
    }
  },
  mergeEditorClips(projectId: string, trackId: string, clipIds: string[]): EditorClipMergeResult {
    const project = mockEditorProjects.find((item) => item.id === projectId)
    const track = project?.tracks.find((item) => item.id === trackId)
    if (!project || !track) return { ok: false, error: '工程或音轨不存在' }
    const requested = [...new Set(clipIds)]
    const clips = track.clips
      .filter((clip) => requested.includes(clip.id))
      .sort((a, b) => a.start - b.start)
    if (clips.length < 2 || clips.length !== requested.length) {
      return { ok: false, error: '至少选择两个同轨片段' }
    }
    mockEditorHistory[projectId] = [...(mockEditorHistory[projectId] || []), cloneProject(project)]
    mockEditorFuture[projectId] = []
    const first = clips[0]!
    const merged: EditorClip = {
      ...first,
      id: rid('clp_'),
      name: clips.map((clip) => clip.name || '片段').join(' + ').slice(0, 80),
      start: Math.min(...clips.map((clip) => clip.start)),
      end: Math.max(...clips.map((clip) => clip.end)),
      offset: 0,
      volume: 1,
      mute: false,
      file: `C:/exports/${projectId}_${Date.now()}_merged.wav`,
      effects: [],
      fade_in: 0,
      fade_out: 0,
      channel: 'stereo',
      volume_envelope: [],
      metadata: {
        ...(first.metadata || {}),
        source: 'editor_merge',
        merged_clip_ids: requested,
      },
    }
    const requestedSet = new Set(requested)
    track.clips = [...track.clips.filter((clip) => !requestedSet.has(clip.id)), merged]
      .sort((a, b) => a.start - b.start)
    project.duration = Math.max(0.05, ...project.tracks.flatMap((item) => item.clips.map((clip) => clip.end)))
    project.waveform_cache = {}
    project.updated_at = now()
    return {
      ok: true,
      project: cloneProject(project),
      clip: { ...merged, metadata: { ...merged.metadata } },
      merged_clip_ids: requested,
      path: merged.file,
    }
  },
  renderEditorPreview(projectId: string): string {
    console.info('[mock] renderEditorPreview', projectId)
    return ''
  },
  renderEditorProject(projectId: string, fmt = 'wav'): string {
    return `C:/exports/${projectId}.${editorFormat(fmt)}`
  },
  importEditorProjectToWorks(projectId: string, fmt = 'wav'): EditorWorkImportResult {
    const project = this.getEditorProject(projectId)
    if (!project) return { ok: false, error: '编辑工程不存在' }
    const work: WorkDTO = {
      id: rid('wrk_'),
      title: project.title || '音频编辑器成品',
      model: '音频编辑器',
      model_id: '',
      status: 'done',
      progress: 100,
      duration: '00:00',
      format: editorFormat(fmt).toUpperCase(),
      size: '—',
      created_at: now(),
      time: '刚刚',
      steps: [{ key: 'editor', label: '音频编辑器', status: 'done' }],
      workflow: 'audio_editor',
      mode: 'single',
      output: MOCK_SILENT_AUDIO,
    }
    mockWorks.unshift(work)
    return { ok: true, work }
  },
  exportEditorProject(projectId: string, fmt = 'wav'): string {
    return `C:/exports/${projectId}.${editorFormat(fmt)}`
  },
  exportEditorTrack(projectId: string, trackId: string, fmt = 'wav'): string {
    return `C:/exports/${projectId}_${trackId}.${editorFormat(fmt)}`
  },
  getEditorWaveform(_projectId: string, clipId: string, bins = 160): EditorWaveform {
    const count = Math.max(16, Math.min(900, bins))
    const peaks = Array.from({ length: count }, (_, i) => {
      const a = Math.abs(Math.sin(i * 0.18))
      const b = Math.abs(Math.sin(i * 0.047 + 1.2))
      return Number(Math.min(1, 0.18 + a * 0.52 + b * 0.22).toFixed(4))
    })
    return { ok: true, clip_id: clipId, bins: count, peaks }
  },
  preloadEditorWaveforms(projectId: string, bins = 160): boolean {
    console.info('[mock] preloadEditorWaveforms', projectId, bins)
    return true
  },
  splitEditorClipBySilence(
    projectId: string,
    trackId: string,
    clipId: string,
    options?: EditorSilenceSplitOptions,
  ): EditorSilenceSplitResult {
    const project = mockEditorProjects.find((p) => p.id === projectId)
    if (!project) return { ok: false, error: '工程不存在' }
    const track = project.tracks.find((t) => t.id === trackId)
    const idx = track?.clips.findIndex((c) => c.id === clipId) ?? -1
    const clip = idx >= 0 ? track?.clips[idx] : null
    if (!track || !clip) return { ok: false, error: '片段不存在' }
    if (track.locked || clip.locked) return { ok: false, error: '片段已锁定' }

    const asNumber = (value: unknown, fallback: number) => {
      const n = Number(value)
      return Number.isFinite(n) ? n : fallback
    }
    const minSilence = Math.max(0.1, Math.min(5, asNumber(options?.min_silence, 0.35)))
    const minClip = Math.max(0.05, Math.min(30, asNumber(options?.min_clip, 0.45)))
    const crossfade = Math.max(0, Math.min(0.8, asNumber(options?.crossfade, 0.06)))
    const threshold = Math.max(-90, Math.min(-1, asNumber(options?.threshold_db ?? options?.noise_db, -40)))
    const duration = Math.max(0, Number(clip.end || 0) - Number(clip.start || 0))
    if (duration < Math.max(0.1, minClip * 2)) {
      return { ok: false, error: '片段太短，无法按静音切句' }
    }

    const targetParts = Math.max(2, Math.min(6, Math.floor(duration / Math.max(8, minClip * 2))))
    const cuts = Array.from({ length: targetParts - 1 }, (_, i) =>
      Number((duration * (i + 1) / targetParts).toFixed(3)),
    ).filter((cut) => cut > minClip && duration - cut > minClip)
    if (!cuts.length) return { ok: false, error: '没有检测到足够长的静音' }

    mockEditorHistory[projectId] = [...(mockEditorHistory[projectId] || []), cloneProject(project)]
    mockEditorFuture[projectId] = []

    const original = cloneProject({
      ...project,
      tracks: [{ ...track, clips: [clip] }],
    }).tracks[0]!.clips[0] as EditorClip
    const total = cuts.length + 1
    const fade = Number(Math.min(crossfade, Math.max(0, minClip / 2 - 0.001)).toFixed(3))
    const half = fade / 2
    const boundaries = [0, ...cuts, duration]
    const baseName = original.name || '片段'
    const newClips: EditorClip[] = []
    for (let i = 0; i < total; i += 1) {
      const baseStart = boundaries[i] || 0
      const baseEnd = boundaries[i + 1] || duration
      const relStart = Math.max(0, baseStart - (i > 0 ? half : 0))
      const relEnd = Math.min(duration, baseEnd + (i < total - 1 ? half : 0))
      newClips.push({
        ...original,
        id: i === 0 ? original.id : rid('clp_'),
        name: `${baseName} ${String(i + 1).padStart(2, '0')}/${String(total).padStart(2, '0')}`,
        start: Number((Number(original.start || 0) + relStart).toFixed(3)),
        end: Number((Number(original.start || 0) + relEnd).toFixed(3)),
        offset: Number((Number(original.offset || 0) + relStart).toFixed(3)),
        fade_in: i === 0 ? Number(original.fade_in || 0) : fade,
        fade_out: i === total - 1 ? Number(original.fade_out || 0) : fade,
        effects: [...(original.effects || [])],
        metadata: {
          ...(original.metadata || {}),
          silence_split: true,
          silence_split_index: i + 1,
          silence_split_total: total,
          silence_split_source: original.id,
          silence_split_range: [Number(baseStart.toFixed(3)), Number(baseEnd.toFixed(3))],
          silence_split_threshold_db: threshold,
          silence_split_min_silence: minSilence,
        },
      })
    }

    track.clips.splice(idx, 1, ...newClips)
    track.clips.sort((a, b) => Number(a.start || 0) - Number(b.start || 0))
    project.duration = projectDuration(project)
    project.waveform_cache = {}
    project.updated_at = now()
    const silences = cuts.map((cut) => {
      const start = Math.max(0, cut - minSilence / 2)
      const end = Math.min(duration, cut + minSilence / 2)
      return {
        start: Number(start.toFixed(3)),
        end: Number(end.toFixed(3)),
        duration: Number((end - start).toFixed(3)),
      }
    })
    return {
      ok: true,
      project: cloneProject(project),
      clips: newClips.map((c) => ({ ...c, metadata: { ...(c.metadata || {}) } })),
      cuts: cuts.map((cut) => Number((Number(original.start || 0) + cut).toFixed(3))),
      relative_cuts: cuts,
      silences,
    }
  },
  separateEditorClipVocals(
    projectId: string,
    trackId: string,
    clipId: string,
    options?: EditorSeparationOptions,
  ): EditorSeparationResult {
    const project = mockEditorProjects.find((p) => p.id === projectId)
    if (!project) return { ok: false, error: '工程不存在' }
    const track = project.tracks.find((t) => t.id === trackId)
    const clip = track?.clips.find((c) => c.id === clipId)
    if (!track || !clip) return { ok: false, error: '片段不存在' }
    if (track.locked || clip.locked) return { ok: false, error: '片段已锁定' }
    const muteSource = options?.mute_source !== false
    const engine = options?.engine === 'pymss' ? 'pymss' : 'uvr'
    const harmonyRemoved = engine === 'pymss' && options?.harmony_removal_enabled === true
    const separationModel = engine === 'pymss'
      ? options?.pymss_model || 'bs_roformer_voc_hyperacev2.ckpt'
      : options?.model || 'MDX-Net'
    const harmonyModel = options?.harmony_model || 'UVR-DeEcho-DeReverb.pth'
    const duration = Math.max(0.05, Number(clip.end || 0) - Number(clip.start || 0))
    const vocalClip: EditorClip = {
      ...clip,
      id: rid('clp_'),
      name: `${clip.name || 'clip'} - 人声`,
      offset: 0,
      file: `C:/mock/stems/${clip.id}/vocals.wav`,
      metadata: {
        ...(clip.metadata || {}),
        source: `${engine}_separation`,
        stem: 'vocals',
        separation_engine: engine,
        uvr_model: engine === 'uvr' ? separationModel : '',
        pymss_model: engine === 'pymss' ? separationModel : '',
        harmony_removal_enabled: harmonyRemoved,
        harmony_model: harmonyRemoved ? harmonyModel : '',
      },
    }
    const bgmClip: EditorClip = {
      ...clip,
      id: rid('clp_'),
      name: `${clip.name || 'clip'} - 伴奏`,
      offset: 0,
      file: `C:/mock/stems/${clip.id}/instrumental.wav`,
      metadata: {
        ...(clip.metadata || {}),
        source: `${engine}_separation`,
        stem: 'instrumental',
        separation_engine: engine,
        uvr_model: engine === 'uvr' ? separationModel : '',
        pymss_model: engine === 'pymss' ? separationModel : '',
        harmony_removal_enabled: harmonyRemoved,
        harmony_model: harmonyRemoved ? harmonyModel : '',
      },
    }
    vocalClip.end = vocalClip.start + duration
    bgmClip.end = bgmClip.start + duration
    const created: EditorTrack[] = [
      {
        id: rid('trk_'),
        name: `人声${engine === 'pymss' ? ' · PyMSS' : ''}${harmonyRemoved ? ' · 去和声' : ''} - ${clip.name || 'clip'}`,
        type: 'vocal',
        volume: 1,
        mute: false,
        locked: false,
        clips: [vocalClip],
      },
      {
        id: rid('trk_'),
        name: `伴奏 - ${clip.name || 'clip'}`,
        type: 'bgm',
        volume: 1,
        mute: false,
        locked: false,
        clips: [bgmClip],
      },
    ]
    mockEditorHistory[projectId] = [...(mockEditorHistory[projectId] || []), cloneProject(project)]
    mockEditorFuture[projectId] = []
    if (muteSource) clip.mute = true
    const insertAt = project.tracks.findIndex((t) => t.id === trackId) + 1
    project.tracks.splice(insertAt || project.tracks.length, 0, ...created)
    project.waveform_cache = {}
    project.updated_at = now()
    return {
      ok: true,
      project: cloneProject(project),
      tracks: created,
      clips: [vocalClip, bgmClip],
      simulated: false,
      engine,
      harmony_removed: harmonyRemoved,
    }
  },
  splitEditorClipByLyrics(
    projectId: string,
    trackId: string,
    clipId: string,
    lyrics: string | EditorLyricLine[],
    options?: EditorLyricSplitOptions,
  ): EditorLyricSplitResult {
    const project = mockEditorProjects.find((p) => p.id === projectId)
    if (!project) return { ok: false, error: '工程不存在' }
    const track = project.tracks.find((t) => t.id === trackId)
    const idx = track?.clips.findIndex((c) => c.id === clipId) ?? -1
    const clip = idx >= 0 ? track?.clips[idx] : null
    if (!track || !clip) return { ok: false, error: '片段不存在' }
    if (track.locked || clip.locked) return { ok: false, error: '片段已锁定' }
    const padding = Math.max(0, Math.min(0.5, Number(options?.padding ?? 0.04)))
    const minClip = Math.max(0.05, Math.min(10, Number(options?.min_clip ?? 0.2)))
    const duration = Math.max(0, Number(clip.end || 0) - Number(clip.start || 0))
    let lines = parseMockLyrics(lyrics)
    let timing: 'timestamp' | 'auto' = 'timestamp'
    let timeMode = options?.time_mode || 'project'
    if (!lines.length) {
      const plainLines = parseMockPlainLyrics(lyrics)
      if (plainLines.length < 2) return { ok: false, error: 'TXT 至少需要两句有效歌词才能自动切句' }
      lines = autoTimeMockLyrics(plainLines, duration)
      timing = 'auto'
      timeMode = 'clip'
    }
    const ranges = lines
      .map((line, i) => {
        const next = lines[i + 1]
        const rawStart = line.time
        const rawEnd = next ? next.time : (timeMode === 'clip' ? duration : Number(clip.end || 0))
        const absStart = timeMode === 'clip' ? Number(clip.start || 0) + rawStart : rawStart
        const absEnd = timeMode === 'clip' ? Number(clip.start || 0) + rawEnd : rawEnd
        const relStart = Math.max(0, Math.min(duration, absStart - Number(clip.start || 0) - padding))
        const relEnd = Math.max(relStart, Math.min(duration, absEnd - Number(clip.start || 0) + padding))
        return { line, relStart, relEnd }
      })
      .filter((item) => item.relEnd - item.relStart >= minClip)
    if (ranges.length <= 1) return { ok: false, error: '歌词时间点不足以切成多个片段', lines }

    mockEditorHistory[projectId] = [...(mockEditorHistory[projectId] || []), cloneProject(project)]
    mockEditorFuture[projectId] = []
    const original = { ...clip, metadata: { ...(clip.metadata || {}) }, effects: [...(clip.effects || [])] }
    const total = ranges.length
    const newClips = ranges.map((item, i) => ({
      ...original,
      id: i === 0 ? original.id : rid('clp_'),
      name: `${original.name || '人声'} ${String(i + 1).padStart(2, '0')}/${String(total).padStart(2, '0')}${item.line.text ? ` ${item.line.text.slice(0, 18)}` : ''}`,
      start: Number((Number(original.start || 0) + item.relStart).toFixed(3)),
      end: Number((Number(original.start || 0) + item.relEnd).toFixed(3)),
      offset: Number((Number(original.offset || 0) + item.relStart).toFixed(3)),
      metadata: {
        ...(original.metadata || {}),
        lyric_split: true,
        lyric_split_index: i + 1,
        lyric_split_total: total,
        lyric_text: item.line.text,
        lyric_time: item.line.time,
        lyric_time_mode: timeMode,
        lyric_timing: timing,
      },
    }))
    track.clips.splice(idx, 1, ...newClips)
    track.clips.sort((a, b) => Number(a.start || 0) - Number(b.start || 0))
    project.waveform_cache = {}
    project.duration = projectDuration(project)
    project.updated_at = now()
    return { ok: true, project: cloneProject(project), clips: newClips, lines, timing }
  },
  rerunEditorClip(
    projectId: string,
    trackId: string,
    clipId: string,
    modelId: string,
    params?: InferenceParams,
    enhance?: {
      enabled?: boolean
      level?: 'basic' | 'advanced'
      device?: string
      pitch_correction?: number
      timing_alignment?: number
      timbre_focus?: number
      ai_eq?: number
      ai_compressor?: number
      ai_exciter?: number
      stereo_width?: number
      loudness_envelope?: number
    },
    locale?: string,
  ): EditorRerunResult {
    const project = mockEditorProjects.find((p) => p.id === projectId)
    if (!project) return { ok: false, error: '工程不存在' }
    const track = project.tracks.find((t) => t.id === trackId)
    const clip = track?.clips.find((c) => c.id === clipId)
    if (!track || !clip) return { ok: false, error: '片段不存在' }
    if ((clip.end || 0) - (clip.start || 0) < mockMinRerunClipSeconds) {
      return { ok: false, error: `片段过短：至少 ${mockMinRerunClipSeconds.toFixed(2)} 秒才能重推理` }
    }
    clip.name = `${clip.name} · ${modelId}`
    clip.metadata = {
      ...(clip.metadata || {}),
      rerun_model_id: modelId,
      rerun_params: { ...(params || {}) },
      rerun_high_pitch_guard: params?.auto_high_pitch_guard !== false,
      rerun_enhanced: Boolean(enhance?.enabled),
      rerun_enhance_level: enhance?.enabled ? (enhance.level || 'basic') : '',
      rerun_pitch_correction: enhance?.enabled ? (enhance.pitch_correction ?? 0.45) : 0,
      rerun_timing_alignment: enhance?.enabled ? (enhance.timing_alignment ?? 0.45) : 0,
      rerun_timbre_focus: enhance?.enabled ? (enhance.timbre_focus ?? 0.60) : 0,
      rerun_ai_eq: enhance?.enabled ? (enhance.ai_eq ?? 0.55) : 0,
      rerun_ai_compressor: enhance?.enabled ? (enhance.ai_compressor ?? 0.45) : 0,
      rerun_ai_exciter: enhance?.enabled ? (enhance.ai_exciter ?? 0.25) : 0,
      rerun_stereo_width: enhance?.enabled ? (enhance.stereo_width ?? 0.30) : 0,
      rerun_loudness_envelope: enhance?.enabled ? (enhance.loudness_envelope ?? 0.58) : 0,
    }
    project.updated_at = now()
    const jobId = `mock_rerun_${Date.now()}`
    mockRerunJobs[jobId] = {
      ok: true,
      status: 'done',
      progress: 100,
      message: '片段替换完成，工程已保存',
      project: cloneProject(project),
      clip: { ...clip },
      log: '[00:00:00] 开始校验片段与模型\n[00:00:01] 模型推理完成\n[00:00:01] 片段替换完成，工程已保存\n',
    }
    return { ok: true, job_id: jobId, status: 'done', progress: 100, message: '片段替换完成，工程已保存' }
  },
  rerunEditorScope(
    projectId: string,
    scope: 'track' | 'role',
    targetId: string,
    modelId: string,
    params?: InferenceParams,
    enhance?: {
      enabled?: boolean
      level?: 'basic' | 'advanced'
      device?: string
      pitch_correction?: number
      timing_alignment?: number
      timbre_focus?: number
      ai_eq?: number
      ai_compressor?: number
      ai_exciter?: number
      stereo_width?: number
      loudness_envelope?: number
    },
  ): EditorRerunResult {
    const project = mockEditorProjects.find((p) => p.id === projectId)
    if (!project) return { ok: false, error: '工程不存在' }
    const targets: Array<{ track: EditorTrack; clip: EditorClip }> = []
    if (scope === 'track') {
      const track = project.tracks.find((t) => t.id === targetId)
      if (!track) return { ok: false, error: '音轨不存在' }
      if (track.mute) return { ok: false, error: '音轨已静音，无需重推理' }
      track.clips.forEach((clip) => targets.push({ track, clip }))
    } else {
      project.tracks.forEach((track) => {
        const trackRole = String((track.metadata as Record<string, unknown> | undefined)?.role_id || '')
        track.clips.forEach((clip) => {
          const clipRole = String((clip.metadata as Record<string, unknown> | undefined)?.role_id || trackRole)
          if (clipRole === targetId) targets.push({ track, clip })
        })
      })
    }
    const usable = targets.filter(
      ({ track, clip }) =>
        !track.mute
        && !track.locked
        && !clip.locked
        && !clip.mute
        && (clip.end || 0) - (clip.start || 0) >= mockMinRerunClipSeconds,
    )
    if (!usable.length) return { ok: false, error: '没有可重推理的片段（可能全部为静音/锁定/过短）' }
    const clips = usable.map(({ track, clip }) => {
      clip.name = `${clip.name} · ${modelId}`
      clip.metadata = {
        ...(clip.metadata || {}),
        rerun_model_id: modelId,
        rerun_params: { ...(params || {}) },
        rerun_high_pitch_guard: params?.auto_high_pitch_guard !== false,
        rerun_enhanced: Boolean(enhance?.enabled),
        rerun_enhance_level: enhance?.enabled ? (enhance.level || 'basic') : '',
      }
      return { track_id: track.id, clip_id: clip.id, clip: { ...clip } }
    })
    project.waveform_cache = {}
    project.updated_at = now()
    const jobId = `mock_rerun_${Date.now()}`
    const skipped = targets
      .filter((item) => !usable.includes(item))
      .map(({ track, clip }) => ({ track_id: track.id, clip_id: clip.id, reason: '静音或不可处理' }))
    const message = `完成：成功 ${clips.length} 段，跳过 ${skipped.length} 段`
    mockRerunJobs[jobId] = {
      ok: true,
      status: 'done',
      progress: 100,
      message,
      project: cloneProject(project),
      clips,
      skipped,
      failed: [],
      log: `[00:00:00] 批量重推理开始\n[00:00:01] ${message}\n`,
    }
    return { ok: true, job_id: jobId, status: 'done', progress: 100, message, total: targets.length }
  },
  getEditorRerunStatus(jobId: string): EditorRerunResult {
    return mockRerunJobs[jobId] || { ok: false, error: '重推理任务不存在' }
  },
  getEditorRerunLog(jobId: string): string {
    return mockRerunJobs[jobId]?.log || ''
  },
  enhanceEditorClip(
    projectId: string,
    trackId: string,
    clipId: string,
    referencePath: string,
    options?: Omit<NonNullable<CreateWorkPayload['vocal_enhancement']>, 'enabled'>,
  ): EditorRerunResult {
    const project = mockEditorProjects.find((p) => p.id === projectId)
    const track = project?.tracks.find((t) => t.id === trackId)
    const clip = track?.clips.find((c) => c.id === clipId)
    if (!project || !track || !clip) return { ok: false, error: '工程或片段不存在' }
    if (!referencePath) return { ok: false, error: '请选择原始歌曲' }
    clip.name = `${clip.name} · AI 增强`
    clip.metadata = {
      ...(clip.metadata || {}),
      ai_enhanced: true,
      ai_enhancement_reference: referencePath,
      ai_enhancement_level: options?.level || 'advanced',
    }
    project.updated_at = now()
    return { ok: true, project: cloneProject(project), clip: { ...clip } }
  },
  getEditorClipMidi(projectId: string, clipId: string, refresh = false): EditorClipMidi {
    const found = findMockMidiClip(projectId, clipId)
    if (!found) return { ok: false, error: '工程或片段不存在' }
    const { clip } = found
    const duration = Math.max(0.3, Number(clip.end) - Number(clip.start))
    const key = `${projectId}:${clipId}`
    if (refresh || !mockMidiNotes[key]) mockMidiNotes[key] = buildMockMidiNotes(duration)
    const notes = mockMidiNotes[key] || []
    return {
      ok: true,
      clip_id: clipId,
      track_id: found.track.id,
      duration,
      notes: notes.map((note) => ({ ...note })),
      analysis: {
        voiced_ratio: 0.86,
        median_hz: 261.6,
        note_count: notes.length,
      },
      meta: (clip.metadata?.midi as Record<string, unknown>) || {},
      cached: !refresh,
      midi_ready: true,
    }
  },
  saveEditorClipMidi(
    projectId: string,
    clipId: string,
    notes: EditorMidiNote[],
  ): EditorClipMidiSaveResult {
    const found = findMockMidiClip(projectId, clipId)
    if (!found) return { ok: false, error: '工程或片段不存在' }
    const key = `${projectId}:${clipId}`
    mockMidiNotes[key] = notes.map((note) => ({ ...note }))
    found.clip.metadata = {
      ...(found.clip.metadata || {}),
      midi: { note_count: notes.length, updated_at: now() },
    }
    found.project.updated_at = now()
    persistMockEditorState()
    return {
      ok: true,
      clip_id: clipId,
      notes: mockMidiNotes[key],
      meta: found.clip.metadata.midi as Record<string, unknown>,
      project: cloneProject(found.project),
    }
  },
  applyEditorClipMidi(
    projectId: string,
    clipId: string,
    notes?: EditorMidiNote[],
  ): EditorClipMidiApplyResult {
    const found = findMockMidiClip(projectId, clipId)
    if (!found) return { ok: false, error: '工程或片段不存在' }
    const key = `${projectId}:${clipId}`
    const applied = notes?.length ? notes : mockMidiNotes[key] || []
    if (!applied.length) return { ok: false, error: '没有 MIDI 音符可以应用' }
    mockMidiNotes[key] = applied.map((note) => ({ ...note }))
    found.clip.metadata = {
      ...(found.clip.metadata || {}),
      midi: {
        note_count: applied.length,
        applied_notes: applied.length,
        applied_seconds: applied.reduce((total, note) => total + (note.end - note.start), 0),
        applied_at: now(),
      },
    }
    if (!found.clip.name.includes('MIDI')) found.clip.name = `${found.clip.name} · MIDI`
    found.project.updated_at = now()
    persistMockEditorState()
    return {
      ok: true,
      scope: 'clip',
      clip_id: clipId,
      report: { applied_notes: applied.length, applied_seconds: 0.5, skipped: [] },
      project: cloneProject(found.project),
      clip: { ...found.clip },
    }
  },
  previewEditorClipMidi(
    _projectId: string,
    _clipId: string,
    _notes?: EditorMidiNote[],
  ): EditorClipMidiApplyResult {
    return { ok: false, error: '浏览器 mock 没有 MIDI 音高重绘：请用桌面版试听' }
  },
  getEditorTrackMidi(projectId: string, trackId: string, refresh = false): EditorClipMidi {
    const found = findMockMidiTrack(projectId, trackId)
    if (!found) return { ok: false, error: '工程或音轨不存在' }
    const duration = mockTrackDuration(found.project, found.track)
    const key = `${projectId}:track:${trackId}`
    const spans = (found.track.clips || []).map((clip) => ({
      id: clip.id,
      name: clip.name,
      start: Number(clip.start) || 0,
      end: Number(clip.end) || 0,
    }))
    if (refresh || !mockMidiNotes[key]) {
      mockMidiNotes[key] = spans.length
        ? spans.flatMap((span, index) =>
            buildMockMidiNotes(Math.max(0.3, span.end - span.start))
              .slice(0, 4)
              .map((note, noteIndex) => ({
                ...note,
                id: `mock_track_${index}_${noteIndex}`,
                start: Math.round((span.start + note.start) * 1000) / 1000,
                end: Math.round((span.start + note.end) * 1000) / 1000,
              })),
          )
        : []
    }
    const notes = mockMidiNotes[key] || []
    return {
      ok: true,
      scope: 'track',
      track_id: trackId,
      duration,
      notes: notes.map((note) => ({ ...note })),
      analysis: { clips: [], empty_track: spans.length === 0 },
      meta: (found.track.metadata?.midi as Record<string, unknown>) || {},
      cached: !refresh,
      midi_ready: true,
      clip_spans: spans,
    }
  },
  saveEditorTrackMidi(
    projectId: string,
    trackId: string,
    notes: EditorMidiNote[],
  ): EditorClipMidiSaveResult {
    const found = findMockMidiTrack(projectId, trackId)
    if (!found) return { ok: false, error: '工程或音轨不存在' }
    const key = `${projectId}:track:${trackId}`
    mockMidiNotes[key] = notes.map((note) => ({ ...note }))
    found.track.metadata = {
      ...(found.track.metadata || {}),
      midi: { scope: 'track', note_count: notes.length, updated_at: now() },
    }
    found.project.updated_at = now()
    persistMockEditorState()
    return {
      ok: true,
      scope: 'track',
      track_id: trackId,
      notes: mockMidiNotes[key],
      meta: found.track.metadata.midi as Record<string, unknown>,
      project: cloneProject(found.project),
    }
  },
  applyEditorTrackMidi(
    projectId: string,
    trackId: string,
    notes?: EditorMidiNote[],
  ): EditorClipMidiApplyResult {
    const found = findMockMidiTrack(projectId, trackId)
    if (!found) return { ok: false, error: '工程或音轨不存在' }
    const clips = found.track.clips || []
    if (!clips.length) {
      return { ok: false, error: '音轨上没有可用片段：先把音频导入该轨再应用 MIDI' }
    }
    const key = `${projectId}:track:${trackId}`
    const applied = notes?.length ? notes : mockMidiNotes[key] || []
    if (!applied.length) return { ok: false, error: '没有 MIDI 音符可以应用' }
    mockMidiNotes[key] = applied.map((note) => ({ ...note }))
    const touched = clips.filter((clip) =>
      applied.some((note) => note.end > clip.start && note.start < clip.end),
    )
    if (!touched.length) return { ok: false, error: '没有音符落在任何片段上' }
    for (const clip of touched) {
      clip.metadata = {
        ...(clip.metadata || {}),
        midi: { note_count: applied.length, applied_notes: applied.length, applied_at: now() },
      }
      if (!clip.name.includes('MIDI')) clip.name = `${clip.name} · MIDI`
    }
    found.track.metadata = {
      ...(found.track.metadata || {}),
      midi: {
        scope: 'track',
        note_count: applied.length,
        applied_notes: applied.length,
        applied_at: now(),
      },
    }
    found.project.updated_at = now()
    persistMockEditorState()
    return {
      ok: true,
      scope: 'track',
      track_id: trackId,
      report: { applied_notes: applied.length, applied_seconds: 0.5, clips: [] },
      project: cloneProject(found.project),
      clips: touched.map((clip) => ({ ...clip })),
    }
  },
  previewEditorTrackMidi(
    _projectId: string,
    _trackId: string,
    _notes?: EditorMidiNote[],
  ): EditorClipMidiApplyResult {
    return { ok: false, error: '浏览器 mock 没有 MIDI 音高重绘：请用桌面版试听' }
  },
  getEditorMidiSession(projectId: string, trackId: string): EditorMidiSessionResult {
    const found = findMockMidiTrack(projectId, trackId)
    if (!found) return { ok: false, error: '工程或音轨不存在' }
    const key = `${projectId}:${trackId}`
    const duration = Math.max(60, mockTrackDuration(found.project, found.track))
    if (!mockMidiSessions[key]) {
      const legacy = mockMidiNotes[`${projectId}:track:${trackId}`] || []
      mockMidiSessions[key] = {
        version: 1,
        tempo: 120,
        time_signature: [4, 4],
        parts: [
          {
            id: 'part_1',
            name: found.track.name || '旋律',
            instrument: 0,
            drum: false,
            channel: 0,
            volume: 1,
            pan: 0,
            mute: false,
            solo: false,
            color: '#5ec2ff',
            notes: legacy.map((note, index) => ({
              id: note.id || `cn_${index}`,
              start: note.start,
              end: note.end,
              pitch: Math.round(note.pitch),
              velocity: 100,
            })),
          },
        ],
      }
    }
    const session = mockMidiSessions[key]!
    const spans = (found.track.clips || []).map((clip) => ({
      id: clip.id,
      name: clip.name,
      start: Number(clip.start) || 0,
      end: Number(clip.end) || 0,
    }))
    return {
      ok: true,
      track_id: trackId,
      track_name: found.track.name || '',
      duration,
      session: { ...session, parts: session.parts.map((part) => ({ ...part, notes: part.notes.map((n) => ({ ...n })) })) },
      instruments: [],
      families: [],
      drums: mockDrumKit,
      clip_spans: spans,
      has_audio: spans.length > 0,
      midi_ready: true,
    }
  },
  saveEditorMidiSession(
    projectId: string,
    trackId: string,
    session: EditorMidiSession,
  ): EditorMidiSessionResult {
    const found = findMockMidiTrack(projectId, trackId)
    if (!found) return { ok: false, error: '工程或音轨不存在' }
    mockMidiSessions[`${projectId}:${trackId}`] = session
    const noteCount = session.parts.reduce((total, part) => total + part.notes.length, 0)
    found.track.metadata = {
      ...(found.track.metadata || {}),
      midi_compose: {
        tempo: session.tempo,
        time_signature: session.time_signature,
        parts: session.parts.length,
        note_count: noteCount,
        updated_at: now(),
      },
    }
    found.project.updated_at = now()
    persistMockEditorState()
    return {
      ok: true,
      track_id: trackId,
      session,
      summary: { note_count: noteCount },
      project: cloneProject(found.project),
    }
  },
  renderEditorMidiSession(
    projectId: string,
    trackId: string,
    session: EditorMidiSession,
    options?: EditorMidiRenderOptions,
  ): EditorMidiSessionResult {
    const found = findMockMidiTrack(projectId, trackId)
    if (!found) return { ok: false, error: '工程或音轨不存在' }
    const audible = session.parts.filter((part) => part.notes.length > 0)
    if (!audible.length) return { ok: false, error: '没有可渲染的音符' }
    mockMidiSessions[`${projectId}:${trackId}`] = session
    const mode = options?.mode === 'mix' ? 'mix' : 'tracks'
    const duration = Math.max(
      0.1,
      ...audible.flatMap((part) => part.notes.map((note) => note.end)),
    )
    const renderedClips: EditorClip[] = []
    if (mode === 'mix') {
      const clip = {
        ...(found.track.clips[0] || {}),
        id: `clp_midi_${Date.now().toString(36)}`,
        name: `MIDI · ${found.track.name || '编曲'}`,
        start: 0,
        end: duration,
        offset: 0,
        volume: 1,
        mute: false,
        file: '',
        effects: [],
        locked: false,
        fade_in: 0,
        fade_out: 0,
        metadata: { midi_render: { source_track: trackId, mode: 'mix', rendered_at: now() } },
      } as EditorClip
      found.track.clips = [clip]
      renderedClips.push(clip)
    } else {
      found.project.tracks = found.project.tracks.filter(
        (track) => (track.metadata || {}).midi_render_source !== trackId,
      )
      for (const part of audible) {
        const first = Math.min(...part.notes.map((note) => note.start))
        const last = Math.max(...part.notes.map((note) => note.end))
        const clip = {
          id: `clp_midi_${Date.now().toString(36)}${part.id}`,
          name: `MIDI · ${part.name}`,
          start: first,
          end: last,
          offset: 0,
          volume: 1,
          mute: false,
          file: '',
          effects: [],
          locked: false,
          fade_in: 0,
          fade_out: 0,
          metadata: { midi_render: { source_track: trackId, mode: 'part', part_id: part.id } },
        } as EditorClip
        found.project.tracks.push({
          id: `trk_midi_${part.id}_${Date.now().toString(36)}`,
          name: `MIDI · ${part.name}`,
          type: 'audio',
          clips: [clip],
          effects: [],
          locked: false,
          mute: false,
          volume: part.volume,
          metadata: { midi_render_source: trackId, midi_part: part.id, midi_program: part.instrument },
        })
        renderedClips.push(clip)
      }
    }
    found.project.updated_at = now()
    persistMockEditorState()
    return {
      ok: true,
      mode,
      track_id: trackId,
      clips: renderedClips,
      report: { mode, parts: audible.length, clips: renderedClips.length },
      project: cloneProject(found.project),
    }
  },
  startEditorMidiRender(
    projectId: string,
    trackId: string,
    session: EditorMidiSession,
    options?: EditorMidiRenderOptions,
  ): EditorMidiRenderJob {
    const result = mock.renderEditorMidiSession(projectId, trackId, session, options)
    const jobId = `mrender_mock_${Date.now().toString(36)}`
    mockMidiRenderJobs[jobId] = {
      ok: true,
      job_id: jobId,
      status: result.ok ? 'done' : 'error',
      progress: result.ok ? 100 : 0,
      message: result.ok ? '渲染完成' : String(result.error || '渲染失败'),
      error: result.error || null,
      result,
    }
    return { ok: true, job_id: jobId, status: 'queued', progress: 0, message: '等待开始' }
  },
  editorMidiRenderStatus(jobId: string): EditorMidiRenderJob {
    return mockMidiRenderJobs[jobId] || {
      ok: false,
      error: '渲染任务不存在或已过期',
    }
  },
  previewEditorMidiSession(
    projectId: string,
    trackId: string,
    session: EditorMidiSession,
  ): EditorMidiSessionResult {
    const found = findMockMidiTrack(projectId, trackId)
    if (!found) return { ok: false, error: '工程或音轨不存在' }
    const count = session.parts.reduce((total, part) => total + part.notes.length, 0)
    if (!count) return { ok: false, error: '没有可试听的音符' }
    return {
      ok: false,
      error: '浏览器 mock 没有 MIDI 合成器：请用桌面版试听或渲染',
      track_id: trackId,
    }
  },
  exportEditorMidiFile(
    projectId: string,
    trackId: string,
    session: EditorMidiSession,
  ): EditorMidiSessionResult {
    const found = findMockMidiTrack(projectId, trackId)
    if (!found) return { ok: false, error: '工程或音轨不存在' }
    mockMidiSessions[`${projectId}:${trackId}`] = session
    persistMockEditorState()
    return {
      ok: true,
      track_id: trackId,
      path: `mock/${trackId}.mid`,
      bytes: 128 + session.parts.reduce((total, part) => total + part.notes.length * 8, 0),
    }
  },
  importEditorMidiFile(_projectId: string, trackId: string): EditorMidiSessionResult {
    return {
      ok: false,
      cancelled: true,
      track_id: trackId,
      error: '浏览器 mock 不支持导入本地 MIDI 文件',
    }
  },
  importEditorMidiTracks(): EditorMidiImportResult {
    return { ok: false, cancelled: true, error: '浏览器 mock 不支持导入本地 MIDI 文件' }
  },
}

const mockProgress: Record<string, number> = {}
const mockJobs: Record<string, HubJob> = {}
