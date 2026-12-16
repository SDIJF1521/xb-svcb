// 与后端 (app/) 应用层返回结构对应的类型定义

export type JobStatus = 'queue' | 'running' | 'done' | 'failed'
export type StepStatus = 'wait' | 'active' | 'done' | 'failed'

export interface ToolStatus {
  key: string
  name: string
  desc: string
  version: string
  status: string
  ok: boolean
  required?: boolean
  role?: 'core' | 'engine' | 'optional'
}

export type InferenceDeviceBackend = 'auto' | 'cuda' | 'rocm' | 'directml' | 'cpu'

export interface InferenceDeviceOption {
  value: InferenceDeviceBackend
  label: string
  backend: InferenceDeviceBackend
  name?: string
  frameworks: string[]
}

export interface InferenceDeviceRuntime {
  ok: boolean
  torch_version: string
  backends: InferenceDeviceBackend[]
  devices: { backend: InferenceDeviceBackend; name: string; index: number }[]
  preferred: InferenceDeviceBackend
  error?: string
}

export interface InferenceDeviceCapabilities {
  preferred: InferenceDeviceBackend
  options: InferenceDeviceOption[]
  frameworks: Record<string, InferenceDeviceRuntime>
}

export interface ThemeMediaPickResult {
  ok: boolean
  cancelled?: boolean
  error?: string
  path?: string
  kind?: 'image' | 'video'
  mime?: string
  name?: string
  converted?: boolean
}

export interface SystemStatus {
  ready: boolean
  tools: ToolStatus[]
  inference_devices?: InferenceDeviceCapabilities
  selected_components?: string[]
  selected_conversion_engines?: string[]
}

export type EngineComponentKind = 'conversion' | 'separation' | 'enhancement'
export type EngineComponentState = 'installed' | 'disabled' | 'missing' | 'not_installed'

export interface EngineRuntimeGroup {
  path: string
  components: string[]
  unmanaged_users: string[]
  size_bytes: number
  shared: boolean
}

export interface EngineComponentStatus {
  id: string
  kind: EngineComponentKind
  name: string
  description: string
  framework?: string | null
  ui_key?: string
  installed: boolean
  payload_present?: boolean
  selected: boolean
  state: EngineComponentState
  env_shared: boolean
  shared_with: string[]
  runtime_groups: EngineRuntimeGroup[]
}

export interface EngineManagerJobResult {
  component: string
  action: 'install' | 'uninstall' | 'reconcile'
  ok: boolean
  message: string
  log_path?: string
  removed?: unknown[]
  kept?: unknown[]
}

export interface EngineManagerJob {
  id: string
  status: 'running' | 'done' | 'failed'
  phase: string
  message: string
  percent: number
  current: string
  started_at: number
  finished_at: number | null
  error: string
  log_path: string
  results: EngineManagerJobResult[]
  selected: string[]
  install: string[]
  disable: string[]
}

export interface EngineManagerStatus {
  layout: string
  stack?: string
  package_repository?: string
  components: EngineComponentStatus[]
  runtime_groups: EngineRuntimeGroup[]
  selected: string[]
  job: EngineManagerJob | null
  error?: string
}

export type HttpApiScope = 'local' | 'lan'

export interface HttpApiKey {
  id: string
  name: string
  secret: string
  enabled: boolean
  expires_at?: string | null
  created_at: string
  expired?: boolean
}

export interface HttpApiKeyResult {
  ok: boolean
  key?: HttpApiKey
  items?: HttpApiKey[]
  error?: string
}

export interface HttpApiStatus {
  running: boolean
  scope: HttpApiScope
  host: string
  port: number
  domain: string
  domain_url: string
  api_key: string
  api_keys: HttpApiKey[]
  base_urls: string[]
  docs_url: string
  redoc_url: string
  last_error?: string
  ok?: boolean
  message?: string
  error?: string
}

export interface HttpApiTestResult {
  ok: boolean
  latency_ms?: number
  model_count?: number
  message?: string
  error?: string
}

export interface DataStorageStatus {
  data_dir: string
  used_bytes: number
  used: string
  free_bytes: number
  free: string
  total_bytes?: number
  total?: string
  pointer_file?: string
  pointer_files?: string[]
}

export interface DataMigrationResult extends DataStorageStatus {
  ok: boolean
  error?: string
  message?: string
  restart_required?: boolean
  old_data_dir?: string
}

export interface DataDirSwitchResult extends DataStorageStatus {
  ok: boolean
  error?: string
  message?: string
  restart_required?: boolean
}

export type DataMigrationStatusName = 'idle' | 'running' | 'done' | 'failed'

export interface DataMigrationProgress {
  status: DataMigrationStatusName
  phase: string
  message: string
  target_dir?: string
  copied_bytes: number
  copied: string
  total_bytes: number
  total: string
  percent: number
  error?: string
  result?: DataMigrationResult
}

export interface DataMigrationStartResult extends DataMigrationProgress {
  ok: boolean
  started?: boolean
}

export interface ModelFileDTO {
  name: string
  path: string
}

export interface ModelDTO {
  id: string
  name: string
  type: string
  sample_rate: string
  size: string
  imported_at: string
  main_model: ModelFileDTO
  main_config: ModelFileDTO
  diffusion_model?: ModelFileDTO | null
  diffusion_config?: ModelFileDTO | null
  /** 模型框架：so-vits-svc / rvc / …（缺省 so-vits-svc）。 */
  framework?: string
  /** RVC 检索特征文件（.index），可选。 */
  index_file?: ModelFileDTO | null
  /** 模型配置中可选的说话人名称或 ID。 */
  speakers?: string[]
  favorite?: boolean
  tags?: string[]
  metadata?: Record<string, unknown>
}

export interface ModelInspectIssue {
  key: string
  level: 'error' | 'warn' | string
  message: string
}

export interface ModelInspectResult {
  ok: boolean
  error?: string
  model?: ModelDTO
  issues: ModelInspectIssue[]
  fixed?: string[]
}

export interface ModelFrameworkSummary {
  id: string
  name: string
  count: number
  size_bytes: number
  size: string
  default_model_id?: string | null
  default_model_name?: string
  supported: boolean
}

export interface ModelLibraryOverview {
  total: number
  total_size_bytes: number
  total_size: string
  default_model_id?: string | null
  frameworks: ModelFrameworkSummary[]
}

