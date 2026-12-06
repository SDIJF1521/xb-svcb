<script setup lang="ts">
/**
 * 工作流「输入音频」节点的一个选择按钮：本地文件 / 已下载素材 / 去资源获取 / 清除。
 *
 * 源文件属于节点自己的 params（一个工作流可以有多个输入节点），所以选择器做成
 * 一个小按钮，选文件与素材库合并进同一个下拉，节点里不再堆两三个按钮。
 */
import { ref } from 'vue'
import { ArrowDown } from '@element-plus/icons-vue'
import { api, type DownloadedMusic } from '@/api'
import { translateUiText } from '@/i18n'

withDefaults(
  defineProps<{
    /** 当前已选源文件路径；有值时菜单里出现「清除」。 */
    path?: string
    disabled?: boolean
  }>(),
  { path: '', disabled: false },
)

const emit = defineEmits<{
  (e: 'pick'): void
  (e: 'select', payload: { path: string; name: string }): void
  (e: 'open-music'): void
  (e: 'clear'): void
}>()

const downloaded = ref<DownloadedMusic[]>([])

async function loadDownloaded() {
  try {
    downloaded.value = await api.listMusic()
  } catch {
    downloaded.value = []
  }
}

function onCommand(command: string | number | object) {
  const value = String(command)
  if (value === 'local') {
    emit('pick')
    return
  }
  if (value === 'more') {
    emit('open-music')
    return
  }
  if (value === 'clear') {
    emit('clear')
    return
  }
  if (!value.startsWith('dl:')) return
  const path = value.slice(3)
  const item = downloaded.value.find((entry) => entry.path === path)
  emit('select', { path, name: item?.name || '' })
}
</script>

<template>
  <el-dropdown
    trigger="click"
    placement="bottom-start"
    class="wf-source-picker"
    popper-class="wf-source-popper"
    :max-height="320"
    @visible-change="(open: boolean) => open && loadDownloaded()"
    @command="onCommand"
  >
    <button type="button" class="wf-source-btn" :disabled="disabled" @click.stop>
      {{ translateUiText('选择音频') }}
      <el-icon class="wf-source-caret"><ArrowDown /></el-icon>
    </button>
    <template #dropdown>
      <el-dropdown-menu class="wf-source-menu">
        <el-dropdown-item command="local">{{ translateUiText('选择本地文件') }}</el-dropdown-item>
        <el-dropdown-item
          v-for="(item, index) in downloaded"
          :key="item.path"
          :command="'dl:' + item.path"
          :divided="index === 0"
        >
          <span class="wf-source-item" :title="item.name">{{ item.name }}</span>
        </el-dropdown-item>
        <el-dropdown-item v-if="!downloaded.length" disabled>
          {{ translateUiText('暂无已下载素材') }}
        </el-dropdown-item>
        <el-dropdown-item divided command="more">{{ translateUiText('去资源获取下载') }}</el-dropdown-item>
        <el-dropdown-item v-if="path" divided command="clear">{{ translateUiText('清除') }}</el-dropdown-item>
      </el-dropdown-menu>
    </template>
  </el-dropdown>
</template>

<style scoped>
.wf-source-picker { flex-shrink: 0; }
.wf-source-btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  border: 1px solid var(--acc, var(--xb-primary));
  border-radius: 6px;
  background: transparent;
  color: var(--xb-text);
  font-size: 11px;
  padding: 3px 8px;
  cursor: pointer;
  white-space: nowrap;
}
.wf-source-btn:hover:not(:disabled) {
  background: color-mix(in srgb, var(--acc, var(--xb-primary)) 18%, transparent);
}
.wf-source-btn:disabled { opacity: 0.55; cursor: default; }
.wf-source-caret { font-size: 10px; }
</style>

<style>
/* 下拉面板被 Teleport 到 body，scoped 样式管不到。素材可能有上百条，高度由
   el-dropdown 的 max-height（内部 ElScrollbar）负责限高滚动，这里只管宽度与
   单行省略：长名字不换行、不把面板撑到屏幕外边。 */
.wf-source-popper.el-popper {
  min-width: 200px;
  max-width: min(320px, 60vw);
}
.wf-source-popper .el-dropdown-menu {
  padding: 4px 0;
}
.wf-source-popper .el-dropdown-menu__item {
  font-size: 12.5px;
  line-height: 1.5;
  padding-top: 5px;
  padding-bottom: 5px;
}
.wf-source-popper .el-dropdown-menu__item .wf-source-item {
  display: block;
  width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
