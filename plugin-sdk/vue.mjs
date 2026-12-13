import { computed, getCurrentInstance, onMounted, onScopeDispose, readonly, ref } from 'vue'

import { host, isHosted } from './client.mjs'

function errorValue(value) {
  return value instanceof Error ? value : new Error(String(value))
}

export function usePluginHost(options = {}) {
  const hosted = ref(isHosted())
  const context = ref(null)
  const theme = ref('')
  const themeVariables = ref({})
  const loading = ref(false)
  const error = ref(null)
  let activeRequests = 0
  let stopTheme = () => {}

  async function invoke(task) {
    activeRequests += 1
    loading.value = true
    error.value = null
    try {
      return await task()
    } catch (value) {
      error.value = errorValue(value)
      throw error.value
    } finally {
      activeRequests -= 1
      loading.value = activeRequests > 0
    }
  }

  async function refreshContext() {
    hosted.value = isHosted()
    if (!hosted.value) return undefined
    const value = await invoke(() => host.getContext())
    context.value = value
    theme.value = value.theme || ''
    themeVariables.value = value.themeVariables || {}
    return value
  }

  const runAction = (actionId, values = {}) => invoke(() => host.runAction(actionId, values))
  const createWork = payload => invoke(() => host.createWork(payload))
  const assetData = path => invoke(() => host.assetData(path))
  const assetUrl = path => invoke(() => host.assetUrl(path))
  const notify = (message, type = 'success') => invoke(() => host.notify(message, type))
  const getStorage = (key, fallback) => invoke(() => host.getStorage(key, fallback))
  const setStorage = (key, value) => invoke(() => host.setStorage(key, value))
  const removeStorage = key => invoke(() => host.removeStorage(key))
  const togglePluginFullscreen = enabled => invoke(() => host.togglePluginFullscreen(enabled))
  const toggleWindowFullscreen = () => invoke(() => host.toggleWindowFullscreen())
  const openYaohuPlayer = url => invoke(() => host.openYaohuPlayer(url))
  const clearError = () => { error.value = null }

  if (getCurrentInstance()) {
    onMounted(() => {
      stopTheme = host.onThemeChange(snapshot => {
        theme.value = snapshot.name
        themeVariables.value = snapshot.variables
        if (context.value) {
          context.value = {
            ...context.value,
            theme: snapshot.name,
            themeVariables: snapshot.variables,
          }
        }
      })
      if (options.loadContext !== false) void refreshContext().catch(() => undefined)
    })
    onScopeDispose(() => stopTheme())
  }

  return {
    hosted: readonly(hosted),
    context: readonly(context),
    plugin: computed(() => context.value?.plugin),
    page: computed(() => context.value?.page),
    theme: computed(() => theme.value),
    themeVariables: computed(() => themeVariables.value),
    loading: readonly(loading),
    error: readonly(error),
    refreshContext,
    runAction,
    createWork,
    assetData,
    assetUrl,
    notify,
    getStorage,
    setStorage,
    removeStorage,
    togglePluginFullscreen,
    toggleWindowFullscreen,
    openYaohuPlayer,
    clearError,
  }
}