export interface ImportModelPayload {
  name?: string
  /** 模型框架：so-vits-svc（默认）/ rvc / seed-vc / ddsp-svc。 */
  framework?: string
  main_model: string
  /** so-vits 必填；RVC 不需要。 */
  main_config?: string
  diffusion_model?: string | null
  diffusion_config?: string | null
  /** RVC 检索特征文件（.index），可选。 */
  index_file?: string | null
}

export interface PipelineStep {
  key: string
  label: string
  status: StepStatus
}

export type CreateWorkflow =
  | 'auto_mix'
  | 'auto_vocal_merge'
  | 'manual_vocal_merge'
  | 'auto_then_editor'
  | 'full_manual_editor'
  | 'realtime_cover'
  | 'ai_enhancement'
  | 'audio_editor'

export type VocalEnhancementLevel = 'basic' | 'advanced'

export interface VocalEnhancementOptions {
  enabled: boolean
  level: VocalEnhancementLevel
  /** 增强推理设备。 */
  device?: string
  /** 自然修音强度（0~1），保留颤音与滑音。 */
  pitch_correction: number
  /** AI 对齐强度（0~1），参考原唱校正局部抢拍与拖拍。 */
  timing_alignment: number
  /** AI 角色共振峰强度（0~1）。 */
  timbre_focus: number
  /** AI EQ 自适应宽带校正强度（0~1）。 */
  ai_eq: number
  /** AI Compressor 自适应动态控制强度（0~1）。 */
  ai_compressor: number
  /** AI Exciter 高频谐波增强强度（0~1）。 */
  ai_exciter: number
  /** Stereo 单声道兼容立体声宽度（0~1）。 */
  stereo_width: number
  /** AI 响度包络恢复强度（0~1），只校正局部响度起伏。 */
  loudness_envelope: number
}

export interface InferenceParams {
  pitch?: number
  f0_method?: string
  index_rate?: number
  rms_mix?: number
  uvr_model?: string
  preprocess_enabled?: boolean
  preprocess_engine?: 'uvr' | 'pymss'
  pymss_model?: string
  harmony_removal_enabled?: boolean
  harmony_model?: string
  diffusion_ratio?: number
  device?: string
  /** RVC：清辅音/呼吸保护 (0~0.5)。 */
  protect?: number
  /** RVC：F0 中值滤波半径 (0~7)。 */
  filter_radius?: number
  /** RVC：模型版本 v1 / v2 / v3（v3 沿用 v2 网络结构）。 */
  rvc_version?: string
  /** RVC：性别因子/声线粗细（-2~2 半音，只改变音色不改变音高，与 RVC 实时变声器一致）。 */
  rvc_formant?: number
  /** SeedVC：本次推理的目标音色参考音频。 */
  reference_audio?: string
  /** DDSP-SVC：Rectified Flow 采样步数。 */
  ddsp_infer_steps?: number
  /** DDSP-SVC：共振峰偏移（-2~2 半音，仅 pitch augmentation 模型有效）。 */
  ddsp_formant_shift?: number
  /** So-VITS / DDSP-SVC：目标说话人名称或 id。 */
  speaker?: string
  /** 高音保护：超出模型可靠音域时降调翻唱，再升回原调并补偿响度。 */
  auto_high_pitch_guard?: boolean
  /** 高音保护重试轮次。 */
  high_pitch_guard_rounds?: number
  /** F0 过滤阈值（0~1）。 */
  f0_filter_threshold?: number
  /** 是否启用全参数手动调整；关闭时使用软件默认值。 */
  manual_params_enabled?: boolean
}

export interface WorkDTO {
  id: string
  title: string
  model: string
  model_id: string
  status: JobStatus
  progress: number
  duration: string
  format: string
  size: string
  created_at: string
  time: string
  source_path?: string | null
  output_path?: string | null
  output?: string | null
  instrumental_path?: string | null
  vocals_path?: string | null
  error?: string | null
  log_path?: string | null
  params?: InferenceParams
  steps: PipelineStep[]
  mode?: 'single' | 'multi' | 'workflow'
  workflow?: CreateWorkflow
  vocal_enhancement?: VocalEnhancementOptions
  preprocess?: PreprocessOptions
  segments?: BlendSegment[]
  queue_position?: number
  history?: InferenceHistoryItem[]
}

export type WorkAudioExportFormat = 'wav' | 'mp3' | 'flac' | 'm4a'

export interface InferenceHistoryItem {
  work_id?: string
  title?: string
  model?: string
  workflow?: CreateWorkflow | string
  status: JobStatus | string
  progress?: number
  output_path?: string | null
  error?: string | null
  finished_at: string
}

export interface InferenceQueueStatus {
  running: boolean
  pending: string[]
  size: number
}

export interface InferencePreset {
  id: string
  name: string
  params: InferenceParams
  updated_at: string
}

/** 多模型混合：某一句歌词指派给一个或多个模型的时间区间。 */
export interface BlendSegment {
  start: number
  end: number
  /** 兼容字段：单模型时的主模型 id（取 model_ids 首个）。 */
  model_id: string
  /** 合唱：参与同唱该句的模型 id 列表（>1 即多模型合唱）。 */
  model_ids?: string[]
}

/** 多模型混合：参与本次翻唱的模型及其各自参数。 */
export interface BlendModel {
  model_id: string
  params: InferenceParams
}

/** 自定义工作流：画布节点类型。 */
export type WorkflowNodeType =
  | 'input'
  | 'separate'
  | 'dereverb'
  | 'repair'
  | 'convert'
  | 'blend'
  | 'enhance'
  | 'mix'
  | 'merge'
  | 'concat'
  | 'effect'
  | 'vst3'
  | 'trim'
  | 'fade'
  | 'pitch'
  | 'stretch'
  | 'normalize'
  | 'output'

/** 自定义工作流：画布节点。 */
export interface WorkflowNode {
  id: string
  type: WorkflowNodeType
  x: number
  y: number
  /** 节点参数（按类型不同，见后端 workflow_graph.NODE_TYPES）。 */
  params: Record<string, any>
}

/** 自定义工作流：画布连线。 */
export interface WorkflowEdge {
  id: string
  from: { node: string; port: string }
  to: { node: string; port: string }
}

