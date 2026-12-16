// 前端统一 API 入口：桌面环境调用 pywebview 后端，浏览器回退 mock。

import { useI18n } from '@/i18n'
import { hasDesktopApiMethod, invoke, isDesktop, whenReady } from './bridge'
import { mock } from './mock'
import type {
  CreateWorkPayload,
  CreateBatchWorkPayload,
  InferenceHistoryItem,
  InferenceParams,
  InferencePreset,
  InferenceQueueStatus,
  ImportModelPayload,
  ModelLibraryOverview,
  ModelInspectResult,
  ModelDTO,
  SystemStatus,
  HttpApiScope,
  HttpApiStatus,
  HttpApiTestResult,
  HttpApiKeyResult,
  WorkDTO,
  WorkAudioExportFormat,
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
  HubProgress,
  HubStartResult,
  HubJob,
  ModelFramework,
  EngineManagerStatus,
  EngineManagerJob,
  EditorProject,
  EditorProjectSummary,
  EditorProjectTransferResult,
  EditorWorkImportResult,
  EditorAudioPasteResult,
  EditorWaveform,
  EditorAudioCopyResult,
  EditorPluginHostStatus,
  EditorPluginInspectResult,
  EditorPluginPathOption,
  EditorPluginWindowResult,
  EditorPluginCloseResult,
  EditorPluginSyncResult,
  EditorPluginTransport,
  WorkflowPluginWindowResult,
  EditorClipMergeResult,
  EditorClipMidi,
  EditorClipMidiApplyResult,
  EditorClipMidiSaveResult,
  EditorMidiNote,
  EditorMidiImportResult,
  EditorMidiRenderJob,
  EditorMidiRenderOptions,
  EditorMidiSession,
  EditorMidiSessionResult,
  EditorRerunResult,
  EditorSeparationOptions,
  EditorSilenceSplitOptions,
  EditorSilenceSplitResult,
  EditorTrackMutationResult,
  EditorSeparationResult,
  EditorLyricSplitOptions,
  EditorLyricSplitResult,
  AiEditorStatus,
  AiConnectionSavePayload,
  AiChatPayload,
  AiChatResult,
  AiChatHistory,
  AiChatProgress,
  AiConnection,
  AiModelListResult,
  AiConnectionTestResult,
  AiQuota,
  DataDirSwitchResult,
  DataMigrationResult,
  DataMigrationStartResult,
  DataMigrationProgress,
  DataStorageStatus,
  ThemeMediaPickResult,
  PluginStatus,
  PluginInfo,
  PluginMarketResult,
  PluginInstallResult,
  PluginInstallStartResult,
  PluginActionResult,
  PluginFrontendDocumentResult,
  PluginFrontendAssetResult,
  RealtimeCoverPayload,
  RealtimeCoverStatus,
  RealtimeCoverChunk,
  SystemAudioDevice,
  PymssModel,
  PymssStatus,
  PymssDownloadJob,
  CoverWorkflow,
  WorkflowGraph,
  WorkflowFileExportResult,
  WorkflowFileImportResult,
  WorkflowHubSearchResult,
  WorkflowHubDetailResult,
  WorkflowHubUploadOptions,
} from './types'

export * from './types'
export { isDesktop, whenReady } from './bridge'

/**
 * 把当前界面语言带进任务负载：后端据此翻译写入磁盘的运行日志，
 * 用户直接打开 run.log 也能读懂。
 */
function withUiLocale<T extends object>(payload: T): T & { ui_locale: string } {
  return { ...payload, ui_locale: useI18n().locale.value }
}

function migrationResultToProgress(
  res: DataMigrationResult,
  targetDir: string,
): DataMigrationStartResult {
  const done = !!res.ok
  return {
    status: done ? 'done' : 'failed',
    phase: done ? 'done' : 'failed',
    message: res.message || res.error || (done ? '数据目录已迁移。' : '迁移失败'),
    target_dir: targetDir,
    copied_bytes: res.used_bytes || 0,
    copied: res.used || '0 B',
    total_bytes: res.used_bytes || 0,
    total: res.used || '0 B',
    percent: done ? 100 : 0,
    ok: done,
    started: true,
    error: res.error,
    result: done ? res : undefined,
  }
}