/** 自定义工作流：完整节点图。 */
export interface WorkflowGraph {
  id: string
  name: string
  updated_at: string
  nodes: WorkflowNode[]
  edges: WorkflowEdge[]
}

/** 工作流来源信息：区分「从商城下载」与「上传到商城」。 */
export interface WorkflowSource {
  origin?: 'downloaded' | 'uploaded' | ''
  repo_id?: string
  version?: string
  uploaded_at?: string
  author?: string
  lineage_id?: string
  /** 远端清单里的名称（用于判断用户是否改过本地名称）。 */
  remote_name?: string
}

/** 已保存的自定义工作流（后端持久化记录）。 */
export interface CoverWorkflow {
  id: string
  name: string
  updated_at: string
  nodes: WorkflowNode[]
  edges: WorkflowEdge[]
  /** 商城来源信息（普通本地工作流没有该字段）。 */
  source?: WorkflowSource
}

/** 工作流文件导出结果。 */
export interface WorkflowFileExportResult {
  ok: boolean
  path?: string
  cancelled?: boolean
  error?: string
}

/** 工作流文件导入结果（成功时带可载入画布的 graph）。 */
export interface WorkflowFileImportResult {
  ok: boolean
  path?: string
  cancelled?: boolean
  error?: string
  graph?: WorkflowGraph
}

export interface CreateWorkPayload {
  title?: string
  model_id?: string
  source_path?: string | null
  params?: InferenceParams
  /** 翻唱前期人声分离；默认启用 UVR，可切换 PyMSS 或关闭。 */
  preprocess?: PreprocessOptions
  workflow?: CreateWorkflow
  /** 模型推理后的可选 AI 美声/歌声增强流程。 */
  vocal_enhancement?: VocalEnhancementOptions
  /** 翻唱模式：single=单模型（默认）；multi=多模型混合；workflow=自定义工作流。 */
  mode?: 'single' | 'multi' | 'workflow'
  /** 多模型混合时参与的模型与参数。 */
  models?: BlendModel[]
  /** 多模型混合时每句歌词的模型指派。 */
  segments?: BlendSegment[]
  /** 自定义工作流：画布节点图。 */
  workflow_graph?: WorkflowGraph
  /** 独立 AI 增强：待处理的已完成翻唱作品 ID。 */
  target_work_id?: string
  /** 独立 AI 增强：与翻唱作品对应的原始歌曲路径。 */
  original_audio_path?: string
  /** 独立 AI 增强：用户直接导入的待增强翻唱音频。 */
  target_audio_path?: string
}

export interface PreprocessOptions {
  enabled: boolean
  engine: 'uvr' | 'pymss'
  pymss_model?: string
  harmony_removal_enabled?: boolean
  harmony_model?: string
}

export type PymssPurpose = 'vocal_separation' | 'dereverb' | 'harmony_removal'

export interface PymssModel {
  name: string
  architecture?: string
  supported?: boolean
  category?: string
  primary_category?: string
  primary_category_label?: string
  secondary_category?: string
  secondary_category_label?: string
  category_label?: string
  purpose?: PymssPurpose | ''
  purpose_label?: string
  target_stem?: string
  /** catalog 目标音轨拆分结果（如 instrumental/vocals → [instrumental, vocals]）。 */
  target_stems?: string[]
  /** 模型 yaml 声明的输出音轨（如 vocals / instrumental / male / female）。 */
  stems?: string[]
  /** 主输出音轨（catalog target_stem 或声明顺序第一路）。 */
  primary_stem?: string
  size_bytes?: number
  downloaded?: boolean
}

export interface PymssStatus {
  ok: boolean
  environment: boolean
  model: string
  status: string
  version?: string | null
}

export interface PymssDownloadJob {
  key: string
  model: string
  status: 'running' | 'done' | 'failed' | 'idle'
  pct: number
  message?: string
  error?: string | null
  result?: { ok?: boolean; model?: string; error?: string }
}

export interface CreateBatchWorkPayload extends CreateWorkPayload {
  source_paths: string[]
}

export type RealtimeCoverState =
  | 'preparing'
  | 'buffering'
  | 'ready'
  | 'live'
  | 'done'
  | 'failed'
  | 'stopped'
  | 'missing'

export interface RealtimeCoverPayload {
  source_path?: string
  input_mode?: 'file' | 'system'
  title?: string
  mode: 'single'
  model_id?: string
  params?: InferenceParams
  chunk_seconds: number
  buffer_seconds: number
  vocal_gain_db: number
  instrumental_gain_db: number
  input_device?: string
  accompaniment_device?: string
  output_device?: string
  sample_rate?: number
  vocal_mode?: 'separate' | 'direct'
  separator_engine?: 'uvr' | 'pymss'
  pymss_model?: string
  uvr_model?: string
  prebuffer_blocks?: number
  latency_mode?: 'live' | 'quality'
}

export interface SystemAudioDevice {
  id: string
  name: string
  kind: 'input' | 'output'
  loopback?: boolean
  system_mix?: boolean
  virtual_capture?: boolean
}

export interface RealtimeCoverStatus {
  id: string
  status: RealtimeCoverState
  message?: string
  error?: string | null
  duration?: number
  chunk_seconds?: number
  buffer_seconds?: number
  prebuffer_blocks?: number
  vocal_mode?: 'separate' | 'direct'
  separator_engine?: 'uvr' | 'pymss' | 'none'
  separator_model?: string
  separator_device?: string
  latency_mode?: 'live' | 'quality'
  latency_ms?: number
  block_ms?: number | null
  infer_ms?: number | null
  dropped_seconds?: number
  ready_seconds?: number
  processed_seconds?: number
  realtime_factor?: number | null
  input_silent?: boolean
  ready_chunks?: number
  total_chunks?: number
  mode?: 'single'
  input_mode?: 'file' | 'system'
  output_path?: string | null
  work_id?: string | null
}

export interface RealtimeCoverChunk {
  ok: boolean
  pending?: boolean
  error?: string
  index?: number
  start?: number
  end?: number
  duration?: number
  model_ids?: string[]
  audio?: string
}

// ---- 音乐资源获取（妖狐 API）----