export const api = {
  // 原生打开 / 保存对话框由后端弹出，先把当前界面语言同步过去
  setUiLocale: (locale: string) =>
    invoke<boolean>('set_ui_locale', [locale], () => true),

  getSystemStatus: () =>
    invoke<SystemStatus>('get_system_status', [], () => mock.getSystemStatus()),

  getEngineManagerStatus: () =>
    invoke<EngineManagerStatus>('get_engine_manager_status', [], () => mock.getEngineManagerStatus()),
  applyEngineSelection: (selected: string[]) =>
    invoke<{ ok: boolean; error?: string; job?: EngineManagerJob }>(
      'apply_engine_selection',
      [{ selected }],
      () => mock.applyEngineSelection({ selected }),
    ),
  getEngineManagerJob: (jobId = '') =>
    invoke<EngineManagerJob | null>('get_engine_manager_job', [jobId], () => mock.getEngineManagerJob(jobId)),

  getHttpApiStatus: () =>
    invoke<HttpApiStatus>('get_http_api_status', [], () => mock.getHttpApiStatus()),

  configureHttpApi: (payload: { scope: HttpApiScope; port: number; domain: string }) =>
    invoke<HttpApiStatus>('configure_http_api', [payload], () =>
      mock.configureHttpApi(payload),
    ),

  regenerateHttpApiKey: () =>
    invoke<HttpApiStatus>('regenerate_http_api_key', [], () =>
      mock.regenerateHttpApiKey(),
    ),

  listHttpApiKeys: () =>
    invoke<HttpApiKeyResult>('list_http_api_keys', [], () => mock.listHttpApiKeys()),

  createHttpApiKey: (payload: { name?: string; expires_at?: string | null; enabled?: boolean }) =>
    invoke<HttpApiKeyResult>('create_http_api_key', [payload], () => mock.createHttpApiKey(payload)),

  updateHttpApiKey: (keyId: string, payload: { name?: string; expires_at?: string | null; enabled?: boolean }) =>
    invoke<HttpApiKeyResult>('update_http_api_key', [keyId, payload], () => mock.updateHttpApiKey(keyId, payload)),

  deleteHttpApiKey: (keyId: string) =>
    invoke<HttpApiKeyResult>('delete_http_api_key', [keyId], () => mock.deleteHttpApiKey(keyId)),

  startHttpApi: (payload: { scope: HttpApiScope; port: number; domain: string }) =>
    invoke<HttpApiStatus>('start_http_api', [payload], () => mock.startHttpApi(payload)),

  stopHttpApi: () =>
    invoke<HttpApiStatus>('stop_http_api', [], () => mock.stopHttpApi()),

  testHttpApi: () =>
    invoke<HttpApiTestResult>('test_http_api', [], () => mock.testHttpApi()),

  getPluginStatus: () =>
    invoke<PluginStatus>('get_plugin_status', [], () => mock.getPluginStatus()),

  configurePlugins: (payload: { enabled?: boolean; market_url?: string }) =>
    invoke<PluginStatus>('configure_plugins', [payload], () => mock.configurePlugins(payload)),

  toggleWindowFullscreen: () =>
    invoke<{ ok: boolean; error?: string }>('toggle_window_fullscreen', [], () => mock.toggleWindowFullscreen()),
  listPlugins: () => invoke<PluginInfo[]>('list_plugins', [], () => mock.listPlugins()),

  setPluginEnabled: (id: string, enabled: boolean) =>
    invoke<boolean>('set_plugin_enabled', [id, enabled], () => mock.setPluginEnabled(id, enabled)),

  pickPluginBundle: () =>
    invoke<string | null>('pick_plugin_bundle', [], () => mock.pickPluginBundle()),

  installPluginBundle: (path: string) =>
    invoke<PluginInstallResult>('install_plugin_bundle', [path], () => mock.installPluginBundle(path)),

  installPluginBundleData: (name: string, data: string) =>
    invoke<PluginInstallResult>('install_plugin_bundle_data', [name, data], () => mock.installPluginBundleData(name, data)),

  installPluginFromMarket: (url: string) =>
    invoke<PluginInstallResult>('install_plugin_from_market', [url], () => mock.installPluginFromMarket(url)),

  startPluginMarketInstall: (url: string, title = '') =>
    invoke<PluginInstallStartResult>('start_plugin_market_install', [url, title], () =>
      mock.startPluginMarketInstall(url, title)),

  uninstallPlugin: (id: string) =>
    invoke<boolean>('uninstall_plugin', [id], () => mock.uninstallPlugin(id)),

  fetchPluginMarket: () =>
    invoke<PluginMarketResult>('fetch_plugin_market', [], () => mock.fetchPluginMarket()),

  runPluginAction: (pluginId: string, actionId: string, values: Record<string, unknown>) =>
    invoke<PluginActionResult>('run_plugin_action', [pluginId, actionId, values], () =>
      mock.runPluginAction(pluginId, actionId, values)),

  getPluginFrontendDocument: (pluginId: string) =>
    invoke<PluginFrontendDocumentResult>('get_plugin_frontend_document', [pluginId], () =>
      mock.getPluginFrontendDocument(pluginId)),

  getPluginFrontendAssetData: (pluginId: string, assetPath: string) =>
    invoke<PluginFrontendAssetResult>('get_plugin_frontend_asset_data', [pluginId, assetPath], () =>
      mock.getPluginFrontendAssetData(pluginId, assetPath)),

  openHttpApiDocs: (kind: 'docs' | 'redoc' = 'docs') =>
    invoke<boolean>('open_http_api_docs', [kind], () => mock.openHttpApiDocs(kind)),

  pickThemeMediaFile: () =>
    invoke<ThemeMediaPickResult>('pick_theme_media_file', [], () => mock.pickThemeMediaFile()),

  getThemeMediaData: (path: string) =>
    invoke<string>('get_theme_media_data', [path], () => mock.getThemeMediaData(path)),

  deleteThemeMediaFile: (path: string) =>
    invoke<boolean>('delete_theme_media_file', [path], () => mock.deleteThemeMediaFile(path)),

  getDataStorageStatus: () =>
    invoke<DataStorageStatus>('get_data_storage_status', [], () =>
      mock.getDataStorageStatus(),
    ),

  pickDataDir: () =>
    invoke<string>('pick_data_dir', [], () => mock.pickDataDir()),

  setDataDir: (targetDir: string) =>
    invoke<DataDirSwitchResult>('set_data_dir', [targetDir], () =>
      mock.setDataDir(targetDir),
    ),

  migrateDataDir: (targetDir: string) =>
    invoke<DataMigrationResult>('migrate_data_dir', [targetDir], () =>
      mock.migrateDataDir(targetDir),
    ),

  startDataMigration: async (targetDir: string) => {
    await whenReady()
    if (isDesktop() && !hasDesktopApiMethod('start_data_migration')) {
      const res = await invoke<DataMigrationResult>('migrate_data_dir', [targetDir], () =>
        mock.migrateDataDir(targetDir),
      )
      return migrationResultToProgress(res, targetDir)
    }
    return invoke<DataMigrationStartResult>('start_data_migration', [targetDir], () =>
      mock.startDataMigration(targetDir),
    )
  },

  getDataMigrationStatus: () =>
    invoke<DataMigrationProgress>('get_data_migration_status', [], () =>
      mock.getDataMigrationStatus(),
    ),

  listModels: () => invoke<ModelDTO[]>('list_models', [], () => mock.listModels()),

  getModelLibraryOverview: () =>
    invoke<ModelLibraryOverview>('get_model_library_overview', [], () =>
      mock.getModelLibraryOverview(),
    ),

  getDefaultModel: () =>
    invoke<string | null>('get_default_model', [], () => mock.getDefaultModel()),

  pickModelFile: () =>
    invoke<string | null>('pick_model_file', [], () => mock.pickModelFile()),

  pickConfigFile: () =>
    invoke<string | null>('pick_config_file', [], () => mock.pickConfigFile()),

  pickIndexFile: () =>
    invoke<string | null>('pick_index_file', [], () => mock.pickIndexFile()),

  importModel: (payload: ImportModelPayload) =>
    invoke<ModelDTO | null>('import_model', [payload], () => mock.importModel(payload)),

  setDefaultModel: (id: string) =>
    invoke<boolean>('set_default_model', [id], () => mock.setDefaultModel(id)),

  deleteModel: (id: string) =>
    invoke<boolean>('delete_model', [id], () => mock.deleteModel(id)),

  inspectModel: (id: string, repair = false) =>
    invoke<ModelInspectResult>('inspect_model', [id, repair], () =>
      mock.inspectModel(id, repair),
    ),

  toggleModelFavorite: (id: string) =>
    invoke<ModelDTO | null>('toggle_model_favorite', [id], () =>
      mock.toggleModelFavorite(id),
    ),

  renameModel: (id: string, name: string) =>
    invoke<boolean>('rename_model', [id, name], () => mock.renameModel(id, name)),

  pickAudioFile: () =>
    invoke<string | null>('pick_audio_file', [], () => mock.pickAudioFile()),

  pickAudioFiles: () =>
    invoke<string[]>('pick_audio_files', [], () => mock.pickAudioFiles()),

  importAudioData: (name: string, data: string) =>
    invoke<string | null>('import_audio_data', [name, data], () => mock.importAudioData(name, data)),

  startAudioImport: (name: string) =>
    invoke<string | null>('start_audio_import', [name], () => mock.startAudioImport(name)),

  appendAudioImport: (token: string, data: string) =>
    invoke<boolean>('append_audio_import', [token, data], () => mock.appendAudioImport(token, data)),

  finishAudioImport: (token: string) =>
    invoke<string | null>('finish_audio_import', [token], () => mock.finishAudioImport(token)),

  cancelAudioImport: (token: string) =>
    invoke<boolean>('cancel_audio_import', [token], () => mock.cancelAudioImport(token)),

  pickLyricsFile: () =>
    invoke<LyricsFileResult>('pick_lyrics_file', [], () => mock.pickLyricsFile()),

  pickEffectPluginFile: () =>
    invoke<string | null>('pick_effect_plugin_file', [], () => mock.pickEffectPluginFile()),

  pickEffectPluginDirectory: () =>
    invoke<string | null>('pick_effect_plugin_directory', [], () => mock.pickEffectPluginDirectory()),

  scanEffectPluginDirectory: (directory: string) =>
    invoke<EditorPluginPathOption[]>('scan_effect_plugin_directory', [directory], () =>
      mock.scanEffectPluginDirectory(directory),
    ),

  autoScanEffectPlugins: () =>
    invoke<EditorPluginPathOption[]>('auto_scan_effect_plugins', [], () => mock.autoScanEffectPlugins()),

  listWorks: () => invoke<WorkDTO[]>('list_works', [], () => mock.listWorks()),

  getWork: (id: string) =>
    invoke<WorkDTO | null>('get_work', [id], () => mock.getWork(id)),

  createWork: (payload: CreateWorkPayload) =>
    invoke<WorkDTO>('create_work', [withUiLocale(payload)], () => mock.createWork(withUiLocale(payload))),

  createBatchWork: (payload: CreateBatchWorkPayload) =>
    invoke<WorkDTO[]>('create_batch_work', [withUiLocale(payload)], () => mock.createBatchWork(withUiLocale(payload))),

  startRealtimeCover: (payload: RealtimeCoverPayload) =>
    invoke<RealtimeCoverStatus>('start_realtime_cover', [payload], () => mock.startRealtimeCover(payload)),

  listSystemAudioDevices: () =>
    invoke<SystemAudioDevice[]>('list_system_audio_devices', [], () => mock.listSystemAudioDevices()),

  startSystemAudioRealtime: (payload: RealtimeCoverPayload) =>
    invoke<RealtimeCoverStatus>('start_system_audio_realtime', [payload], () => mock.startSystemAudioRealtime(payload)),

  getRealtimeCoverStatus: (id: string) =>
    invoke<RealtimeCoverStatus>('get_realtime_cover_status', [id], () => mock.getRealtimeCoverStatus(id)),

  getRealtimeCoverChunk: (id: string, index: number) =>
    invoke<RealtimeCoverChunk>('get_realtime_cover_chunk', [id, index], () => mock.getRealtimeCoverChunk(id, index)),

  stopRealtimeCover: (id: string) =>
    invoke<RealtimeCoverStatus>('stop_realtime_cover', [id], () => mock.stopRealtimeCover(id)),

  cleanupRealtimeCover: (id: string) =>
    invoke<boolean>('cleanup_realtime_cover', [id], () => mock.cleanupRealtimeCover(id)),

  exportRealtimeCover: (id: string) =>
    invoke<string>('export_realtime_cover', [id], () => mock.exportRealtimeCover(id)),

  getInferenceQueue: () =>
    invoke<InferenceQueueStatus>('get_inference_queue', [], () => mock.getInferenceQueue()),

  listInferenceHistory: (limit = 50) =>
    invoke<InferenceHistoryItem[]>('list_inference_history', [limit], () =>
      mock.listInferenceHistory(limit),
    ),

  listInferencePresets: () =>
    invoke<InferencePreset[]>('list_inference_presets', [], () => mock.listInferencePresets()),

  saveInferencePreset: (name: string, params: Record<string, unknown>) =>
    invoke<InferencePreset>('save_inference_preset', [name, params], () =>
      mock.saveInferencePreset(name, params),
    ),

  deleteInferencePreset: (id: string) =>
    invoke<boolean>('delete_inference_preset', [id], () => mock.deleteInferencePreset(id)),

  listCoverWorkflows: () =>
    invoke<CoverWorkflow[]>('list_cover_workflows', [], () => mock.listCoverWorkflows()),

  saveCoverWorkflow: (name: string, graph: WorkflowGraph) =>
    invoke<CoverWorkflow>('save_cover_workflow', [name, graph], () =>
      mock.saveCoverWorkflow(name, graph),
    ),

  deleteCoverWorkflow: (id: string) =>
    invoke<boolean>('delete_cover_workflow', [id], () => mock.deleteCoverWorkflow(id)),

  /** 把工作流导出成可分享的 JSON 文件（对话框文案用当前语言）。 */
  exportCoverWorkflowFile: (graph: WorkflowGraph, dialogTitle = '') =>
    invoke<WorkflowFileExportResult>('export_cover_workflow_file', [graph, dialogTitle], () =>
      mock.exportCoverWorkflowFile(graph),
    ),

  /** 从 JSON 文件导入工作流（载入画布，不直接写入已保存列表）。 */
  importCoverWorkflowFile: (
    labels: { title?: string; file?: string; allFiles?: string } = {},
  ) =>
    invoke<WorkflowFileImportResult>(
      'import_cover_workflow_file',
      [labels.title || '', labels.file || '', labels.allFiles || ''],
      () => mock.importCoverWorkflowFile(),
    ),

  // ---- 工作流商城（ModelScope 魔搭社区）----

  /** 分页搜索工作流商城（可按关键词、只看自己上传筛选）。 */
  workflowHubSearch: (
    query = '',
    page = 1,
    pageSize = 12,
    mineOnly = false,
  ) =>
    invoke<WorkflowHubSearchResult>(
      'workflow_hub_search',
      [query, page, pageSize, mineOnly],
      () => mock.workflowHubSearch(query, page, pageSize, mineOnly),
    ),

  /** 读取商城工作流详情（完整节点图 + PyMSS 依赖状态）。 */
  workflowHubDetail: (repoId: string) =>
    invoke<WorkflowHubDetailResult>('workflow_hub_detail', [repoId], () =>
      mock.workflowHubDetail(repoId),
    ),

  /** 后台下载工作流并同步其 PyMSS 依赖，立即返回任务 key。 */
  workflowHubStartDownload: (repoId: string) =>
    invoke<HubStartResult>('workflow_hub_start_download', [repoId], () =>
      mock.workflowHubStartDownload(repoId),
    ),

  /** 后台上传本地已保存工作流，立即返回任务 key。 */
  workflowHubStartUpload: (workflowId: string, options?: WorkflowHubUploadOptions) =>
    invoke<HubStartResult>(
      'workflow_hub_start_upload',
      [workflowId, options],
      () => mock.workflowHubStartUpload(workflowId, options),
    ),

  workflowHubProgress: (key: string) =>
    invoke<HubProgress>('workflow_hub_progress', [key], () => mock.workflowHubProgress(key)),

  workflowHubListJobs: () =>
    invoke<HubJob[]>('workflow_hub_list_jobs', [], () => mock.workflowHubListJobs()),

  workflowHubClearJob: (key: string) =>
    invoke<boolean>('workflow_hub_clear_job', [key], () => mock.workflowHubClearJob(key)),

  retryWork: (id: string) =>
    invoke<boolean>('retry_work', [id], () => mock.retryWork(id)),

  renameWork: (id: string, title: string) =>
    invoke<boolean>('rename_work', [id, title], () => mock.renameWork(id, title)),

  deleteWork: (id: string) =>
    invoke<boolean>('delete_work', [id], () => mock.deleteWork(id)),

  openWorkLog: (id: string) =>
    invoke<boolean>('open_work_log', [id], () => mock.openWorkLog(id)),

  getWorkLog: (id: string, tail = 300) =>
    invoke<string>('get_work_log', [id, tail], () => mock.getWorkLog(id, tail)),

  openPath: (path: string) =>
    invoke<boolean>('open_path', [path], () => mock.openPath(path)),

  getWorkAudio: (id: string) =>
    invoke<string>('get_work_audio', [id], () => mock.getWorkAudio(id)),

  /** 作品直通播放地址（本地 HTTP + Range，保留无损原始音频）。 */
  getWorkStream: (id: string, kind: 'output' | 'instrumental' | 'vocals' = 'output') =>
    invoke<AudioStreamInfo>('get_work_stream', [id, kind], () => mock.getWorkStream(id, kind)),

  /** 已下载歌曲的直通播放地址。 */
  getMusicStream: (path: string) =>
    invoke<AudioStreamInfo>('get_music_stream', [path], () => mock.getMusicStream(path)),

  /** 整首在线歌曲的播放地址（后端代理，保留原始音质）。 */
  streamMusicOnline: (msg: string, n: number, source?: string, songId?: string) =>
    invoke<AudioStreamInfo>('stream_music_online', [msg, n, source, songId], () =>
      mock.streamMusicOnline(msg, n, source, songId),
    ),

  getStemAudio: (id: string, kind: 'output' | 'instrumental' | 'vocals') =>
    invoke<string>('get_stem_audio', [id, kind], () => mock.getStemAudio(id, kind)),

  exportWork: (id: string, fmt: WorkAudioExportFormat = 'wav') =>
    invoke<string>('export_work', [id, fmt], () => mock.exportWork(id, fmt)),

  // ---- 音乐资源获取 ----
  getMusicApiKey: () =>
    invoke<string>('get_music_api_key', [], () => mock.getMusicApiKey()),

  setMusicApiKey: (key: string) =>
    invoke<boolean>('set_music_api_key', [key], () => mock.setMusicApiKey(key)),

  listMusicSources: () =>
    invoke<MusicSource[]>('list_music_sources', [], () => mock.listMusicSources()),

  getMusicSource: () =>
    invoke<string>('get_music_source', [], () => mock.getMusicSource()),

  setMusicSource: (source: string) =>
    invoke<boolean>('set_music_source', [source], () => mock.setMusicSource(source)),

  getMusicCookie: () =>
    invoke<string>('get_music_cookie', [], () => mock.getMusicCookie()),

  setMusicCookie: (cookie: string) =>
    invoke<boolean>('set_music_cookie', [cookie], () => mock.setMusicCookie(cookie)),

  searchMusic: (msg: string, source?: string) =>
    invoke<MusicSearchResult>('search_music', [msg, 1, 15, source], () =>
      mock.searchMusic(msg, source),
    ),

  getMusicSong: (msg: string, n: number, source?: string, songId?: string) =>
    invoke<MusicSongResult>('get_music_song', [msg, n, source, songId], () =>
      mock.getMusicSong(msg, n, source, songId),
    ),

  downloadMusic: (msg: string, n: number, source?: string, songId?: string) =>
    invoke<MusicDownloadResult>('download_music', [msg, n, source, songId], () =>
      mock.downloadMusic(msg, n, source, songId),
    ),

  previewMusic: (msg: string, n: number, source?: string, songId?: string) =>
    invoke<MusicPreviewResult>('preview_music', [msg, n, source, songId], () =>
      mock.previewMusic(msg, n, source, songId),
    ),

  getMusicLyrics: (msg: string, n: number, source?: string, songId?: string) =>
    invoke<LyricsResult>('get_music_lyrics', [msg, n, source, songId], () =>
      mock.getMusicLyrics(msg, n, source, songId),
    ),

  listMusic: () =>
    invoke<DownloadedMusic[]>('list_music', [], () => mock.listMusic()),

  deleteMusic: (path: string) =>
    invoke<boolean>('delete_music', [path], () => mock.deleteMusic(path)),

  getAudioDuration: (path: string) =>
    invoke<number>('get_audio_duration', [path], () => mock.getAudioDuration(path)),

  // ---- 模型站（ModelScope 魔搭社区）----
  getModelscopeToken: () =>
    invoke<string>('get_modelscope_token', [], () => mock.getModelscopeToken()),

  setModelscopeToken: (token: string) =>
    invoke<boolean>('set_modelscope_token', [token], () => mock.setModelscopeToken(token)),

  verifyModelscopeToken: (token?: string) =>
    invoke<HubTokenResult>('verify_modelscope_token', [token], () =>
      mock.verifyModelscopeToken(token),
    ),

  modelhubUploadReady: () =>
    invoke<boolean>('modelhub_upload_ready', [], () => mock.modelhubUploadReady()),

  listModelFrameworks: () =>
    invoke<ModelFramework[]>('list_model_frameworks', [], () => mock.listModelFrameworks()),

  pymssStatus: (model?: string) =>
    invoke<PymssStatus>('pymss_status', [model], () => mock.pymssStatus(model)),

  pymssModels: (purpose?: 'vocal_separation' | 'dereverb' | 'harmony_removal', includeAll = false) =>
    invoke<PymssModel[]>('pymss_models', [purpose, includeAll], () => mock.pymssModels(purpose, includeAll)),

  pymssDownloadModel: (model: string) =>
    invoke<{ ok: boolean; error?: string; model?: string; key?: string; already?: boolean }>('pymss_download_model', [model], () =>
      mock.pymssDownloadModel(model),
    ),

  deletePymssModel: (model: string) =>
    invoke<boolean>('delete_pymss_model', [model], () => mock.deletePymssModel(model)),

  pymssDownloadProgress: (key: string) =>
    invoke<PymssDownloadJob>('pymss_download_progress', [key], () => ({
      key,
      model: '',
      status: 'idle',
      pct: 0,
      message: '',
    })),

  pymssDownloadJobs: () =>
    invoke<PymssDownloadJob[]>('pymss_download_jobs', [], () => []),

  pickModelhubPreviewAudioFile: () =>
    invoke<string | null>('pick_modelhub_preview_audio_file', [], () =>
      mock.pickModelhubPreviewAudioFile(),
    ),

  pickModelhubScreenshotFiles: () =>
    invoke<string[]>('pick_modelhub_screenshot_files', [], () =>
      mock.pickModelhubScreenshotFiles(),
    ),

  hubSearchModels: (query = '', page = 1, framework?: string, pageSize = 12) =>
    invoke<HubSearchResult>('hub_search_models', [query, page, framework, pageSize], () =>
      mock.hubSearchModels(query, page, framework, pageSize),
    ),

  hubDownloadModel: (repoId: string) =>
    invoke<HubDownloadResult>('hub_download_model', [repoId], () =>
      mock.hubDownloadModel(repoId),
    ),

  hubUploadModel: (modelId: string, name?: string, framework?: string, options?: HubUploadOptions) =>
    invoke<HubUploadResult>('hub_upload_model', [modelId, name, framework, options], () =>
      mock.hubUploadModel(modelId, name, framework, options),
    ),

  hubModelDetail: (repoId: string) =>
    invoke<HubModelDetailResult>('hub_model_detail', [repoId], () =>
      mock.hubModelDetail(repoId),
    ),

  hubAssetData: (repoId: string, path: string) =>
    invoke<HubAssetDataResult>('hub_asset_data', [repoId, path], () =>
      mock.hubAssetData(repoId, path),
    ),

  hubCheckUpdates: () =>
    invoke<HubModelUpdateResult>('hub_check_updates', [], () => mock.hubCheckUpdates()),

  hubStartUpgrade: (modelId: string) =>
    invoke<HubStartResult>('hub_start_upgrade', [modelId], () =>
      mock.hubStartUpgrade(modelId),
    ),

  hubProgress: (key: string) =>
    invoke<HubProgress>('hub_progress', [key], () => mock.hubProgress(key)),

  // 后台传输：上传/下载挂后台，不阻塞前端
  hubStartDownload: (repoId: string) =>
    invoke<HubStartResult>('hub_start_download', [repoId], () =>
      mock.hubStartDownload(repoId),
    ),

  hubStartUpload: (modelId: string, name?: string, framework?: string, options?: HubUploadOptions) =>
    invoke<HubStartResult>('hub_start_upload', [modelId, name, framework, options], () =>
      mock.hubStartUpload(modelId, name, framework, options),
    ),

  hubListJobs: () =>
    invoke<HubJob[]>('hub_list_jobs', [], () => mock.hubListJobs()),

  hubClearJob: (key: string) =>
    invoke<boolean>('hub_clear_job', [key], () => mock.hubClearJob(key)),

  // ---- 音频编辑器 ----
  listEditorProjects: () =>
    invoke<EditorProjectSummary[]>('list_editor_projects', [], () => mock.listEditorProjects()),

  getEditorProject: (projectId: string) =>
    invoke<EditorProject | null>('get_editor_project', [projectId], () =>
      mock.getEditorProject(projectId),
    ),

  deleteEditorProject: (projectId: string) =>
    invoke<boolean>('delete_editor_project', [projectId], () =>
      mock.deleteEditorProject(projectId),
    ),

  createEditorProjectFromAudio: (path: string, title?: string) =>
    invoke<EditorProject | null>('create_editor_project_from_audio', [path, title], () =>
      mock.createEditorProjectFromAudio(path, title),
    ),

  createEditorProjectFromWork: (workId: string) =>
    invoke<EditorProject | null>('create_editor_project_from_work', [workId], () =>
      mock.createEditorProjectFromWork(workId),
    ),

  createEditorProjectBlank: (title?: string) =>
    invoke<EditorProject | null>('create_editor_project_blank', [title], () =>
      mock.createEditorProjectBlank(title),
    ),

  exportEditorProjectBundle: (projectId: string) =>
    invoke<EditorProjectTransferResult>('export_editor_project_bundle', [projectId], () =>
      mock.exportEditorProjectBundle(projectId),
    ),

  importEditorProjectBundle: () =>
    invoke<EditorProjectTransferResult>('import_editor_project_bundle', [], () =>
      mock.importEditorProjectBundle(),
    ),

  addEditorTrack: (projectId: string, name?: string, kind = 'audio') =>
    invoke<EditorTrackMutationResult>('add_editor_track', [projectId, name, kind], () =>
      mock.addEditorTrack(projectId, name, kind),
    ),

  deleteEditorTrack: (projectId: string, trackId: string) =>
    invoke<EditorTrackMutationResult>('delete_editor_track', [projectId, trackId], () =>
      mock.deleteEditorTrack(projectId, trackId),
    ),

  importAudioToEditorTrack: (
    projectId: string,
    path: string,
    trackId?: string | null,
    start = 0,
  ) =>
    invoke<EditorTrackMutationResult>(
      'import_audio_to_editor_track',
      [projectId, path, trackId, start],
      () => mock.importAudioToEditorTrack(projectId, path, trackId, start),
    ),

  pasteAudioToEditorTrack: (
    projectId: string,
    trackId?: string | null,
    start = 0,
  ) =>
    invoke<EditorAudioPasteResult>(
      'paste_audio_to_editor_track',
      [projectId, trackId, start],
      () => mock.pasteAudioToEditorTrack(projectId, trackId, start),
    ),

  saveEditorProject: (project: EditorProject) =>
    invoke<EditorProject | null>('save_editor_project', [project], () =>
      mock.saveEditorProject(project),
    ),

  undoEditorProject: (projectId: string) =>
    invoke<EditorProject | null>('undo_editor_project', [projectId], () =>
      mock.undoEditorProject(projectId),
    ),

  redoEditorProject: (projectId: string) =>
    invoke<EditorProject | null>('redo_editor_project', [projectId], () =>
      mock.redoEditorProject(projectId),
    ),

  getEditorClipAudio: (projectId: string, clipId: string) =>
    invoke<string>('get_editor_clip_audio', [projectId, clipId], () =>
      mock.getEditorClipAudio(projectId, clipId),
    ),

  getEditorPluginHostStatus: () =>
    invoke<EditorPluginHostStatus>('get_editor_plugin_host_status', [], () =>
      mock.getEditorPluginHostStatus(),
    ),

  inspectEditorEffectPlugin: (path: string) =>
    invoke<EditorPluginInspectResult>('inspect_editor_effect_plugin', [path], () =>
      mock.inspectEditorEffectPlugin(path),
    ),

  openEditorEffectPlugin: (
    projectId: string,
    trackId: string,
    clipId: string,
    effectId: string,
    parentWindow = '',
    effectScope: 'clip' | 'track' | 'role' = 'clip',
    roleId = '',
  ) =>
    invoke<EditorPluginWindowResult>(
      'open_editor_effect_plugin',
      [projectId, trackId, clipId, effectId, parentWindow, effectScope, roleId],
      () => mock.openEditorEffectPlugin(projectId, trackId, clipId, effectId, parentWindow, effectScope, roleId),
    ),

  closeEditorEffectPlugin: (sessionId: string) =>
    invoke<EditorPluginCloseResult>('close_editor_effect_plugin', [sessionId], () =>
      mock.closeEditorEffectPlugin(sessionId),
    ),

  syncEditorEffectPlugin: (sessionId: string, transport: EditorPluginTransport) =>
    invoke<EditorPluginSyncResult>('sync_editor_effect_plugin', [sessionId, transport], () =>
      mock.syncEditorEffectPlugin(sessionId, transport),
    ),

  // 工作流 VST3 节点：插件原生窗口（工作流节点没有工程上下文，不挂监听音频）。
  openWorkflowPluginWindow: (params: Record<string, unknown>, parentWindow = '') =>
    invoke<WorkflowPluginWindowResult>('open_workflow_plugin_window', [params, parentWindow], () =>
      mock.openWorkflowPluginWindow(params, parentWindow),
    ),

  syncWorkflowPluginWindow: (sessionId: string) =>
    invoke<WorkflowPluginWindowResult>('sync_workflow_plugin_window', [sessionId], () =>
      mock.syncWorkflowPluginWindow(sessionId),
    ),

  closeWorkflowPluginWindow: (sessionId: string) =>
    invoke<WorkflowPluginWindowResult>('close_workflow_plugin_window', [sessionId], () =>
      mock.closeWorkflowPluginWindow(sessionId),
    ),

  copyEditorClipAudio: (projectId: string, clipId: string, fmt = 'wav') =>
    invoke<EditorAudioCopyResult>('copy_editor_clip_audio', [projectId, clipId, fmt], () =>
      mock.copyEditorClipAudio(projectId, clipId, fmt),
    ),

  copyEditorTrackAudio: (projectId: string, trackId: string, fmt = 'wav') =>
    invoke<EditorAudioCopyResult>('copy_editor_track_audio', [projectId, trackId, fmt], () =>
      mock.copyEditorTrackAudio(projectId, trackId, fmt),
    ),

  mergeEditorClips: (projectId: string, trackId: string, clipIds: string[]) =>
    invoke<EditorClipMergeResult>('merge_editor_clips', [projectId, trackId, clipIds], () =>
      mock.mergeEditorClips(projectId, trackId, clipIds),
    ),

  renderEditorPreview: (projectId: string) =>
    invoke<string>('render_editor_preview', [projectId], () => mock.renderEditorPreview(projectId)),

  renderEditorProject: (projectId: string, fmt = 'wav') =>
    invoke<string>('render_editor_project', [projectId, fmt], () =>
      mock.renderEditorProject(projectId, fmt),
    ),

  /** 把编辑器成品渲染并归档到「我的作品」。 */
  importEditorProjectToWorks: (projectId: string, fmt = 'wav') =>
    invoke<EditorWorkImportResult>('import_editor_project_to_works', [projectId, fmt], () =>
      mock.importEditorProjectToWorks(projectId, fmt),
    ),

  exportEditorProject: (projectId: string, fmt = 'wav') =>
    invoke<string>('export_editor_project', [projectId, fmt], () =>
      mock.exportEditorProject(projectId, fmt),
    ),

  /** 导出单条音轨的音频文件（只渲染该轨的片段与效果）。 */
  exportEditorTrack: (projectId: string, trackId: string, fmt = 'wav') =>
    invoke<string>('export_editor_track', [projectId, trackId, fmt], () =>
      mock.exportEditorTrack(projectId, trackId, fmt),
    ),

  getEditorWaveform: (projectId: string, clipId: string, bins = 160) =>
    invoke<EditorWaveform>('get_editor_waveform', [projectId, clipId, bins], () =>
      mock.getEditorWaveform(projectId, clipId, bins),
    ),

  preloadEditorWaveforms: (projectId: string, bins = 160) =>
    invoke<boolean>('preload_editor_waveforms', [projectId, bins], () =>
      mock.preloadEditorWaveforms(projectId, bins),
    ),

  splitEditorClipBySilence: (
    projectId: string,
    trackId: string,
    clipId: string,
    options?: EditorSilenceSplitOptions,
  ) =>
    invoke<EditorSilenceSplitResult>(
      'split_editor_clip_by_silence',
      [projectId, trackId, clipId, options],
      () => mock.splitEditorClipBySilence(projectId, trackId, clipId, options),
    ),

  separateEditorClipVocals: (
    projectId: string,
    trackId: string,
    clipId: string,
    options?: EditorSeparationOptions,
  ) =>
    invoke<EditorSeparationResult>(
      'separate_editor_clip_vocals',
      [projectId, trackId, clipId, options],
      () => mock.separateEditorClipVocals(projectId, trackId, clipId, options),
    ),

  splitEditorClipByLyrics: (
    projectId: string,
    trackId: string,
    clipId: string,
    lyrics: string | { time: number; text: string }[],
    options?: EditorLyricSplitOptions,
  ) =>
    invoke<EditorLyricSplitResult>(
      'split_editor_clip_by_lyrics',
      [projectId, trackId, clipId, lyrics, options],
      () => mock.splitEditorClipByLyrics(projectId, trackId, clipId, lyrics, options),
    ),

  rerunEditorClip: (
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
  ) =>
    invoke<EditorRerunResult>(
      'rerun_editor_clip',
      [projectId, trackId, clipId, modelId, params, enhance, useI18n().locale.value],
      () =>
        mock.rerunEditorClip(
          projectId,
          trackId,
          clipId,
          modelId,
          params,
          enhance,
          useI18n().locale.value,
        ),
    ),

  rerunEditorScope: (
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
  ) =>
    invoke<EditorRerunResult>(
      'rerun_editor_scope',
      [projectId, scope, targetId, modelId, params, enhance, useI18n().locale.value],
      () =>
        mock.rerunEditorScope(
          projectId,
          scope,
          targetId,
          modelId,
          params,
          enhance,
        ),
    ),

  getEditorRerunStatus: (jobId: string) =>
    invoke<EditorRerunResult>('get_editor_rerun_status', [jobId], () => mock.getEditorRerunStatus(jobId)),

  getEditorRerunLog: (jobId: string) =>
    invoke<string>('get_editor_rerun_log', [jobId], () => mock.getEditorRerunLog(jobId)),

  enhanceEditorClip: (
    projectId: string,
    trackId: string,
    clipId: string,
    referencePath: string,
    options?: Omit<NonNullable<CreateWorkPayload['vocal_enhancement']>, 'enabled'>,
  ) =>
    invoke<EditorRerunResult>('enhance_editor_clip', [projectId, trackId, clipId, referencePath, options], () =>
      mock.enhanceEditorClip(projectId, trackId, clipId, referencePath, options),
    ),

  getEditorClipMidi: (projectId: string, clipId: string, refresh = false) =>
    invoke<EditorClipMidi>('get_editor_clip_midi', [projectId, clipId, refresh], () =>
      mock.getEditorClipMidi(projectId, clipId, refresh),
    ),

  saveEditorClipMidi: (projectId: string, clipId: string, notes: EditorMidiNote[]) =>
    invoke<EditorClipMidiSaveResult>('save_editor_clip_midi', [projectId, clipId, notes], () =>
      mock.saveEditorClipMidi(projectId, clipId, notes),
    ),

  applyEditorClipMidi: (projectId: string, clipId: string, notes?: EditorMidiNote[]) =>
    invoke<EditorClipMidiApplyResult>('apply_editor_clip_midi', [projectId, clipId, notes], () =>
      mock.applyEditorClipMidi(projectId, clipId, notes),
    ),

  previewEditorClipMidi: (projectId: string, clipId: string, notes?: EditorMidiNote[]) =>
    invoke<EditorClipMidiApplyResult>('preview_editor_clip_midi', [projectId, clipId, notes], () =>
      mock.previewEditorClipMidi(projectId, clipId, notes),
    ),

  getEditorTrackMidi: (projectId: string, trackId: string, refresh = false) =>
    invoke<EditorClipMidi>('get_editor_track_midi', [projectId, trackId, refresh], () =>
      mock.getEditorTrackMidi(projectId, trackId, refresh),
    ),

  saveEditorTrackMidi: (projectId: string, trackId: string, notes: EditorMidiNote[]) =>
    invoke<EditorClipMidiSaveResult>('save_editor_track_midi', [projectId, trackId, notes], () =>
      mock.saveEditorTrackMidi(projectId, trackId, notes),
    ),

  applyEditorTrackMidi: (projectId: string, trackId: string, notes?: EditorMidiNote[]) =>
    invoke<EditorClipMidiApplyResult>('apply_editor_track_midi', [projectId, trackId, notes], () =>
      mock.applyEditorTrackMidi(projectId, trackId, notes),
    ),

  previewEditorTrackMidi: (projectId: string, trackId: string, notes?: EditorMidiNote[]) =>
    invoke<EditorClipMidiApplyResult>('preview_editor_track_midi', [projectId, trackId, notes], () =>
      mock.previewEditorTrackMidi(projectId, trackId, notes),
    ),

  // ---- MIDI 编曲（多乐器音序器） ----

  getEditorMidiSession: (projectId: string, trackId: string) =>
    invoke<EditorMidiSessionResult>('get_editor_midi_session', [projectId, trackId], () =>
      mock.getEditorMidiSession(projectId, trackId),
    ),

  saveEditorMidiSession: (
    projectId: string,
    trackId: string,
    session: EditorMidiSession,
  ) =>
    invoke<EditorMidiSessionResult>('save_editor_midi_session', [projectId, trackId, session], () =>
      mock.saveEditorMidiSession(projectId, trackId, session),
    ),

  renderEditorMidiSession: (
    projectId: string,
    trackId: string,
    session: EditorMidiSession,
    options: EditorMidiRenderOptions = {},
  ) =>
    invoke<EditorMidiSessionResult>(
      'render_editor_midi_session',
      [projectId, trackId, session, options],
      () => mock.renderEditorMidiSession(projectId, trackId, session, options),
    ),

  startEditorMidiRender: (
    projectId: string,
    trackId: string,
    session: EditorMidiSession,
    options: EditorMidiRenderOptions = {},
  ) =>
    invoke<EditorMidiRenderJob>(
      'start_editor_midi_render',
      [projectId, trackId, session, options],
      () => mock.startEditorMidiRender(projectId, trackId, session, options),
    ),

  editorMidiRenderStatus: (jobId: string) =>
    invoke<EditorMidiRenderJob>(
      'editor_midi_render_status',
      [jobId],
      () => mock.editorMidiRenderStatus(jobId),
    ),

  previewEditorMidiSession: (projectId: string, trackId: string, session: EditorMidiSession) =>
    invoke<EditorMidiSessionResult>(
      'preview_editor_midi_session',
      [projectId, trackId, session],
      () => mock.previewEditorMidiSession(projectId, trackId, session),
    ),

  exportEditorMidiFile: (projectId: string, trackId: string, session: EditorMidiSession) =>
    invoke<EditorMidiSessionResult>('export_editor_midi_file', [projectId, trackId, session], () =>
      mock.exportEditorMidiFile(projectId, trackId, session),
    ),

  importEditorMidiFile: (projectId: string, trackId: string) =>
    invoke<EditorMidiSessionResult>('import_editor_midi_file', [projectId, trackId], () =>
      mock.importEditorMidiFile(projectId, trackId),
    ),

  importEditorMidiTracks: () =>
    invoke<EditorMidiImportResult>('import_midi_tracks', [], () =>
      mock.importEditorMidiTracks(),
    ),

  // ---- AI 音频编辑助手 ----

  getAiEditorStatus: () =>
    invoke<AiEditorStatus>('get_ai_editor_status', [], () => mock.getAiEditorStatus()),

  saveAiConnection: (payload: AiConnectionSavePayload) =>
    invoke<{ ok: boolean; connection: AiConnection }>('save_ai_connection', [payload], () =>
      mock.saveAiConnection(payload),
    ),

  deleteAiConnection: (connectionId: string) =>
    invoke<{ ok: boolean; status: AiEditorStatus }>('delete_ai_connection', [connectionId], () =>
      mock.deleteAiConnection(connectionId),
    ),

  setActiveAiConnection: (connectionId: string, model = '') =>
    invoke<{ ok: boolean; status: AiEditorStatus }>('set_active_ai_connection', [connectionId, model], () =>
      mock.setActiveAiConnection(connectionId, model),
    ),

  listAiModels: (connectionId = '', payload: Record<string, unknown> = {}) =>
    invoke<AiModelListResult>('list_ai_models', [connectionId, payload], () =>
      mock.listAiModels(connectionId, payload),
    ),

  testAiConnection: (connectionId = '', payload: Record<string, unknown> = {}) =>
    invoke<AiConnectionTestResult>('test_ai_connection', [connectionId, payload], () =>
      mock.testAiConnection(connectionId, payload),
    ),

  refreshAiQuota: (connectionId = '') =>
    invoke<AiQuota>('refresh_ai_quota', [connectionId], () => mock.refreshAiQuota(connectionId)),

  aiEditorChat: (payload: AiChatPayload) =>
    invoke<AiChatResult>('ai_editor_chat', [payload], () => mock.aiEditorChat(payload)),

  getAiChatHistory: (projectId = '', sessionId = '') =>
    invoke<AiChatHistory>('get_ai_chat_history', [projectId, sessionId], () =>
      mock.getAiChatHistory(projectId, sessionId),
    ),

  getAiChatProgress: (turnId: string) =>
    invoke<AiChatProgress | null>('get_ai_chat_progress', [turnId], () =>
      mock.getAiChatProgress(turnId),
    ),

  resetAiChat: (projectId = '', sessionId = '') =>
    invoke<AiChatHistory>('reset_ai_chat', [projectId, sessionId], () =>
      mock.resetAiChat(projectId, sessionId),
    ),

  cancelAiChat: (sessionId: string) =>
    invoke<{ ok: boolean }>('cancel_ai_chat', [sessionId], () => mock.cancelAiChat(sessionId)),
}

const palette = ['#00f0ff', '#2f6bff', '#ff2e88', '#19f59a', '#ffae00', '#b65cff', '#5ce0c8', '#ff7ac0']

/** 按索引/字符串稳定地分配一个主题色。 */
export function pickColor(seed: number | string): string {
  if (typeof seed === 'number') return palette[seed % palette.length] as string
  let h = 0
  for (let i = 0; i < seed.length; i++) h = (h * 31 + seed.charCodeAt(i)) >>> 0
  return palette[h % palette.length] as string
}