/** 可选曲库（网易云 / QQ音乐 / 酷我音乐 …）。 */
export interface MusicSource {
  id: string
  name: string
  /** 是否支持配置会员 Cookie（仅 QQ音乐）。 */
  cookie: boolean
}

/** 搜索结果中的单条歌曲索引项。 */
export interface MusicSearchItem {
  n: number
  name: string
  singer: string
  album: string
  /** 收费标记，如「[收费]」（仅部分曲库返回）。 */
  pay?: string
  /** 酷我返回的歌曲 RID，用于标识搜索结果；歌词按同一次搜索的 query+n 获取。 */
  rid?: string
  subtitle?: string
}

export interface MusicSearchResult {
  ok: boolean
  error?: string
  keyword?: string
  source?: string
  songs?: MusicSearchItem[]
}

/** 单曲详情（含播放与下载地址）。 */
export interface MusicSongDetail {
  name: string
  singer: string
  album: string
  title: string
  picture: string
  url: string
  musicurl: string
  vipmusicurl?: string
  /** 酷我 vipmusic 返回的实际音频格式。 */
  format?: string
  /** 酷我 vipmusic 返回的音质描述。 */
  quality?: string
  /** 酷我歌曲 RID。 */
  rid?: string
  lrc: string
}

export interface MusicSongResult {
  ok: boolean
  error?: string
  song?: MusicSongDetail
}

/** 下载结果。 */
export interface MusicDownloadResult {
  ok: boolean
  error?: string
  path?: string
  name?: string
  size?: string
}

/** 在线试听结果（酷我返回 data URI，其它曲库返回直链）。 */
export interface MusicPreviewResult {
  ok: boolean
  error?: string
  src?: string
}

/**
 * 播放器直通音频流信息。
 *
 * `url` 指向本机回环音频服务（支持 Range 与跨域），因此可以完整播放、
 * 拖动进度，并让 Web Audio 读取同一路音频。`lossless` 表示原始文件为
 * 无损格式；`sample_rate` / `bit_depth` / `channels` 用于界面展示。
 */
export interface AudioStreamInfo {
  ok: boolean
  error?: string
  url?: string
  format?: string
  codec?: string
  sample_rate?: number
  channels?: number
  bit_depth?: number
  duration?: number
  size?: number
  lossless?: boolean
  quality?: string
  /** 后端无法代理而直接返回上游地址时为 true（不保证可跨域处理）。 */
  direct?: boolean
}


/** 已下载到本地的歌曲。 */
export interface DownloadedMusic {
  name: string
  path: string
  size: string
}

/** 一句带时间轴的歌词（time 为秒）。 */
export interface LyricLine {
  time: number
  text: string
}

export interface LyricsResult {
  ok: boolean
  error?: string
  lines?: LyricLine[]
  name?: string
  singer?: string
}

export interface LyricsFileResult {
  ok: boolean
  cancelled?: boolean
  error?: string
  path?: string
  name?: string
  text?: string
}

// ---- 模型站（ModelScope 魔搭社区）----

/** 校验 ModelScope 访问令牌的结果。 */
export interface HubTokenResult {
  ok: boolean
  error?: string
  username?: string
  email?: string
}

/** 模型架构标签（so-vits-svc / rvc …）。 */
export interface ModelFramework {
  id: string
  name: string
}

export interface PluginStatus {
  enabled: boolean
  market_url: string
  /** 内置默认商城地址（设置留空时使用）。 */
  market_default?: string
  /** 当前商城地址是否由用户自定义。 */
  market_custom?: boolean
  /** 自定义代理前缀 / 内置镜像（仅展示用）。 */
  mirrors?: string[]
  development_dir: string
  environment_dir: string
  security: string
  ok?: boolean
  error?: string
}

export interface PluginField {
  id: string
  label?: string
  type: 'text' | 'number' | 'select' | 'switch' | 'textarea'
  default?: string | number | boolean
  options?: { label: string; value: string | number }[]
  placeholder?: string
  help?: string
}

export interface PluginPage {
  id: string
  title: string
  description?: string
  fields: PluginField[]
  actions?: string[]
}

export interface PluginFrontend {
  entry?: string
}

export interface PluginAction {
  id: string
  label: string
  type: 'message' | 'create_work' | 'python'
  message?: string
}

export interface PluginInfo {
  id: string
  name: string
  version: string
  description: string
  author: string
  runtime: 'frontend' | 'python' | 'hybrid'
  frontend?: PluginFrontend
  permissions: string[]
  pages: PluginPage[]
  actions: PluginAction[]
  enabled: boolean
  installed: boolean
  runtime_status?: {
    ready: boolean
    error: string
    managed?: boolean
    mode?: 'none' | 'isolated' | 'bundled'
    path?: string
    python?: string
    python_version?: string
  }
  last_error?: string
  path: string
}

export interface PluginMarketTag {
  label: string
  color?: string
}

export interface PluginMarketItem {
  id: string
  module_name?: string
  project_link?: string
  name: string
  version: string
  description: string
  author: string
  bundle_url?: string
  homepage?: string
  tags?: PluginMarketTag[]
  is_official?: boolean
}

export interface PluginMarketResult {
  ok: boolean
  items: PluginMarketItem[]
  /** 归一化后的条目总数（= items.length，分页在界面完成）。 */
  total?: number
  /** 实际拉取成功的那条地址（直连或镜像）。 */
  source_url?: string
  /** 是否走了镜像（直连被污染时自动回退）。 */
  mirrored?: boolean
  /** 每个候选地址的失败原因（排查 DNS 污染用）。 */
  attempts?: { url: string; error: string }[]
  error?: string
}

export interface PluginInstallResult {
  ok: boolean
  plugin?: PluginInfo
  message?: string
  error?: string
}

/** 启动商城插件后台下载：立即返回任务 key（进度走传输中心 / 任务列表）。 */
export interface PluginInstallStartResult {
  ok: boolean
  key?: string
  error?: string
  /** 同一插件包已经在安装中（连点 / 重复触发时复用原任务）。 */
  already?: boolean
}

export interface PluginActionResult {
  ok: boolean
  type?: 'message' | 'create_work'
  message?: string
  payload?: CreateWorkPayload
  error?: string
}

export interface PluginFrontendDocumentResult {
  ok: boolean
  entry?: string
  html?: string
  error?: string
}

export interface PluginFrontendAssetResult {
  ok: boolean
  name?: string
  mime?: string
  data?: string
  error?: string
}

export interface HubModelAsset {
  path: string
  name: string
  kind: 'image' | 'audio' | string
  mime?: string
}

export interface HubModelDependency {
  id: string
  name: string
  required: boolean
  kind: string
  present?: boolean
  ok: boolean
  message: string
}

export interface HubModelVersion {
  version: string
  uploaded_at?: string
  repo_id?: string
  current?: boolean
}

export interface HubModelUpdateInfo {
  installed: boolean
  /** 是否通过本地主模型 SHA-256 与远端文件摘要匹配（来源元数据缺失时使用）。 */
  installed_by_hash?: boolean
  available: boolean
  model_id?: string
  model_name?: string
  installed_version?: string
  latest_version?: string
  installed_models?: {
    model_id: string
    model_name: string
    installed_version: string
    installed_at: string
    source_uploaded_at?: string
    /** repo：来源仓库匹配；sha256：主模型内容哈希匹配。 */
    matched_by?: 'repo' | 'sha256'
  }[]
}

/** 模型站搜索到的一个（经清单校验、确为本软件上传的）模型。 */
export interface HubModelItem {
  repo_id: string
  name: string
  type: string
  /** 模型架构 id，如 so-vits-svc / rvc。 */
  framework: string
  /** 模型架构显示名。 */
  framework_label: string
  sample_rate: string
  author: string
  has_diffusion: boolean
  url: string
  description?: string
  tags?: string[]
  version?: string
  uploaded_at?: string
  screenshots?: HubModelAsset[]
  preview_audio?: HubModelAsset | null
  dependency_ok?: boolean
  dependencies?: HubModelDependency[]
  versions?: HubModelVersion[]
  update?: HubModelUpdateInfo
  score?: number
}

export interface HubSearchResult {
  ok: boolean
  error?: string
  items?: HubModelItem[]
  page?: number
  page_size?: number
  /** 服务端返回的总条数（用于分页组件）。 */
  total?: number
  /** 是否还有更多结果（兼容旧调用方；新 UI 以 total 为准）。 */
  has_more?: boolean
}

/** 下载结果：成功时附带导入到本地模型库的模型。 */
export interface HubDownloadResult {
  ok: boolean
  error?: string
  model?: ModelDTO
}

/** 上传结果。 */
export interface HubUploadResult {
  ok: boolean
  error?: string
  url?: string
  repo_id?: string
}

export interface HubUploadOptions {
  version?: string
  description?: string
  tags?: string[]
  preview_audio?: string
  screenshots?: string[]
}

export interface HubModelDetailResult {
  ok: boolean
  error?: string
  item?: HubModelItem
}

export interface HubAssetDataResult {
  ok: boolean
  error?: string
  name?: string
  mime?: string
  data?: string
  url?: string
}

export interface HubModelUpdateItem {
  model_id: string
  model_name: string
  repo_id: string
  installed_version: string
  latest_version: string
  uploaded_at: string
  framework: string
}

export interface HubModelUpdateResult {
  ok: boolean
  error?: string
  items?: HubModelUpdateItem[]
}

/** 上传/下载进度（前端轮询）。 */
export interface HubProgress {
  phase: string
  pct: number
  msg: string
  done: number
  total: number
}

/** 启动后台上传/下载任务的返回。 */
export interface HubStartResult {
  ok: boolean
  error?: string
  /** 任务 key，形如 'dl:<repo_id>' 或 'ul:<model_id>'。 */
  key?: string
  /** 该任务已在进行中（重复触发时）。 */
  already?: boolean
}

/** 后台传输任务（上传/下载）记录，含实时进度。 */
export interface HubJob {
  key: string
  kind: 'upload' | 'download'
  title: string
  status: 'running' | 'done' | 'failed'
  error?: string | null
  result?: {
    model?: ModelDTO
    url?: string
    repo_id?: string
    workflow?: CoverWorkflow
    warnings?: string[]
    pymss_failed?: { name: string; error: string }[]
    /** 插件商城下载完成后回填的插件 ID。 */
    plugin_id?: string
  } | null
  created_at?: string
  pct: number
  msg: string
  phase: string
  /** 插件包下载任务携带的原始地址（用于把任务对回商城条目）。 */
  url?: string
  /**
   * 插件安装阶段：download / prepare / venv / dependencies / verify /
   * environment / done / failed。其它传输任务可能为空。
   */
  stage?: string
  /** 最近一次进度更新时间（epoch 秒），用于识别长时间无响应的任务。 */
  updated_at?: number
}

// ---- 工作流商城（ModelScope 魔搭社区）----

/** 工作流依赖的一个 PyMSS 模型及其本地安装状态。 */
export interface WorkflowHubPymssModel {
  name: string
  purpose?: string
  purpose_label?: string
  architecture?: string
  category_label?: string
  target_stem?: string
  size_bytes?: number
  downloaded: boolean
}

/** 工作流缩略图数据：只有节点位置与连线，不含节点参数。 */
export interface WorkflowPreviewNode {
  id: string
  type: string
  x: number
  y: number
}

export interface WorkflowPreviewGraph {
  nodes: WorkflowPreviewNode[]
  edges: WorkflowEdge[]
}

/** 一份可预览 / 可下载的商城工作流。 */
export interface WorkflowHubItem {
  repo_id: string
  name: string
  description?: string
  author: string
  version: string
  uploaded_at?: string
  tags?: string[]
  url: string
  node_count: number
  edge_count: number
  pymss_models?: WorkflowHubPymssModel[]
  /** 本地「已保存工作流」中是否已有该来源。 */
  downloaded: boolean
  /** repo：来源仓库匹配；graph_hash：工作流图内容哈希匹配。 */
  download_match?: 'repo' | 'graph_hash' | ''
  /** 已下载时对应的本地工作流 ID。 */
  local_workflow_id?: string
  /** 列表缩略图用的轻量节点图（不含节点参数）。 */
  preview_graph?: WorkflowPreviewGraph | null
  /** 详情接口返回的完整节点图。 */
  graph?: WorkflowGraph | null
}

export interface WorkflowHubSearchResult {
  ok: boolean
  error?: string
  items?: WorkflowHubItem[]
  page?: number
  page_size?: number
  /** 服务端返回的总条数（用于分页组件）。 */
  total?: number
  has_more?: boolean
  /** 当前 ModelScope 登录用户名（用于「我上传的」与上传提示）。 */
  viewer?: string
  mine_only?: boolean
}

export interface WorkflowHubDetailResult {
  ok: boolean
  error?: string
  item?: WorkflowHubItem
}

/** 上传工作流到商城时可填写的展示信息。 */
export interface WorkflowHubUploadOptions {
  name?: string
  version?: string
  description?: string
  tags?: string[]
}

export interface WorkflowHubUploadResult {
  ok: boolean
  error?: string
  url?: string
  repo_id?: string
}

/** 工作流下载结果：工作流已保存，并附带 PyMSS 依赖同步结果。 */
export interface WorkflowHubDownloadResult {
  ok: boolean
  error?: string
  repo_id?: string
  workflow?: CoverWorkflow
  pymss_downloaded?: string[]
  pymss_failed?: { name: string; error: string }[]
  warnings?: string[]
}

// ---- 音频编辑器（Audio Editor Lite）----

export type EditorTrackType = 'source' | 'vocal' | 'bgm' | 'ai' | 'effect' | 'audio'
export type EditorClipChannel = 'stereo' | 'left' | 'right'
export type EditorEffectType =
  | 'reverb'
  | 'denoise'
  | 'noise_gate'
  | 'compressor'
  | 'eq'
  | 'delay'
  | 'chorus'
  | 'limiter'
  | 'gain'
  | 'highpass'
  | 'lowpass'
  | 'plugin'

export interface EditorClipEffect {
  id: string
  type: EditorEffectType | string
  name: string
  enabled: boolean
  params: Record<string, unknown>
}

export interface EditorVolumeEnvelopePoint {
  time: number
  volume: number
}

export interface EditorRole {
  id: string
  name: string
  color: string
  effects?: EditorClipEffect[]
  model_id?: string
  pitch?: number
  /** 角色音量倍数（0~2，默认 1）；渲染时先于音轨音量叠加。 */
  volume?: number
  notes?: string
}

export interface EditorTimelineTemplateRole {
  name: string
  color: string
  pitch?: number
  notes?: string
}

export interface EditorTimelineTemplateTrack {
  name: string
  type: EditorTrackType | string
  roleIndex?: number
}

export interface EditorTimelineTemplate {
  id: string
  name: string
  description: string
  roles: EditorTimelineTemplateRole[]
  tracks: EditorTimelineTemplateTrack[]
}

export interface EditorClip {
  id: string
  name: string
  start: number
  end: number
  offset: number
  volume: number
  mute: boolean
  file: string
  effects: EditorClipEffect[]
  locked: boolean
  fade_in: number
  fade_out: number
  channel?: EditorClipChannel
  volume_envelope?: EditorVolumeEnvelopePoint[]
  /** 片段时间拉伸倍率；1 为原速，2 为时长加倍。旧工程缺省为 1。 */
  time_stretch?: number
  metadata: Record<string, unknown>
}

export interface EditorTrack {
  id: string
  name: string
  type: EditorTrackType | string
  clips: EditorClip[]
  effects?: EditorClipEffect[]
  locked?: boolean
  mute?: boolean
  volume?: number
  metadata?: Record<string, unknown>
}

export interface EditorProject {
  id: string
  title: string
  tracks: EditorTrack[]
  roles?: EditorRole[]
  duration: number
  sample_rate: number
  waveform_cache: Record<string, unknown>
  metadata: Record<string, unknown>
  created_at: string
  updated_at: string
}

export interface EditorProjectSummary {
  id: string
  title: string
  duration: number
  tracks: number
  updated_at: string
}

export interface EditorProjectTransferResult {
  ok: boolean
  cancelled?: boolean
  error?: string
  path?: string
  project?: EditorProject
}

/** 编辑器成品归档到「我的作品」的结果。 */
export interface EditorWorkImportResult {
  ok: boolean
  error?: string
  work?: WorkDTO
}

export interface EditorWaveform {
  ok: boolean
  clip_id?: string
  bins?: number
  peaks: number[]
}

export interface EditorAudioCopyResult {
  ok: boolean
  error?: string
  path: string
  clipboard?: boolean
}

export interface EditorClipMergeResult {
  ok: boolean
  error?: string
  project?: EditorProject
  clip?: EditorClip
  merged_clip_ids?: string[]
  path?: string
}

/** MIDI 子编辑器的音符（片段内时间，秒；pitch 为 MIDI 编号，detune 为音分）。 */
export interface EditorMidiNote {
  id: string
  start: number
  end: number
  pitch: number
  detune: number
  /** 音高曲线（OpenUtau 风格滑音/颤音）：t 相对音符起点秒，v 相对音高半音。 */
  curve?: Array<{ t: number; v: number }>
}

export interface EditorMidiClipSpan {
  id: string
  name: string
  start: number
  end: number
}

export interface EditorClipMidi {
  ok: boolean
  error?: string | null
  scope?: 'clip' | 'track'
  clip_id?: string
  track_id?: string
  duration?: number
  notes?: EditorMidiNote[]
  analysis?: Record<string, unknown>
  /** 音频片段原本的音高曲线：[[秒, MIDI 音高], ...]，只含浊音帧。 */
  pitch_curve?: Array<[number, number]>
  meta?: Record<string, unknown>
  cached?: boolean
  midi_ready?: boolean
  clip_spans?: EditorMidiClipSpan[]
}

export interface EditorClipMidiSaveResult {
  ok: boolean
  error?: string | null
  scope?: 'clip' | 'track'
  clip_id?: string
  track_id?: string
  duration?: number
  notes?: EditorMidiNote[]
  meta?: Record<string, unknown>
  project?: EditorProject | null
}

export interface EditorClipMidiApplyResult {
  ok: boolean
  error?: string | null
  scope?: 'clip' | 'track'
  clip_id?: string
  track_id?: string
  report?: {
    applied_notes?: number
    applied_seconds?: number
    skipped?: unknown[]
    clips?: unknown[]
  }
  audio_path?: string
  audio?: string
  project?: EditorProject | null
  clip?: EditorClip | null
  clips?: EditorClip[]
}

/** MIDI 编曲：一个音符（绝对时间，秒；pitch 为 MIDI 编号；velocity 为力度）。 */
export interface EditorMidiComposeNote {
  id: string
  start: number
  end: number
  pitch: number
  velocity: number
}

/** MIDI 编曲：一个声部 = 一件乐器。 */
export interface EditorMidiPart {
  id: string
  name: string
  /** GM program（0~127） */
  instrument: number
  drum: boolean
  channel: number
  volume: number
  pan: number
  mute: boolean
  solo: boolean
  color: string
  notes: EditorMidiComposeNote[]
}

/** MIDI 编曲会话：速度、拍号与多个声部。 */
export interface EditorMidiSession {
  version: number
  tempo: number
  time_signature: number[]
  parts: EditorMidiPart[]
  name?: string
  loop?: boolean
  metronome?: boolean
}

/** 按声部导入 .mid：解析后的一轨音符。 */
export interface EditorMidiImportTrack {
  name: string
  program: number
  drum: boolean
  notes: Array<{ start: number; end: number; pitch: number; velocity: number }>
}

export interface EditorMidiImportResult {
  ok: boolean
  cancelled?: boolean
  error?: string
  tempo?: number
  tracks?: EditorMidiImportTrack[]
}

export interface EditorMidiInstrument {
  program: number
  name_en: string
  name_zh: string
  family: string
  family_zh: string
  family_en: string
}

export interface EditorMidiInstrumentFamily {
  id: string
  name_zh: string
  name_en: string
  programs: number[]
  default_program: number
}

/** 架子鼓鼓件：GM 打击乐里一个音高 = 一件鼓。 */
export interface EditorMidiDrumPiece {
  pitch: number
  name_zh: string
  name_en: string
  group: string
  group_zh: string
  tone?: number
  decay?: number
  noise?: number
  metallic?: number
  choke?: number
}

export interface EditorMidiSessionResult {
  ok: boolean
  error?: string | null
  cancelled?: boolean
  track_id?: string
  track_name?: string
  duration?: number
  session?: EditorMidiSession
  summary?: Record<string, unknown>
  instruments?: EditorMidiInstrument[]
  families?: EditorMidiInstrumentFamily[]
  drums?: EditorMidiDrumPiece[]
  clip_spans?: EditorMidiClipSpan[]
  has_audio?: boolean
  midi_ready?: boolean
  mode?: 'tracks' | 'mix' | string
  audio?: string
  path?: string
  bytes?: number
  report?: Record<string, unknown>
  project?: EditorProject | null
  clips?: EditorClip[]
  tracks?: EditorTrack[]
}

export interface EditorMidiRenderOptions {
  mode?: 'tracks' | 'mix'
}

export interface EditorMidiRenderJob {
  ok: boolean
  job_id?: string
  status?: 'queued' | 'running' | 'done' | 'error'
  progress?: number
  message?: string
  error?: string | null
  result?: EditorMidiSessionResult | null
}

export interface EditorPluginHostStatus {
  ok: boolean
  ready: boolean
  host_path: string
  protocol: number
  schema: string
  message?: string
  error?: string
  monitor_ready?: boolean
  realtime_ready?: boolean
  realtime_reason?: string
  monitor_reason?: string
  monitor?: EditorPluginMonitorStatus
}

export interface EditorPluginTransport {
  playing: boolean
  audible?: boolean
  output_enabled?: boolean
  position_seconds: number
  seek_revision?: number
}

export interface EditorPluginMonitorStatus {
  ready?: boolean
  realtime_ready?: boolean
  audio_output_ready?: boolean
  effect_capable?: boolean
  playhead_ready?: boolean
  output_enabled?: boolean
  playing?: boolean
  ended?: boolean
  position_seconds?: number
  duration_seconds?: number
  blocks?: number
  peak?: number
  output_peak?: number
  safety_bypassed?: boolean
  silent_output_ms?: number
  device_name?: string
  sample_rate?: number
  block_size?: number
  latency_samples?: number
  latency_ms?: number
  xruns?: number
  error?: string
}

export interface EditorPluginInspectResult extends EditorPluginHostStatus {
  plugin?: Record<string, unknown>
}

export interface EditorPluginPathOption {
  name: string
  path: string
  collection: string
}

export interface EditorPluginWindowResult extends EditorPluginHostStatus {
  session_id?: string
  state_path?: string
}

export interface EditorPluginCloseResult extends EditorPluginHostStatus {
  closed?: boolean
  state_path?: string
  plugin?: Record<string, unknown>
  project?: EditorProject
}

export interface EditorPluginSyncResult extends EditorPluginCloseResult {}

/** 工作流 VST3 节点：插件原生窗口（打开 / 同步 / 关闭）的返回。 */
export interface WorkflowPluginWindowResult extends EditorPluginHostStatus {
  ok: boolean
  error?: string
  closed?: boolean
  session_id?: string
  state_path?: string
  plugin_name?: string
  /** 插件完整状态（含非参数属性），随节点保存，运行时交给 Host 还原。 */
  state?: string
  /** 参数 id → 0~1 归一化值。 */
  parameters?: Record<string, number>
}

export interface EditorRerunClipSummary {
  track_id: string
  clip_id: string
  clip?: EditorClip
  reason?: string
  error?: string
}

export interface EditorRerunResult {
  ok: boolean
  error?: string
  project?: EditorProject
  clip?: EditorClip
  job_id?: string
  status?: 'queued' | 'running' | 'done' | 'failed'
  progress?: number
  message?: string
  log_path?: string
  /** 片段在空白时间段 / 静音 / 锁定时被跳过（单片段任务也会返回）。 */
  skipped?: boolean | EditorRerunClipSummary[]
  reason?: string
  /** 批量重推理（整轨 / 角色）的成功片段。 */
  clips?: EditorRerunClipSummary[]
  /** 批量重推理中失败的片段。 */
  failed?: EditorRerunClipSummary[]
  total?: number
}

export interface EditorSeparationOptions {
  engine?: 'uvr' | 'pymss'
  model?: string
  pymss_model?: string
  pymss_purpose?: PymssPurpose | 'generic'
  harmony_removal_enabled?: boolean
  harmony_model?: string
  mute_source?: boolean
  device?: 'auto' | 'cuda' | 'rocm' | 'directml' | 'cpu'
}

export interface EditorSilenceSplitOptions {
  threshold_db?: number
  noise_db?: number
  min_silence?: number
  min_clip?: number
  crossfade?: number
  padding?: number
  adaptive?: boolean
}

export interface EditorSilenceInterval {
  start: number
  end: number
  duration: number
}

export interface EditorSilenceSplitResult {
  ok: boolean
  error?: string
  project?: EditorProject
  clips?: EditorClip[]
  cuts?: number[]
  relative_cuts?: number[]
  silences?: EditorSilenceInterval[]
}

export interface EditorTrackMutationResult {
  ok: boolean
  error?: string
  project?: EditorProject
  track?: EditorTrack
  clip?: EditorClip
  removed_track_id?: string
}

export interface EditorAudioPasteResult extends EditorTrackMutationResult {
  clips?: EditorClip[]
  paths?: string[]
}

export interface EditorSeparationResult {
  ok: boolean
  error?: string
  project?: EditorProject
  tracks?: EditorTrack[]
  clips?: EditorClip[]
  simulated?: boolean
  engine?: 'uvr' | 'pymss'
  harmony_removed?: boolean
}

export interface EditorLyricSplitOptions {
  padding?: number
  min_clip?: number
  time_mode?: 'project' | 'clip'
  auto_silence?: boolean
  threshold_db?: number
  min_silence?: number
}

export interface EditorLyricLine {
  time: number
  text: string
}

export interface EditorLyricSplitResult {
  ok: boolean
  error?: string
  project?: EditorProject
  clips?: EditorClip[]
  lines?: EditorLyricLine[]
  timing?: 'timestamp' | 'auto'
}

// ---- AI 音频编辑助手 ----

export type AiProtocol = 'openai' | 'anthropic' | 'gemini'

export interface AiProviderInfo {
  id: string
  label: string
  protocol: AiProtocol
  base_url: string
  docs_url: string
  key_required: boolean
  models: string[]
  balance_supported: boolean
  balance_currency: string
  hint: string
}

export interface AiConnection {
  id: string
  provider: string
  provider_label?: string
  label: string
  protocol: AiProtocol
  base_url: string
  model: string
  models: string[]
  models_source?: string
  models_updated_at?: string
  balance_url?: string
  balance_path?: string
  balance_currency?: string
  has_key: boolean
  key_hint: string
  key_required: boolean
  balance_supported: boolean
  created_at?: string
  updated_at?: string
}

export interface AiUsage {
  input_tokens?: number
  output_tokens?: number
  total_tokens?: number
  requests?: number
  last_at?: string
  models?: Record<string, { input_tokens: number; output_tokens: number; requests: number }>
}

export interface AiQuota {
  ok?: boolean
  supported?: boolean
  remaining?: number | null
  total?: number | null
  used?: number | null
  currency?: string
  message?: string
  status?: number
  fetched_at?: string
  connection_id?: string
  provider_label?: string
  usage?: AiUsage
}

export interface AiSecretStatus {
  available: boolean
  scheme: string
  message: string
}

export interface AiEditorLimits {
  max_steps: number
  max_commands: number
  rerun_timeout_seconds: number
}

export interface AiEditorStatus {
  ok: boolean
  ready: boolean
  providers: AiProviderInfo[]
  connections: AiConnection[]
  active: { connection_id: string; model: string } | null
  quota: AiQuota
  usage: AiUsage
  secrets: AiSecretStatus
  limits: AiEditorLimits
  vst3_host?: EditorPluginHostStatus
}

export interface AiActionResult {
  tool: string
  ok: boolean
  summary: string
  error?: string
  at?: string
}

export interface AiChoiceOption {
  id: string
  label: string
  description?: string
}

export interface AiChoice {
  question: string
  options: AiChoiceOption[]
  allow_custom?: boolean
  answered?: boolean
  answer?: string
}

export interface AiChatMessage {
  role: 'user' | 'assistant'
  content: string
  actions?: AiActionResult[]
  choice?: AiChoice
  activities?: AiProgressTask[]
  activity_phase?: string
  streaming?: boolean
  error?: boolean
  at?: string
}

export interface AiProgressTask {
  id: string
  title: string
  status: 'running' | 'done' | 'failed' | string
  detail?: string
  output?: string
}

export interface AiChatProgress {
  turn_id: string
  project_id?: string
  phase: 'thinking' | 'tool' | 'waiting' | 'done' | 'error' | string
  tasks: AiProgressTask[]
  text?: string
  error?: string
  updated_at?: string
}

export interface AiEditorSelectionContext {
  kind?: 'clip' | 'track' | ''
  track_id?: string
  track_name?: string
  clip_id?: string
  clip_name?: string
  role_id?: string
  role_name?: string
}

export interface AiEditorContextPayload {
  selection?: AiEditorSelectionContext
  playhead?: number
  time_range?: { start: number; end: number }
}

export interface AiChatPayload {
  project_id: string
  message: string
  session_id?: string
  connection_id?: string
  model?: string
  turn_id?: string
  reasoning_effort?: 'low' | 'high' | 'max' | ''
  context?: AiEditorContextPayload
}

export interface AiChatResult {
  ok: boolean
  code?: string
  cancelled?: boolean
  error?: string
  session_id?: string
  message?: string
  actions?: AiActionResult[]
  project?: EditorProject | null
  usage?: { input_tokens: number; output_tokens: number; total_tokens: number }
  connection_id?: string
  model?: string
  quota?: AiQuota
  steps?: number
  turn_id?: string
  choice?: AiChoice
}

export interface AiChatHistory {
  ok: boolean
  session_id?: string
  project_id?: string
  messages: AiChatMessage[]
}

export interface AiConnectionSavePayload {
  id?: string
  provider?: string
  label?: string
  protocol?: AiProtocol
  base_url?: string
  model?: string
  models?: string[]
  api_key?: string
  clear_key?: boolean
  balance_url?: string
  balance_path?: string
  balance_currency?: string
  activate?: boolean
}

export interface AiModelOption {
  id: string
  label: string
}

export interface AiModelListResult {
  ok: boolean
  models?: AiModelOption[]
  error?: string
  message?: string
  connection?: AiConnection
}

export interface AiConnectionTestResult {
  ok: boolean
  models?: AiModelOption[]
  latency_ms?: number
  message?: string
  error?: string
  connection?: AiConnection
}
