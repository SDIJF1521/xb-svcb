<template>
  <div class="editor-page" @keydown.enter="onEditorEnter">
    <audio
      ref="audioPrimaryEl"
      hidden
      preload="auto"
      @ended="onAudioEnded($event)"
      @pause="onAudioPause($event)"
      @playing="onAudioPlaying($event)"
      @waiting="onAudioWaiting($event)"
      @error="onAudioError($event)"
      @timeupdate="onAudioTimeUpdate($event)"
    />
    <audio
      ref="audioSecondaryEl"
      hidden
      preload="auto"
      @ended="onAudioEnded($event)"
      @pause="onAudioPause($event)"
      @playing="onAudioPlaying($event)"
      @waiting="onAudioWaiting($event)"
      @error="onAudioError($event)"
      @timeupdate="onAudioTimeUpdate($event)"
    />

    <EditorImportTrackDialog
      v-model="importTrackDialogOpen"
      v-model:target-track-id="importTargetTrackId"
      :tracks="project?.tracks || []"
      @confirm="confirmImportTrack"
    />

    <EditorPluginDialog
      v-model="pluginDialogOpen"
      :effect="activePluginEffect"
      :active-path="activePluginPath"
      :host-status="pluginHostStatus"
      :loading="pluginHostLoading"
      :session-id="pluginWindowSessionId"
      :editable="effectScopeEditable"
      :plugins="vst3Plugins"
      :scanning="pluginDirectoryScanning"
      @closed="onPluginDialogClose"
      @refresh="refreshPluginHostStatus"
      @inspect="inspectActivePlugin"
      @close-native="closePluginNativeEditor"
      @open-native="openPluginNativeEditor"
      @pick-plugin="activePluginEffect && pickPluginFile(activePluginEffect)"
      @set-path="activePluginEffect && setPluginPath(activePluginEffect, $event)"
      @set-params="activePluginEffect && setPluginParamJson(activePluginEffect, $event)"
      @scan-directory="scanVst3Directory"
      @select-plugin="activePluginEffect && selectVst3Plugin(activePluginEffect, $event)"
    />

    <MidiEditorDialog
      v-model="midiDialogOpen"
      :mode="midiMode"
      :scope="midiScope"
      :clip-name="midiClipName"
      :track-name="midiTrackName"
      :duration="midiDuration"
      :has-audio="midiHasAudio"
      :notes="midiNotes"
      :clip-spans="midiClipSpans"
      :loading="midiLoading"
      :applying="midiApplying"
      :ready="midiReady"
      :error="midiError"
      :analysis="midiAnalysis"
      :pitch-curve="midiPitchCurve"
      :playhead="midiDialogOpen && clipPlaybackClipId === midiTargetId ? clipPreviewPosition : -1"
      :playing="playing && clipPlaybackClipId === midiTargetId"
      :compose-session="composeSession"
      :compose-duration="composeDuration"
      :instruments="composeInstruments"
      :families="composeFamilies"
      :compose-loading="composeLoading"
      :compose-busy="composeBusy"
      :compose-busy-action="composeBusyAction"
      :compose-error="composeError"
      :preview-url="composePreviewUrl"
      :preview-loading="composePreviewLoading"
      :render-progress="composeRenderProgress"
      @update:mode="switchMidiMode"
      @refresh="refreshMidiNotes"
      @save="saveMidiNotesFromDialog"
      @apply="applyMidiNotesToAudio"
      @preview="previewMidiAudio"
      @seek="seekMidiPlayhead"
      @save-session="saveComposeSession"
      @render-session="renderComposeSession"
      @export-session="exportComposeSession"
      @preview-session="previewComposeSession"
      @import-session="importComposeSession"
    />

    <div class="editor-head" data-guide="editor-toolbar" :data-locale="locale">
      <div class="editor-heading">
        <p class="eyebrow">// Audio Editor Lite</p>
        <h1>音频编辑工作台</h1>
      </div>
      <div class="head-actions">
        <div class="action-group">
          <el-button round class="ghost-btn" @click="importAudio">
            <el-icon class="el-icon--left"><FolderAdd /></el-icon>导入音频
          </el-button>
          <el-button :disabled="!project" round class="ghost-btn" @click="addEmptyTrack">
            <el-icon class="el-icon--left"><FolderAdd /></el-icon>新音轨
          </el-button>
          <el-button :disabled="!project" round class="ghost-btn" @click="importAudioToSelectedTrack">
            <el-icon class="el-icon--left"><FolderAdd /></el-icon>导入到音轨
          </el-button>
          <el-button :disabled="!project || pastingAudio" :loading="pastingAudio" round class="ghost-btn" @click="pasteAudioToSelectedTrack">
            <el-icon class="el-icon--left"><CopyDocument /></el-icon>粘贴音频
          </el-button>
        </div>
        <div class="action-group">
          <el-tooltip :content="translateUiText('撤销')" placement="bottom">
            <el-button :disabled="!project" round class="ghost-btn icon-action" :aria-label="translateUiText('撤销')" @click="undo">
              <el-icon class="action-icon"><RefreshLeft /></el-icon>
              <span class="action-label">{{ translateUiText('撤销') }}</span>
            </el-button>
          </el-tooltip>
          <el-tooltip :content="translateUiText('重做')" placement="bottom">
            <el-button :disabled="!project" round class="ghost-btn icon-action" :aria-label="translateUiText('重做')" @click="redo">
              <el-icon class="action-icon"><RefreshRight /></el-icon>
              <span class="action-label">{{ translateUiText('重做') }}</span>
            </el-button>
          </el-tooltip>
        </div>
        <div class="action-group">
          <el-button
            :disabled="!project"
            round
            class="ghost-btn inspector-entry-btn"
            :class="{ active: inspectorDrawerOpen }"
            @click="inspectorDrawerOpen = !inspectorDrawerOpen"
          >
            <el-icon class="el-icon--left"><Operation /></el-icon>{{ translateUiText('工程与角色') }}
          </el-button>
          <el-button :disabled="!project" round class="ghost-btn ai-entry-btn" @click="toggleAiPanel">
            <el-icon class="el-icon--left"><MagicStick /></el-icon>{{ translateUiText('AI 助手') }}
          </el-button>
        </div>
        <div class="action-group">
          <el-button :disabled="!project || (previewing && !playing)" round class="cta-btn editor-play-btn" @click="playMix">
            <el-icon class="el-icon--left" :class="{ spin: playbackBuffering }"><component :is="playbackBuffering ? Loading : playing ? VideoPause : VideoPlay" /></el-icon>
            {{ playing ? (playbackBuffering ? '缓冲中' : '暂停') : '播放' }}
          </el-button>
        </div>
        <div class="action-group action-group-output">
          <el-dropdown :disabled="!project" trigger="click" @command="(cmd: string | number | object) => handleExportCommand(String(cmd))">
            <el-button :disabled="!project" round class="ghost-btn">
              <el-icon class="el-icon--left"><Download /></el-icon>{{ exportLabel }}
            </el-button>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item command="wav">WAV</el-dropdown-item>
                <el-dropdown-item command="mp3">MP3</el-dropdown-item>
                <el-dropdown-item command="flac">FLAC</el-dropdown-item>
                <el-dropdown-item command="project" divided>工程文件 (.xbproject)</el-dropdown-item>
                <el-dropdown-item command="track-wav" divided :disabled="!canExportTrack">
                  导出选中音轨 WAV
                </el-dropdown-item>
                <el-dropdown-item command="track-mp3" :disabled="!canExportTrack">导出选中音轨 MP3</el-dropdown-item>
                <el-dropdown-item command="track-flac" :disabled="!canExportTrack">导出选中音轨 FLAC</el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
          <el-dropdown trigger="click" @command="handleMoreCommand">
            <el-button round class="ghost-btn">
              <el-icon class="el-icon--left"><MoreFilled /></el-icon>{{ translateUiText('更多') }}
            </el-button>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item command="save" :disabled="!project">
                  <el-icon><Files /></el-icon>{{ translateUiText('保存到作品') }}
                </el-dropdown-item>
                <el-dropdown-item command="exit" divided>
                  <el-icon><Close /></el-icon>{{ translateUiText('退出') }}
                </el-dropdown-item>
                <el-dropdown-item command="discard" :disabled="!project" divided>
                  <el-icon><Delete /></el-icon>{{ translateUiText('放弃工程') }}
                </el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </div>
      </div>
    </div>

    <div class="editor-body" :class="{ 'ai-maximized': aiPanelMaximized }">
      <div class="editor-main">
        <div v-if="project" class="editor-shell" :class="{ 'inspector-closed': !inspectorDrawerOpen }">
      <aside class="inspector glass" data-guide="editor-inspector">
        <div class="inspector-drawer-head">
          <span>{{ translateUiText('工程与角色') }}</span>
          <button class="inspector-close" :title="translateUiText('关闭')" @click="inspectorDrawerOpen = false">
            <el-icon><Close /></el-icon>
          </button>
        </div>
        <div class="project-block">
          <label>工程</label>
          <input v-model="project.title" class="title-input" @change="saveProject" />
          <div class="project-meta">
            <span>{{ fmtTime(project.duration) }}</span>
            <span>{{ project.tracks.length }} 轨</span>
            <span>{{ project.sample_rate }} Hz</span>
          </div>
        </div>

        <div class="tool-block" data-guide="editor-tools">
          <div class="tool-row">
            <span>吸附</span>
            <el-switch v-model="snapEnabled" />
          </div>
          <div class="tool-row">
            <span>缩放</span>
            <el-slider v-model="zoom" :min="ZOOM_MIN" :max="ZOOM_MAX" :step="ZOOM_STEP" />
          </div>
          <div class="tool-row">
            <span>切口淡化</span>
            <el-slider v-model="cutCrossfade" :min="0.02" :max="0.8" :step="0.01" />
          </div>
          <div class="tool-row">
            <span>静音阈值</span>
            <el-slider v-model="silenceThresholdDb" :min="-60" :max="-20" :step="1" :format-tooltip="dbTooltip" />
          </div>
          <div class="tool-row">
            <span>静音时长</span>
            <el-slider v-model="minSilenceSeconds" :min="0.15" :max="1.5" :step="0.05" :format-tooltip="secondsTooltip" />
          </div>
          <div class="tool-row">
            <span>最短片段</span>
            <el-slider v-model="silenceMinClipSeconds" :min="0.15" :max="3" :step="0.05" :format-tooltip="secondsTooltip" />
          </div>
          <el-button
            :disabled="!canSplitBySilence || silenceSplitting"
            :loading="silenceSplitting"
            round
            class="ghost-btn mini"
            title="静音检测切句"
            @click="splitSelectedClipBySilence"
          >
            <el-icon class="el-icon--left"><MagicStick /></el-icon>静音切句
          </el-button>
        </div>

        <div class="role-block" data-guide="editor-roles">
          <EditorRoleManager
            :roles="projectRoles"
            :models="models"
            :assigned-role-id="assignedClipRoleId"
            :active-role-id="effectRoleId"
            :has-selected-clip="!!selectedClip"
            :has-selected-track="!!selectedTrack"
            :assigned-track-role-id="selectedTrackRoleId"
            @add="addRole"
            @update="updateRole"
            @remove="removeRole"
            @assign="assignRoleToSelectedClip"
            @select="selectRoleEffects"
            @assign-track="assignRoleToSelectedTrack"
          />
        </div>

        <div class="template-block" data-guide="editor-templates">
          <TimelineTemplatePanel
            :templates="timelineTemplates"
            :active-template-id="activeTemplateId"
            :disabled="!project"
            @apply="applyTimelineTemplate"
          />
        </div>

        <div v-if="selectedTrack || selectedEffectRole" class="clip-block" data-guide="editor-clip">
          <div class="clip-title">
            <span>{{ translateUiText(selectedClip?.name || effectScopeTarget) }}</span>
            <div v-if="selectedClip" class="clip-title-actions">
              <button :class="{ active: selectedClip.locked }" title="锁定片段" @click="toggleClipLock">
                <el-icon><Lock /></el-icon>
              </button>
              <button title="取消片段选择" @click="clearClipSelection">
                <el-icon><Close /></el-icon>
              </button>
            </div>
          </div>
          <div v-if="selectedTrack" class="slider-row track-volume-row">
            <span>音轨音量</span>
            <div class="volume-control">
              <el-slider
                :model-value="selectedTrack.volume ?? 1"
                :disabled="!!selectedTrack.locked"
                :min="0"
                :max="2"
                :step="0.01"
                @pointerdown="pushHistory"
                @update:model-value="setTrackVolumeLive"
                @input="queueLiveControlSave"
                @change="flushLiveControlSave"
              />
              <b>{{ Number(selectedTrack.volume ?? 1).toFixed(2) }}x</b>
            </div>
          </div>
          <div class="inspector-tabs">
            <button
              type="button"
              :class="{ active: activeInspectorPanel === 'clip' }"
              :disabled="!selectedClip"
              @click="activeInspectorPanel = 'clip'"
            >
              {{ translateUiText('片段') }}
            </button>
            <button
              type="button"
              :class="{ active: activeInspectorPanel === 'effects' }"
              @click="activeInspectorPanel = 'effects'"
            >
              {{ translateUiText('效果') }}
            </button>
            <button
              type="button"
              :class="{ active: activeInspectorPanel === 'vocal' }"
              :disabled="!selectedClip"
              @click="activeInspectorPanel = 'vocal'"
            >
              {{ translateUiText('人声') }}
            </button>
            <button
              type="button"
              :class="{ active: activeInspectorPanel === 'rerun' }"
              :disabled="!selectedClip && !selectedTrack"
              @click="openRerunPanel"
            >
              {{ translateUiText('重推理') }}
            </button>
            <button
              type="button"
              :class="{ active: activeInspectorPanel === 'enhance' }"
              :disabled="!selectedClip"
              @click="activeInspectorPanel = 'enhance'"
            >
              {{ translateUiText('AI 增强') }}
            </button>
          </div>

          <div v-if="activeInspectorPanel === 'clip' && selectedClip" class="clip-panel">
          <div class="field-grid">
            <label>开始</label>
            <input type="number" step="0.01" :value="round(selectedClip.start)" :disabled="!selectedClipEditable" @change="setClipNumber('start', $event)" />
            <label>结束</label>
            <input type="number" step="0.01" :value="round(selectedClip.end)" :disabled="!selectedClipEditable" @change="setClipNumber('end', $event)" />
            <label>偏移</label>
            <input type="number" step="0.01" :value="round(selectedClip.offset)" :disabled="!selectedClipEditable" @change="setClipNumber('offset', $event)" />
          </div>
          <div class="channel-row">
            <span>片段声道</span>
            <div class="channel-segment">
              <button
                v-for="option in channelOptions"
                :key="option.value"
                :class="{ active: clipChannel(selectedClip) === option.value }"
                :title="translateUiText(option.title)"
                :disabled="!selectedClipEditable"
                @click="setClipChannel(option.value)"
              >
                {{ translateUiText(option.label) }}
              </button>
            </div>
          </div>
          <div class="role-row">
            <span>角色</span>
            <select
              :value="selectedClipRoleId"
              :disabled="!selectedClipEditable"
              @change="onSelectedClipRoleChange"
            >
              <option value="">未分配</option>
              <option v-for="role in projectRoles" :key="role.id" :value="role.id">
                {{ translateUiText(role.name) }}
              </option>
            </select>
          </div>
          <div class="slider-row">
            <span>音量</span>
            <el-slider v-model="selectedClip.volume" :disabled="!selectedClipEditable" :min="0" :max="2" :step="0.01" @pointerdown="pushHistory" @input="queueLiveControlSave" @change="flushLiveControlSave" />
          </div>
          <div class="slider-row stretch-row">
            <span>时间拉伸</span>
            <div class="stretch-control">
              <el-slider
                :model-value="selectedClip.time_stretch"
                :disabled="!selectedClipEditable"
                :min="0.25"
                :max="4"
                :step="0.01"
                @pointerdown="pushHistory"
                @update:model-value="setClipTimeStretch"
                @change="flushLiveControlSave"
              />
              <b>{{ Math.round(Number(selectedClip.time_stretch || 1) * 100) }}%</b>
            </div>
          </div>
          <div class="slider-row">
            <span>淡入</span>
            <el-slider v-model="selectedClip.fade_in" :disabled="!selectedClipEditable" :min="0" :max="2" :step="0.01" @pointerdown="pushHistory" @input="queueLiveControlSave" @change="flushLiveControlSave" />
          </div>
          <div class="slider-row">
            <span>淡出</span>
            <el-slider v-model="selectedClip.fade_out" :disabled="!selectedClipEditable" :min="0" :max="2" :step="0.01" @pointerdown="pushHistory" @input="queueLiveControlSave" @change="flushLiveControlSave" />
          </div>
          <div class="clip-actions">
            <button title="静音片段" :disabled="!selectedClipEditable" :class="{ active: selectedClip.mute }" @click="toggleClipMute">
              <el-icon><Mute /></el-icon>
            </button>
            <button title="按播放头剪切" :disabled="!canSplitAtPlayhead" @click="splitAtPlayhead">
              <el-icon><Scissor /></el-icon>
            </button>
            <button title="静音检测切句" :disabled="!canSplitBySilence || silenceSplitting" @click="splitSelectedClipBySilence">
              <el-icon><MagicStick /></el-icon>
            </button>
            <button title="预览片段" @click="playSelectedClip">
              <el-icon><Aim /></el-icon>
            </button>
            <button :title="translateUiText('MIDI 音高编辑（音符级）')" :disabled="!selectedClip" @click="openMidiEditor('clip')">
              <el-icon><EditPen /></el-icon>
            </button>
            <button title="复制片段音频" :disabled="copyingAudio" @click="copySelectedClipAudio">
              <el-icon><CopyDocument /></el-icon>
            </button>
            <button title="与时间线中的下一片段合并" :disabled="!canMergeNextClip || mergingAudio" @click="mergeSelectedClipWithNext">
              <el-icon><Connection /></el-icon>
            </button>
            <button :title="translateUiText('删除片段（Delete / Backspace）')" class="danger" :disabled="!selectedClipEditable" @click="deleteSelectedClip">
              <el-icon><Delete /></el-icon>
            </button>
          </div>
          </div>

          <div v-if="activeInspectorPanel === 'effects'" class="effects-box" data-guide="editor-effects">
            <div class="effect-scope-segment" aria-label="效果作用范围">
              <button
                type="button"
                :class="{ active: effectScope === 'clip' }"
                :disabled="!selectedClip"
                @click="setEffectScope('clip')"
              >{{ translateUiText('片段') }} <b>{{ selectedClip?.effects.length || 0 }}</b></button>
              <button
                type="button"
                :class="{ active: effectScope === 'track' }"
                :disabled="!selectedTrack"
                @click="setEffectScope('track')"
              >{{ translateUiText('整轨') }} <b>{{ selectedTrack?.effects?.length || 0 }}</b></button>
              <button
                type="button"
                :class="{ active: effectScope === 'role' }"
                :disabled="!selectedClipRoleId"
                title="先为片段分配角色"
                @click="setEffectScope('role')"
              >{{ translateUiText('角色') }} <b>{{ selectedEffectRole?.effects?.length || 0 }}</b></button>
            </div>
            <div class="effect-scope-target">
              <span>{{ translateUiText(effectScope === 'clip' ? '片段效果' : effectScope === 'track' ? '整轨效果' : '角色效果') }}</span>
              <b>{{ translateUiText(effectScopeTarget) }}</b>
            </div>

            <div v-if="effectScope === 'clip' && selectedClip" class="effects-section-head">
              <label>音量包络</label>
              <el-switch
                :model-value="!!selectedClip?.volume_envelope?.length"
                :disabled="!selectedClipEditable"
                @change="toggleVolumeEnvelope"
              />
            </div>
            <div v-if="effectScope === 'clip' && selectedClip?.volume_envelope?.length" class="envelope-list">
              <div
                v-for="(point, index) in selectedClip?.volume_envelope || []"
                :key="`${index}-${point.time}`"
                class="envelope-point"
              >
                <input
                  type="number"
                  min="0"
                  :max="selectedClipDuration"
                  step="0.01"
                  :value="round(point.time)"
                  :disabled="!selectedClipEditable"
                  @change="setEnvelopePoint(index, 'time', $event)"
                />
                <input
                  type="range"
                  min="0"
                  max="2.5"
                  step="0.01"
                  :value="point.volume"
                  :disabled="!selectedClipEditable"
                  @pointerdown="pushHistory"
                  @input="setEnvelopePointLive(index, 'volume', $event)"
                  @change="flushLiveControlSave"
                />
                <b>{{ point.volume.toFixed(2) }}x</b>
                <button
                  title="删除节点"
                  :disabled="!selectedClipEditable || (selectedClip?.volume_envelope?.length || 0) <= 2"
                  @click="removeEnvelopePoint(index)"
                >
                  <el-icon><Delete /></el-icon>
                </button>
              </div>
              <button
                class="effect-add-wide"
                :disabled="!selectedClipEditable"
                @click="addEnvelopePoint"
              >
                <el-icon><Plus /></el-icon>
                <span>节点</span>
              </button>
            </div>

            <div class="effects-section-head">
              <label>效果器</label>
            </div>
            <div class="effect-add-grid">
              <button
                v-for="effect in effectCatalog"
                :key="effect.type"
                :disabled="!effectScopeEditable"
                @click="addScopedEffect(effect.type)"
              >
                <el-icon><Plus /></el-icon>
                <span>{{ translateUiText(effect.label) }}</span>
              </button>
            </div>

            <div v-if="activeEffects.length" class="effect-rack">
              <div
                v-for="effect in activeEffects"
                :key="effect.id"
                class="effect-item"
                :class="{ 'plugin-opening': openingPluginEffectId === effect.id }"
                :aria-busy="openingPluginEffectId === effect.id"
              >
                <div class="effect-item-head">
                  <button
                    :class="{ active: effect.enabled }"
                    :disabled="!effectScopeEditable"
                    :title="effect.enabled ? '关闭效果' : '开启效果'"
                    @click="toggleScopedEffect(effect)"
                  >
                    <el-icon><SwitchButton /></el-icon>
                  </button>
                  <span>{{ effectLabel(effect.type) }}</span>
                  <button
                    class="danger"
                    :disabled="!effectScopeEditable"
                    title="删除效果"
                    @click="removeScopedEffect(effect.id)"
                  >
                    <el-icon><Delete /></el-icon>
                  </button>
                </div>
                <div v-if="effect.type === 'plugin'" class="plugin-fields">
                  <div class="plugin-library-row">
                    <el-select
                      class="vst3-select"
                      :model-value="String(effect.params.path || '')"
                      :disabled="!effectScopeEditable"
                      filterable
                      placeholder="选择 VST3 插件"
                      no-data-text="未发现 VST3 插件"
                      popper-class="editor-vst3-select-popper"
                      @change="onInlinePluginSelect(effect, $event)"
                    >
                      <el-option
                        v-if="effect.params.path && !vst3Plugins.some((item) => item.path === effect.params.path)"
                        :label="String(effect.params.path)"
                        :value="String(effect.params.path)"
                      />
                      <el-option-group v-for="group in vst3PluginGroups" :key="group.name" :label="group.name">
                        <el-option v-for="item in group.items" :key="item.path" :label="item.name" :value="item.path" />
                      </el-option-group>
                    </el-select>
                    <button :disabled="!effectScopeEditable || pluginDirectoryScanning" title="扫描 VST3 插件目录" @click="scanVst3Directory">
                      <el-icon><Search /></el-icon>
                    </button>
                  </div>
                  <div class="plugin-path-row">
                    <input
                      :value="String(effect.params.path || '')"
                      :disabled="!effectScopeEditable"
                      placeholder="VST3 / AU 路径"
                      @change="setPluginPath(effect, $event)"
                    />
                    <button
                      :disabled="!effectScopeEditable"
                      title="选择插件"
                      @click="pickPluginFile(effect)"
                    >
                      <el-icon><FolderAdd /></el-icon>
                    </button>
                  </div>
                  <div class="plugin-parameters">
                    <div class="plugin-parameters-head">
                      <span>{{ translateUiText('参数') }}</span>
                      <span v-if="pluginParametersLoading(effect)" class="plugin-parameters-status">{{ translateUiText('读取中…') }}</span>
                      <button :disabled="!effectScopeEditable" @click="togglePluginRawJson(effect.id)">
                        {{ pluginRawJsonOpen[effect.id] ? translateUiText('隐藏 JSON') : translateUiText('原始 JSON') }}
                      </button>
                    </div>
                    <div v-if="pluginParameters(effect).length" class="plugin-parameter-list">
                      <div v-for="param in pluginParameters(effect)" :key="param.id || param.index" class="plugin-parameter-row">
                        <div class="plugin-parameter-label">
                          <span>{{ param.name || param.id }}</span>
                          <b>{{ pluginParameterText(effect, param) }}</b>
                        </div>
                        <input
                          type="range"
                          min="0"
                          max="1"
                          step="0.0001"
                          :value="pluginParameterValue(effect, param)"
                          :disabled="!effectScopeEditable || !effect.enabled"
                          @pointerdown="pushHistory"
                          @input="onPluginParameterInput(effect, param, $event)"
                          @change="flushLiveControlSave"
                        />
                      </div>
                    </div>
                    <div v-else class="plugin-parameters-empty">
                      {{ pluginParametersLoading(effect) ? translateUiText('读取中…') : (pluginParameterError(effect) || translateUiText('暂无参数信息')) }}
                    </div>
                    <input
                      v-if="pluginRawJsonOpen[effect.id]"
                      :value="pluginParamJson(effect)"
                      :disabled="!effectScopeEditable"
                      placeholder='{"gain":0.5}'
                      @change="setPluginParamJson(effect, $event)"
                    />
                  </div>
                  <button
                    class="effect-add-wide"
                    :disabled="!effect.params.path || openingPluginEffectId === effect.id"
                    :title="openingPluginEffectId === effect.id ? '正在启动 VST3 插件' : '打开 VST3 原生界面'"
                    @click="openPluginDirect(effect)"
                  >
                    <el-icon :class="{ spin: openingPluginEffectId === effect.id }">
                      <component :is="openingPluginEffectId === effect.id ? Loading : SwitchButton" />
                    </el-icon>
                    <span>{{ openingPluginEffectId === effect.id ? '正在打开' : '打开插件' }}</span>
                  </button>
                </div>
                <div v-for="control in effectControls(effect)" :key="control.key" class="effect-control">
                  <div class="effect-control-label">
                    <span>{{ translateUiText(control.label) }}</span>
                    <b>{{ effectParamText(effect, control) }}</b>
                  </div>
                  <input
                    type="range"
                    :min="control.min"
                    :max="control.max"
                    :step="control.step"
                    :value="effectParamNumber(effect, control)"
                    :disabled="!effectScopeEditable || !effect.enabled"
                    @pointerdown="pushHistory"
                    @input="onEffectRangeInput(effect, control, $event)"
                    @change="flushLiveControlSave"
                  />
                </div>
              </div>
            </div>
            <div v-else class="effect-rack-empty">当前作用范围尚未添加效果</div>
          </div>

          <div v-if="activeInspectorPanel === 'vocal'" class="stem-box" data-guide="editor-vocal">
            <div class="stem-head">
              <label>人声编辑</label>
              <span class="stem-engine-badge">{{ separationEngine === 'pymss' ? 'PyMSS' : 'UVR' }}</span>
            </div>
            <div class="editor-separation-panel">
              <div class="editor-separation-label">{{ translateUiText('分离引擎') }}</div>
              <div class="editor-separation-engines">
                <button
                  type="button"
                  :class="{ active: separationEngine === 'uvr' }"
                  @click="setSeparationEngine('uvr')"
                >
                  <span class="editor-engine-mark">U</span>
                  <span>UVR</span>
                  <small>{{ translateUiText('通用') }}</small>
                </button>
                <button
                  type="button"
                  :class="{ active: separationEngine === 'pymss' }"
                  @click="setSeparationEngine('pymss')"
                >
                  <span class="editor-engine-mark">P</span>
                  <span>PyMSS</span>
                  <small>{{ translateUiText('高质量') }}</small>
                </button>
              </div>
              <template v-if="separationEngine === 'pymss'">
                <div class="editor-separation-field">
                  <div class="editor-field-head">
                    <span>{{ translateUiText('PyMSS 模型') }}</span>
                    <router-link to="/models?tab=pymss">{{ translateUiText('模型站') }} <el-icon><Right /></el-icon></router-link>
                  </div>
                  <el-select v-model="separationPymssModel" filterable :disabled="!downloadedSeparationPymssModels.length" :placeholder="translateUiText('选择已下载的模型')">
                    <el-option-group v-for="group in separationPymssModelGroups" :key="group.label" :label="group.label">
                      <el-option v-for="item in group.items" :key="item.name" :label="item.name" :value="item.name" />
                    </el-option-group>
                  </el-select>
                  <div v-if="selectedSeparationPymssModel" class="editor-pymss-model-meta">
                    <span>{{ selectedPymssCategoryLabel }}</span>
                    <span>{{ translateUiText('目标音轨') }}: {{ selectedSeparationPymssModel.target_stem ? translatePymssTargetStem(selectedSeparationPymssModel.target_stem) : translateUiText('按模型输出') }}</span>
                    <span>{{ translateUiText(selectedPymssIsGeneric ? '多音轨输出' : '人声处理') }}</span>
                  </div>
                  <span class="editor-separation-status" :class="{ ready: separationPymssStatus?.ok }">
                    <i></i>{{ translateUiText(separationStatusText) }}
                  </span>
                </div>
                <label v-if="separationHarmonyEligible" class="editor-harmony-toggle">
                  <input v-model="separationHarmonyEnabled" type="checkbox" :disabled="!separationPymssModel" />
                  <span>{{ translateUiText('分离后去混响 / 净化人声') }}</span>
                  <small>PyMSS · {{ translateUiText('去混响 / 人声净化') }}</small>
                </label>
                <div v-if="separationHarmonyEnabled" class="editor-separation-field harmony-field">
                  <div class="editor-field-head">
                    <span>{{ translateUiText('去混响 / 人声净化模型') }}</span>
                    <router-link to="/models?tab=pymss">{{ translateUiText('下载模型') }} <el-icon><Right /></el-icon></router-link>
                  </div>
                  <select v-model="separationHarmonyModel" :disabled="!downloadedSeparationHarmonyModels.length">
                    <option value="">{{ translateUiText('选择已下载的模型') }}</option>
                    <option v-for="item in downloadedSeparationHarmonyModels" :key="item.name" :value="item.name">
                      {{ item.name }}
                    </option>
                  </select>
                  <span v-if="!downloadedSeparationHarmonyModels.length" class="editor-separation-status">{{ translateUiText('请先在模型站下载去混响模型') }}</span>
                </div>
              </template>
              <span v-if="separationEngine === 'uvr'" class="editor-separation-hint">{{ translateUiText('使用编辑器默认 UVR 模型，可在翻唱工作台调整详细配置。') }}</span>
            </div>
            <el-button
              :disabled="!selectedClipEditable || separating || !separationReady"
              :loading="separating"
              round
              class="ghost-btn mini"
              @click="separateSelectedClip"
            >
              <el-icon class="el-icon--left"><MagicStick /></el-icon>{{ translateUiText(separationEngine === 'pymss' ? '用 PyMSS 分离' : '用 UVR 分离') }}
            </el-button>
            <div class="lyric-source-tabs">
              <button
                type="button"
                :class="{ active: lyricSourceMode === 'manual' }"
                @click="setLyricSourceMode('manual')"
              >
                {{ translateUiText('粘贴') }}
              </button>
              <button
                type="button"
                :class="{ active: lyricSourceMode === 'api' }"
                @click="setLyricSourceMode('api')"
              >
                API
              </button>
              <button
                type="button"
                :class="{ active: lyricSourceMode === 'file' }"
                @click="setLyricSourceMode('file')"
              >
                {{ translateUiText('文件') }}
              </button>
            </div>
            <div v-if="lyricSourceMode === 'api'" class="lyric-api-panel">
              <input v-model="lyricApiKeyword" :placeholder="translateUiText('歌曲名 / 歌手')" />
              <div class="lyric-api-row">
                <input v-model.number="lyricApiIndex" type="number" min="1" step="1" />
                <select v-model="lyricApiSource">
                  <option value="">{{ translateUiText('默认源') }}</option>
                  <option v-for="source in lyricSources" :key="source.id" :value="source.id">
                    {{ source.name }}
                  </option>
                </select>
              </div>
              <el-button
                :disabled="lyricFetching || !lyricApiKeyword.trim()"
                :loading="lyricFetching"
                round
                class="ghost-btn mini"
                @click="fetchLyricsFromApi"
              >
                {{ translateUiText('获取歌词') }}
              </el-button>
            </div>
            <div v-if="lyricSourceMode === 'file'" class="lyric-file-panel">
              <el-button
                :disabled="lyricImporting"
                :loading="lyricImporting"
                round
                class="ghost-btn mini"
                @click="importLyricsFile"
              >
                {{ translateUiText('导入 TXT / LRC') }}
              </el-button>
              <span v-if="lyricFileName" class="lyric-file-name">{{ lyricFileName }}</span>
            </div>
            <textarea v-model="lyricSplitText" class="lyric-input" rows="5" :placeholder="translateUiText('普通 TXT 每行一句，或粘贴带时间戳的 LRC')"></textarea>
            <div class="lyric-controls">
              <select v-if="lyricHasTimestamps" v-model="lyricTimeMode">
                <option value="project">{{ translateUiText('工程时间') }}</option>
                <option value="clip">{{ translateUiText('片段时间') }}</option>
              </select>
              <el-button
                :disabled="!selectedClipEditable || lyricSplitting || !lyricSplitText.trim()"
                :loading="lyricSplitting"
                round
                class="ghost-btn mini"
                @click="splitSelectedClipByLyrics"
              >
                <el-icon class="el-icon--left"><Scissor /></el-icon>{{ translateUiText(lyricHasTimestamps ? '歌词切分' : '自动切句') }}
              </el-button>
            </div>
          </div>

          <div v-if="activeInspectorPanel === 'enhance'" class="rerun-box editor-enhance-box" data-guide="editor-ai-enhance">
            <label>当前片段 AI 增强</label>
            <button type="button" class="rerun-path-picker" @click="pickEditorEnhanceReference">
              {{ baseName(editorEnhanceReference) || '选择对应的原始歌曲' }}
            </button>
            <div class="rerun-enhance-level">
              <button type="button" class="enhance-level" :class="{ active: rerunEnhanceLevel === 'basic' }" @click="rerunEnhanceLevel = 'basic'">基础层</button>
              <button type="button" class="enhance-level" :class="{ active: rerunEnhanceLevel === 'advanced' }" @click="rerunEnhanceLevel = 'advanced'">高级层</button>
            </div>
            <div class="rerun-mini"><span>设备</span><select v-model="rerunDevice"><option v-for="d in deviceOptions" :key="d.value" :value="d.value">{{ translateUiText(d.label) }}</option></select></div>
            <div class="rerun-enhance-controls">
              <div v-for="control in editorEnhanceControls" :key="control.key" class="rerun-param">
                <div class="rerun-param-label"><span>{{ translateUiText(control.label) }}</span><b>{{ Math.round(control.value() * 100) }}%</b></div>
                <input :value="control.value()" type="range" min="0" max="1" step="0.05" @input="control.set(Number(($event.target as HTMLInputElement).value))" />
              </div>
            </div>
            <span v-if="!editorEnhanceReference" class="rerun-hint">需要原始歌曲作为当前时间段的音准、节奏和动态参考。</span>
            <el-button :disabled="!selectedClipEditable || !editorEnhanceReference || enhancingClip" :loading="enhancingClip" round class="cta-btn mini" @click="enhanceSelectedClip">
              <el-icon class="el-icon--left"><MagicStick /></el-icon>增强并替换片段
            </el-button>
          </div>

          <div v-if="activeInspectorPanel === 'rerun'" class="rerun-box" data-guide="editor-rerun">
            <label>局部重推理</label>
            <div class="rerun-target-row">
              <span>目标</span>
              <el-select v-model="rerunTarget" class="rerun-target-select" size="small">
                <el-option :label="translateUiText('当前片段')" value="clip" :disabled="!selectedClip" />
                <el-option
                  :label="translateUiText(`整条音轨（${selectedTrack?.clips?.length || 0} 段）`)"
                  value="track"
                  :disabled="!selectedTrack"
                />
                <el-option :label="translateUiText('指定角色')" value="role" :disabled="!projectRoles.length" />
              </el-select>
              <el-select
                v-if="rerunTarget === 'role'"
                v-model="rerunRoleId"
                class="rerun-role-select"
                size="small"
              >
                <el-option
                  v-for="role in projectRoles"
                  :key="role.id"
                  :label="translateUiText(role.name)"
                  :value="role.id"
                />
              </el-select>
            </div>
            <p class="rerun-scope-note">
              {{ translateUiText('整轨/角色会按片段逐个重推理；片段之间的空白不会送入模型，静音片段和首尾空白会自动跳过。') }}
            </p>
            <select v-model="rerunModelId">
              <option value="">选择模型</option>
              <option v-for="m in models" :key="m.id" :value="m.id">
                {{ m.name }} · {{ modelFrameworkLabel(m.framework) }}
              </option>
            </select>
            <div v-if="rerunModelId" class="rerun-param-head">
              <span>{{ rerunFrameworkText }}</span>
              <label class="editor-manual-switch">
                <input v-model="rerunManualParamsEnabled" type="checkbox" />
                <span>全参数手动调整</span>
                <small>{{ rerunManualParamsEnabled ? '已启用' : '高级使用默认' }}</small>
              </label>
              <button type="button" title="恢复默认参数" @click="resetRerunParams">
                <el-icon><RefreshLeft /></el-icon>
              </button>
            </div>
            <div v-if="rerunModelId" class="rerun-params">
              <div class="rerun-param">
                <div class="rerun-param-label">
                  <span>变调</span>
                  <b>{{ signedRerunPitch }}</b>
                </div>
                <input v-model.number="rerunPitch" type="range" min="-12" max="12" step="1" />
              </div>
              <template v-if="!isRvcRerunModel">
                <div class="rerun-param">
                  <div class="rerun-param-label">
                    <span>{{ isSeedVcRerunModel ? '扩散步数' : isDdspRerunModel ? '采样步数' : '扩散占比' }}</span>
                    <b>{{ isDdspRerunModel ? ddspQualitySteps(rerunDiffusionRatio) : isSeedVcRerunModel ? qualitySteps(rerunDiffusionRatio) : Math.round(rerunDiffusionRatio * 100) + '%' }}</b>
                  </div>
                  <input v-model.number="rerunDiffusionRatio" type="range" min="0" max="1" step="0.05" />
                </div>
                <div v-if="isDdspRerunModel" class="rerun-param">
                  <div class="rerun-param-label">
                    <span>共振峰偏移</span>
                    <b>{{ signedRerunFormantShift }}</b>
                  </div>
                  <input v-model.number="rerunFormantShift" type="range" min="-2" max="2" step="0.05" />
                </div>
                <div v-if="isSeedVcRerunModel" class="rerun-param">
                  <div class="rerun-param-label">
                    <span>参考音频</span>
                  </div>
                  <button type="button" class="rerun-path-picker" @click="pickRerunReference">
                    {{ baseName(rerunReferenceAudio) || '选择音色参考' }}
                  </button>
                </div>
              </template>
              <template v-else>
                <div class="rerun-param">
                  <div class="rerun-param-label">
                    <span>检索比率</span>
                    <b>{{ rerunIndexRate.toFixed(2) }}</b>
                  </div>
                  <input v-model.number="rerunIndexRate" type="range" min="0" max="1" step="0.05" />
                </div>
                <div class="rerun-param">
                  <div class="rerun-param-label">
                    <span>响度融合</span>
                    <b>{{ rerunRmsMix.toFixed(2) }}</b>
                  </div>
                  <input v-model.number="rerunRmsMix" type="range" min="0" max="1" step="0.05" />
                </div>
                <div class="rerun-param">
                  <div class="rerun-param-label">
                    <span>清辅音保护</span>
                    <b>{{ rerunProtect.toFixed(2) }}</b>
                  </div>
                  <input v-model.number="rerunProtect" type="range" min="0" max="0.5" step="0.01" />
                </div>
                <div class="rerun-param">
                  <div class="rerun-param-label">
                    <span>滤波半径</span>
                    <b>{{ rerunFilterRadius }}</b>
                  </div>
                  <input v-model.number="rerunFilterRadius" type="range" min="0" max="7" step="1" />
                </div>
              </template>
              <div v-if="rerunManualParamsEnabled && (isSovitsRerunModel || isDdspRerunModel)" class="rerun-param">
                <div class="rerun-param-label">
                  <span>目标说话人 / 音色 ID</span>
                </div>
                <select v-model="rerunSpeaker" aria-label="局部重推理说话人">
                  <option value="">默认（模型首位）</option>
                  <option v-for="name in rerunSpeakerOptions" :key="name" :value="name">{{ name }}</option>
                </select>
              </div>
              <div class="rerun-mini-grid">
                <div v-if="!isSeedVcRerunModel" class="rerun-mini">
                  <span>F0</span>
                  <select v-model="rerunF0Method">
                    <option v-for="f in rerunF0Methods" :key="f" :value="f">{{ f }}</option>
                  </select>
                </div>
                <div class="rerun-mini">
                  <span>设备</span>
                  <select v-model="rerunDevice">
                    <option v-for="d in deviceOptions" :key="d.value" :value="d.value">{{ translateUiText(d.label) }}</option>
                  </select>
                </div>
                <div v-if="isRvcRerunModel" class="rerun-mini">
                  <span>版本</span>
                  <select v-if="detectedRerunRvcVersion" disabled>
                    <option>自动 · {{ detectedRerunRvcVersion }}</option>
                  </select>
                  <select v-else v-model="rerunRvcVersion">
                    <option v-for="v in rvcVersions" :key="v" :value="v">{{ v }}</option>
                  </select>
                </div>
              </div>
              <label class="rerun-enhance-toggle high-pitch-toggle">
                <input v-model="rerunHighPitchGuard" type="checkbox" />
                <span>高音保护</span>
                <small>选择性降调/复原，减少高音失真</small>
              </label>
              <div v-if="rerunManualParamsEnabled && rerunHighPitchGuard" class="rerun-param advanced-rerun-param">
                <div class="rerun-param-label">
                  <span>高音保护轮次</span>
                  <b>{{ highPitchGuardRoundsText(rerunHighPitchGuardRounds) }}</b>
                </div>
                <input v-model.number="rerunHighPitchGuardRounds" type="range" min="0" max="8" step="1" />
                <small class="rerun-hint">{{ rerunHighPitchGuardRounds === 0 ? '轮次为 0 时由系统自动接管，行为与普通模式一致' : '每轮失败后会根据实际哑音位置自动降低内部保护起点' }}</small>
              </div>
              <div v-if="rerunManualParamsEnabled" class="rerun-param advanced-rerun-param">
                <div class="rerun-param-label">
                  <span>F0 过滤阈值</span>
                  <b>{{ rerunF0FilterThreshold.toFixed(2) }}</b>
                </div>
                <input v-model.number="rerunF0FilterThreshold" type="range" min="0" max="1" step="0.01" />
              </div>
              <label class="rerun-enhance-toggle">
                <input v-model="rerunEnhanceEnabled" type="checkbox" />
                <span>重推理后自动美声</span>
              </label>
              <div v-if="rerunEnhanceEnabled" class="rerun-enhance-level">
                <button
                  type="button"
                  class="enhance-level"
                  :class="{ active: rerunEnhanceLevel === 'basic' }"
                  @click="rerunEnhanceLevel = 'basic'"
                >
                  基础层
                </button>
                <button
                  type="button"
                  class="enhance-level"
                  :class="{ active: rerunEnhanceLevel === 'advanced' }"
                  @click="rerunEnhanceLevel = 'advanced'"
                >
                  高级层
                </button>
              </div>
              <div v-if="rerunEnhanceEnabled" class="rerun-enhance-controls">
                <div class="rerun-param">
                  <div class="rerun-param-label">
                    <span>自然修音</span>
                    <b>{{ Math.round(rerunPitchCorrection * 100) }}%</b>
                  </div>
                  <input v-model.number="rerunPitchCorrection" type="range" min="0" max="1" step="0.05" />
                </div>
                <div class="rerun-param">
                  <div class="rerun-param-label">
                    <span>AI 对齐</span>
                    <b>{{ Math.round(rerunTimingAlignment * 100) }}%</b>
                  </div>
                  <input v-model.number="rerunTimingAlignment" type="range" min="0" max="1" step="0.05" />
                </div>
                <div class="rerun-param">
                  <div class="rerun-param-label">
                    <span>AI 角色共振峰</span>
                    <b>{{ Math.round(rerunTimbreFocus * 100) }}%</b>
                  </div>
                  <input v-model.number="rerunTimbreFocus" type="range" min="0" max="1" step="0.05" />
                </div>
                <div class="rerun-param">
                  <div class="rerun-param-label">
                    <span>AI EQ</span>
                    <b>{{ Math.round(rerunAiEq * 100) }}%</b>
                  </div>
                  <input v-model.number="rerunAiEq" type="range" min="0" max="1" step="0.05" />
                </div>
                <div class="rerun-param">
                  <div class="rerun-param-label">
                    <span>AI Compressor</span>
                    <b>{{ Math.round(rerunAiCompressor * 100) }}%</b>
                  </div>
                  <input v-model.number="rerunAiCompressor" type="range" min="0" max="1" step="0.05" />
                </div>
                <div class="rerun-param">
                  <div class="rerun-param-label">
                    <span>AI Exciter</span>
                    <b>{{ Math.round(rerunAiExciter * 100) }}%</b>
                  </div>
                  <input v-model.number="rerunAiExciter" type="range" min="0" max="1" step="0.05" />
                </div>
                <div class="rerun-param">
                  <div class="rerun-param-label">
                    <span>Stereo</span>
                    <b>{{ Math.round(rerunStereoWidth * 100) }}%</b>
                  </div>
                  <input v-model.number="rerunStereoWidth" type="range" min="0" max="1" step="0.05" />
                </div>
                <div class="rerun-param">
                  <div class="rerun-param-label">
                    <span>AI 响度包络</span>
                    <b>{{ Math.round(rerunLoudnessEnvelope * 100) }}%</b>
                  </div>
                  <input v-model.number="rerunLoudnessEnvelope" type="range" min="0" max="1" step="0.05" />
                </div>
              </div>
            </div>
            <span v-if="rerunGuardText" class="rerun-hint">{{ rerunGuardText }}</span>
            <el-button
              :disabled="!rerunModelId || rerunning || !canRerunTarget"
              :loading="rerunning"
              round
              class="cta-btn mini"
              @click="startRerun"
            >
              <el-icon class="el-icon--left"><Cpu /></el-icon>
              {{
                translateUiText(
                  rerunTarget === 'clip'
                    ? '替换片段'
                    : rerunTarget === 'track'
                      ? `重推理整轨（${rerunScopeCount} 段）`
                      : `重推理角色（${rerunScopeCount} 段）`,
                )
              }}
            </el-button>
            <div v-if="rerunJobId" class="rerun-progress" aria-live="polite">
              <div class="rerun-progress-head"><span>{{ translateUiText(rerunMessage || '正在处理') }}</span><b>{{ rerunProgress }}%</b></div>
              <div class="rerun-progress-track"><i :style="{ width: `${rerunProgress}%` }"></i></div>
              <pre v-if="rerunLog" class="rerun-log">{{ translateLogText(rerunLog) }}</pre>
            </div>
          </div>
        </div>

        <div v-else class="empty-side">
          <el-icon><Mouse /></el-icon>
          <span>选择一个片段</span>
        </div>
      </aside>

      <section class="timeline glass" data-guide="editor-timeline">
        <div class="timeline-top">
          <div class="timeline-main-tools">
            <div class="transport">
              <button title="回到开始" @click="seekStart"><el-icon><DArrowLeft /></el-icon></button>
              <button title="播放混音" :disabled="previewing && !playing" @click="playMix">
                <el-icon :class="{ spin: previewing || playbackBuffering }"><component :is="previewing || playbackBuffering ? Loading : playing ? VideoPause : VideoPlay" /></el-icon>
              </button>
              <button
                :class="{ active: followPlayhead }"
                :title="followPlayhead ? '关闭播放头跟随' : '重新跟随播放头'"
                :aria-pressed="followPlayhead"
                @click="togglePlayheadFollow"
              >
                <el-icon><Aim /></el-icon>
              </button>
              <span ref="playheadLabelEl" class="transport-clock">0:00</span>
            </div>
            <div class="edit-tools">
              <button
                class="split-btn"
                :disabled="!canSplitAtPlayhead"
                title="按播放头剪切并添加交叉淡化"
                @click="splitAtPlayhead"
              >
                <el-icon><Scissor /></el-icon>
                <span>剪切</span>
              </button>
              <button
                class="split-btn"
                :disabled="!canSplitBySilence || silenceSplitting"
                title="静音检测切句"
                @click="splitSelectedClipBySilence"
              >
                <el-icon><MagicStick /></el-icon>
                <span>静音切句</span>
              </button>
              <button
                class="split-btn"
                :disabled="!canMergeNextClip || mergingAudio"
                title="将所选片段与后一片段渲染合并"
                @click="mergeSelectedClipWithNext"
              >
                <el-icon><Connection /></el-icon>
                <span>{{ translateUiText(mergingAudio ? '合并中' : '合并下一段') }}</span>
              </button>
              <button
                class="split-btn"
                :disabled="!selectedTrack || copyingAudio"
                title="复制选中音轨音频"
                @click="copySelectedTrackAudio"
              >
                <el-icon><CopyDocument /></el-icon>
                <span>复制音轨</span>
              </button>
              <button
                class="split-btn"
                :disabled="!project || pastingAudio"
                title="粘贴剪贴板音频到音轨"
                @click="pasteAudioToSelectedTrack"
              >
                <el-icon><CopyDocument /></el-icon>
                <span>粘贴音频</span>
              </button>
              <span class="xf-badge">{{ cutCrossfade.toFixed(2) }}s</span>
            </div>
          </div>
          <div class="render-path" :title="renderedPath">{{ renderedPath || '未导出' }}</div>
        </div>

        <div
          ref="scrollEl"
          class="timeline-scroll"
          @pointerdown="onTimelinePointer"
          @scroll="onTimelineScroll"
          @wheel="onTimelineWheel"
        >
          <div
            ref="rulerEl"
            class="ruler"
            :style="{ width: timelineWidth + 'px' }"
            @contextmenu.prevent.stop="openTimelineContext"
          >
            <span
              v-for="tick in ticks"
              :key="tick"
              class="tick"
              :style="{ left: tick * zoom + 'px' }"
            >
              {{ fmtTick(tick) }}
            </span>
            <!-- 播放线位置用 transform 直接写 DOM，避免每帧触发整个时间轴重新渲染。 -->
            <i ref="playheadEl" class="playhead" aria-hidden="true"></i>
          </div>

          <div class="tracks" data-guide="editor-tracks" :style="{ width: timelineWidth + 'px' }">
            <div
              v-for="track in project.tracks"
              :key="track.id"
              class="track-row"
              :class="{ selected: selectedTrack?.id === track.id }"
            >
              <div
                class="track-label"
                @pointerdown.stop
                @click="selectTrack(track.id)"
                @contextmenu.prevent.stop="openTrackContext($event, track, false)"
              >
                <button :title="track.locked ? '解除轨道锁定' : '锁定轨道'" :class="{ active: track.locked }" @click="toggleTrackLock(track)">
                  <el-icon><Lock /></el-icon>
                </button>
                <button :title="track.mute ? '取消静音' : '静音轨道'" :class="{ active: track.mute }" @click="toggleTrackMute(track)">
                  <el-icon><Mute /></el-icon>
                </button>
                <button title="导入音频" :disabled="track.locked" @click="importAudioToTrack(track.id)">
                  <el-icon><FolderAdd /></el-icon>
                </button>
                <button title="粘贴音频" :disabled="track.locked || pastingAudio" @click="pasteAudioToTrack(track.id)">
                  <el-icon><CopyDocument /></el-icon>
                </button>
                <button
                  title="导出该音轨音频"
                  :disabled="!track.clips.length"
                  @click.stop="exportTrackAudio(track, 'wav')"
                >
                  <el-icon><Download /></el-icon>
                </button>
                <button title="删除音轨" class="danger" :disabled="track.locked" @click="deleteTrack(track)">
                  <el-icon><Delete /></el-icon>
                </button>
                <input
                  v-if="renamingTrackId === track.id"
                  :data-track-name-input="track.id"
                  v-model="renamingTrackName"
                  class="track-name-input"
                  type="text"
                  maxlength="80"
                  :aria-label="`重命名音轨 ${track.name}`"
                  @click.stop
                  @pointerdown.stop
                  @keydown.enter.prevent="finishRenameTrack(track)"
                  @keydown.esc.prevent="finishRenameTrack(track, true)"
                  @blur="finishRenameTrack(track)"
                />
                <span
                  v-else
                  class="track-name"
                  :title="`双击重命名：${translateUiText(track.name)}`"
                  @dblclick.stop="startRenameTrack(track)"
                >
                  <i
                    v-if="trackRole(track)"
                    class="track-role-dot"
                    :style="{ '--role-color': trackRole(track)?.color }"
                  ></i>
                  <span class="track-name-text">{{ translateUiText(track.name) }}</span>
                </span>
                <button
                  class="track-fx-btn"
                  :class="{ active: selectedTrack?.id === track.id && effectScope === 'track' }"
                  :title="translateUiText(`管理 ${track.name} 的整轨效果`)"
                  @click.stop="selectTrack(track.id, { forceEffects: true })"
                >
                  <span>FX</span><b>{{ track.effects?.length || 0 }}</b>
                </button>
              </div>

              <div
                class="track-lane"
                :data-track-id="track.id"
                @contextmenu.prevent.stop="openTrackContext($event, track, true)"
              >
                <div
                  v-for="clip in track.clips"
                  :key="clip.id"
                  class="clip"
                  :class="[
                    track.type,
                    {
                      selected: selected?.clipId === clip.id,
                      muted: clip.mute || track.mute,
                      locked: clip.locked || track.locked,
                      'has-role': !!clipRole(clip),
                      'clip-previewing': playbackMode === 'clip' && clipPlaybackClipId === clip.id,
                    },
                  ]"
                  :style="[clipStyle(clip), clipRoleStyle(clip)]"
                  @pointerdown.stop="startDrag($event, track, clip, 'move')"
                  @click.stop="selectClip(track.id, clip.id)"
                  @contextmenu.prevent.stop="openClipContext($event, track, clip)"
                >
                  <button class="handle left" @pointerdown.stop="startDrag($event, track, clip, 'start')"></button>
                  <div class="wave">
                    <ClipWaveform :peaks="waveformPeaks(clip)" />
                  </div>
                  <span v-if="clip.fade_in > 0" class="fade-guide fade-in" :style="fadeStyle(clip.fade_in, clip)"></span>
                  <span v-if="clip.fade_out > 0" class="fade-guide fade-out" :style="fadeStyle(clip.fade_out, clip)"></span>
                  <i
                    v-if="playbackMode === 'clip' && clipPlaybackClipId === clip.id"
                    :ref="setClipPreviewPlayhead"
                    class="clip-preview-playhead"
                    aria-hidden="true"
                  ></i>
                  <span v-if="clipChannel(clip) !== 'stereo'" class="channel-pill">{{ channelLabel(clipChannel(clip)) }}</span>
                  <span
                    v-if="clipRole(clip)"
                    class="role-pill"
                    :style="{ '--role-color': clipRole(clip)?.color }"
                  >
                    {{ translateUiText(clipRole(clip)?.name || '') }}
                  </span>
                  <span class="clip-name">{{ translateUiText(clip.name) }}</span>
                  <button class="handle right" @pointerdown.stop="startDrag($event, track, clip, 'end')"></button>
                </div>
              </div>
            </div>
          </div>
        </div>

        <Teleport to="body">
          <div
            v-if="contextMenu.visible"
            ref="contextMenuEl"
            class="editor-context-menu"
            :style="{ left: contextMenu.x + 'px', top: contextMenu.y + 'px' }"
            role="menu"
            :aria-label="contextMenuLabel"
            @pointerdown.stop
            @contextmenu.prevent
          >
            <template v-for="item in contextMenuItems" :key="item.id">
              <i v-if="item.separatorBefore" class="context-separator" aria-hidden="true"></i>
              <button
                type="button"
                role="menuitem"
                :class="{ danger: item.danger }"
                :disabled="item.disabled"
                @click="runContextMenuItem(item)"
              >
                <el-icon><component :is="item.icon" /></el-icon>
                <span>{{ translateUiText(item.label) }}</span>
                <kbd v-if="item.shortcut">{{ item.shortcut }}</kbd>
              </button>
            </template>
          </div>
        </Teleport>
      </section>
    </div>

    <div v-else-if="initialLoading" class="empty-state glass editor-loading-state">
      <el-icon class="spin"><Loading /></el-icon>
      <p>{{ initialLoadingText }}</p>
    </div>

    <div v-else class="empty-state glass">
      <el-icon><Scissor /></el-icon>
      <p>暂无编辑工程</p>
      <el-button round class="cta-btn" @click="importAudio">
        <el-icon class="el-icon--left"><FolderAdd /></el-icon>导入音频
      </el-button>
    </div>
      </div>
      <aside v-if="project" class="ai-dock" :class="{ closed: !aiPanelOpen, maximized: aiPanelMaximized }">
        <AiEditorPanel
          v-model="aiPanelOpen"
          :maximized="aiPanelMaximized"
          :project="project"
          :selection="aiSelectionContext"
          :get-playhead="currentPlayhead"
          :time-range="aiTimeRange"
          :ensure-saved="flushProjectSaves"
          @close="aiPanelOpen = false"
          @toggle-maximize="toggleAiMaximized"
          @started="onAiStarted"
          @applied="onAiProjectApplied"
        />
      </aside>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, onUpdated, reactive, ref, shallowRef, watch, type Component } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { storeToRefs } from 'pinia'
import {
  Aim,
  Close,
  CopyDocument,
  Connection,
  Cpu,
  DArrowLeft,
  Delete,
  Download,
  EditPen,
  Files,
  FolderAdd,
  Loading,
  Lock,
  MagicStick,
  Mouse,
  Mute,
  MoreFilled,
  Operation,
  Plus,
  RefreshLeft,
  RefreshRight,
  Right,
  Search,
  Scissor,
  SwitchButton,
  VideoPause,
  VideoPlay,
} from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox, ElNotification } from 'element-plus'
import EditorImportTrackDialog from '@/components/editor/EditorImportTrackDialog.vue'
import ClipWaveform from '@/components/editor/ClipWaveform.vue'
import EditorPluginDialog from '@/components/editor/EditorPluginDialog.vue'
import EditorRoleManager from '@/components/editor/EditorRoleManager.vue'
import AiEditorPanel from '@/components/editor/AiEditorPanel.vue'
import MidiEditorDialog from '@/components/editor/MidiEditorDialog.vue'
import TimelineTemplatePanel from '@/components/editor/TimelineTemplatePanel.vue'
import { api } from '@/api'
import { translateLogText, translatePymssCategory, translatePymssTargetStem, translateUiText, useI18n } from '@/i18n'
import { useModelsStore } from '@/stores/models'
import { useSystemStore } from '@/stores/system'
import { f0MethodsForFramework, normalizeF0Method } from '@/utils/f0'
import { isDeleteShortcut, isTextEditingTarget } from '@/utils/keyboard'
import { createFrameTask } from '@/utils/frame'
import type { MidiNote } from '@/utils/midi'
import type {
  AiEditorSelectionContext,
  EditorClip,
  EditorClipChannel,
  EditorClipEffect,
  EditorEffectType,
  EditorPluginHostStatus,
  EditorPluginInspectResult,
  EditorMidiClipSpan,
  EditorMidiInstrument,
  EditorMidiInstrumentFamily,
  EditorMidiSession,
  EditorMidiSessionResult,
  EditorProject,
  EditorRole,
  EditorTimelineTemplate,
  EditorTrack,
  EditorVolumeEnvelopePoint,
  InferenceParams,
  EditorSeparationOptions,
  PymssModel,
  PymssStatus,
} from '@/api'

defineOptions({ name: 'AudioEditorPage' })

type DragMode = 'move' | 'start' | 'end'
type PlaybackMode = 'none' | 'mix' | 'clip'
type EffectScope = 'clip' | 'track' | 'role'
type LyricSourceMode = 'manual' | 'api' | 'file'
type InspectorPanel = 'clip' | 'effects' | 'vocal' | 'rerun' | 'enhance'
interface Selection { trackId: string; clipId: string }
interface DragState {
  mode: DragMode
  startX: number
  startY: number
  trackId: string
  clipId: string
  original: EditorClip
  originalTrackIndex: number
}
type ContextMenuKind = 'clip' | 'track' | 'timeline'
interface ContextMenuState {
  visible: boolean
  x: number
  y: number
  kind: ContextMenuKind
  trackId: string
  clipId: string
}
interface ContextMenuItem {
  id: string
  label: string
  icon: Component
  shortcut?: string
  disabled?: boolean
  danger?: boolean
  separatorBefore?: boolean
  run: () => void | Promise<void>
}
interface RerunPrefs {
  manualParamsEnabled?: boolean
  pitch?: number
  formantShift?: number
  f0Method?: string
  indexRate?: number
  rmsMix?: number
  diffusionRatio?: number
  device?: string
  protect?: number
  filterRadius?: number
  rvcVersion?: string
  referenceAudio?: string
  speaker?: string
  highPitchGuardRounds?: number
  f0FilterThreshold?: number
  enhanceEnabled?: boolean
  enhanceLevel?: 'basic' | 'advanced'
  pitchCorrection?: number
  timingAlignment?: number
  timbreFocus?: number
  aiEq?: number
  aiCompressor?: number
  aiExciter?: number
  stereoWidth?: number
  loudnessEnvelope?: number
  autoHighPitchGuard?: boolean
}
interface SeparationPrefs {
  engine?: 'uvr' | 'pymss'
  pymssModel?: string
  harmonyEnabled?: boolean
  harmonyModel?: string
}
interface EffectControl {
  key: string
  label: string
  min: number
  max: number
  step: number
  default: number
  unit?: string
  digits?: number
}
interface EffectDefinition {
  type: EditorEffectType
  label: string
  defaults: Record<string, unknown>
  controls: EffectControl[]
}

const router = useRouter()
const route = useRoute()
const { locale } = useI18n()
const modelsStore = useModelsStore()
const systemStore = useSystemStore()
const { models } = storeToRefs(modelsStore)

const project = ref<EditorProject | null>(null)
const initialLoading = ref(true)
const initialLoadingText = ref('正在打开编辑工程')
const selected = ref<Selection | null>(null)
const effectRoleId = ref('')
// 峰值数组只整体替换、从不原地修改，用 shallowRef 避免把几千个采样点
// 逐个包成响应式代理（波形加载后要遍历它们生成 SVG path）。
const waveformMap = shallowRef<Record<string, number[]>>({})
const zoom = ref(64)
const snapEnabled = ref(true)
const cutCrossfade = ref(0.08)
const silenceThresholdDb = ref(-40)
const minSilenceSeconds = ref(0.35)
const silenceMinClipSeconds = ref(0.45)
const playhead = ref(0)
const clipPreviewPosition = ref(0)
const playing = ref(false)
const previewing = ref(false)
const playbackBuffering = ref(false)
const followPlayhead = ref(true)
const copyingAudio = ref(false)
const mergingAudio = ref(false)
const pastingAudio = ref(false)
const rerunning = ref(false)
const rerunJobId = ref('')
const rerunProgress = ref(0)
const rerunMessage = ref('')
const rerunLog = ref('')
const enhancingClip = ref(false)
const silenceSplitting = ref(false)
const separating = ref(false)
const separationEngine = ref<'uvr' | 'pymss'>('uvr')
const separationPymssModels = ref<PymssModel[]>([])
const separationPymssModel = ref('')
const separationHarmonyEnabled = ref(false)
const separationHarmonyModel = ref('')
const separationPymssStatus = ref<PymssStatus | null>(null)
const lyricSplitting = ref(false)
const lyricSplitText = ref('')
const lyricTimeMode = ref<'project' | 'clip'>('project')
const lyricSourceMode = ref<LyricSourceMode>('manual')
const lyricApiKeyword = ref('')
const lyricApiIndex = ref(1)
const lyricApiSource = ref('')
const lyricSources = ref<{ id: string; name: string }[]>([])
const lyricFetching = ref(false)
const lyricImporting = ref(false)
const lyricFileName = ref('')
const lyricHasTimestamps = computed(() => /\[\d{1,3}:\d{1,2}(?:[.:]\d{1,3})?\]/.test(lyricSplitText.value))
const importTrackDialogOpen = ref(false)
const importTargetTrackId = ref('')
const pluginDialogOpen = ref(false)
const aiPanelOpen = ref(false)
const aiPanelMaximized = ref(false)
watch(aiPanelOpen, (open) => {
  if (!open) aiPanelMaximized.value = false
})
// 本地编辑序号：AI 请求开始时记下，AI 结果返回时若已变化，就说明人和 AI 同时改了工程。
let localEditSeq = 0
let aiBaseLocalSeq = 0
const inspectorDrawerOpen = ref(localStorage.getItem('xb-editor-inspector-open') !== '0')
watch(inspectorDrawerOpen, (open) => {
  localStorage.setItem('xb-editor-inspector-open', open ? '1' : '0')
})
const activePluginEffectId = ref('')
const pluginHostStatus = ref<EditorPluginHostStatus | null>(null)
const pluginInspectResult = ref<EditorPluginInspectResult | null>(null)
const pluginHostLoading = ref(false)
interface EditorPluginParameterInfo {
  id?: string
  index?: number
  name?: string
  value?: number
  default?: number
  text?: string
  discrete?: boolean
  boolean?: boolean
  samples?: Array<{ value?: number; text?: string }>
}
const pluginParametersByPath = ref<Record<string, EditorPluginParameterInfo[]>>({})
const pluginParameterLoading = reactive<Record<string, boolean>>({})
const pluginParameterErrors = reactive<Record<string, string>>({})
const pluginRawJsonOpen = reactive<Record<string, boolean>>({})
const pluginInspectPromises = new Map<string, Promise<void>>()
const pluginWindowSessionId = ref('')
const openingPluginEffectId = ref('')
const vst3Plugins = ref<Array<{ name: string; path: string; collection: string }>>([])
const pluginDirectoryScanning = ref(false)
const pluginMonitorClipId = ref('')
const pluginMonitorTimelineStart = ref(0)
const nativeSeekRevision = ref(0)
const playbackMode = ref<PlaybackMode>('none')
const timelineSeeking = ref(false)
const contextMenuEl = ref<HTMLElement | null>(null)
const contextMenu = ref<ContextMenuState>({
  visible: false,
  x: 0,
  y: 0,
  kind: 'timeline',
  trackId: '',
  clipId: '',
})
const activeInspectorPanel = ref<InspectorPanel>('clip')
const effectScope = ref<EffectScope>('clip')
const rerunModelId = ref('')
const rerunTarget = ref<'clip' | 'track' | 'role'>('clip')
const rerunRoleId = ref('')
const renamingTrackId = ref('')
const renamingTrackName = ref('')
const renderedPath = ref('')
const audioPrimaryEl = ref<HTMLAudioElement | null>(null)
const audioSecondaryEl = ref<HTMLAudioElement | null>(null)
const activeAudioSlot = ref<0 | 1>(0)
const audioEl = computed(() => activeAudioSlot.value === 0 ? audioPrimaryEl.value : audioSecondaryEl.value)
const nativeRealtimeReady = computed(() => {
  const monitor = pluginHostStatus.value?.monitor
  return !!pluginWindowSessionId.value
    && !!pluginHostStatus.value?.realtime_ready
    && !!monitor?.audio_output_ready
})
const scrollEl = ref<HTMLElement | null>(null)
const rulerEl = ref<HTMLElement | null>(null)
const playheadEl = ref<HTMLElement | null>(null)
const playheadLabelEl = ref<HTMLElement | null>(null)
const clipPreviewPlayheadEl = ref<HTMLElement | null>(null)
const history = ref<EditorProject[]>([])
const future = ref<EditorProject[]>([])
const drag = ref<DragState | null>(null)
let clipStopTimer: ReturnType<typeof setTimeout> | null = null
let rerunPollTimer: ReturnType<typeof setInterval> | null = null
let clipPlaybackClipId = ''
let clipPreviewFrame = 0
let mixPlayheadFrame = 0
let lastPlayToggleAt = 0
let mixPreviewRequestId = 0
let clipPreviewRequestId = 0
let activeMixSignature = ''
let pendingMixSignature = ''
let liveMixRefreshTimer: ReturnType<typeof setTimeout> | null = null
let liveMixRenderInFlight = false
let mixPreloadPromise: Promise<string> | null = null
let mixPreloadSignature = ''
let cachedMixData = ''
let cachedMixSignature = ''
let programmaticTimelineScroll = false
let programmaticScrollFrame = 0
let lastTimelineScrollLeft = 0
let liveControlSaveTimer: ReturnType<typeof setTimeout> | null = null
let projectSaveChain: Promise<void> = Promise.resolve()
let pluginStateSyncTimer: ReturnType<typeof setInterval> | null = null
let pluginStateSyncInFlight = false
let pluginSafetyWarningShown = false
let waveformZoomTimer: ReturnType<typeof setTimeout> | null = null
let deferredWaveformTimer: ReturnType<typeof setTimeout> | null = null
let visibleWaveformTimer: ReturnType<typeof setTimeout> | null = null
let projectLoadRequestId = 0
let activeProjectLoadKey = ''
let editorDependenciesStarted = false
let vst3AutoScanPromise: Promise<void> | null = null
const waveformLoading = new Set<string>()
const waveformQueue: Array<{ clip: EditorClip; key: string; projectId: string; resolve: () => void }> = []
let waveformWorkers = 0
const MAX_WAVEFORM_WORKERS = 3

const fallbackPeaks = Array.from({ length: 56 }, (_, i) => 0.18 + Math.abs(Math.sin(i * 0.33)) * 0.5)
const MIN_RERUN_CLIP_SECONDS = 1
const PLAY_TOGGLE_DEBOUNCE_MS = 350
const LIVE_MIX_REFRESH_DEBOUNCE_MS = 90
const LIVE_CONTROL_SAVE_DEBOUNCE_MS = 120
const MIX_CROSSFADE_MS = 90
// 预览渲染/实时切换的看门狗：后端卡住或页面被挂起（requestAnimationFrame
// 暂停）时，必须让 previewing 复位，否则播放按钮会一直处于禁用状态。
const PREVIEW_RENDER_TIMEOUT_MS = 30_000
const CROSSFADE_WATCHDOG_MS = MIX_CROSSFADE_MS + 1_200
const PLAY_START_TIMEOUT_MS = 15_000
const PLUGIN_STATE_SYNC_INTERVAL_MS = 200
const TRACK_LABEL_WIDTH = 160
const ZOOM_MIN = 24
const ZOOM_MAX = 180
const ZOOM_STEP = 4
const RERUN_PREFS_KEY = 'xb-editor-rerun-params'
const SEPARATION_PREFS_KEY = 'xb-editor-separation-params'
const rerunFramework = () => models.value.find((m) => m.id === rerunModelId.value)?.framework || 'so-vits-svc'
const rerunF0Methods = computed(() => f0MethodsForFramework(rerunFramework()))
const deviceOptions = computed(() => systemStore.optionsForFramework(rerunFramework()))
const rvcVersions = ['v2', 'v1', 'v3']
const channelOptions: { value: EditorClipChannel; label: string; title: string }[] = [
  { value: 'stereo', label: '双', title: '双声道' },
  { value: 'left', label: 'L', title: '左声道' },
  { value: 'right', label: 'R', title: '右声道' },
]
const effectCatalog: EffectDefinition[] = [
  {
    type: 'reverb',
    label: '混响',
    defaults: { room_size: 0.45, damping: 0.35, wet_level: 0.18, dry_level: 0.88, width: 0.8 },
    controls: [
      { key: 'room_size', label: '空间', min: 0, max: 1, step: 0.01, default: 0.45, digits: 2 },
      { key: 'damping', label: '阻尼', min: 0, max: 1, step: 0.01, default: 0.35, digits: 2 },
      { key: 'wet_level', label: '湿声', min: 0, max: 1, step: 0.01, default: 0.18, digits: 2 },
    ],
  },
  {
    type: 'denoise',
    label: '降噪',
    defaults: { noise_floor_db: -35, reduction_db: 12 },
    controls: [
      { key: 'noise_floor_db', label: '噪声底', min: -80, max: -20, step: 1, default: -35, unit: 'dB' },
      { key: 'reduction_db', label: '强度', min: 0, max: 36, step: 1, default: 12, unit: 'dB' },
    ],
  },
  {
    type: 'noise_gate',
    label: '门限',
    defaults: { threshold_db: -42, ratio: 2.5, attack_ms: 5, release_ms: 120 },
    controls: [
      { key: 'threshold_db', label: '阈值', min: -96, max: 0, step: 1, default: -42, unit: 'dB' },
      { key: 'ratio', label: '比率', min: 1, max: 20, step: 0.1, default: 2.5, digits: 1 },
      { key: 'release_ms', label: '释放', min: 1, max: 500, step: 1, default: 120, unit: 'ms' },
    ],
  },
  {
    type: 'compressor',
    label: '压缩',
    defaults: { threshold_db: -18, ratio: 2.5, attack_ms: 8, release_ms: 120 },
    controls: [
      { key: 'threshold_db', label: '阈值', min: -60, max: 0, step: 1, default: -18, unit: 'dB' },
      { key: 'ratio', label: '比率', min: 1, max: 20, step: 0.1, default: 2.5, digits: 1 },
      { key: 'release_ms', label: '释放', min: 1, max: 500, step: 1, default: 120, unit: 'ms' },
    ],
  },
  {
    type: 'eq',
    label: 'EQ',
    defaults: { frequency_hz: 1200, gain_db: 0, q: 1 },
    controls: [
      { key: 'frequency_hz', label: '频点', min: 20, max: 16000, step: 10, default: 1200, unit: 'Hz' },
      { key: 'gain_db', label: '增益', min: -24, max: 24, step: 0.5, default: 0, unit: 'dB', digits: 1 },
      { key: 'q', label: 'Q', min: 0.1, max: 12, step: 0.1, default: 1, digits: 1 },
    ],
  },
  {
    type: 'highpass',
    label: '高通',
    defaults: { cutoff_frequency_hz: 80 },
    controls: [
      { key: 'cutoff_frequency_hz', label: '截止', min: 10, max: 1000, step: 5, default: 80, unit: 'Hz' },
    ],
  },
  {
    type: 'lowpass',
    label: '低通',
    defaults: { cutoff_frequency_hz: 16000 },
    controls: [
      { key: 'cutoff_frequency_hz', label: '截止', min: 1000, max: 22000, step: 50, default: 16000, unit: 'Hz' },
    ],
  },
  {
    type: 'delay',
    label: '延迟',
    defaults: { delay_seconds: 0.18, feedback: 0.18, mix: 0.18 },
    controls: [
      { key: 'delay_seconds', label: '时间', min: 0, max: 1.5, step: 0.01, default: 0.18, unit: 's', digits: 2 },
      { key: 'feedback', label: '反馈', min: 0, max: 0.95, step: 0.01, default: 0.18, digits: 2 },
      { key: 'mix', label: '混合', min: 0, max: 1, step: 0.01, default: 0.18, digits: 2 },
    ],
  },
  {
    type: 'chorus',
    label: '合唱',
    defaults: { rate_hz: 0.8, depth: 0.25, mix: 0.22 },
    controls: [
      { key: 'rate_hz', label: '速率', min: 0.01, max: 5, step: 0.01, default: 0.8, unit: 'Hz', digits: 2 },
      { key: 'depth', label: '深度', min: 0, max: 1, step: 0.01, default: 0.25, digits: 2 },
      { key: 'mix', label: '混合', min: 0, max: 1, step: 0.01, default: 0.22, digits: 2 },
    ],
  },
  {
    type: 'limiter',
    label: '限幅',
    defaults: { threshold_db: -1, release_ms: 80 },
    controls: [
      { key: 'threshold_db', label: '上限', min: -30, max: 0, step: 0.5, default: -1, unit: 'dB', digits: 1 },
      { key: 'release_ms', label: '释放', min: 1, max: 500, step: 1, default: 80, unit: 'ms' },
    ],
  },
  {
    type: 'gain',
    label: '增益',
    defaults: { gain_db: 0 },
    controls: [{ key: 'gain_db', label: '增益', min: -24, max: 24, step: 0.5, default: 0, unit: 'dB', digits: 1 }],
  },
  {
    type: 'plugin',
    label: '插件',
    defaults: { path: '', parameters: {} },
    controls: [],
  },
]
const DEFAULT_ROLE_COLOR = '#4f8cff'
const rolePalette = ['#4f8cff', '#ff7aa8', '#2fc7a1', '#f3a13b', '#8c7cf6', '#16b8a6']
const timelineTemplates: EditorTimelineTemplate[] = [
  {
    id: 'solo',
    name: '独唱基础',
    description: '主唱、人声、伴奏三轨结构',
    roles: [{ name: '主唱', color: '#4f8cff' }],
    tracks: [
      { name: '主唱轨', type: 'vocal', roleIndex: 0 },
      { name: '人声参考', type: 'source' },
      { name: '伴奏轨', type: 'bgm' },
    ],
  },
  {
    id: 'duet',
    name: '双人对唱',
    description: 'A/B 两个角色分轨编排',
    roles: [
      { name: '角色 A', color: '#4f8cff' },
      { name: '角色 B', color: '#ff7aa8' },
    ],
    tracks: [
      { name: '角色 A 轨', type: 'vocal', roleIndex: 0 },
      { name: '角色 B 轨', type: 'vocal', roleIndex: 1 },
      { name: '合唱叠加', type: 'ai' },
      { name: '伴奏轨', type: 'bgm' },
    ],
  },
  {
    id: 'harmony',
    name: '主唱 + 和声',
    description: '主旋律、和声、气声铺底',
    roles: [
      { name: '主唱', color: '#4f8cff' },
      { name: '和声', color: '#2fc7a1', pitch: 3 },
      { name: '气声', color: '#8c7cf6' },
    ],
    tracks: [
      { name: '主唱轨', type: 'vocal', roleIndex: 0 },
      { name: '和声轨', type: 'ai', roleIndex: 1 },
      { name: '气声铺底', type: 'effect', roleIndex: 2 },
      { name: '伴奏轨', type: 'bgm' },
    ],
  },
  {
    id: 'drama',
    name: '三角色剧情',
    description: '旁白、角色与合唱分层',
    roles: [
      { name: '旁白', color: '#f3a13b' },
      { name: '角色 A', color: '#4f8cff' },
      { name: '角色 B', color: '#ff7aa8' },
    ],
    tracks: [
      { name: '旁白轨', type: 'source', roleIndex: 0 },
      { name: '角色 A 轨', type: 'vocal', roleIndex: 1 },
      { name: '角色 B 轨', type: 'vocal', roleIndex: 2 },
      { name: '合唱 / 群像', type: 'ai' },
      { name: '环境音效', type: 'effect' },
    ],
  },
]

function loadRerunPrefs(): RerunPrefs {
  try {
    const raw = localStorage.getItem(RERUN_PREFS_KEY)
    return raw ? JSON.parse(raw) as RerunPrefs : {}
  } catch {
    return {}
  }
}
function loadSeparationPrefs(): SeparationPrefs {
  try {
    const raw = localStorage.getItem(SEPARATION_PREFS_KEY)
    return raw ? JSON.parse(raw) as SeparationPrefs : {}
  } catch {
    return {}
  }
}
function prefNum(value: unknown, fallback: number, min: number, max: number) {
  const n = typeof value === 'number' && Number.isFinite(value) ? value : fallback
  return Math.max(min, Math.min(max, n))
}
function prefStr(value: unknown, fallback: string, allowed?: string[]) {
  const next = typeof value === 'string' && value ? value : fallback
  return allowed && !allowed.includes(next) ? fallback : next
}
const rerunPrefs = loadRerunPrefs()
const separationPrefs = loadSeparationPrefs()
separationEngine.value = separationPrefs.engine === 'pymss' ? 'pymss' : 'uvr'
separationPymssModel.value = separationPrefs.pymssModel || ''
separationHarmonyEnabled.value = separationPrefs.harmonyEnabled === true
separationHarmonyModel.value = separationPrefs.harmonyModel || ''
const rerunPitch = ref(prefNum(rerunPrefs.pitch, 0, -12, 12))
const rerunFormantShift = ref(prefNum(rerunPrefs.formantShift, 0, -2, 2))
const rerunF0Method = ref(normalizeF0Method('so-vits-svc', prefStr(rerunPrefs.f0Method, 'rmvpe')))
const rerunIndexRate = ref(prefNum(rerunPrefs.indexRate, 0.75, 0, 1))
const rerunRmsMix = ref(prefNum(rerunPrefs.rmsMix, 0.25, 0, 1))
const rerunDiffusionRatio = ref(prefNum(rerunPrefs.diffusionRatio, 0.5, 0, 1))
const rerunDevice = ref(prefStr(rerunPrefs.device, 'auto', deviceOptions.value.map((d) => d.value)))
const rerunProtect = ref(prefNum(rerunPrefs.protect, 0.33, 0, 0.5))
const rerunFilterRadius = ref(prefNum(rerunPrefs.filterRadius, 3, 0, 7))
const rerunRvcVersion = ref(prefStr(rerunPrefs.rvcVersion, 'v2', rvcVersions))
const rerunReferenceAudio = ref(prefStr(rerunPrefs.referenceAudio, ''))
const rerunManualParamsEnabled = ref(rerunPrefs.manualParamsEnabled === true)
const rerunSpeaker = ref(prefStr(rerunPrefs.speaker, ''))
const rerunHighPitchGuardRounds = ref(prefNum(rerunPrefs.highPitchGuardRounds, 3, 0, 8))
const rerunF0FilterThreshold = ref(prefNum(rerunPrefs.f0FilterThreshold, 0.05, 0, 1))
const rerunHighPitchGuard = ref(rerunPrefs.autoHighPitchGuard !== false)
const editorEnhanceReference = ref('')
const rerunEnhanceEnabled = ref(Boolean(rerunPrefs.enhanceEnabled))
const rerunEnhanceLevel = ref<'basic' | 'advanced'>(
  rerunPrefs.enhanceLevel === 'advanced' ? 'advanced' : 'basic',
)
const rerunPitchCorrection = ref(prefNum(rerunPrefs.pitchCorrection, 0.45, 0, 1))
const rerunTimingAlignment = ref(prefNum(rerunPrefs.timingAlignment, 0.45, 0, 1))
const rerunTimbreFocus = ref(prefNum(rerunPrefs.timbreFocus, 0.60, 0, 1))
const rerunAiEq = ref(prefNum(rerunPrefs.aiEq, 0.55, 0, 1))
const rerunAiCompressor = ref(prefNum(rerunPrefs.aiCompressor, 0.45, 0, 1))
const rerunAiExciter = ref(prefNum(rerunPrefs.aiExciter, 0.25, 0, 1))
const rerunStereoWidth = ref(prefNum(rerunPrefs.stereoWidth, 0.30, 0, 1))
const rerunLoudnessEnvelope = ref(prefNum(rerunPrefs.loudnessEnvelope, 0.58, 0, 1))
const editorEnhanceControls = [
  { key: 'pitch_correction', label: '自然修音', value: () => rerunPitchCorrection.value, set: (value: number) => { rerunPitchCorrection.value = value } },
  { key: 'timing_alignment', label: 'AI 对齐', value: () => rerunTimingAlignment.value, set: (value: number) => { rerunTimingAlignment.value = value } },
  { key: 'timbre_focus', label: '角色音色', value: () => rerunTimbreFocus.value, set: (value: number) => { rerunTimbreFocus.value = value } },
  { key: 'ai_eq', label: 'AI EQ', value: () => rerunAiEq.value, set: (value: number) => { rerunAiEq.value = value } },
  { key: 'ai_compressor', label: 'AI 压缩', value: () => rerunAiCompressor.value, set: (value: number) => { rerunAiCompressor.value = value } },
  { key: 'ai_exciter', label: 'AI 激励', value: () => rerunAiExciter.value, set: (value: number) => { rerunAiExciter.value = value } },
  { key: 'stereo_width', label: '立体声宽度', value: () => rerunStereoWidth.value, set: (value: number) => { rerunStereoWidth.value = value } },
  { key: 'loudness_envelope', label: '响度包络', value: () => rerunLoudnessEnvelope.value, set: (value: number) => { rerunLoudnessEnvelope.value = value } },
]

const selectedTrack = computed(() => {
  if (!project.value || !selected.value) return null
  return project.value.tracks.find((t) => t.id === selected.value?.trackId) || null
})
const selectedClip = computed(() => {
  const track = selectedTrack.value
  if (!track || !selected.value) return null
  return track.clips.find((c) => c.id === selected.value?.clipId) || null
})
const projectRoles = computed(() => project.value?.roles || [])
const assignedClipRoleId = computed(() => roleIdFromMetadata(selectedClip.value?.metadata))
const selectedClipRoleId = computed(() =>
  assignedClipRoleId.value || roleIdFromMetadata(selectedTrack.value?.metadata),
)
const selectedTrackRoleId = computed(() => roleIdFromMetadata(selectedTrack.value?.metadata))
const selectedEffectRole = computed(() => roleById(effectRoleId.value || selectedClipRoleId.value))
const aiSelectionContext = computed<AiEditorSelectionContext>(() => {
  const clip = selectedClip.value
  const track = selectedTrack.value
  const roleId = (effectScope.value === 'role' ? effectRoleId.value : '') || selectedClipRoleId.value
  const roleName = roleId ? roleById(roleId)?.name : ''
  if (clip && track) {
    return {
      kind: 'clip',
      track_id: track.id,
      track_name: track.name,
      clip_id: clip.id,
      clip_name: clip.name,
      ...(roleId ? { role_id: roleId, role_name: roleName } : {}),
    }
  }
  if (track) {
    return {
      kind: 'track',
      track_id: track.id,
      track_name: track.name,
      ...(roleId ? { role_id: roleId, role_name: roleName } : {}),
    }
  }
  if (roleId) return { role_id: roleId, role_name: roleName }
  return {}
})
const aiTimeRange = computed(() => {
  const clip = selectedClip.value
  if (!clip) return undefined
  return { start: clip.start, end: clip.end }
})
// 播放头每帧变化；用函数按需读取，避免把 playhead 作为 prop 让父组件按帧渲染。
function currentPlayhead() {
  return playhead.value
}
const activeEffects = computed(() => {
  if (effectScope.value === 'track') return selectedTrack.value?.effects || []
  if (effectScope.value === 'role') return selectedEffectRole.value?.effects || []
  return selectedClip.value?.effects || []
})
const activePluginEffect = computed(() => {
  if (!activePluginEffectId.value) return null
  return activeEffects.value.find((effect) => effect.id === activePluginEffectId.value) || null
})
const activePluginPath = computed(() => String(activePluginEffect.value?.params.path || ''))
const vst3PluginGroups = computed(() => {
  const groups = new Map<string, typeof vst3Plugins.value>()
  for (const plugin of vst3Plugins.value) {
    const name = plugin.collection || '未分组'
    groups.set(name, [...(groups.get(name) || []), plugin])
  }
  return [...groups.entries()].map(([name, items]) => ({ name, items }))
})
const activeTemplateId = computed(() => {
  const value = project.value?.metadata?.timeline_template_id
  return typeof value === 'string' ? value : ''
})
const exportLabel = computed(() =>
  project.value?.metadata?.export_mode === 'vocal' ? '导出人声' : '导出',
)
const savingToWorks = ref(false)
/** 选中音轨有片段时才允许导出单轨。 */
const canExportTrack = computed(() => Boolean(selectedTrack.value?.clips?.length))
const selectedClipDuration = computed(() => {
  const clip = selectedClip.value
  return clip ? Math.max(0, clip.end - clip.start) : 0
})
const downloadedSeparationPymssModels = computed(() =>
  separationPymssModels.value.filter((item) => item.downloaded),
)
const selectedSeparationPymssModel = computed(() =>
  separationPymssModels.value.find((item) => item.name === separationPymssModel.value),
)
const selectedPymssIsGeneric = computed(() => selectedSeparationPymssModel.value?.purpose !== 'vocal_separation' && selectedSeparationPymssModel.value?.purpose !== 'dereverb' && selectedSeparationPymssModel.value?.purpose !== 'harmony_removal')
const selectedPymssCategoryLabel = computed(() => {
  const item = selectedSeparationPymssModel.value
  if (!item) return ''
  return translatePymssCategory(item.primary_category, item.secondary_category, item.category_label || item.category || 'PyMSS')
})
const separationHarmonyEligible = computed(() =>
  selectedSeparationPymssModel.value?.purpose === 'vocal_separation',
)
const separationPymssModelGroups = computed(() => {
  const groups = new Map<string, PymssModel[]>()
  for (const item of downloadedSeparationPymssModels.value) {
    const label = translatePymssCategory(item.primary_category, item.secondary_category, item.primary_category_label || item.category_label || item.category || 'PyMSS')
    const values = groups.get(label) || []
    values.push(item)
    groups.set(label, values)
  }
  return [...groups.entries()]
    .sort((a, b) => a[0].localeCompare(b[0]))
    .map(([label, items]) => ({ label, items: items.sort((a, b) => a.name.localeCompare(b.name)) }))
})
const downloadedSeparationHarmonyModels = computed(() =>
  separationPymssModels.value.filter((item) => (item.purpose === 'dereverb' || item.purpose === 'harmony_removal') && item.downloaded),
)
const separationReady = computed(() =>
  separationEngine.value === 'uvr'
    || (
      downloadedSeparationPymssModels.value.some((item) => item.name === separationPymssModel.value)
      && separationPymssStatus.value?.ok === true
      && (!separationHarmonyEnabled.value
        || downloadedSeparationHarmonyModels.value.some((item) => item.name === separationHarmonyModel.value))
    ),
)
const separationStatusText = computed(() => {
  if (separationEngine.value === 'uvr') return '使用现有 UVR 分离配置'
  if (!separationPymssModel.value) return '请先在模型站下载 PyMSS 模型'
  if (!separationPymssStatus.value) return '正在检查 PyMSS 环境'
  return separationPymssStatus.value.status
})
const selectedClipEditable = computed(() => {
  const clip = selectedClip.value
  const track = selectedTrack.value
  return !!clip && !clip.locked && !track?.locked
})
const effectScopeEditable = computed(() => {
  if (effectScope.value === 'track') return !!selectedTrack.value && !selectedTrack.value.locked
  if (effectScope.value === 'role') return !!selectedEffectRole.value && !!project.value
  return selectedClipEditable.value
})
const effectScopeTarget = computed(() => {
  if (effectScope.value === 'track') return selectedTrack.value?.name || '未选择音轨'
  if (effectScope.value === 'role') return selectedEffectRole.value?.name || '片段未分配角色'
  return selectedClip.value?.name || '未选择片段'
})
const selectedRerunModel = computed(() => models.value.find((m) => m.id === rerunModelId.value) || null)
const selectedRerunFramework = computed(() => selectedRerunModel.value?.framework || 'so-vits-svc')
const detectedRerunRvcVersion = computed(() => {
  const value = String(selectedRerunModel.value?.metadata?.rvc_version || '').toLowerCase()
  return value === 'v1' || value === 'v2' || value === 'v3' ? value : ''
})
const rerunSpeakerOptions = computed(() => selectedRerunModel.value?.speakers || [])
const isRvcRerunModel = computed(() => selectedRerunFramework.value === 'rvc')
const isSeedVcRerunModel = computed(() => selectedRerunFramework.value === 'seed-vc')
const isDdspRerunModel = computed(() => selectedRerunFramework.value === 'ddsp-svc')
const isSovitsRerunModel = computed(() => selectedRerunFramework.value === 'so-vits-svc')
const canRerunSelectedClip = computed(() => {
  return (
    selectedClipEditable.value &&
    selectedClipDuration.value >= MIN_RERUN_CLIP_SECONDS &&
    (!isSeedVcRerunModel.value || !!rerunReferenceAudio.value)
  )
})
const nextMergeClip = computed(() => {
  const track = selectedTrack.value
  const clip = selectedClip.value
  if (!track || !clip) return null
  const ordered = [...track.clips].sort((a, b) => a.start - b.start || a.id.localeCompare(b.id))
  const index = ordered.findIndex((item) => item.id === clip.id)
  return index >= 0 ? ordered[index + 1] || null : null
})
const canMergeNextClip = computed(() => {
  const next = nextMergeClip.value
  return selectedClipEditable.value && !!next && !next.locked && !selectedTrack.value?.locked
})
const rerunFrameworkText = computed(() => modelFrameworkLabel(selectedRerunFramework.value))
const signedRerunPitch = computed(() => rerunPitch.value > 0 ? `+${rerunPitch.value}` : String(rerunPitch.value))
const signedRerunFormantShift = computed(() => {
  const value = Number(rerunFormantShift.value.toFixed(2))
  return `${value > 0 ? '+' : ''}${value.toFixed(2)}`
})
const canSplitBySilence = computed(() => {
  return selectedClipEditable.value && selectedClipDuration.value >= silenceMinClipSeconds.value * 2
})
const rerunRole = computed(() => roleById(rerunRoleId.value) || selectedEffectRole.value)
const rerunTargetId = computed(() => {
  if (rerunTarget.value === 'track') return selectedTrack.value?.id || ''
  if (rerunTarget.value === 'role') return rerunRole.value?.id || ''
  return selectedClip.value?.id || ''
})
const rerunScopeCount = computed(() => {
  if (rerunTarget.value === 'track') return selectedTrack.value?.clips?.length || 0
  if (rerunTarget.value === 'role') {
    const roleId = rerunRole.value?.id
    if (!roleId) return 0
    let count = 0
    for (const track of project.value?.tracks || []) {
      const trackRole = roleIdFromMetadata(track.metadata)
      for (const clip of track.clips || []) {
        if ((roleIdFromMetadata(clip.metadata) || trackRole) === roleId) count += 1
      }
    }
    return count
  }
  return selectedClip.value ? 1 : 0
})
const canRerunTarget = computed(() => {
  if (!rerunModelId.value || rerunScopeCount.value <= 0) return false
  if (isSeedVcRerunModel.value && !rerunReferenceAudio.value) return false
  if (rerunTarget.value === 'clip') return canRerunSelectedClip.value
  if (selectedTrack.value?.locked) return false
  return true
})
const rerunGuardText = computed(() => {
  if (rerunTarget.value === 'track' && !selectedTrack.value) return '请先选择一条音轨'
  if (rerunTarget.value === 'role' && !rerunRole.value) return '请先选择角色'
  if (rerunScopeCount.value <= 0) return '目标下没有可重推理的片段'
  if (rerunTarget.value === 'clip') {
    if (!selectedClip.value) return ''
    if (selectedTrack.value?.locked || selectedClip.value.locked) return '片段已锁定，不能重推理'
    if (selectedClipDuration.value < MIN_RERUN_CLIP_SECONDS) {
      return `片段 ${selectedClipDuration.value.toFixed(2)}s，至少 ${MIN_RERUN_CLIP_SECONDS.toFixed(2)}s 才能重推理`
    }
  }
  if (isSeedVcRerunModel.value && !rerunReferenceAudio.value) return '请先选择 SeedVC 参考音频'
  return ''
})
watch(rerunTarget, (target) => {
  if (target === 'role') {
    rerunRoleId.value = rerunRoleId.value || selectedClipRoleId.value || projectRoles.value[0]?.id || ''
    const role = roleById(rerunRoleId.value)
    if (role?.model_id && !rerunModelId.value) rerunModelId.value = role.model_id
  } else if (target === 'track') {
    const role = roleById(selectedTrackRoleId.value)
    if (role?.model_id && !rerunModelId.value) rerunModelId.value = role.model_id
  }
})
watch(rerunRoleId, (id) => {
  const role = roleById(id)
  if (role?.model_id) rerunModelId.value = role.model_id
})
const timelineWidth = computed(() => Math.max(980, (project.value?.duration || 60) * zoom.value + 240))
const tickStep = computed(() => (zoom.value < 34 ? 10 : zoom.value < 72 ? 5 : zoom.value < 130 ? 2 : 1))
const splitTarget = computed(() => findSplitTarget())
const canSplitAtPlayhead = computed(() => !!splitTarget.value)
const contextMenuLabel = computed(() => {
  if (contextMenu.value.kind === 'clip') return '片段操作'
  if (contextMenu.value.kind === 'track') return '音轨操作'
  return '时间轴操作'
})
const contextMenuItems = computed<ContextMenuItem[]>(() => {
  const state = contextMenu.value
  const track = project.value?.tracks.find((item) => item.id === state.trackId) || null
  const clip = track?.clips.find((item) => item.id === state.clipId) || null
  if (state.kind === 'clip') {
    return [
      { id: 'preview', label: '试听片段', icon: VideoPlay, run: () => playClip(state.trackId, state.clipId) },
      { id: 'clip-midi', label: 'MIDI 音高编辑（片段）', icon: EditPen, run: () => openMidiEditor('clip', state.trackId, state.clipId) },
      { id: 'split', label: '在播放头剪切', icon: Scissor, shortcut: 'Ctrl+K', disabled: !canSplitAtPlayhead.value, run: splitAtPlayhead },
      { id: 'copy-clip', label: '复制片段音频', icon: CopyDocument, shortcut: 'Ctrl+C', disabled: copyingAudio.value, run: copySelectedClipAudio },
      { id: 'merge', label: mergingAudio.value ? '正在合并' : '与下一片段合并', icon: Connection, disabled: !canMergeNextClip.value || mergingAudio.value, run: mergeSelectedClipWithNext },
      { id: 'mute-clip', label: clip?.mute ? '取消片段静音' : '静音片段', icon: Mute, separatorBefore: true, disabled: !clip || !!clip.locked || !!track?.locked, run: toggleClipMute },
      { id: 'lock-clip', label: clip?.locked ? '解除片段锁定' : '锁定片段', icon: Lock, disabled: !clip || !!track?.locked, run: toggleClipLock },
      { id: 'delete-clip', label: '删除片段', icon: Delete, shortcut: 'Delete / Backspace', danger: true, separatorBefore: true, disabled: !selectedClipEditable.value, run: deleteSelectedClip },
    ]
  }
  if (state.kind === 'track') {
    return [
      { id: 'track-compose', label: 'MIDI 编曲（多乐器 / 空轨道可用）', icon: EditPen, disabled: !track, run: () => { if (track) openMidiEditor('track', track.id, undefined, 'compose') } },
      { id: 'track-midi', label: track?.clips.length ? 'MIDI 音高编辑（整轨）' : 'MIDI 编辑（空白轨道）', icon: EditPen, disabled: !track, run: () => { if (track) openMidiEditor('track', track.id, undefined, track.clips.length ? 'pitch' : 'compose') } },
      { id: 'import-track', label: '导入音频到此轨', icon: FolderAdd, separatorBefore: true, disabled: !track || !!track.locked, run: () => importAudioToTrack(state.trackId) },
      { id: 'paste-track', label: '粘贴到播放头', icon: CopyDocument, shortcut: 'Ctrl+V', disabled: !track || !!track.locked || pastingAudio.value, run: () => pasteAudioToTrack(state.trackId) },
      { id: 'copy-track', label: '复制整轨音频', icon: CopyDocument, disabled: !track?.clips.length || copyingAudio.value, run: copySelectedTrackAudio },
      { id: 'export-track', label: '导出该音轨音频 (WAV)', icon: Download, disabled: !track?.clips.length, run: () => exportTrackAudio(track, 'wav') },
      { id: 'rename-track', label: '重命名音轨', icon: Operation, separatorBefore: true, disabled: !track || !!track.locked, run: () => { if (track) startRenameTrack(track) } },
      { id: 'track-effects', label: '管理整轨效果', icon: Operation, disabled: !track, run: () => { if (track) selectTrack(track.id, { forceEffects: true }) } },
      { id: 'mute-track', label: track?.mute ? '取消音轨静音' : '静音音轨', icon: Mute, disabled: !track, run: () => { if (track) toggleTrackMute(track) } },
      { id: 'lock-track', label: track?.locked ? '解除音轨锁定' : '锁定音轨', icon: Lock, disabled: !track, run: () => { if (track) toggleTrackLock(track) } },
      { id: 'delete-track', label: '删除音轨', icon: Delete, danger: true, separatorBefore: true, disabled: !track || !!track.locked, run: () => track ? deleteTrack(track) : undefined },
    ]
  }
  return [
    { id: 'play-mix', label: playing.value ? '暂停播放' : '从此处播放', icon: playing.value ? VideoPause : VideoPlay, shortcut: 'Space', disabled: previewing.value && !playing.value, run: playMix },
    { id: 'paste-timeline', label: '粘贴到播放头', icon: CopyDocument, shortcut: 'Ctrl+V', disabled: !project.value || pastingAudio.value, run: pasteAudioToSelectedTrack },
    { id: 'seek-start', label: '回到开始', icon: DArrowLeft, separatorBefore: true, run: seekStart },
    { id: 'follow', label: followPlayhead.value ? '关闭播放头跟随' : '启用播放头跟随', icon: Aim, run: togglePlayheadFollow },
  ]
})
const ticks = computed(() => {
  const total = Math.ceil(project.value?.duration || 0)
  const arr: number[] = []
  for (let t = 0; t <= total + tickStep.value; t += tickStep.value) arr.push(t)
  return arr
})

function modelFrameworkLabel(framework: string | undefined) {
  const map: Record<string, string> = {
    'so-vits-svc': 'So-VITS-SVC',
    rvc: 'RVC',
    'seed-vc': 'SeedVC',
    'ddsp-svc': 'DDSP-SVC',
    other: '其他',
  }
  return map[framework || 'so-vits-svc'] || framework || 'So-VITS-SVC'
}
function qualitySteps(ratio: number): number {
  return Math.round(20 + Math.max(0, Math.min(1, ratio || 0)) * 30)
}
function highPitchGuardRoundsText(rounds: number): string {
  return Math.round(rounds || 0) === 0 ? '自动（系统接管）' : `${Math.round(rounds)} 轮`
}
function ddspQualitySteps(ratio: number): number {
  return Math.round(50 + Math.max(0, Math.min(1, ratio || 0)) * 50)
}
function baseName(p: string): string {
  return p ? p.split(/[/\\]/).pop() || p : ''
}

function currentRerunParams(): InferenceParams {
  const f0Method = normalizeF0Method(selectedRerunFramework.value, rerunF0Method.value)
  const manual = rerunManualParamsEnabled.value
  const params: InferenceParams = {
    pitch: Math.round(rerunPitch.value),
    device: rerunDevice.value,
    auto_high_pitch_guard: rerunHighPitchGuard.value,
    manual_params_enabled: manual,
    speaker: manual && rerunSpeakerOptions.value.includes(rerunSpeaker.value) ? rerunSpeaker.value : '',
    high_pitch_guard_rounds: manual && rerunHighPitchGuard.value ? Math.round(rerunHighPitchGuardRounds.value) : 3,
    f0_filter_threshold: manual ? rerunF0FilterThreshold.value : 0.05,
  }
  if (isSeedVcRerunModel.value) {
    params.diffusion_ratio = Number(rerunDiffusionRatio.value.toFixed(3))
    params.reference_audio = rerunReferenceAudio.value
  } else if (isRvcRerunModel.value) {
    params.f0_method = f0Method
    params.index_rate = Number(rerunIndexRate.value.toFixed(3))
    params.rms_mix = Number(rerunRmsMix.value.toFixed(3))
    params.protect = Number(rerunProtect.value.toFixed(3))
    params.filter_radius = Math.round(rerunFilterRadius.value)
    params.rvc_version = rerunRvcVersion.value
  } else if (isDdspRerunModel.value) {
    params.f0_method = f0Method
    params.ddsp_infer_steps = ddspQualitySteps(rerunDiffusionRatio.value)
    params.ddsp_formant_shift = Number(rerunFormantShift.value.toFixed(2))
  } else {
    params.f0_method = f0Method
    params.diffusion_ratio = Number(rerunDiffusionRatio.value.toFixed(3))
  }
  return params
}

function resetRerunParams() {
  rerunPitch.value = 0
  rerunFormantShift.value = 0
  rerunF0Method.value = 'rmvpe'
  rerunIndexRate.value = 0.75
  rerunRmsMix.value = 0.25
  rerunDiffusionRatio.value = 0.5
  rerunDevice.value = 'auto'
  rerunProtect.value = 0.33
  rerunFilterRadius.value = 3
  rerunRvcVersion.value = 'v2'
  rerunReferenceAudio.value = ''
  rerunSpeaker.value = ''
  rerunHighPitchGuardRounds.value = 3
  rerunF0FilterThreshold.value = 0.05
  rerunHighPitchGuard.value = true
  rerunPitchCorrection.value = 0.45
  rerunTimingAlignment.value = 0.45
  rerunTimbreFocus.value = 0.60
  rerunAiEq.value = 0.55
  rerunAiCompressor.value = 0.45
  rerunAiExciter.value = 0.25
  rerunStereoWidth.value = 0.30
  rerunLoudnessEnvelope.value = 0.58
}

async function pickRerunReference() {
  const path = await api.pickAudioFile()
  if (path) rerunReferenceAudio.value = path
}

async function pickEditorEnhanceReference() {
  const path = await api.pickAudioFile()
  if (path) editorEnhanceReference.value = path
}

function snapshot(options: { withWaveformCache?: boolean } = {}): EditorProject | null {
  if (!project.value) return null
  // waveform_cache 是每个片段、每个缩放档位的峰值数组，动辄几百 KB 到几 MB。
  // 撤销栈只用来还原编辑操作，不需要为每个历史点各存一份峰值；
  // 保存到后端时仍然要带上，否则后端会丢掉已有的波形缓存。
  const withWaveformCache = options.withWaveformCache !== false
  const raw = withWaveformCache
    ? JSON.stringify(project.value)
    : JSON.stringify(project.value, (key, value) => (key === 'waveform_cache' ? undefined : value))
  return JSON.parse(raw) as EditorProject
}
function pushHistory() {
  localEditSeq += 1
  const snap = snapshot({ withWaveformCache: false })
  if (!snap) return
  history.value.push(snap)
  if (history.value.length > 80) history.value.shift()
  future.value = []
}
// 从撤销栈还原时把当前工程的波形缓存接回去，避免保存后把后端缓存清空、
// 让所有片段重新解码算峰值。
function restoreHistoryProject(next: EditorProject) {
  if (project.value?.waveform_cache) next.waveform_cache = project.value.waveform_cache
}
function applyProject(next: EditorProject | null) {
  if (!next) return
  ensureEditorProjectStructure(next)
  project.value = next
  initialLoading.value = false
  syncSeparationPrefsFromProject(next)
  if (deferredWaveformTimer) {
    clearTimeout(deferredWaveformTimer)
    deferredWaveformTimer = null
  }
  waveformQueue.splice(0).forEach((task) => task.resolve())
  waveformLoading.clear()
  waveformMap.value = waveformCacheForProject(next)
  selected.value = keepSelection(next)
  if (!route.query.work && route.query.project !== next.id) {
    void router.replace({ path: '/editor', query: { project: next.id } })
  }
  nextTick(() => {
    void loadWaveforms()
  })
  requestLiveMixRefresh()
}

function mergePluginProjectState(next: EditorProject) {
  const current = project.value
  if (!current || current.id !== next.id) {
    applyProject(next)
    return
  }
  const updateEffects = (target: { effects?: EditorClipEffect[] } | undefined, source: { effects?: EditorClipEffect[] } | undefined) => {
    if (!target || !source) return
    const byId = new Map((target.effects || []).map((effect) => [effect.id, effect]))
    for (const effect of source.effects || []) {
      const currentEffect = byId.get(effect.id)
      if (currentEffect) {
        currentEffect.params = { ...(effect.params || {}) }
      }
    }
  }
  for (const track of next.tracks || []) {
    const currentTrack = current.tracks.find((item) => item.id === track.id)
    if (!currentTrack) continue
    updateEffects(currentTrack, track)
    for (const clip of track.clips || []) {
      const currentClip = currentTrack.clips.find((item) => item.id === clip.id)
      if (currentClip) updateEffects(currentClip, clip)
    }
  }
  for (const role of next.roles || []) {
    const currentRole = (current.roles || []).find((item) => item.id === role.id)
    if (currentRole) updateEffects(currentRole, role)
  }
  current.updated_at = next.updated_at
  renderedPath.value = ''
  requestLiveMixRefresh()
}

function onAiStarted() {
  aiBaseLocalSeq = localEditSeq
}

function toggleAiPanel() {
  if (aiPanelOpen.value) {
    aiPanelMaximized.value = false
    aiPanelOpen.value = false
    return
  }
  aiPanelOpen.value = true
}

function toggleAiMaximized() {
  if (!aiPanelOpen.value) return
  aiPanelMaximized.value = !aiPanelMaximized.value
}

async function onAiProjectApplied(next: EditorProject) {
  if (!next) return
  if (project.value && next.id !== project.value.id) return
  if (localEditSeq !== aiBaseLocalSeq) {
    try {
      await ElMessageBox.confirm(
        translateUiText('AI 工作期间你手动修改了工程。应用 AI 结果会覆盖这些手动修改；保留修改则本轮 AI 结果不应用。'),
        translateUiText('检测到同时修改'),
        {
          confirmButtonText: translateUiText('应用 AI 结果'),
          cancelButtonText: translateUiText('保留我的修改'),
          type: 'warning',
          showClose: false,
        },
      )
    } catch {
      ElMessage.info(translateUiText('已保留你的手动修改，AI 本轮结果未应用'))
      return
    }
    // 用户在确认框打开期间又改了工程，不能再覆盖第二次。
    if (localEditSeq !== aiBaseLocalSeq) {
      ElMessage.warning(translateUiText('确认期间工程又被修改，AI 结果未应用'))
      return
    }
  }
  stopPlayback()
  // AI 的一整轮修改在本地历史里只占一个撤销点；用户之后仍可正常手动编辑。
  pushHistory()
  renderedPath.value = ''
  applyProject(next)
  ElMessage.success(translateUiText('AI 修改已应用，可用「撤销」恢复或继续手动调整'))
}

function syncSeparationPrefsFromProject(next: EditorProject) {
  const raw = next.metadata?.preprocess
  if (!raw || typeof raw !== 'object') return
  const settings = raw as Record<string, unknown>
  if (settings.engine === 'uvr' || settings.engine === 'pymss') {
    separationEngine.value = settings.engine
  }
  if (typeof settings.pymss_model === 'string') separationPymssModel.value = settings.pymss_model
  if (typeof settings.harmony_model === 'string') separationHarmonyModel.value = settings.harmony_model
  separationHarmonyEnabled.value = settings.harmony_removal_enabled === true
}

function ensureEditorProjectStructure(next: EditorProject) {
  next.metadata = next.metadata || {}
  next.waveform_cache = next.waveform_cache || {}
  next.roles = sanitizeRoles(next.roles)
  if (!next.roles.length) {
    next.roles = [createRole('主唱', rolePalette[0])]
  }
  for (const track of next.tracks || []) {
    track.metadata = track.metadata || {}
    track.effects = sanitizeClipEffects(track.effects)
    track.clips = track.clips || []
    for (const clip of track.clips) {
      clip.metadata = clip.metadata || {}
      clip.effects = sanitizeClipEffects(clip.effects)
      clip.time_stretch = clamp(Number(clip.time_stretch || 1), 0.25, 4)
      clip.volume_envelope = sanitizeVolumeEnvelope(clip.volume_envelope, clipDuration(clip))
    }
  }
}

function sanitizeClipEffects(input: unknown): EditorClipEffect[] {
  const items = Array.isArray(input) ? input : []
  return items
    .filter((item): item is Record<string, unknown> => !!item && typeof item === 'object')
    .map((item) => {
      const type = String(item.type || '').replace(/-/g, '_') || 'gain'
      const def = effectDefinition(type)
      const params = item.params && typeof item.params === 'object'
        ? { ...(item.params as Record<string, unknown>) }
        : {}
      return {
        id: typeof item.id === 'string' && item.id ? item.id : makeId('fx_'),
        type,
        name: typeof item.name === 'string' && item.name ? item.name : (def?.label || type),
        enabled: item.enabled !== false,
        params: { ...(def?.defaults || {}), ...params },
      }
    })
}

function sanitizeVolumeEnvelope(
  input: EditorVolumeEnvelopePoint[] | undefined,
  duration: number,
): EditorVolumeEnvelopePoint[] {
  const items = Array.isArray(input) ? input : []
  const byTime = new Map<number, number>()
  for (const item of items) {
    const time = clamp(Number(item?.time ?? 0), 0, Math.max(0.01, duration))
    const volume = clamp(Number(item?.volume ?? 1), 0, 2.5)
    if (Number.isFinite(time) && Number.isFinite(volume)) {
      byTime.set(roundTime(time), Number(volume.toFixed(4)))
    }
  }
  return [...byTime.entries()]
    .sort((a, b) => a[0] - b[0])
    .map(([time, volume]) => ({ time, volume }))
}

function sanitizeRoles(input: EditorRole[] | undefined): EditorRole[] {
  const seen = new Set<string>()
  return (Array.isArray(input) ? input : [])
    .map((role, index) => ({
      id: typeof role.id === 'string' && role.id ? role.id : makeId('role_'),
      name: typeof role.name === 'string' && role.name.trim() ? role.name.trim().slice(0, 18) : `角色 ${index + 1}`,
      color: isHexColor(role.color) ? role.color : rolePaletteColor(index),
      effects: sanitizeClipEffects(role.effects),
      model_id: typeof role.model_id === 'string' && role.model_id ? role.model_id : undefined,
      pitch: typeof role.pitch === 'number' && Number.isFinite(role.pitch) ? clamp(Math.round(role.pitch), -24, 24) : 0,
      notes: typeof role.notes === 'string' ? role.notes.slice(0, 40) : '',
    }))
    .filter((role) => {
      if (seen.has(role.id)) return false
      seen.add(role.id)
      return true
    })
}

function rolePaletteColor(index: number) {
  return rolePalette[index % rolePalette.length] || DEFAULT_ROLE_COLOR
}

function createRole(name = '新角色', color = DEFAULT_ROLE_COLOR): EditorRole {
  return {
    id: makeId('role_'),
    name,
    color,
    effects: [],
    model_id: models.value[0]?.id,
    pitch: 0,
    volume: 1,
    notes: '',
  }
}

function isHexColor(value: unknown): value is string {
  return typeof value === 'string' && /^#[0-9a-f]{6}$/i.test(value)
}

function roleIdFromMetadata(metadata: Record<string, unknown> | undefined): string {
  const value = metadata?.role_id
  return typeof value === 'string' ? value : ''
}

function roleById(id: string) {
  return projectRoles.value.find((role) => role.id === id) || null
}

function clipRole(clip: EditorClip) {
  return roleById(roleIdFromMetadata(clip.metadata))
}

function trackRole(track: EditorTrack) {
  return roleById(roleIdFromMetadata(track.metadata))
}

function clipRoleStyle(clip: EditorClip): Record<string, string> {
  const role = clipRole(clip)
  return role ? { '--clip-role': role.color } : {}
}

async function addRole() {
  if (!project.value) return
  pushHistory()
  const roles = project.value.roles || []
  const next = createRole(`角色 ${roles.length + 1}`, rolePaletteColor(roles.length))
  project.value.roles = [...roles, next]
  await saveProject()
}

async function updateRole(id: string, patch: Partial<EditorRole>) {
  if (!project.value) return
  const roles = project.value.roles || []
  const index = roles.findIndex((role) => role.id === id)
  if (index < 0) return
  const current = roles[index]
  if (!current) return
  pushHistory()
  const next: EditorRole = { ...current, ...patch, id: current.id }
  next.name = (next.name || '角色').trim().slice(0, 18)
  next.color = isHexColor(next.color) ? next.color : rolePaletteColor(index)
  next.pitch = typeof next.pitch === 'number' && Number.isFinite(next.pitch) ? clamp(Math.round(next.pitch), -24, 24) : 0
  next.volume = typeof next.volume === 'number' && Number.isFinite(next.volume) ? clamp(next.volume, 0, 2) : 1
  next.notes = typeof next.notes === 'string' ? next.notes.slice(0, 40) : ''
  project.value.roles = roles.map((role) => role.id === id ? next : role)
  await saveProject()
}

async function removeRole(id: string) {
  if (!project.value || projectRoles.value.length <= 1) {
    ElMessage.info(translateUiText('至少保留一个角色'))
    return
  }
  const role = roleById(id)
  if (!role) return
  try {
    await ElMessageBox.confirm(
      translateUiText(`删除角色「${role.name}」后，已分配给它的片段会变为未分配。`),
      translateUiText('删除角色？'),
      {
        confirmButtonText: translateUiText('删除角色'),
        cancelButtonText: translateUiText('取消'),
        type: 'warning',
        showClose: false,
      },
    )
  } catch {
    return
  }
  pushHistory()
  project.value.roles = projectRoles.value.filter((item) => item.id !== id)
  if (effectRoleId.value === id) effectRoleId.value = ''
  for (const track of project.value.tracks) {
    if (roleIdFromMetadata(track.metadata) === id) {
      track.metadata = { ...(track.metadata || {}) }
      delete track.metadata.role_id
    }
    for (const clip of track.clips) {
      if (roleIdFromMetadata(clip.metadata) === id) {
        clip.metadata = { ...(clip.metadata || {}) }
        delete clip.metadata.role_id
      }
    }
  }
  await saveProject()
}

async function assignRoleToSelectedClip(id: string) {
  await setSelectedClipRole(id)
}

async function assignRoleToSelectedTrack(id: string) {
  const track = selectedTrack.value
  if (!track || track.locked) {
    ElMessage.warning(track?.locked ? '音轨已锁定' : '请先选择音轨')
    return
  }
  pushHistory()
  track.metadata = { ...(track.metadata || {}) }
  if (roleIdFromMetadata(track.metadata) === id) delete track.metadata.role_id
  else track.metadata.role_id = id
  renderedPath.value = ''
  await saveProject()
}

function onSelectedClipRoleChange(e: Event) {
  void setSelectedClipRole((e.target as HTMLSelectElement).value)
}

async function setSelectedClipRole(id: string) {
  const clip = selectedClip.value
  if (!clip) return
  if (!selectedClipEditable.value) {
    ElMessage.info('片段或音轨已锁定')
    return
  }
  if (id && !roleById(id)) return
  pushHistory()
  clip.metadata = { ...(clip.metadata || {}) }
  if (id) {
    clip.metadata.role_id = id
  } else {
    delete clip.metadata.role_id
  }
  renderedPath.value = ''
  await saveProject()
}

function matchingRole(name: string) {
  const target = name.trim().toLowerCase()
  return projectRoles.value.find((role) => role.name.trim().toLowerCase() === target) || null
}

function roleForTemplate(name: string, color: string, pitch = 0, notes = '') {
  const existing = matchingRole(name)
  if (existing) return existing
  const role: EditorRole = {
    ...createRole(name, color),
    pitch,
    notes,
  }
  project.value!.roles = [...projectRoles.value, role]
  return role
}

async function applyTimelineTemplate(templateId: string) {
  if (!project.value) return
  const template = timelineTemplates.find((item) => item.id === templateId)
  if (!template) return
  stopPlayback()
  pushHistory()
  ensureEditorProjectStructure(project.value)
  const roleMap = template.roles.map((role) =>
    roleForTemplate(role.name, role.color, role.pitch || 0, role.notes || ''),
  )
  let added = 0
  for (const spec of template.tracks) {
    const role = typeof spec.roleIndex === 'number' ? roleMap[spec.roleIndex] : null
    const alreadyAdded = project.value.tracks.some((track) =>
      track.metadata?.template_id === template.id && track.name === spec.name,
    )
    if (alreadyAdded) continue
    project.value.tracks.push({
      id: makeId('trk_'),
      name: spec.name,
      type: spec.type,
      clips: [],
      locked: false,
      mute: false,
      volume: 1,
      metadata: {
        template_id: template.id,
        ...(role ? { role_id: role.id } : {}),
      },
    })
    added += 1
  }
  project.value.metadata = {
    ...(project.value.metadata || {}),
    timeline_template_id: template.id,
    timeline_template_name: template.name,
  }
  renderedPath.value = ''
  await saveProject()
  ElMessage.success(added ? `已应用「${template.name}」，新增 ${added} 条轨道` : `「${template.name}」已在时间轴中`)
}
function keepSelection(next: EditorProject): Selection | null {
  if (!selected.value) return null
  const track = next.tracks.find((t) => t.id === selected.value?.trackId)
  if (!track) return null
  if (!selected.value.clipId || track.clips.some((c) => c.id === selected.value?.clipId)) return selected.value
  return null
}

function loadEditorDependencies() {
  if (editorDependenciesStarted) return
  editorDependenciesStarted = true
  void Promise.all([
    modelsStore.load().catch(() => undefined),
    loadSeparationModels(),
    systemStore.loaded ? Promise.resolve() : systemStore.load().catch(() => undefined),
    autoScanVst3Plugins(),
  ])
}

async function loadProjectRoute(kind: 'project' | 'work', id: string) {
  const key = `${kind}:${id}`
  if (!id || activeProjectLoadKey === key) return
  if (kind === 'project' && project.value?.id === id) {
    initialLoading.value = false
    return
  }
  const requestId = ++projectLoadRequestId
  activeProjectLoadKey = key
  initialLoading.value = true
  initialLoadingText.value = kind === 'work' ? '正在准备作品时间轴' : '正在打开编辑工程'
  try {
    const loaded = kind === 'work'
      ? await api.createEditorProjectFromWork(id)
      : await api.getEditorProject(id)
    if (requestId !== projectLoadRequestId) return
    if (loaded) applyProject(loaded)
    else {
      initialLoading.value = false
      ElMessage.error(kind === 'work' ? '无法从该作品创建编辑工程' : '编辑工程不存在或已被删除')
    }
  } catch (err) {
    if (requestId !== projectLoadRequestId) return
    initialLoading.value = false
    ElMessage.error(
      err instanceof Error
        ? `编辑工程加载失败：${err.message}`
        : '编辑工程加载失败',
    )
  } finally {
    if (requestId === projectLoadRequestId) activeProjectLoadKey = ''
  }
}

async function loadInitial() {
  const projectId = typeof route.query.project === 'string' ? route.query.project : ''
  const workId = typeof route.query.work === 'string' ? route.query.work : ''
  if (projectId) {
    await loadProjectRoute('project', projectId)
    loadEditorDependencies()
    return
  }
  if (workId) {
    await loadProjectRoute('work', workId)
    loadEditorDependencies()
    return
  }
  initialLoading.value = false
  await router.replace('/editor/projects')
}

async function loadSeparationModels() {
  try {
    separationPymssModels.value = await api.pymssModels(undefined, true)
    if (!downloadedSeparationPymssModels.value.some((item) => item.name === separationPymssModel.value)) {
      separationPymssModel.value = downloadedSeparationPymssModels.value[0]?.name || separationPymssModel.value
    }
    if (!downloadedSeparationHarmonyModels.value.some((item) => item.name === separationHarmonyModel.value)) {
      separationHarmonyModel.value = downloadedSeparationHarmonyModels.value[0]?.name || separationHarmonyModel.value
    }
    await refreshSeparationStatus()
  } catch {
    separationPymssModels.value = []
    separationPymssStatus.value = null
  }
}

async function refreshSeparationStatus() {
  if (separationEngine.value !== 'pymss' || !separationPymssModel.value) {
    separationPymssStatus.value = null
    return
  }
  try {
    separationPymssStatus.value = await api.pymssStatus(separationPymssModel.value)
  } catch {
    separationPymssStatus.value = null
  }
}

function setSeparationEngine(engine: 'uvr' | 'pymss') {
  separationEngine.value = engine
  if (engine !== 'pymss') separationHarmonyEnabled.value = false
  void refreshSeparationStatus()
}

watch(
  [separationEngine, separationPymssModel, separationHarmonyEnabled, separationHarmonyModel],
  () => {
    localStorage.setItem(
      SEPARATION_PREFS_KEY,
      JSON.stringify({
        engine: separationEngine.value,
        pymssModel: separationPymssModel.value,
        harmonyEnabled: separationHarmonyEnabled.value,
        harmonyModel: separationHarmonyModel.value,
      } satisfies SeparationPrefs),
    )
  },
)
watch(separationPymssModel, () => {
  if (!separationHarmonyEligible.value) separationHarmonyEnabled.value = false
  void refreshSeparationStatus()
})

async function importAudio() {
  const path = await api.pickAudioFile()
  if (!path) return
  const created = await api.createEditorProjectFromAudio(path)
  if (!created) {
    ElMessage.error('导入音频失败')
    return
  }
  history.value = []
  future.value = []
  applyProject(created)
}

async function addEmptyTrack() {
  if (!project.value) return
  stopPlayback()
  const res = await api.addEditorTrack(project.value.id)
  if (!res.ok || !res.project) {
    ElMessage.error(res.error || '添加音轨失败')
    return
  }
  history.value = []
  future.value = []
  applyProject(res.project)
  ElMessage.success('已添加音轨')
}

async function importAudioToSelectedTrack() {
  if (!project.value) return
  const preferred = selectedTrack.value && !selectedTrack.value.locked
    ? selectedTrack.value.id
    : project.value.tracks.find((track) => !track.locked)?.id
  importTargetTrackId.value = preferred || '__new__'
  importTrackDialogOpen.value = true
}

async function confirmImportTrack() {
  const target = importTargetTrackId.value === '__new__' ? null : importTargetTrackId.value
  importTrackDialogOpen.value = false
  await importAudioToTrack(target)
}

async function importAudioToTrack(trackId?: string | null) {
  if (!project.value) return
  const picked = await api.pickAudioFiles()
  const paths = picked.length ? picked : []
  if (!paths.length) return
  stopPlayback()
  let targetTrackId = trackId || null
  let cursor = playhead.value
  let latestProject = project.value
  let latestTrackId = ''
  let latestClipId = ''
  for (const path of paths) {
    const res = await api.importAudioToEditorTrack(
      latestProject.id,
      path,
      targetTrackId,
      cursor,
    )
    if (!res.ok || !res.project) {
      ElMessage.error(res.error || '导入到音轨失败')
      return
    }
    latestProject = res.project
    if (res.track) {
      targetTrackId = res.track.id
      latestTrackId = res.track.id
    }
    if (res.clip) {
      latestClipId = res.clip.id
      cursor = res.clip.end
    }
  }
  history.value = []
  future.value = []
  renderedPath.value = ''
  applyProject(latestProject)
  if (latestTrackId && latestClipId) selected.value = { trackId: latestTrackId, clipId: latestClipId }
  ElMessage.success(paths.length > 1 ? `已导入 ${paths.length} 个音频资源` : '已导入到音轨')
}

async function pasteAudioToSelectedTrack() {
  if (!project.value) return
  const preferred = selectedTrack.value && !selectedTrack.value.locked
    ? selectedTrack.value.id
    : project.value.tracks.find((track) => !track.locked)?.id
  await pasteAudioToTrack(preferred || null)
}

async function pasteAudioToTrack(trackId?: string | null) {
  if (!project.value || pastingAudio.value) return
  await saveProject()
  if (!project.value) return
  stopPlayback()
  pastingAudio.value = true
  try {
    const res = await api.pasteAudioToEditorTrack(project.value.id, trackId || null, playhead.value)
    if (!res.ok || !res.project) {
      ElMessage.error(res.error || '粘贴音频失败')
      return
    }
    history.value = []
    future.value = []
    renderedPath.value = ''
    applyProject(res.project)
    const pastedClip = res.clip || res.clips?.[Math.max(0, (res.clips?.length || 1) - 1)]
    if (res.track && pastedClip) selected.value = { trackId: res.track.id, clipId: pastedClip.id }
    const count = res.clips?.length || 1
    ElMessage.success(count > 1 ? `已粘贴 ${count} 个音频资源` : '已粘贴音频')
  } finally {
    pastingAudio.value = false
  }
}

function queueLiveControlSave() {
  renderedPath.value = ''
  localEditSeq += 1
  if (liveControlSaveTimer) clearTimeout(liveControlSaveTimer)
  liveControlSaveTimer = setTimeout(() => {
    liveControlSaveTimer = null
    void (async () => {
      await saveProject()
      await refreshSelectedClipWaveform()
    })()
  }, LIVE_CONTROL_SAVE_DEBOUNCE_MS)
}

async function flushLiveControlSave() {
  if (liveControlSaveTimer) {
    clearTimeout(liveControlSaveTimer)
    liveControlSaveTimer = null
  }
  await saveProject()
  await refreshSelectedClipWaveform()
}

function saveProject(): Promise<void> {
  localEditSeq += 1
  projectSaveChain = projectSaveChain
    .catch(() => undefined)
    .then(async () => {
      const outgoing = snapshot()
      if (!outgoing) return
      outgoing.duration = calcDuration(outgoing)
      const mixSignature = mixRenderSignature(outgoing)
      const saved = await api.saveEditorProject(outgoing)
      if (!saved || project.value?.id !== outgoing.id) return
      project.value.duration = calcDuration(project.value)
      project.value.updated_at = saved.updated_at
      requestLiveMixRefresh(mixSignature)
    })
  return projectSaveChain
}

async function flushProjectSaves() {
  try {
    if (liveControlSaveTimer) await flushLiveControlSave()
    await projectSaveChain
  } catch {
    // 保存失败由 saveProject 自己的提示负责；这里只负责让 AI 从已落盘状态开始。
  }
}

async function undo() {
  if (!project.value) return
  localEditSeq += 1
  const prev = history.value.pop()
  if (prev) {
    const cur = snapshot({ withWaveformCache: false })
    if (cur) future.value.push(cur)
    restoreHistoryProject(prev)
    project.value = prev
    waveformMap.value = {}
    await api.saveEditorProject(prev)
    nextTick(loadWaveforms)
    requestLiveMixRefresh()
    return
  }
  applyProject(await api.undoEditorProject(project.value.id))
}

async function redo() {
  if (!project.value) return
  localEditSeq += 1
  const next = future.value.pop()
  if (next) {
    const cur = snapshot({ withWaveformCache: false })
    if (cur) history.value.push(cur)
    restoreHistoryProject(next)
    project.value = next
    waveformMap.value = {}
    await api.saveEditorProject(next)
    nextTick(loadWaveforms)
    requestLiveMixRefresh()
    return
  }
  applyProject(await api.redoEditorProject(project.value.id))
}

function selectClip(trackId: string, clipId: string) {
  selected.value = { trackId, clipId }
  effectRoleId.value = ''
  // 选中片段后，效果面板默认回到「片段」，不要在整轨作用域里改错对象。
  effectScope.value = 'clip'
  const track = project.value?.tracks.find((t) => t.id === trackId)
  const clip = track?.clips.find((c) => c.id === clipId)
  if (clip) loadWaveform(clip)
}

function selectTrack(
  trackId: string,
  options: { openEffects?: boolean; forceEffects?: boolean } = {},
) {
  selected.value = { trackId, clipId: '' }
  effectRoleId.value = ''
  effectScope.value = 'track'
  // 选中音轨只改变选择与效果作用范围，不自动切标签页；只有明确点
  // 「FX / 管理整轨效果」才进入效果面板，避免打断重推理/片段面板。
  if (options.forceEffects) {
    activeInspectorPanel.value = 'effects'
  } else if (options.openEffects === true && activeInspectorPanel.value !== 'rerun') {
    activeInspectorPanel.value = 'effects'
  }
}

function setEffectScope(scope: EffectScope) {
  effectScope.value = scope
  if (scope !== 'role') effectRoleId.value = ''
}

function selectRoleEffects(roleId: string) {
  effectRoleId.value = roleId
  effectScope.value = 'role'
  activeInspectorPanel.value = 'effects'
}

function clearClipSelection() {
  if (!selected.value?.clipId) return false
  selected.value = { trackId: selected.value.trackId, clipId: '' }
  effectScope.value = 'track'
  // 重推理面板打开时只切换目标（片段 → 整轨），不要把人踢回效果页。
  if (activeInspectorPanel.value !== 'rerun') activeInspectorPanel.value = 'effects'
  return true
}

function clearEditorSelection() {
  selected.value = null
  effectRoleId.value = ''
}

// 指针事件可能比屏幕刷新还密集（高回报率鼠标 / 高刷屏），合并到每帧一次。
const dragMoveTask = createFrameTask((clientX: number, clientY: number) => applyDragMove(clientX, clientY))

function startDrag(e: PointerEvent, track: EditorTrack, clip: EditorClip, mode: DragMode) {
  if (e.button !== 0) return
  if (!project.value || track.locked || clip.locked) return
  pushHistory()
  selectClip(track.id, clip.id)
  drag.value = {
    mode,
    startX: e.clientX,
    startY: e.clientY,
    trackId: track.id,
    clipId: clip.id,
    original: { ...clip },
    originalTrackIndex: project.value.tracks.findIndex((t) => t.id === track.id),
  }
  dragMoveTask.cancel()
  window.addEventListener('pointermove', onDragMove)
  window.addEventListener('pointerup', stopDrag, { once: true })
}

function onDragMove(e: PointerEvent) {
  dragMoveTask.schedule(e.clientX, e.clientY)
}

function applyDragMove(clientX: number, clientY: number) {
  if (!project.value || !drag.value) return
  const d = drag.value
  const dt = (clientX - d.startX) / zoom.value
  const rowShift = Math.round((clientY - d.startY) / 72)
  const sourceTrack = project.value.tracks.find((t) => t.id === selected.value?.trackId)
  if (!sourceTrack) return
  const clip = sourceTrack.clips.find((c) => c.id === d.clipId)
  if (!clip) return
  const minDur = 0.05
  if (d.mode === 'move') {
    const dur = d.original.end - d.original.start
    const start = snapTime(Math.max(0, d.original.start + dt), d.clipId)
    clip.start = start
    clip.end = start + dur
    const targetIndex = clamp(d.originalTrackIndex + rowShift, 0, project.value.tracks.length - 1)
    const target = project.value.tracks[targetIndex]
    if (target && target.id !== sourceTrack.id && !target.locked) {
      sourceTrack.clips = sourceTrack.clips.filter((c) => c.id !== clip.id)
      target.clips.push(clip)
      selected.value = { trackId: target.id, clipId: clip.id }
    }
  } else if (d.mode === 'start') {
    const start = snapTime(Math.min(d.original.end - minDur, Math.max(0, d.original.start + dt)), d.clipId)
    const shift = start - d.original.start
    clip.start = start
    clip.offset = Math.max(0, d.original.offset + shift)
  } else {
    // 右边缘调整大小会保持源切片，并将其拉伸或压缩以适应。
    const sourceDuration = clipSourceDuration(d.original)
    const rawEnd = snapTime(Math.max(d.original.start + minDur, d.original.end + dt), d.clipId)
    const nextDuration = clamp(rawEnd - d.original.start, sourceDuration * 0.25, sourceDuration * 4)
    clip.end = d.original.start + nextDuration
    clip.time_stretch = clamp(nextDuration / sourceDuration, 0.25, 4)
  }
  project.value.duration = calcDuration(project.value)
}

async function stopDrag() {
  // 松手前把最后一帧的指针位置补上，否则最终位置会停在上一次 rAF 的位置。
  dragMoveTask.flush()
  window.removeEventListener('pointermove', onDragMove)
  const clip = selected.value?.clipId ? findClipById(selected.value.clipId) : null
  drag.value = null
  await saveProject()
  if (clip) loadWaveform(clip)
}

// 拖动播放头时同样每帧只处理一次指针位置。
const seekMoveTask = createFrameTask((clientX: number) => setPlayheadFromPointer({ clientX }))

function onTimelinePointer(e: PointerEvent) {
  if (e.button !== 0) return
  const el = scrollEl.value
  if (!el || !project.value) return
  if (shouldIgnoreTimelinePointer(e, el)) return
  const target = e.target instanceof Element ? e.target : null
  const lane = target?.closest<HTMLElement>('.track-lane')
  if (lane?.dataset.trackId && !target?.closest('.clip')) {
    selectTrack(lane.dataset.trackId, { openEffects: false })
  }
  timelineSeeking.value = true
  seekMoveTask.cancel()
  setPlayheadFromPointer(e)
  window.addEventListener('pointermove', onTimelinePointerMove)
  window.addEventListener('pointerup', stopTimelinePointer)
  window.addEventListener('pointercancel', stopTimelinePointer)
}

function closeContextMenu() {
  contextMenu.value.visible = false
}

function setContextPlayhead(clientX: number) {
  setPlayheadFromPointer({ clientX })
}

function openContextMenu(event: MouseEvent, kind: ContextMenuKind, trackId = '', clipId = '') {
  const padding = 8
  const estimatedWidth = 238
  const estimatedHeight = kind === 'clip' ? 330 : kind === 'track' ? 292 : 196
  contextMenu.value = {
    visible: true,
    kind,
    trackId,
    clipId,
    x: clamp(event.clientX, padding, Math.max(padding, window.innerWidth - estimatedWidth - padding)),
    y: clamp(event.clientY, padding, Math.max(padding, window.innerHeight - estimatedHeight - padding)),
  }
  void nextTick(() => {
    const menu = contextMenuEl.value
    if (!menu || !contextMenu.value.visible) return
    contextMenu.value.x = clamp(contextMenu.value.x, padding, Math.max(padding, window.innerWidth - menu.offsetWidth - padding))
    contextMenu.value.y = clamp(contextMenu.value.y, padding, Math.max(padding, window.innerHeight - menu.offsetHeight - padding))
    menu.querySelector<HTMLButtonElement>('button:not(:disabled)')?.focus({ preventScroll: true })
  })
}

function openTimelineContext(event: MouseEvent) {
  setContextPlayhead(event.clientX)
  openContextMenu(event, 'timeline')
}

function openTrackContext(event: MouseEvent, track: EditorTrack, movePlayhead: boolean) {
  if (movePlayhead) setContextPlayhead(event.clientX)
  selectTrack(track.id, { openEffects: false })
  openContextMenu(event, 'track', track.id)
}

function openClipContext(event: MouseEvent, track: EditorTrack, clip: EditorClip) {
  setContextPlayhead(event.clientX)
  selectClip(track.id, clip.id)
  openContextMenu(event, 'clip', track.id, clip.id)
}

async function runContextMenuItem(item: ContextMenuItem) {
  if (item.disabled) return
  closeContextMenu()
  await item.run()
}

function onWindowPointerDown(event: PointerEvent) {
  const target = event.target instanceof Node ? event.target : null
  if (target && contextMenuEl.value?.contains(target)) return
  closeContextMenu()
}

function shouldIgnoreTimelinePointer(e: PointerEvent, el: HTMLElement) {
  const rect = el.getBoundingClientRect()
  const horizontalScrollbar = Math.max(0, el.offsetHeight - el.clientHeight)
  const verticalScrollbar = Math.max(0, el.offsetWidth - el.clientWidth)
  if (horizontalScrollbar > 0 && e.clientY >= rect.bottom - horizontalScrollbar) return true
  if (verticalScrollbar > 0 && e.clientX >= rect.right - verticalScrollbar) return true
  const target = e.target instanceof Element ? e.target : null
  return !!target?.closest('.track-label, button, .el-slider, .el-input, .el-select')
}

function onTimelinePointerMove(e: PointerEvent) {
  if (!timelineSeeking.value) return
  seekMoveTask.schedule(e.clientX)
}

function stopTimelinePointer() {
  // 松手先补最后一帧，避免播放线停在上一次 rAF 的位置。
  seekMoveTask.flush()
  const wasSeeking = timelineSeeking.value
  window.removeEventListener('pointermove', onTimelinePointerMove)
  window.removeEventListener('pointerup', stopTimelinePointer)
  window.removeEventListener('pointercancel', stopTimelinePointer)
  timelineSeeking.value = false
  if (wasSeeking) syncMixAudioToPlayhead()
}

function setPlayheadFromPointer(e: { clientX: number }) {
  const el = scrollEl.value
  const ruler = rulerEl.value
  if (!el || !ruler || !project.value) return
  // 标尺的左边界就是时间轴零点；它已包含轨道标题宽度和横向滚动偏移。
  const next = (e.clientX - ruler.getBoundingClientRect().left) / zoom.value
  playhead.value = clamp(next, 0, project.value.duration)
  syncMixAudioToPlayhead()
}

function syncMixAudioToPlayhead() {
  if (nativeRealtimeReady.value && playbackMode.value === 'mix') {
    nativeSeekRevision.value += 1
    void syncPluginNativeEditor()
    return
  }
  const el = audioEl.value
  if (!el || playbackMode.value !== 'mix' || !el.src) return
  const max = Number.isFinite(el.duration) && el.duration > 0 ? el.duration : project.value?.duration || playhead.value
  el.currentTime = clamp(playhead.value, 0, max)
}

function setPlayheadFollow(value: boolean, reveal = false) {
  followPlayhead.value = value
  try { localStorage.setItem('xb-editor-follow-playhead', value ? '1' : '0') } catch { /* ignore */ }
  if (value && reveal) followPlayheadIntoView(true)
}

function togglePlayheadFollow() {
  setPlayheadFollow(!followPlayhead.value, true)
}

function onTimelineScroll() {
  closeContextMenu()
  const nextLeft = scrollEl.value?.scrollLeft || 0
  const movedHorizontally = Math.abs(nextLeft - lastTimelineScrollLeft) > 1
  lastTimelineScrollLeft = nextLeft
  if (programmaticTimelineScroll) return
  if (movedHorizontally && playing.value && playbackMode.value === 'mix') setPlayheadFollow(false)
  if (movedHorizontally) {
    if (visibleWaveformTimer) clearTimeout(visibleWaveformTimer)
    visibleWaveformTimer = setTimeout(() => {
      visibleWaveformTimer = null
      void loadWaveforms()
    }, 120)
  }
}

async function onTimelineWheel(event: WheelEvent) {
  if (!event.ctrlKey || !scrollEl.value || !project.value || event.deltaY === 0) return
  event.preventDefault()

  const el = scrollEl.value
  const oldZoom = zoom.value
  const direction = event.deltaY < 0 ? 1 : -1
  const nextZoom = clamp(oldZoom + direction * ZOOM_STEP, ZOOM_MIN, ZOOM_MAX)
  if (nextZoom === oldZoom) return

  const rect = el.getBoundingClientRect()
  const laneWidth = Math.max(0, el.clientWidth - TRACK_LABEL_WIDTH)
  const pointerInLane = clamp(event.clientX - rect.left - TRACK_LABEL_WIDTH, 0, laneWidth)
  const anchorSeconds = (el.scrollLeft + pointerInLane) / oldZoom

  zoom.value = nextZoom
  await nextTick()

  const target = anchorSeconds * nextZoom - pointerInLane
  programmaticTimelineScroll = true
  el.scrollLeft = clamp(target, 0, Math.max(0, el.scrollWidth - el.clientWidth))
  lastTimelineScrollLeft = el.scrollLeft
  if (programmaticScrollFrame) cancelAnimationFrame(programmaticScrollFrame)
  programmaticScrollFrame = requestAnimationFrame(() => {
    programmaticTimelineScroll = false
    programmaticScrollFrame = 0
  })
}

// 播放时每帧都会问一次「要不要跟随滚动」。真正需要滚动只在播放线快出屏时发生，
// 因此按时间节流，避免每帧都读写滚动容器并触发 scroll 事件。
const FOLLOW_PLAYHEAD_THROTTLE_MS = 200
let lastFollowPlayheadAt = 0

function followPlayheadIntoView(force = false) {
  const el = scrollEl.value
  if (!el || !followPlayhead.value || timelineSeeking.value) return
  const playheadX = TRACK_LABEL_WIDTH + playhead.value * zoom.value
  const visibleStart = el.scrollLeft + TRACK_LABEL_WIDTH
  const visibleEnd = el.scrollLeft + el.clientWidth
  const margin = Math.min(120, Math.max(48, (el.clientWidth - TRACK_LABEL_WIDTH) * 0.18))
  if (!force && playheadX >= visibleStart + margin && playheadX <= visibleEnd - margin) return
  const now = performance.now()
  if (!force && now - lastFollowPlayheadAt < FOLLOW_PLAYHEAD_THROTTLE_MS) return
  lastFollowPlayheadAt = now

  const laneWidth = Math.max(1, el.clientWidth - TRACK_LABEL_WIDTH)
  const target = clamp(playheadX - TRACK_LABEL_WIDTH - laneWidth * 0.5, 0, Math.max(0, el.scrollWidth - el.clientWidth))
  programmaticTimelineScroll = true
  el.scrollTo({ left: target, behavior: 'auto' })
  if (programmaticScrollFrame) cancelAnimationFrame(programmaticScrollFrame)
  programmaticScrollFrame = requestAnimationFrame(() => {
    programmaticTimelineScroll = false
    programmaticScrollFrame = 0
  })
}

// ---- 播放线视觉同步：不进入响应式渲染 ----
// 播放线每帧都在动。如果把它绑在模板上，整棵时间轴（每个片段的样式、波形、
// 角色、淡入淡出标记）都会跟着每帧重新渲染，播放和拖拽时主线程被占满。
// 现在 playhead 变化只做一次 transform / textContent 写入，组件本身完全不重渲染。
let playheadVisualX = Number.NaN
let playheadVisualText = ''
let syncedPlayheadEl: HTMLElement | null = null
let syncedPlayheadLabelEl: HTMLElement | null = null

function syncPlayheadVisual(force = false) {
  const el = playheadEl.value
  const labelEl = playheadLabelEl.value
  const x = Math.round(playhead.value * zoom.value * 1000) / 1000
  const label = fmtTime(playhead.value)
  const dirty = force
    || el !== syncedPlayheadEl
    || labelEl !== syncedPlayheadLabelEl
    || x !== playheadVisualX
    || label !== playheadVisualText
  if (!dirty) return
  playheadVisualX = x
  playheadVisualText = label
  if (el) {
    el.style.transform = `translate3d(${x}px, 0, 0)`
    syncedPlayheadEl = el
  }
  if (labelEl) {
    labelEl.textContent = label
    syncedPlayheadLabelEl = labelEl
  }
}

// 片段试听播放线同理：只有正在试听的片段有这根线，用函数 ref 直接拿节点。
function setClipPreviewPlayhead(el: unknown) {
  clipPreviewPlayheadEl.value = el instanceof HTMLElement ? el : null
  syncClipPreviewPlayhead()
}

function syncClipPreviewPlayhead() {
  const el = clipPreviewPlayheadEl.value
  if (!el) return
  const clip = clipPlaybackClipId ? findClipById(clipPlaybackClipId) : null
  const duration = clip ? clipDuration(clip) : 0
  const progress = duration > 0 ? clamp(clipPreviewPosition.value / duration, 0, 1) : 0
  el.style.left = `${Math.round(progress * 10000) / 100}%`
}

// zoom 变化会重建整个时间轴，flush: 'post' 保证在新节点上重新写一次位置。
watch([playhead, zoom], () => syncPlayheadVisual(), { flush: 'post' })
watch(clipPreviewPosition, () => syncClipPreviewPlayhead(), { flush: 'post' })
// 节点被重建（切换工程、v-if 重新挂载）时兜底：onUpdated 里按需补一次写入。
onMounted(() => syncPlayheadVisual())
onUpdated(() => {
  syncPlayheadVisual()
  syncClipPreviewPlayhead()
})

function clipStyle(clip: EditorClip) {
  const left = Math.max(0, clip.start * zoom.value)
  const width = clipPixelWidth(clip)
  return { left: left + 'px', width: width + 'px' }
}

function clipDuration(clip: EditorClip) {
  return Math.max(0.05, Number(clip.end || 0) - Number(clip.start || 0))
}

function clipSourceDuration(clip: EditorClip) {
  const duration = clipDuration(clip)
  const stretch = clamp(Number(clip.time_stretch || 1), 0.25, 4)
  return Math.max(0.05, duration / stretch)
}

function clipPixelWidth(clip: EditorClip) {
  return Math.max(30, clipDuration(clip) * zoom.value)
}

function waveformBins(clip: EditorClip) {
  const drawable = Math.max(12, clipPixelWidth(clip))
  return Math.max(32, Math.min(4096, Math.round(drawable / 2)))
}

// waveformKey 在每次渲染里对每个片段都要算一次（两次 toFixed + join）。片段内容
// 不变时直接把上一次的结果还回去，避免渲染时的字符串分配。
const waveformKeyMemo = new WeakMap<EditorClip, {
  file: string
  start: number
  end: number
  offset: number
  stretch: number
  bins: number
  key: string
}>()

function waveformKey(clip: EditorClip) {
  const file = clip.file || ''
  const start = Number(clip.start || 0)
  const end = Number(clip.end || 0)
  const offset = Number(clip.offset || 0)
  const stretch = Number(clip.time_stretch || 1)
  const bins = waveformBins(clip)
  const memo = waveformKeyMemo.get(clip)
  if (memo
    && memo.file === file
    && memo.start === start
    && memo.end === end
    && memo.offset === offset
    && memo.stretch === stretch
    && memo.bins === bins) {
    return memo.key
  }
  const key = [
    clip.id,
    file,
    offset.toFixed(3),
    Math.max(0.05, end - start).toFixed(3),
    stretch.toFixed(3),
    bins,
  ].join('|')
  waveformKeyMemo.set(clip, { file, start, end, offset, stretch, bins, key })
  return key
}

// 波形还没加载好时用固定占位波形。同一个柱数只生成一次，返回稳定引用：
// 每次渲染新建数组会让 SVG path 缓存失效，也会给 GC 添不必要的压力。
const fallbackWaveformCache = new Map<number, number[]>()
const FALLBACK_WAVEFORM_CACHE_LIMIT = 64

function fallbackWaveform(clip: EditorClip) {
  const count = waveformBins(clip)
  const cached = fallbackWaveformCache.get(count)
  if (cached) return cached
  const next = Array.from({ length: count }, (_, i) => fallbackPeaks[i % fallbackPeaks.length] || 0.18)
  if (fallbackWaveformCache.size >= FALLBACK_WAVEFORM_CACHE_LIMIT) {
    const oldest = fallbackWaveformCache.keys().next()
    if (!oldest.done) fallbackWaveformCache.delete(oldest.value)
  }
  fallbackWaveformCache.set(count, next)
  return next
}

function waveformPeaks(clip: EditorClip) {
  const key = waveformKey(clip)
  const peaks = waveformMap.value[key]
  return peaks?.length ? peaks : fallbackWaveform(clip)
}

function findClipById(clipId: string) {
  for (const track of project.value?.tracks || []) {
    const clip = track.clips.find((c) => c.id === clipId)
    if (clip) return clip
  }
  return null
}

function snapTime(value: number, excludeClipId?: string): number {
  const v = Math.max(0, value)
  if (!snapEnabled.value || !project.value) return v
  const threshold = 10 / zoom.value
  const grid = Math.round(v / 0.25) * 0.25
  let best = grid
  let bestDelta = Math.abs(v - grid)
  for (const track of project.value.tracks) {
    for (const clip of track.clips) {
      if (clip.id === excludeClipId) continue
      for (const b of [clip.start, clip.end]) {
        const delta = Math.abs(v - b)
        if (delta < threshold && delta < bestDelta) {
          best = b
          bestDelta = delta
        }
      }
    }
  }
  return Math.max(0, Number(best.toFixed(3)))
}

function toggleTrackMute(track: EditorTrack) {
  pushHistory()
  track.mute = !track.mute
  saveProject()
}

function setTrackVolumeLive(value: number | number[]) {
  const track = selectedTrack.value
  if (!track) return
  const raw = Array.isArray(value) ? value[0] : value
  const next = Number(raw)
  track.volume = Number.isFinite(next) ? clamp(next, 0, 2) : 1
  renderedPath.value = ''
}
function toggleTrackLock(track: EditorTrack) {
  track.locked = !track.locked
  saveProject()
}
function startRenameTrack(track: EditorTrack) {
  if (track.locked) return
  renamingTrackId.value = track.id
  renamingTrackName.value = track.name
  void nextTick(() => {
    document.querySelector<HTMLInputElement>(`[data-track-name-input="${track.id}"]`)?.select()
  })
}
async function finishRenameTrack(track: EditorTrack, cancelled = false) {
  if (renamingTrackId.value !== track.id) return
  const nextName = renamingTrackName.value.trim()
  renamingTrackId.value = ''
  renamingTrackName.value = ''
  if (cancelled || !nextName || nextName === track.name) return
  pushHistory()
  track.name = nextName
  renderedPath.value = ''
  await saveProject()
}
async function deleteTrack(track: EditorTrack) {
  if (!project.value || track.locked) return
  try {
    await ElMessageBox.confirm(
      translateUiText(`删除音轨「${track.name}」会从当前工程移除该轨道上的所有片段，但不会删除原始音频文件。`),
      translateUiText('删除音轨'),
      {
        confirmButtonText: translateUiText('删除音轨'),
        cancelButtonText: translateUiText('取消'),
        type: 'warning',
        showClose: false,
      },
    )
  } catch {
    return
  }
  stopPlayback()
  const res = await api.deleteEditorTrack(project.value.id, track.id)
  if (!res.ok || !res.project) {
    ElMessage.error(res.error ? translateUiText(res.error) : translateUiText('删除音轨失败'))
    return
  }
  history.value = []
  future.value = []
  renderedPath.value = ''
  if (selected.value?.trackId === track.id) selected.value = null
  applyProject(res.project)
  ElMessage.success(translateUiText('已删除音轨'))
}
function toggleClipMute() {
  if (!selectedClip.value) return
  if (!selectedClipEditable.value) return
  pushHistory()
  selectedClip.value.mute = !selectedClip.value.mute
  saveProject()
}
function toggleClipLock() {
  if (!selectedClip.value) return
  selectedClip.value.locked = !selectedClip.value.locked
  saveProject()
}
function deleteSelectedClip() {
  if (!project.value) return
  const track = selectedTrack.value
  const clip = selectedClip.value
  if (!selected.value || !clip || !track) {
    // 快捷键没有可删对象时给一句提示，避免「按了 Delete 却毫无反应」。
    // grouping 让长按 Delete 时提示合并计数，而不是弹出一串相同消息。
    ElMessage.info({ message: translateUiText('选中片段后按 Delete 或 Backspace 删除'), grouping: true })
    return
  }
  if (!selectedClipEditable.value) {
    ElMessage.info({
      message: translateUiText(clip.locked ? '片段已锁定，不能删除' : '音轨已锁定，不能删除片段'),
      grouping: true,
    })
    return
  }
  pushHistory()
  const clipId = clip.id
  track.clips = track.clips.filter((c) => c.id !== clipId)
  selected.value = null
  saveProject()
}

async function setClipChannel(channel: EditorClipChannel) {
  const clip = selectedClip.value
  if (!clip || clipChannel(clip) === channel) return
  if (!selectedClipEditable.value) {
    ElMessage.info('锁定片段不能修改声道')
    return
  }
  pushHistory()
  stopPlayback()
  clip.channel = channel
  renderedPath.value = ''
  await saveProject()
}

function clipChannel(clip?: EditorClip | null): EditorClipChannel {
  if (clip?.channel === 'left' || clip?.channel === 'right') return clip.channel
  return 'stereo'
}

function channelLabel(channel: EditorClipChannel) {
  if (channel === 'left') return 'L'
  if (channel === 'right') return 'R'
  return '双'
}

function effectDefinition(type: string) {
  return effectCatalog.find((item) => item.type === type)
}

function effectLabel(type: string) {
  return effectDefinition(type)?.label || type
}

function effectControls(effect: EditorClipEffect): EffectControl[] {
  return effectDefinition(effect.type)?.controls || []
}

function effectParamNumber(effect: EditorClipEffect, control: EffectControl) {
  const value = Number(effect.params?.[control.key] ?? control.default)
  return Number.isFinite(value) ? value : control.default
}

function effectParamText(effect: EditorClipEffect, control: EffectControl) {
  const value = effectParamNumber(effect, control)
  const digits = control.digits ?? (Number.isInteger(control.step) ? 0 : 2)
  return `${value.toFixed(digits)}${control.unit || ''}`
}

function cloneEffect(effect: EditorClipEffect): EditorClipEffect {
  return {
    ...effect,
    params: { ...(effect.params || {}) },
  }
}

function cloneEffects(effects: EditorClipEffect[] | undefined): EditorClipEffect[] {
  return (effects || []).map(cloneEffect)
}

function replaceActiveEffects(effects: EditorClipEffect[]) {
  if (effectScope.value === 'track') {
    if (selectedTrack.value) selectedTrack.value.effects = effects
    return
  }
  if (effectScope.value === 'role') {
    if (selectedEffectRole.value) selectedEffectRole.value.effects = effects
    return
  }
  if (selectedClip.value) selectedClip.value.effects = effects
}

async function addScopedEffect(type: EditorEffectType) {
  if (!effectScopeEditable.value) return
  const def = effectDefinition(type)
  pushHistory()
  replaceActiveEffects([
    ...activeEffects.value,
    {
      id: makeId('fx_'),
      type,
      name: def?.label || type,
      enabled: true,
      params: { ...(def?.defaults || {}) },
    },
  ])
  renderedPath.value = ''
  await saveProject()
  if (type === 'plugin' && !vst3Plugins.value.length) await autoScanVst3Plugins(true)
}

async function toggleScopedEffect(effect: EditorClipEffect) {
  if (!effectScopeEditable.value) return
  pushHistory()
  effect.enabled = !effect.enabled
  renderedPath.value = ''
  await saveProject()
}

async function removeScopedEffect(effectId: string) {
  if (!effectScopeEditable.value) return
  pushHistory()
  replaceActiveEffects(activeEffects.value.filter((effect) => effect.id !== effectId))
  renderedPath.value = ''
  await saveProject()
}

function onEffectRangeInput(effect: EditorClipEffect, control: EffectControl, e: Event) {
  if (!effectScopeEditable.value) return
  const value = Number((e.target as HTMLInputElement).value)
  if (!Number.isFinite(value)) return
  effect.params = { ...(effect.params || {}), [control.key]: value }
  queueLiveControlSave()
}

async function setPluginPath(effect: EditorClipEffect, e: Event) {
  if (!effectScopeEditable.value) return
  const path = (e.target as HTMLInputElement).value.trim()
  pushHistory()
  effect.params = { ...(effect.params || {}), path }
  renderedPath.value = ''
  await saveProject()
}

async function pickPluginFile(effect: EditorClipEffect) {
  if (!effectScopeEditable.value) return
  const path = await api.pickEffectPluginFile()
  if (!path) return
  pushHistory()
  effect.params = { ...(effect.params || {}), path }
  renderedPath.value = ''
  await saveProject()
  if (activePluginEffectId.value === effect.id) {
    await inspectActivePlugin()
  }
}

async function selectVst3Plugin(effect: EditorClipEffect, path: string) {
  if (!effectScopeEditable.value || !path) return
  pushHistory()
  effect.params = { ...(effect.params || {}), path }
  renderedPath.value = ''
  await saveProject()
  if (activePluginEffectId.value === effect.id) await inspectActivePlugin()
}

function onInlinePluginSelect(effect: EditorClipEffect, value: unknown) {
  const path = String(value || '')
  void selectVst3Plugin(effect, path)
}

async function scanVst3Directory() {
  if (!effectScopeEditable.value || pluginDirectoryScanning.value) return
  const directory = await api.pickEffectPluginDirectory()
  if (!directory) return
  pluginDirectoryScanning.value = true
  try {
    const found = await api.scanEffectPluginDirectory(directory)
    vst3Plugins.value = found
    if (found.length) ElMessage.success(`已发现 ${found.length} 个 VST3 插件`)
    else ElMessage.info('所选目录中未发现 VST3 插件')
  } finally {
    pluginDirectoryScanning.value = false
  }
}

function autoScanVst3Plugins(force = false) {
  if (vst3Plugins.value.length && !force) return Promise.resolve()
  if (vst3AutoScanPromise) return vst3AutoScanPromise
  pluginDirectoryScanning.value = true
  vst3AutoScanPromise = api.autoScanEffectPlugins()
    .then((found) => {
      vst3Plugins.value = found
    })
    .catch(() => {
      vst3Plugins.value = []
    })
    .finally(() => {
      pluginDirectoryScanning.value = false
      vst3AutoScanPromise = null
    })
  return vst3AutoScanPromise
}

function pluginParamJson(effect: EditorClipEffect) {
  const params = effect.params?.parameters
  try {
    return JSON.stringify(params && typeof params === 'object' ? params : {}, null, 0)
  } catch {
    return '{}'
  }
}

function pluginPath(effect: EditorClipEffect) {
  return String(effect.params?.path || '')
}

function pluginParameters(effect: EditorClipEffect): EditorPluginParameterInfo[] {
  return pluginParametersByPath.value[pluginPath(effect)] || []
}

function pluginParametersLoading(effect: EditorClipEffect) {
  return !!pluginParameterLoading[pluginPath(effect)]
}

function pluginParameterError(effect: EditorClipEffect) {
  return pluginParameterErrors[pluginPath(effect)] || ''
}

function togglePluginRawJson(effectId: string) {
  pluginRawJsonOpen[effectId] = !pluginRawJsonOpen[effectId]
}

let pluginParameterQueue: Promise<void> = Promise.resolve()
const pluginParameterQueued = new Set<string>()

function ensurePluginParameters(path: string) {
  if (!path || pluginParametersByPath.value[path] || pluginParameterLoading[path]) return Promise.resolve()
  const existing = pluginInspectPromises.get(path)
  if (existing) return existing
  if (pluginParameterQueued.has(path)) return Promise.resolve()
  pluginParameterQueued.add(path)
  const job = pluginParameterQueue.then(() => inspectPluginParameters(path))
  pluginParameterQueue = job.catch(() => undefined)
  pluginInspectPromises.set(path, job)
  void job.finally(() => {
    pluginParameterQueued.delete(path)
    pluginInspectPromises.delete(path)
  })
  return job
}

async function inspectPluginParameters(path: string) {
  pluginParameterLoading[path] = true
  pluginParameterErrors[path] = ''
  try {
    const res = await api.inspectEditorEffectPlugin(path)
    if (!res.ok) {
      pluginParameterErrors[path] = res.error || '插件参数读取失败'
      return
    }
    const raw = res.plugin?.parameters
    const parameters = Array.isArray(raw)
      ? raw.filter((item): item is EditorPluginParameterInfo => !!item && typeof item === 'object')
      : []
    pluginParametersByPath.value = { ...pluginParametersByPath.value, [path]: parameters }
    if (!parameters.length) pluginParameterErrors[path] = '插件没有返回可编辑参数'
  } catch (error) {
    pluginParameterErrors[path] = error instanceof Error ? error.message : '插件参数读取失败'
  } finally {
    pluginParameterLoading[path] = false
  }
}

function pluginParameterValue(effect: EditorClipEffect, param: EditorPluginParameterInfo) {
  const parameters = effect.params?.parameters
  const parameterId = param.id || (param.index != null ? String(param.index) : '')
  const raw = parameters && typeof parameters === 'object' && parameterId
    ? (parameters as Record<string, unknown>)[parameterId]
    : undefined
  const value = Number(raw ?? param.value ?? param.default ?? 0)
  return Number.isFinite(value) ? Math.min(1, Math.max(0, value)) : 0
}

function pluginParameterText(effect: EditorClipEffect, param: EditorPluginParameterInfo) {
  const value = pluginParameterValue(effect, param)
  const samples = Array.isArray(param.samples) ? param.samples : []
  let closest = ''
  let distance = Number.POSITIVE_INFINITY
  for (const sample of samples) {
    const sampleValue = Number(sample?.value)
    if (!Number.isFinite(sampleValue)) continue
    const nextDistance = Math.abs(sampleValue - value)
    if (nextDistance < distance) {
      distance = nextDistance
      closest = String(sample?.text || '')
    }
  }
  if (closest) return closest
  return param.text || value.toFixed(3)
}

function onPluginParameterInput(effect: EditorClipEffect, param: EditorPluginParameterInfo, event: Event) {
  if (!effectScopeEditable.value) return
  const parameterId = param.id || (param.index != null ? String(param.index) : '')
  if (!parameterId) return
  const raw = Number((event.target as HTMLInputElement).value)
  if (!Number.isFinite(raw)) return
  const parameters = effect.params?.parameters
  effect.params = {
    ...(effect.params || {}),
    parameters: {
      ...(parameters && typeof parameters === 'object' ? parameters : {}),
      [parameterId]: Math.min(1, Math.max(0, raw)),
    },
  }
  renderedPath.value = ''
}

const activePluginPathsKey = computed(() => {
  const paths = activeEffects.value
    .filter((effect) => effect.type === 'plugin')
    .map((effect) => pluginPath(effect))
    .filter(Boolean)
  return [...new Set(paths)].join('\n')
})

watch(
  activePluginPathsKey,
  (key) => {
    for (const path of key.split('\n').filter(Boolean)) void ensurePluginParameters(path)
  },
  { immediate: true },
)

async function setPluginParamJson(effect: EditorClipEffect, e: Event) {
  if (!effectScopeEditable.value) return
  const text = (e.target as HTMLInputElement).value.trim() || '{}'
  let parameters: Record<string, unknown>
  try {
    const parsed = JSON.parse(text)
    parameters = parsed && typeof parsed === 'object' && !Array.isArray(parsed) ? parsed : {}
  } catch {
    ElMessage.error('插件参数 JSON 无效')
    return
  }
  pushHistory()
  effect.params = { ...(effect.params || {}), parameters }
  renderedPath.value = ''
  await saveProject()
}

async function openPluginDialog(effect: EditorClipEffect) {
  activePluginEffectId.value = effect.id
  pluginInspectResult.value = null
  pluginDialogOpen.value = true
  if (!vst3Plugins.value.length) {
    await autoScanVst3Plugins(true)
  }
  await refreshPluginHostStatus()
}

async function openPluginDirect(effect: EditorClipEffect) {
  if (!effect.params.path) {
    ElMessage.warning('请先选择 VST3 插件')
    return
  }
  if (openingPluginEffectId.value) return
  if (pluginHostLoading.value) {
    ElMessage.info('插件状态正在刷新，请稍后再试')
    return
  }
  if (pluginWindowSessionId.value) {
    await syncPluginNativeEditor()
    if (pluginWindowSessionId.value) {
      ElMessage.warning('已有插件窗口打开，请先关闭当前插件窗口')
      return
    }
  }
  openingPluginEffectId.value = effect.id
  activePluginEffectId.value = effect.id
  pluginInspectResult.value = null
  try {
    await refreshPluginHostStatus()
    if (!pluginHostStatus.value?.ready) {
      ElMessage.error(pluginHostStatus.value?.error || pluginHostStatus.value?.message || 'JUCE Host 未就绪')
      return
    }
    await openPluginNativeEditor()
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : 'VST3 插件启动失败')
  } finally {
    if (openingPluginEffectId.value === effect.id) openingPluginEffectId.value = ''
  }
}

async function refreshPluginHostStatus() {
  pluginHostLoading.value = true
  try {
    pluginHostStatus.value = await api.getEditorPluginHostStatus()
  } catch (err) {
    pluginHostStatus.value = {
      ok: false,
      ready: false,
      host_path: '',
      protocol: 1,
      schema: 'xb-svcb.juce-vst3-host.v1',
      error: err instanceof Error ? err.message : 'JUCE Host 状态获取失败',
    }
  } finally {
    pluginHostLoading.value = false
  }
}

async function inspectActivePlugin() {
  const path = activePluginPath.value
  if (!path) return
  pluginHostLoading.value = true
  try {
    const res = await api.inspectEditorEffectPlugin(path)
    pluginInspectResult.value = res
    pluginHostStatus.value = res
    if (!res.ok) {
      ElMessage.warning(res.error || '插件检查失败')
    } else {
      ElMessage.success('插件检查完成')
    }
  } finally {
    pluginHostLoading.value = false
  }
}

async function openPluginNativeEditor() {
  if (!project.value || !activePluginEffect.value) {
    ElMessage.warning('插件效果不存在，请重新选择效果器')
    return
  }
  if (effectScope.value !== 'role' && !selected.value) {
    ElMessage.warning('请先选中片段或音轨')
    return
  }
  if (pluginWindowSessionId.value) {
    ElMessage.warning('已有插件窗口打开，请先关闭当前插件窗口')
    return
  }
  pluginHostLoading.value = true
  try {
    const res = await api.openEditorEffectPlugin(
      project.value.id,
      selected.value?.trackId || '',
      selected.value?.clipId || '',
      activePluginEffect.value.id,
      'editor-plugin-dialog',
      effectScope.value,
      selectedEffectRole.value?.id || '',
    )
    pluginHostStatus.value = res
    if (!res.ok || !res.session_id) {
      ElMessage.error(res.error || '打开插件 GUI 失败')
      return
    }
    pluginWindowSessionId.value = res.session_id
    pluginSafetyWarningShown = false
    pluginMonitorClipId.value = effectScope.value === 'clip' ? selectedClip.value?.id || '' : ''
    pluginMonitorTimelineStart.value = effectScope.value === 'clip' ? selectedClip.value?.start || 0 : 0
    if (res.realtime_ready && res.monitor?.audio_output_ready && playbackMode.value === 'mix') {
      const current = audioEl.value
      const continuePlaying = playing.value || htmlAudioOutputActive()
      if (continuePlaying) {
        playhead.value = clamp(current?.currentTime || playhead.value, 0, project.value.duration)
      }
      cancelScheduledLiveMixRefresh()
      resetAudioPlayer(audioPrimaryEl.value)
      resetAudioPlayer(audioSecondaryEl.value)
      activeAudioSlot.value = 0
      playing.value = continuePlaying
      if (continuePlaying) nativeSeekRevision.value += 1
    }
    startPluginStateSync()
    if (res.realtime_ready && res.monitor?.audio_output_ready) {
      ElMessage.success(`插件 GUI 已打开，${res.monitor.block_size || 128} samples 实时播放已连接`)
    } else if (res.realtime_reason) {
      ElMessage.warning(res.realtime_reason)
    } else if (res.monitor_ready) ElMessage.success('插件 GUI 已打开，实时监听已连接')
    else ElMessage.warning(res.monitor_reason || '插件 GUI 已打开，但监听音频准备失败')
  } finally {
    pluginHostLoading.value = false
  }
}

function stopPluginStateSync() {
  if (pluginStateSyncTimer) {
    clearInterval(pluginStateSyncTimer)
    pluginStateSyncTimer = null
  }
}

function startPluginStateSync() {
  stopPluginStateSync()
  void syncPluginNativeEditor()
  pluginStateSyncTimer = setInterval(() => void syncPluginNativeEditor(), PLUGIN_STATE_SYNC_INTERVAL_MS)
}

function currentPluginTransport() {
  const el = audioEl.value
  if (nativeRealtimeReady.value && playbackMode.value === 'mix') {
    pauseHtmlAudioOutputs()
    return {
      playing: playing.value,
      audible: true,
      output_enabled: true,
      position_seconds: playhead.value,
      seek_revision: nativeSeekRevision.value,
    }
  }
  const active = !!el && playing.value && !el.paused
  if (playbackMode.value === 'mix') {
    return {
      playing: active,
      audible: active,
      output_enabled: false,
      position_seconds: el?.currentTime || playhead.value,
    }
  }
  if (playbackMode.value === 'clip') {
    const audible = active && clipPlaybackClipId === pluginMonitorClipId.value
    return {
      playing: audible,
      audible,
      output_enabled: false,
      position_seconds: pluginMonitorTimelineStart.value + (el?.currentTime || 0),
    }
  }
  return {
    playing: false,
    audible: false,
    output_enabled: false,
    position_seconds: playhead.value,
  }
}

async function syncPluginNativeEditor() {
  const session = pluginWindowSessionId.value
  if (!session || pluginStateSyncInFlight) return
  pluginStateSyncInFlight = true
  try {
    const wasNativeRealtime = nativeRealtimeReady.value
    const res = await api.syncEditorEffectPlugin(session, currentPluginTransport())
    if (pluginWindowSessionId.value !== session) return
    pluginHostStatus.value = res
    if (wasNativeRealtime && !res.closed && res.monitor?.audio_output_ready === false) {
      playing.value = false
      playbackMode.value = 'none'
      ElMessage.warning(res.monitor.error || '原生音频设备已断开，播放已暂停')
    }
    if (nativeRealtimeReady.value && playbackMode.value === 'mix' && res.monitor) {
      const nextPosition = Number(res.monitor.position_seconds)
      if (!timelineSeeking.value && Number.isFinite(nextPosition)) {
        playhead.value = clamp(nextPosition, 0, project.value?.duration || nextPosition)
        followPlayheadIntoView()
      }
      if (res.monitor.ended) {
        playing.value = false
        playbackMode.value = 'none'
        if (project.value) playhead.value = project.value.duration
      }
      if (res.monitor.safety_bypassed && !pluginSafetyWarningShown) {
        pluginSafetyWarningShown = true
        ElMessage.warning('插件持续输出静音或非法采样，已自动旁通为干声保护')
      } else if (!res.monitor.safety_bypassed) {
        pluginSafetyWarningShown = false
      }
    }
    if (res.project) {
      if (res.project.updated_at !== project.value?.updated_at) localEditSeq += 1
      renderedPath.value = ''
      mergePluginProjectState(res.project)
    }
    if (res.closed) {
      if (wasNativeRealtime && playbackMode.value === 'mix') {
        playing.value = false
        playbackMode.value = 'none'
      }
      pluginWindowSessionId.value = ''
      stopPluginStateSync()
    }
  } catch {
    // A temporary state-file race must not interrupt playback or close the native editor.
  } finally {
    pluginStateSyncInFlight = false
  }
}

async function closePluginNativeEditor() {
  if (!pluginWindowSessionId.value) return
  if (nativeRealtimeReady.value && playbackMode.value === 'mix' && playing.value) {
    stopPlayback()
  }
  const session = pluginWindowSessionId.value
  pluginWindowSessionId.value = ''
  pluginMonitorClipId.value = ''
  pluginMonitorTimelineStart.value = 0
  pluginSafetyWarningShown = false
  stopPluginStateSync()
  const res = await api.closeEditorEffectPlugin(session)
  pluginHostStatus.value = res
  if (res.project) {
    renderedPath.value = ''
    mergePluginProjectState(res.project)
  }
}

async function onPluginDialogClose() {
  await closePluginNativeEditor()
  activePluginEffectId.value = ''
  pluginInspectResult.value = null
}

function defaultEnvelope(clip: EditorClip): EditorVolumeEnvelopePoint[] {
  return [
    { time: 0, volume: 1 },
    { time: roundTime(clipDuration(clip)), volume: 1 },
  ]
}

async function toggleVolumeEnvelope(enabled: boolean | string | number) {
  const clip = selectedClip.value
  if (!clip || !selectedClipEditable.value) return
  pushHistory()
  clip.volume_envelope = enabled ? defaultEnvelope(clip) : []
  renderedPath.value = ''
  await saveProject()
}

async function addEnvelopePoint() {
  const clip = selectedClip.value
  if (!clip || !selectedClipEditable.value) return
  const duration = clipDuration(clip)
  const points = sanitizeVolumeEnvelope(clip.volume_envelope, duration)
  let time = duration / 2
  let widest = 0
  for (let i = 0; i < points.length - 1; i += 1) {
    const gap = points[i + 1]!.time - points[i]!.time
    if (gap > widest) {
      widest = gap
      time = points[i]!.time + gap / 2
    }
  }
  pushHistory()
  clip.volume_envelope = sanitizeVolumeEnvelope(
    [...points, { time: roundTime(time), volume: envelopeValueAt(points, time, duration) }],
    duration,
  )
  renderedPath.value = ''
  await saveProject()
}

async function setEnvelopePoint(index: number, field: 'time' | 'volume', e: Event) {
  const clip = selectedClip.value
  if (!clip || !selectedClipEditable.value) return
  const points = [...(clip.volume_envelope || [])]
  const current = points[index]
  if (!current) return
  const value = Number((e.target as HTMLInputElement).value)
  if (!Number.isFinite(value)) return
  pushHistory()
  points[index] = {
    ...current,
    [field]: field === 'time'
      ? clamp(value, 0, clipDuration(clip))
      : clamp(value, 0, 2.5),
  }
  clip.volume_envelope = sanitizeVolumeEnvelope(points, clipDuration(clip))
  renderedPath.value = ''
  await saveProject()
}

function setEnvelopePointLive(index: number, field: 'time' | 'volume', e: Event) {
  const clip = selectedClip.value
  if (!clip || !selectedClipEditable.value) return
  const points = [...(clip.volume_envelope || [])]
  const current = points[index]
  if (!current) return
  const value = Number((e.target as HTMLInputElement).value)
  if (!Number.isFinite(value)) return
  points[index] = {
    ...current,
    [field]: field === 'time'
      ? clamp(value, 0, clipDuration(clip))
      : clamp(value, 0, 2.5),
  }
  clip.volume_envelope = sanitizeVolumeEnvelope(points, clipDuration(clip))
  queueLiveControlSave()
}

async function removeEnvelopePoint(index: number) {
  const clip = selectedClip.value
  if (!clip || !selectedClipEditable.value) return
  const points = [...(clip.volume_envelope || [])]
  if (points.length <= 2) return
  pushHistory()
  points.splice(index, 1)
  clip.volume_envelope = sanitizeVolumeEnvelope(points, clipDuration(clip))
  renderedPath.value = ''
  await saveProject()
}

function envelopeValueAt(points: EditorVolumeEnvelopePoint[], time: number, duration: number) {
  const normalized = sanitizeVolumeEnvelope(points, duration)
  if (!normalized.length) return 1
  if (time <= normalized[0]!.time) return normalized[0]!.volume
  for (let i = 0; i < normalized.length - 1; i += 1) {
    const a = normalized[i]!
    const b = normalized[i + 1]!
    if (time <= b.time) {
      const span = Math.max(0.001, b.time - a.time)
      const ratio = (time - a.time) / span
      return Number((a.volume + (b.volume - a.volume) * ratio).toFixed(4))
    }
  }
  return normalized[normalized.length - 1]!.volume
}

function sliceEnvelope(
  points: EditorVolumeEnvelopePoint[] | undefined,
  sourceDuration: number,
  start: number,
  end: number,
) {
  const normalized = sanitizeVolumeEnvelope(points, sourceDuration)
  if (!normalized.length) return []
  const duration = Math.max(0.01, end - start)
  const sliced: EditorVolumeEnvelopePoint[] = [
    { time: 0, volume: envelopeValueAt(normalized, start, sourceDuration) },
  ]
  for (const point of normalized) {
    if (point.time > start && point.time < end) {
      sliced.push({ time: roundTime(point.time - start), volume: point.volume })
    }
  }
  sliced.push({ time: roundTime(duration), volume: envelopeValueAt(normalized, end, sourceDuration) })
  return sanitizeVolumeEnvelope(sliced, duration)
}

async function copySelectedClipAudio() {
  if (!project.value || !selectedClip.value) return
  await saveProject()
  if (!project.value || !selectedClip.value) return
  copyingAudio.value = true
  try {
    const res = await api.copyEditorClipAudio(project.value.id, selectedClip.value.id, 'wav')
    handleCopyAudioResult(res, '片段音频')
  } finally {
    copyingAudio.value = false
  }
}

async function copySelectedTrackAudio() {
  if (!project.value || !selectedTrack.value) return
  await saveProject()
  if (!project.value || !selectedTrack.value) return
  copyingAudio.value = true
  try {
    const res = await api.copyEditorTrackAudio(project.value.id, selectedTrack.value.id, 'wav')
    handleCopyAudioResult(res, '音轨音频')
  } finally {
    copyingAudio.value = false
  }
}

async function mergeSelectedClipWithNext() {
  const currentProject = project.value
  const track = selectedTrack.value
  const clip = selectedClip.value
  const next = nextMergeClip.value
  if (!currentProject || !track || !clip || !next || !canMergeNextClip.value) {
    ElMessage.info('请选择一个后面还有可编辑片段的音频片段')
    return
  }
  await flushLiveControlSave()
  stopPlayback()
  mergingAudio.value = true
  try {
    const res = await api.mergeEditorClips(currentProject.id, track.id, [clip.id, next.id])
    if (!res.ok || !res.project || !res.clip) {
      ElMessage.error(res.error || '音频合并失败')
      return
    }
    history.value = []
    future.value = []
    renderedPath.value = res.path || ''
    applyProject(res.project)
    selected.value = { trackId: track.id, clipId: res.clip.id }
    ElMessage.success('已将两个片段渲染合并，可使用撤销恢复')
  } catch (err) {
    ElMessage.error(err instanceof Error ? err.message : '音频合并失败')
  } finally {
    mergingAudio.value = false
  }
}

function handleCopyAudioResult(res: { ok: boolean; path?: string; clipboard?: boolean; error?: string }, label: string) {
  if (!res.ok) {
    ElMessage.error(res.error || `${label}复制失败`)
    return
  }
  renderedPath.value = res.path || ''
  if (res.clipboard) {
    ElMessage.success(`已复制${label}`)
  } else {
    ElMessage.warning(res.error || `${label}已生成，剪贴板不可用`)
  }
}

function findSplitTarget(): { track: EditorTrack; clip: EditorClip } | null {
  if (!project.value) return null
  const t = playhead.value
  const isReady = (track: EditorTrack, clip: EditorClip) => {
    if (track.locked || clip.locked) return false
    return t > clip.start + 0.05 && t < clip.end - 0.05
  }
  if (selectedTrack.value && selectedClip.value && isReady(selectedTrack.value, selectedClip.value)) {
    return { track: selectedTrack.value, clip: selectedClip.value }
  }
  for (const track of project.value.tracks) {
    for (const clip of track.clips) {
      if (isReady(track, clip)) return { track, clip }
    }
  }
  return null
}

async function splitAtPlayhead() {
  if (!project.value) return
  const target = splitTarget.value
  if (!target) {
    ElMessage.info('把播放头放在可编辑片段内部再剪切')
    return
  }
  const { track, clip } = target
  const cut = snapTime(playhead.value, clip.id)
  if (cut <= clip.start + 0.05 || cut >= clip.end - 0.05) {
    ElMessage.info('切口离片段边缘太近')
    return
  }

  pushHistory()
  const original = {
    ...clip,
    metadata: { ...(clip.metadata || {}) },
    effects: cloneEffects(clip.effects),
    volume_envelope: sanitizeVolumeEnvelope(clip.volume_envelope, clipDuration(clip)),
  }
  const minDur = 0.05
  const maxHalf = Math.max(0, Math.min(cut - original.start - minDur, original.end - cut - minDur))
  const half = Math.min(Math.max(0, cutCrossfade.value / 2), maxHalf)
  const fade = roundTime(half * 2)
  const leftEnd = roundTime(cut + half)
  const rightStart = roundTime(cut - half)
  const rightOffset = roundTime(original.offset + (rightStart - original.start))
  const rightClip: EditorClip = {
    ...original,
    id: makeId('clp_'),
    name: `${original.name || '片段'} · 后段`,
    start: rightStart,
    end: original.end,
    offset: Math.max(0, rightOffset),
    fade_in: fade,
    fade_out: original.fade_out || 0,
    channel: clipChannel(original),
    effects: cloneEffects(original.effects),
    volume_envelope: sliceEnvelope(
      original.volume_envelope,
      original.end - original.start,
      rightStart - original.start,
      original.end - original.start,
    ),
    metadata: {
      ...(original.metadata || {}),
      split_parent: original.id,
      split_at: roundTime(cut),
      split_crossfade: fade,
      split_side: 'right',
    },
  }
  clip.end = leftEnd
  clip.fade_in = original.fade_in || 0
  clip.fade_out = fade
  clip.channel = clipChannel(original)
  clip.effects = cloneEffects(original.effects)
  clip.volume_envelope = sliceEnvelope(
    original.volume_envelope,
    original.end - original.start,
    0,
    leftEnd - original.start,
  )
  clip.metadata = {
    ...(original.metadata || {}),
    split_at: roundTime(cut),
    split_crossfade: fade,
    split_side: 'left',
  }

  const idx = track.clips.findIndex((c) => c.id === clip.id)
  track.clips.splice(idx >= 0 ? idx + 1 : track.clips.length, 0, rightClip)
  selected.value = { trackId: track.id, clipId: rightClip.id }
  project.value.duration = calcDuration(project.value)
  await saveProject()
  loadWaveform(clip)
  loadWaveform(rightClip)
  ElMessage.success(fade > 0 ? `已剪切，切口交叉淡化 ${fade.toFixed(2)}s` : '已剪切')
}

async function splitSelectedClipBySilence() {
  if (!project.value || !selected.value || !selectedClip.value) {
    ElMessage.info('选择一个可编辑片段')
    return
  }
  if (!canSplitBySilence.value) {
    ElMessage.info('片段过短或已锁定')
    return
  }
  const current = { ...selected.value }
  stopPlayback()
  silenceSplitting.value = true
  try {
    const res = await api.splitEditorClipBySilence(
      project.value.id,
      current.trackId,
      current.clipId,
      {
        threshold_db: silenceThresholdDb.value,
        min_silence: minSilenceSeconds.value,
        min_clip: silenceMinClipSeconds.value,
        crossfade: cutCrossfade.value,
      },
    )
    if (!res.ok || !res.project) {
      const message = res.error || '静音切句失败'
      if (message.includes('没有检测到') || message.includes('太靠近')) ElMessage.info(message)
      else ElMessage.error(message)
      return
    }
    history.value = []
    future.value = []
    renderedPath.value = ''
    applyProject(res.project)
    const firstClip = res.clips?.[0]
    if (firstClip) selected.value = { trackId: current.trackId, clipId: firstClip.id }
    const count = res.clips?.length || 0
    ElMessage.success(count ? `已按静音切成 ${count} 段` : '已完成静音切句')
  } catch (err) {
    ElMessage.error(err instanceof Error ? err.message : '静音切句失败')
  } finally {
    silenceSplitting.value = false
  }
}

async function separateSelectedClip() {
  if (!project.value || !selected.value || !selectedClip.value) {
    ElMessage.info('选择一个可编辑片段')
    return
  }
  if (!selectedClipEditable.value) {
    ElMessage.info('片段或音轨已锁定')
    return
  }
  const current = { ...selected.value }
  stopPlayback()
  separating.value = true
  try {
    await saveProject()
    const options: EditorSeparationOptions = {
      engine: separationEngine.value,
      mute_source: true,
    }
    if (separationEngine.value === 'pymss') {
      options.pymss_model = separationPymssModel.value || undefined
      const purpose = selectedSeparationPymssModel.value?.purpose
      options.pymss_purpose = purpose === 'vocal_separation' || purpose === 'dereverb' || purpose === 'harmony_removal'
        ? purpose
        : 'generic'
      options.harmony_removal_enabled = separationHarmonyEnabled.value
      options.harmony_model = separationHarmonyModel.value || undefined
    }
    const res = await api.separateEditorClipVocals(
      project.value.id,
      current.trackId,
      current.clipId,
      options,
    )
    if (!res.ok || !res.project) {
      ElMessage.error(res.error || '人声分离失败')
      return
    }
    history.value = []
    future.value = []
    renderedPath.value = ''
    applyProject(res.project)
    const first = res.tracks?.[0]?.clips?.[0]
    if (res.tracks?.[0] && first) selected.value = { trackId: res.tracks[0].id, clipId: first.id }
    if (res.simulated) {
      ElMessage.success('已创建人声轨（UVR 降级模式）')
    } else if (res.harmony_removed) {
      ElMessage.success('人声、伴奏已加入时间线，并已完成去混响净化')
    } else {
      ElMessage.success(translateUiText(res.engine === 'pymss' ? 'PyMSS 分离音轨已加入时间线' : '人声与伴奏已加入时间线'))
    }
  } catch (err) {
    ElMessage.error(err instanceof Error ? err.message : '人声分离失败')
  } finally {
    separating.value = false
  }
}

function setLyricSourceMode(mode: LyricSourceMode) {
  lyricSourceMode.value = mode
  if (mode === 'api') void ensureLyricSources()
}

async function ensureLyricSources() {
  if (lyricSources.value.length) return
  try {
    lyricSources.value = (await api.listMusicSources()).map((source) => ({
      id: source.id,
      name: source.name,
    }))
    if (!lyricApiSource.value) lyricApiSource.value = await api.getMusicSource()
  } catch {
    lyricSources.value = []
  }
}

function formatLyricStamp(seconds: number) {
  const total = Math.max(0, Math.round(Number(seconds || 0) * 100))
  const minutes = Math.floor(total / 6000)
  const sec = Math.floor(total / 100) % 60
  const cent = total % 100
  return `[${String(minutes).padStart(2, '0')}:${String(sec).padStart(2, '0')}.${String(cent).padStart(2, '0')}]`
}

function lyricLinesToText(lines: { time: number; text: string }[]) {
  return lines
    .filter((line) => Number.isFinite(Number(line.time)))
    .map((line) => `${formatLyricStamp(Number(line.time))}${line.text || ''}`)
    .join('\n')
}

async function fetchLyricsFromApi() {
  const keyword = lyricApiKeyword.value.trim()
  if (!keyword) {
    ElMessage.info('输入歌曲名或歌手')
    return
  }
  lyricFetching.value = true
  try {
    await ensureLyricSources()
    const index = Math.max(1, Math.round(Number(lyricApiIndex.value || 1)))
    const res = await api.getMusicLyrics(keyword, index, lyricApiSource.value || undefined)
    if (!res.ok || !res.lines?.length) {
      ElMessage.error(res.error || '没有获取到带时间戳的歌词')
      return
    }
    lyricSplitText.value = lyricLinesToText(res.lines)
    lyricFileName.value = res.name ? `${res.name}${res.singer ? ` - ${res.singer}` : ''}` : ''
    ElMessage.success(`已获取 ${res.lines.length} 行歌词`)
  } catch (err) {
    ElMessage.error(err instanceof Error ? err.message : '获取歌词失败')
  } finally {
    lyricFetching.value = false
  }
}

async function importLyricsFile() {
  lyricImporting.value = true
  try {
    const res = await api.pickLyricsFile()
    if (res.cancelled) return
    if (!res.ok || !res.text) {
      ElMessage.error(res.error || '导入歌词文件失败')
      return
    }
    lyricSplitText.value = res.text
    lyricFileName.value = res.name || ''
    ElMessage.success(res.name?.toLowerCase().endsWith('.txt') ? '已导入 TXT 歌词' : '已导入歌词文件')
  } catch (err) {
    ElMessage.error(err instanceof Error ? err.message : '导入歌词文件失败')
  } finally {
    lyricImporting.value = false
  }
}

async function splitSelectedClipByLyrics() {
  if (!project.value || !selected.value || !selectedClip.value) {
    ElMessage.info('选择一个可编辑片段')
    return
  }
  const text = lyricSplitText.value.trim()
  if (!text) return
  if (!selectedClipEditable.value) {
    ElMessage.info('片段或音轨已锁定')
    return
  }
  const current = { ...selected.value }
  stopPlayback()
  lyricSplitting.value = true
  try {
    const res = await api.splitEditorClipByLyrics(
      project.value.id,
      current.trackId,
      current.clipId,
      text,
      {
        padding: 0.04,
        min_clip: 0.2,
        time_mode: lyricTimeMode.value,
        auto_silence: true,
        threshold_db: silenceThresholdDb.value,
        min_silence: minSilenceSeconds.value,
      },
    )
    if (!res.ok || !res.project) {
      ElMessage.error(res.error || '歌词切分失败')
      return
    }
    history.value = []
    future.value = []
    renderedPath.value = ''
    applyProject(res.project)
    const first = res.clips?.[0]
    if (first) selected.value = { trackId: current.trackId, clipId: first.id }
    ElMessage.success(
      res.timing === 'auto'
        ? `已自动切成 ${res.clips?.length || 0} 句`
        : `已按歌词切成 ${res.clips?.length || 0} 段`,
    )
  } catch (err) {
    ElMessage.error(err instanceof Error ? err.message : '歌词切分失败')
  } finally {
    lyricSplitting.value = false
  }
}

async function setClipNumber(field: 'start' | 'end' | 'offset', e: Event) {
  const clip = selectedClip.value
  if (!clip) return
  if (!selectedClipEditable.value) return
  const value = Number((e.target as HTMLInputElement).value)
  if (!Number.isFinite(value)) return
  pushHistory()
  if (field === 'start') clip.start = Math.max(0, Math.min(value, clip.end - 0.05))
  else if (field === 'end') clip.end = Math.max(clip.start + 0.05, value)
  else clip.offset = Math.max(0, value)
  if (project.value) project.value.duration = calcDuration(project.value)
  await saveProject()
  loadWaveform(clip)
}

function setClipTimeStretch(value: number | number[]) {
  const clip = selectedClip.value
  if (!clip || !selectedClipEditable.value) return
  const raw = Array.isArray(value) ? value[0] : value
  const next = clamp(Number(raw || 1), 0.25, 4)
  const current = clamp(Number(clip.time_stretch || 1), 0.25, 4)
  if (Math.abs(next - current) < 1e-6) return
  pushHistory()
  const previousKey = waveformKey(clip)
  const baseDuration = clipSourceDuration(clip)
  clip.time_stretch = next
  clip.end = clip.start + Math.max(0.05, baseDuration * next)
  if (project.value) project.value.duration = calcDuration(project.value)
  dropWaveformKey(previousKey)
  queueLiveControlSave()
}

function claimPlayToggle() {
  const now = Date.now()
  if (now - lastPlayToggleAt < PLAY_TOGGLE_DEBOUNCE_MS) return false
  lastPlayToggleAt = now
  return true
}

function isMixPlaybackActive() {
  if (nativeRealtimeReady.value) return playing.value && playbackMode.value === 'mix'
  return !!audioEl.value?.src && playing.value && playbackMode.value === 'mix'
}

function mixRenderSignature(value: EditorProject) {
  return JSON.stringify({
    projectId: value.id,
    duration: value.duration,
    sampleRate: value.sample_rate,
    roleEffects: (value.roles || []).map((role) => ({
      id: role.id,
      effects: role.effects || [],
      // 角色变调也必须进签名，否则改了变调仍会复用旧的混音缓存（听起来「没效果」）。
      pitch: Number(role.pitch) || 0,
    })),
    tracks: value.tracks.map((track) => ({
      volume: track.volume,
      mute: track.mute,
      effects: track.effects || [],
      clips: track.clips.map((clip) => ({
        file: clip.file,
        start: clip.start,
        end: clip.end,
        offset: clip.offset,
        volume: clip.volume,
        mute: clip.mute,
        fadeIn: clip.fade_in,
        fadeOut: clip.fade_out,
        channel: clip.channel,
        timeStretch: clip.time_stretch,
        roleId: roleIdFromMetadata(clip.metadata) || roleIdFromMetadata(track.metadata),
        envelope: clip.volume_envelope,
        effects: clip.effects,
      })),
    })),
  })
}

function cancelScheduledLiveMixRefresh() {
  pendingMixSignature = ''
  if (liveMixRefreshTimer) {
    clearTimeout(liveMixRefreshTimer)
    liveMixRefreshTimer = null
  }
  mixPreviewRequestId += 1
}

function standbyAudioEl() {
  return activeAudioSlot.value === 0 ? audioSecondaryEl.value : audioPrimaryEl.value
}

function resetAudioPlayer(el: HTMLAudioElement | null) {
  if (!el) return
  el.pause()
  el.volume = 1
  el.removeAttribute('src')
  el.load()
}

function stopClipPreviewTicker() {
  if (!clipPreviewFrame) return
  cancelAnimationFrame(clipPreviewFrame)
  clipPreviewFrame = 0
}

function startClipPreviewTicker() {
  stopClipPreviewTicker()
  const update = () => {
    const el = audioEl.value
    if (!el || playbackMode.value !== 'clip' || el.paused || el.ended) {
      clipPreviewFrame = 0
      return
    }
    clipPreviewPosition.value = Math.max(0, el.currentTime)
    clipPreviewFrame = requestAnimationFrame(update)
  }
  clipPreviewFrame = requestAnimationFrame(update)
}

function stopMixPlayheadTicker() {
  if (!mixPlayheadFrame) return
  cancelAnimationFrame(mixPlayheadFrame)
  mixPlayheadFrame = 0
}

// 混音播放时用 requestAnimationFrame 每帧把播放线贴到真实 currentTime，
// 而不是只靠 HTMLMediaElement 约 4Hz 的 timeupdate 事件，否则播放线会一顿一顿地跳。
function startMixPlayheadTicker() {
  stopMixPlayheadTicker()
  const update = () => {
    const el = audioEl.value
    if (!el || playbackMode.value !== 'mix' || el.paused || el.ended) {
      mixPlayheadFrame = 0
      return
    }
    if (!timelineSeeking.value) {
      playhead.value = clamp(el.currentTime, 0, project.value?.duration || el.currentTime)
      followPlayheadIntoView()
    }
    mixPlayheadFrame = requestAnimationFrame(update)
  }
  mixPlayheadFrame = requestAnimationFrame(update)
}

function htmlAudioOutputActive() {
  return [audioPrimaryEl.value, audioSecondaryEl.value]
    .some((el) => !!el?.src && !el.paused)
}

function pauseHtmlAudioOutputs() {
  audioPrimaryEl.value?.pause()
  audioSecondaryEl.value?.pause()
}

function withTimeout<T>(promise: Promise<T>, ms: number, label: string): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    let settled = false
    const timer = setTimeout(() => {
      if (settled) return
      settled = true
      reject(new Error(`${label}超时（${Math.round(ms / 1000)} 秒）`))
    }, ms)
    promise.then(
      (value) => {
        if (settled) return
        settled = true
        clearTimeout(timer)
        resolve(value)
      },
      (error) => {
        if (settled) return
        settled = true
        clearTimeout(timer)
        reject(error)
      },
    )
  })
}

async function getMixPreviewData(projectId: string, signature: string): Promise<string> {
  if (cachedMixSignature === signature && cachedMixData) return cachedMixData
  if (mixPreloadSignature === signature && mixPreloadPromise) return mixPreloadPromise

  mixPreloadSignature = signature
  const task = withTimeout(api.renderEditorPreview(projectId), PREVIEW_RENDER_TIMEOUT_MS, '预览渲染')
    .then((data) => {
      if (!data) throw new Error('后端没有返回预览音频')
      if (project.value?.id === projectId && mixRenderSignature(project.value) === signature) {
        cachedMixData = data
        cachedMixSignature = signature
      }
      return data
    })
    .finally(() => {
      if (mixPreloadPromise === task) {
        mixPreloadPromise = null
        mixPreloadSignature = ''
      }
    })
  mixPreloadPromise = task
  return task
}

function scheduleLiveMixRefresh(delay = LIVE_MIX_REFRESH_DEBOUNCE_MS) {
  if (!pendingMixSignature || liveMixRenderInFlight || !isMixPlaybackActive()) return
  if (liveMixRefreshTimer) clearTimeout(liveMixRefreshTimer)
  liveMixRefreshTimer = setTimeout(() => {
    liveMixRefreshTimer = null
    void refreshLiveMixPreview()
  }, delay)
}

function requestLiveMixRefresh(signature?: string) {
  if (!project.value || !isMixPlaybackActive() || nativeRealtimeReady.value) return
  const mixSignature = signature || mixRenderSignature(project.value)
  if (mixSignature === activeMixSignature && !liveMixRenderInFlight) {
    pendingMixSignature = ''
    return
  }
  pendingMixSignature = mixSignature
  scheduleLiveMixRefresh()
}

function crossfadeAudioPlayers(
  from: HTMLAudioElement,
  to: HTMLAudioElement,
  requestId: number,
) {
  return new Promise<boolean>((resolve) => {
    const started = performance.now()
    let settled = false
    const finish = (value: boolean) => {
      if (settled) return
      settled = true
      clearTimeout(watchdog)
      resolve(value)
    }
    // 页面切到后台时 requestAnimationFrame 会被暂停，跨淡 Promise 永远不
    // resolve，会把 previewing 卡在 true；加一个看门狗强制收尾。
    const watchdog = setTimeout(() => {
      from.volume = 1
      resetAudioPlayer(to)
      finish(false)
    }, CROSSFADE_WATCHDOG_MS)
    const step = (now: number) => {
      if (settled) return
      if (requestId !== mixPreviewRequestId || !isMixPlaybackActive()) {
        from.volume = 1
        resetAudioPlayer(to)
        finish(false)
        return
      }
      const ratio = clamp((now - started) / MIX_CROSSFADE_MS, 0, 1)
      from.volume = 1 - ratio
      to.volume = ratio
      if (ratio < 1) {
        requestAnimationFrame(step)
        return
      }
      activeAudioSlot.value = to === audioPrimaryEl.value ? 0 : 1
      to.volume = 1
      resetAudioPlayer(from)
      finish(true)
    }
    requestAnimationFrame(step)
  })
}

async function refreshLiveMixPreview() {
  const from = audioEl.value
  const currentProject = project.value
  const mixSignature = pendingMixSignature
  if (!from || !currentProject || !mixSignature || !isMixPlaybackActive()) return

  const requestId = ++mixPreviewRequestId
  pendingMixSignature = ''
  liveMixRenderInFlight = true
  previewing.value = true
  try {
    const data = await withTimeout(api.renderEditorPreview(currentProject.id), PREVIEW_RENDER_TIMEOUT_MS, '实时预览渲染')
    if (requestId !== mixPreviewRequestId || !isMixPlaybackActive()) return
    if (!data) throw new Error('后端没有返回预览音频')

    const to = standbyAudioEl()
    if (!to) throw new Error('备用播放器未就绪')
    const resumeAt = clamp(from.currentTime, 0, project.value?.duration || from.currentTime)
    resetAudioPlayer(to)
    try {
      to.volume = 0
      to.src = data
      to.currentTime = resumeAt
      await withTimeout(to.play(), PLAY_START_TIMEOUT_MS, '播放启动')
      if (await crossfadeAudioPlayers(from, to, requestId)) activeMixSignature = mixSignature
    } catch (err) {
      from.volume = 1
      resetAudioPlayer(to)
      throw err
    }
  } catch (err) {
    if (requestId === mixPreviewRequestId && isMixPlaybackActive()) {
      ElMessage.warning(err instanceof Error ? `实时预览更新失败：${err.message}` : '实时预览更新失败')
    }
  } finally {
    if (requestId === mixPreviewRequestId) {
      previewing.value = false
    }
    liveMixRenderInFlight = false
    if (pendingMixSignature && pendingMixSignature !== activeMixSignature) {
      scheduleLiveMixRefresh(0)
    }
  }
}

function stopPlayback() {
  clipPreviewRequestId += 1
  stopClipPreviewTicker()
  clipPreviewPosition.value = 0
  cancelScheduledLiveMixRefresh()
  mixPreviewRequestId += 1
  activeMixSignature = ''
  clipPlaybackClipId = ''
  previewing.value = false
  if (clipStopTimer) {
    clearTimeout(clipStopTimer)
    clipStopTimer = null
  }
  resetAudioPlayer(audioPrimaryEl.value)
  resetAudioPlayer(audioSecondaryEl.value)
  activeAudioSlot.value = 0
  playing.value = false
  playbackBuffering.value = false
  playbackMode.value = 'none'
  if (pluginWindowSessionId.value) void syncPluginNativeEditor()
}

function pauseMixPlayback() {
  cancelScheduledLiveMixRefresh()
  mixPreviewRequestId += 1
  previewing.value = false
  playing.value = false
  playbackBuffering.value = false
  if (nativeRealtimeReady.value) {
    void syncPluginNativeEditor()
    return
  }
  pauseHtmlAudioOutputs()
}

async function playMix() {
  if (!project.value || !audioEl.value) return
  if (!claimPlayToggle()) return
  if (playing.value) {
    if (playbackMode.value === 'mix') pauseMixPlayback()
    else stopPlayback()
    return
  }
  if (previewing.value) {
    // 上一次预览渲染/跨淡没有收尾（后端超时、页面挂起等）时不能把播放按钮
    // 永久锁死：取消在途请求后继续播放。
    mixPreviewRequestId += 1
    previewing.value = false
    playbackBuffering.value = false
  }
  timelineSeeking.value = false
  followPlayheadIntoView(true)
  if (nativeRealtimeReady.value) {
    await saveProject()
    cancelScheduledLiveMixRefresh()
    resetAudioPlayer(audioPrimaryEl.value)
    resetAudioPlayer(audioSecondaryEl.value)
    activeAudioSlot.value = 0
    playbackMode.value = 'mix'
    clipPlaybackClipId = ''
    nativeSeekRevision.value += 1
    playing.value = true
    activeMixSignature = project.value ? mixRenderSignature(project.value) : ''
    await syncPluginNativeEditor()
    return
  }
  if (liveControlSaveTimer) await flushLiveControlSave()
  else await projectSaveChain.catch(() => undefined)
  if (!project.value) return
  const signature = mixRenderSignature(project.value)
  if (playhead.value >= project.value.duration - 0.02) playhead.value = 0
  const reusable = playbackMode.value === 'mix'
    && activeMixSignature === signature
    && !!audioEl.value?.src
  if (reusable) {
    const el = audioEl.value
    if (!el) return
    playbackBuffering.value = true
    try {
      el.currentTime = clamp(playhead.value, 0, project.value.duration)
      await withTimeout(el.play(), PLAY_START_TIMEOUT_MS, '播放启动')
      playing.value = true
    } catch (err) {
      playbackBuffering.value = false
      ElMessage.error(err instanceof Error ? err.message : '播放失败')
    }
    return
  }
  const requestId = ++mixPreviewRequestId
  previewing.value = true
  try {
    const data = await getMixPreviewData(project.value.id, signature)
    if (requestId !== mixPreviewRequestId) return
    if (!data) {
      ElMessage.error('预览渲染失败')
      return
    }
    if (clipStopTimer) {
      clearTimeout(clipStopTimer)
      clipStopTimer = null
    }
    playbackMode.value = 'mix'
    clipPlaybackClipId = ''
    const el = audioEl.value
    if (!el) return
    resetAudioPlayer(standbyAudioEl())
    el.volume = 1
    el.src = data
    el.currentTime = Math.max(0, playhead.value)
    playbackBuffering.value = true
    await withTimeout(el.play(), PLAY_START_TIMEOUT_MS, '播放启动')
    playing.value = true
    activeMixSignature = signature
  } catch (err) {
    playbackMode.value = 'none'
    playbackBuffering.value = false
    ElMessage.error(err instanceof Error ? err.message : '播放失败')
  } finally {
    if (requestId === mixPreviewRequestId) previewing.value = false
  }
}

async function playSelectedClip() {
  const selection = selected.value
  if (!selection) return
  await playClip(selection.trackId, selection.clipId)
}

async function playClip(trackId: string, clipId: string) {
  const currentProject = project.value
  const track = currentProject?.tracks.find((item) => item.id === trackId)
  const clip = track?.clips.find((item) => item.id === clipId)
  if (!currentProject || !clip || !audioEl.value) {
    ElMessage.error('找不到要试听的片段')
    return
  }

  stopPlayback()
  const requestId = clipPreviewRequestId
  playbackMode.value = 'clip'
  clipPlaybackClipId = clip.id
  clipPreviewPosition.value = 0
  previewing.value = true
  playbackBuffering.value = true
  try {
    await saveProject()
    if (requestId !== clipPreviewRequestId || project.value?.id !== currentProject.id) return

    const data = await withTimeout(api.getEditorClipAudio(currentProject.id, clip.id), PREVIEW_RENDER_TIMEOUT_MS, '片段音频加载')
    if (requestId !== clipPreviewRequestId || project.value?.id !== currentProject.id) return
    if (!data) throw new Error('后端没有返回片段音频')

    const el = audioEl.value
    if (!el) throw new Error('音频播放器未就绪')
    el.src = data
    el.currentTime = 0
    await withTimeout(el.play(), PLAY_START_TIMEOUT_MS, '播放启动')
    if (requestId !== clipPreviewRequestId) {
      el.pause()
      return
    }
    playing.value = true
    const previewDuration = Number.isFinite(el.duration) && el.duration > 0
      ? el.duration
      : Math.max(0, clip.end - clip.start)
    clipStopTimer = setTimeout(() => {
      if (requestId !== clipPreviewRequestId) return
      el.pause()
      clipPlaybackClipId = ''
      clipPreviewPosition.value = 0
      playing.value = false
      playbackMode.value = 'none'
      clipStopTimer = null
    }, Math.max(80, previewDuration * 1000))
  } catch (err) {
    if (requestId !== clipPreviewRequestId) return
    playbackMode.value = 'none'
    clipPlaybackClipId = ''
    clipPreviewPosition.value = 0
    ElMessage.error(err instanceof Error ? `片段试听失败：${err.message}` : '片段试听失败')
  } finally {
    if (requestId === clipPreviewRequestId) {
      previewing.value = false
      playbackBuffering.value = false
    }
  }
}

async function exportMix(fmt: string) {
  if (!project.value) return
  await saveProject()
  const dest = await api.exportEditorProject(project.value.id, fmt)
  if (dest) {
    renderedPath.value = dest
    ElMessage.success('已导出到：' + dest)
  } else {
    ElMessage.info('已取消导出')
  }
}

async function exportProjectBundle() {
  if (!project.value) return
  await saveProject()
  const result = await api.exportEditorProjectBundle(project.value.id)
  if (result.cancelled) return
  if (!result.ok) {
    ElMessage.error(result.error || '工程导出失败')
    return
  }
  ElMessage.success('工程已导出到：' + result.path)
}

async function handleExportCommand(command: string) {
  if (command === 'project') {
    await exportProjectBundle()
    return
  }
  if (command.startsWith('track-')) {
    await exportTrackAudio(selectedTrack.value, command.slice('track-'.length))
    return
  }
  await exportMix(command)
}

function handleMoreCommand(command: string | number | object) {
  const action = String(command)
  if (action === 'save') void saveToWorks()
  else if (action === 'exit') void exitEditor()
  else if (action === 'discard') void discardProject()
}

/** 导出指定音轨的音频文件（只渲染该轨的片段与整轨效果）。 */
async function exportTrackAudio(track: EditorTrack | null | undefined, fmt = 'wav') {
  if (!project.value || !track) return
  if (!track.clips?.length) {
    ElMessage.info('该音轨还没有音频片段')
    return
  }
  await saveProject()
  const dest = await api.exportEditorTrack(project.value.id, track.id, fmt)
  if (dest) {
    ElMessage.success(`音轨「${translateUiText(track.name)}」已导出到：${dest}`)
  } else {
    ElMessage.info('已取消导出')
  }
}

/**
 * 把当前工程渲染成 WAV 并归档到「我的作品」。
 *
 * 归档后作品会走统一的播放器、下载、二次编辑和删除路径；编辑器本身保持打开，
 * 用户可以继续调整后再保存一次。
 */
async function saveToWorks() {
  if (!project.value || savingToWorks.value) return
  savingToWorks.value = true
  try {
    await saveProject()
    const result = await api.importEditorProjectToWorks(project.value.id, 'wav')
    if (!result.ok || !result.work) {
      throw new Error(result.error || '保存到我的作品失败')
    }
    ElNotification({
      title: '已保存到我的作品',
      message: `${result.work.title} · 点击打开作品库`,
      type: 'success',
      duration: 6000,
      onClick: () => {
        void router.push('/works')
      },
    })
  } catch (err) {
    ElMessage.error(err instanceof Error ? translateUiText(err.message) : '保存到我的作品失败')
  } finally {
    savingToWorks.value = false
  }
}

async function exitEditor() {
  stopPlayback()
  await closePluginNativeEditor()
  if (project.value) await saveProject()
  await router.push('/editor/projects')
}

async function discardProject() {
  const current = project.value
  if (!current) return
  try {
    await ElMessageBox.confirm(
      translateUiText('放弃后会删除当前编辑工程和导入到工程里的编辑素材，原始歌曲与翻唱作品不会删除。'),
      translateUiText('放弃这个工程？'),
      {
        confirmButtonText: translateUiText('放弃工程'),
        cancelButtonText: translateUiText('继续编辑'),
        type: 'warning',
        showClose: false,
      },
    )
  } catch {
    return
  }
  stopPlayback()
  const ok = await api.deleteEditorProject(current.id)
  if (!ok) {
    ElMessage.error(translateUiText('放弃工程失败'))
    return
  }
  project.value = null
  selected.value = null
  history.value = []
  future.value = []
  renderedPath.value = ''
  ElMessage.success(translateUiText('已放弃编辑工程'))
  await router.push('/editor/projects')
}

function smartRerunTarget(): 'clip' | 'track' | 'role' {
  // 最具体的上下文优先：正在改角色效果 → 角色；选中了片段 → 片段；只有音轨 → 整轨。
  if (effectScope.value === 'role' && (effectRoleId.value || selectedClipRoleId.value)) return 'role'
  if (selectedClip.value) return 'clip'
  if (selectedTrack.value) return 'track'
  return 'clip'
}

function applySmartRerunTarget() {
  const target = smartRerunTarget()
  rerunTarget.value = target
  if (target === 'role') {
    const roleId = effectRoleId.value || selectedClipRoleId.value || projectRoles.value[0]?.id || ''
    if (roleId) rerunRoleId.value = roleId
    const role = roleById(rerunRoleId.value)
    if (role?.model_id && !rerunModelId.value) rerunModelId.value = role.model_id
  } else if (target === 'track') {
    const role = roleById(selectedTrackRoleId.value)
    if (role?.model_id && !rerunModelId.value) rerunModelId.value = role.model_id
  } else if (target === 'clip') {
    // 片段没有单独指定模型时，沿用所属角色的关联模型。
    const role = roleById(selectedClipRoleId.value)
    if (role?.model_id && !rerunModelId.value) rerunModelId.value = role.model_id
  }
}

function ensureRerunTargetAvailable() {
  if (activeInspectorPanel.value !== 'rerun') return
  if (rerunTarget.value === 'clip' && !selectedClip.value) {
    rerunTarget.value = selectedTrack.value ? 'track' : 'clip'
  } else if (rerunTarget.value === 'track' && !selectedTrack.value) {
    rerunTarget.value = selectedClip.value ? 'clip' : 'track'
  } else if (rerunTarget.value === 'role' && !rerunRole.value) {
    rerunTarget.value = selectedClip.value ? 'clip' : selectedTrack.value ? 'track' : 'clip'
  }
}

function openRerunPanel() {
  activeInspectorPanel.value = 'rerun'
  // 每次打开都按当前选择重新给默认值，避免沿用上一次的「整轨」。
  applySmartRerunTarget()
}

watch([selectedClip, selectedTrack, effectScope], () => {
  ensureRerunTargetAvailable()
})

watch(selectedClip, (clip) => {
  if (!clip) return
  // 粘贴 / 切分 / 复制等路径也会直接改 selected，统一保证效果默认落在片段上。
  if (effectScope.value === 'track') effectScope.value = 'clip'
  if (activeInspectorPanel.value !== 'rerun') return
  // 重新选中片段时，默认回到最具体的片段重推理。
  rerunTarget.value = 'clip'
  rerunRoleId.value = ''
})

async function startRerun() {
  if (!project.value || !rerunModelId.value) return
  if (!canRerunTarget.value) {
    ElMessage.warning(rerunGuardText.value || '当前目标不能重推理')
    return
  }
  rerunning.value = true
  rerunJobId.value = ''
  rerunProgress.value = 0
  rerunMessage.value = '正在提交重推理任务'
  rerunLog.value = ''
  const params = currentRerunParams()
  const enhancePayload = rerunEnhanceEnabled.value
    ? {
        enabled: true,
        level: rerunEnhanceLevel.value,
        device: rerunDevice.value,
        pitch_correction: Number(rerunPitchCorrection.value.toFixed(2)),
        timing_alignment: Number(rerunTimingAlignment.value.toFixed(2)),
        timbre_focus: Number(rerunTimbreFocus.value.toFixed(2)),
        ai_eq: Number(rerunAiEq.value.toFixed(2)),
        ai_compressor: Number(rerunAiCompressor.value.toFixed(2)),
        ai_exciter: Number(rerunAiExciter.value.toFixed(2)),
        stereo_width: Number(rerunStereoWidth.value.toFixed(2)),
        loudness_envelope: Number(rerunLoudnessEnvelope.value.toFixed(2)),
      }
    : { enabled: false }
  const res = rerunTarget.value === 'clip' && selected.value
    ? await api.rerunEditorClip(
        project.value.id,
        selected.value.trackId,
        selected.value.clipId,
        rerunModelId.value,
        params,
        enhancePayload,
      )
    : await api.rerunEditorScope(
        project.value.id,
        rerunTarget.value === 'role' ? 'role' : 'track',
        rerunTargetId.value,
        rerunModelId.value,
        params,
        enhancePayload,
      )
  if (!res.ok || !res.job_id) {
    rerunning.value = false
    ElMessage.error(translateUiText(res.error || '局部重推理失败'))
    return
  }
  rerunJobId.value = res.job_id
  await pollRerun(res.job_id)
}

async function pollRerun(jobId: string) {
  const refresh = async () => {
    const status = await api.getEditorRerunStatus(jobId)
    rerunProgress.value = Number(status.progress || 0)
    rerunMessage.value = status.message || (status.status === 'done' ? '处理完成' : '正在处理')
    rerunLog.value = (await api.getEditorRerunLog(jobId))
      .split(/\r?\n/u)
      .map((line) => {
        const match = line.match(/^(\[[^\]]+\]\s*)(.*)$/u)
        return match ? `${match[1]}${translateUiText(match[2] || '')}` : translateUiText(line)
      })
      .join('\n')
    if (status.status === 'done' || status.status === 'failed') {
      if (rerunPollTimer) clearInterval(rerunPollTimer)
      rerunPollTimer = null
      rerunning.value = false
      if (status.status === 'failed') {
        ElMessage.error(translateUiText(status.error || '局部重推理失败'))
        return true
      }
      const skippedList = Array.isArray(status.skipped) ? status.skipped : []
      const skippedCount = typeof status.skipped === 'boolean'
        ? (status.skipped ? 1 : 0)
        : skippedList.length
      if (!status.project) {
        ElMessage.warning(translateUiText(status.reason || status.message || '片段位于空白时间段，已跳过'))
        return true
      }
      applyProject(status.project)
      const successClips = Array.isArray(status.clips) ? status.clips : []
      if (successClips.length > 0) {
        const failedCount = Array.isArray(status.failed) ? status.failed.length : 0
        let msg = `已完成 ${successClips.length} 段重推理`
        if (skippedCount > 0) msg += `，跳过 ${skippedCount} 段（空白/静音/锁定）`
        if (failedCount > 0) msg += `，${failedCount} 段失败`
        ElMessage.success(translateUiText(msg))
        return true
      }
      const removed = status.clip?.metadata?.rerun_removed_plugin_effects
      const enhanceErr = status.clip?.metadata?.rerun_enhance_error
      const enhanced = status.clip?.metadata?.rerun_enhanced
      const removedCount = Array.isArray(removed) ? removed.length : 0
      let msg = '片段已替换'
      if (enhanced) msg = `片段已替换，已应用 ${status.clip?.metadata?.rerun_enhance_level || 'basic'} 美声`
      if (enhanceErr) msg += `（美声失败：${enhanceErr}）`
      if (removedCount > 0 && !enhanced) msg = `片段已替换，已移除 ${removedCount} 个插件效果避免污染干声`
      ElMessage.success(translateUiText(msg))
      return true
    }
    return false
  }
  if (await refresh()) return
  rerunPollTimer = setInterval(() => void refresh(), 500)
}

async function enhanceSelectedClip() {
  if (!project.value || !selected.value || !editorEnhanceReference.value || !selectedClipEditable.value) return
  enhancingClip.value = true
  const result = await api.enhanceEditorClip(
    project.value.id,
    selected.value.trackId,
    selected.value.clipId,
    editorEnhanceReference.value,
    {
      level: rerunEnhanceLevel.value,
      device: rerunDevice.value,
      pitch_correction: Number(rerunPitchCorrection.value.toFixed(2)),
      timing_alignment: Number(rerunTimingAlignment.value.toFixed(2)),
      timbre_focus: Number(rerunTimbreFocus.value.toFixed(2)),
      ai_eq: Number(rerunAiEq.value.toFixed(2)),
      ai_compressor: Number(rerunAiCompressor.value.toFixed(2)),
      ai_exciter: Number(rerunAiExciter.value.toFixed(2)),
      stereo_width: Number(rerunStereoWidth.value.toFixed(2)),
      loudness_envelope: Number(rerunLoudnessEnvelope.value.toFixed(2)),
    },
  )
  enhancingClip.value = false
  if (!result.ok || !result.project) {
    ElMessage.error(result.error || '片段 AI 增强失败')
    return
  }
  applyProject(result.project)
  ElMessage.success('当前片段已增强，可使用撤销恢复原片段')
}

// ---- MIDI 子编辑器：编曲（多乐器）+ 演唱音准（音符级音高） ----
const midiDialogOpen = ref(false)
const midiMode = ref<'compose' | 'pitch'>('compose')
const midiScope = ref<'clip' | 'track'>('clip')
const midiTargetId = ref('')
const midiTrackId = ref('')
const midiClipName = ref('')
const midiTrackName = ref('')
const midiClipSpans = ref<EditorMidiClipSpan[]>([])
const midiDuration = ref(0)
const midiHasAudio = ref(false)
const midiNotes = ref<MidiNote[]>([])
const midiAnalysis = ref<Record<string, unknown>>({})
/** 音频原本的音高曲线（[[秒, MIDI], ...]），钢琴卷帘里画成参考线。 */
const midiPitchCurve = ref<Array<[number, number]>>([])
const midiLoading = ref(false)
const midiApplying = ref(false)
const midiReady = ref(true)
const midiError = ref('')
const midiNotesLoaded = ref(false)

// 编曲模式
const composeSession = ref<EditorMidiSession | null>(null)
const composeDuration = ref(0)
const composeInstruments = ref<EditorMidiInstrument[]>([])
const composeFamilies = ref<EditorMidiInstrumentFamily[]>([])
const composeLoading = ref(false)
const composeBusy = ref(false)
const composeBusyAction = ref('')
const composeRenderProgress = ref<{ percent: number; message: string } | null>(null)
const composeError = ref('')
const composePreviewUrl = ref('')
const composePreviewLoading = ref(false)
const composeLoaded = ref(false)

async function openMidiEditor(
  scope: 'clip' | 'track' = 'clip',
  trackId?: string,
  clipId?: string,
  mode?: 'compose' | 'pitch',
) {
  const currentProject = project.value
  if (!currentProject) {
    ElMessage.error('先打开一个编辑工程')
    return
  }
  const targetTrackId = trackId || selected.value?.trackId || ''
  const track = currentProject.tracks.find((item) => item.id === targetTrackId) || null
  if (scope === 'clip') {
    const targetClipId = clipId || selected.value?.clipId || ''
    const clip = track?.clips.find((item) => item.id === targetClipId) || null
    if (!track || !clip) {
      ElMessage.error(translateUiText('先选中一个片段再打开 MIDI 编辑器'))
      return
    }
    midiScope.value = 'clip'
    midiTargetId.value = clip.id
    midiTrackId.value = track.id
    midiClipName.value = clip.name || '片段'
    midiTrackName.value = track.name || ''
    midiClipSpans.value = []
    midiHasAudio.value = true
  } else {
    if (!track) {
      ElMessage.error('找不到要编辑的音轨')
      return
    }
    midiScope.value = 'track'
    midiTargetId.value = track.id
    midiTrackId.value = track.id
    midiClipName.value = ''
    midiTrackName.value = track.name || '音轨'
    midiClipSpans.value = (track.clips || []).map((clip) => ({
      id: clip.id,
      name: clip.name || '片段',
      start: Number(clip.start) || 0,
      end: Number(clip.end) || 0,
    }))
    midiHasAudio.value = (track.clips || []).length > 0
  }
  midiDuration.value =
    midiScope.value === 'clip' && selectedClip.value
      ? Math.max(0.01, Number(selectedClip.value.end) - Number(selectedClip.value.start))
      : Math.max(0.3, Number(currentProject.duration) || 600)
  // 有音频时默认做音高修正；空白轨道直接进编曲。
  const fallbackMode: 'compose' | 'pitch' = midiHasAudio.value && midiScope.value === 'clip' ? 'pitch' : 'compose'
  midiMode.value = mode || (midiHasAudio.value ? 'pitch' : fallbackMode)
  midiNotes.value = []
  midiNotesLoaded.value = false
  midiAnalysis.value = {}
  midiPitchCurve.value = []
  midiError.value = ''
  midiReady.value = true
  composeSession.value = null
  composeLoaded.value = false
  composeError.value = ''
  composePreviewUrl.value = ''
  composeLoading.value = false
  composeBusy.value = false
  composeBusyAction.value = ''
  midiDialogOpen.value = true
  await loadActiveMidiMode()
}

async function loadActiveMidiMode() {
  if (midiMode.value === 'compose') {
    await loadComposeSession()
    return
  }
  if (midiNotesLoaded.value) return
  await loadMidiNotes(false)
}

async function switchMidiMode(mode: 'compose' | 'pitch') {
  if (mode === midiMode.value) return
  midiMode.value = mode
  composePreviewUrl.value = ''
  composePreviewLoading.value = false
  await loadActiveMidiMode()
}

async function loadComposeSession() {
  const currentProject = project.value
  const trackId = midiTrackId.value
  if (!currentProject || !trackId) return
  composeLoading.value = true
  composeError.value = ''
  try {
    await saveProject()
    const result = await api.getEditorMidiSession(currentProject.id, trackId)
    if (project.value?.id !== currentProject.id || midiTrackId.value !== trackId) return
    if (!result?.ok || !result.session) {
      composeSession.value = null
      composeError.value = translateUiText(result?.error || 'MIDI 编曲会话读取失败')
      return
    }
    composeSession.value = result.session
    composeDuration.value = Math.max(Number(result.duration) || 0, 60)
    composeInstruments.value = result.instruments || []
    composeFamilies.value = result.families || []
    composeLoaded.value = true
    composePreviewUrl.value = ''
    if (result.clip_spans) midiClipSpans.value = result.clip_spans
    midiHasAudio.value = result.has_audio ?? midiHasAudio.value
  } catch (err) {
    composeSession.value = null
    composeError.value = err instanceof Error ? translateUiText(err.message) : 'MIDI 编曲会话读取失败'
  } finally {
    composeLoading.value = false
  }
}

async function saveComposeSession(session: EditorMidiSession) {
  const currentProject = project.value
  const trackId = midiTrackId.value
  if (!currentProject || !trackId) return
  composeBusy.value = true
  composeBusyAction.value = 'save'
  composeError.value = ''
  try {
    const result = await api.saveEditorMidiSession(currentProject.id, trackId, session)
    if (!result?.ok) {
      composeError.value = translateUiText(result?.error || 'MIDI 编曲保存失败')
      ElMessage.error(composeError.value)
      return
    }
    if (result.session) composeSession.value = result.session
    if (result.project) applyProject(result.project)
    const parts = Number(result.summary?.parts ?? session.parts.length)
    const notes = Number(result.summary?.note_count ?? 0)
    ElMessage.success(translateUiText(`MIDI 编曲已保存（${parts} 个声部 · ${notes} 个音符）`))
  } catch (err) {
    composeError.value = err instanceof Error ? translateUiText(err.message) : 'MIDI 编曲保存失败'
    ElMessage.error(composeError.value)
  } finally {
    composeBusy.value = false
    composeBusyAction.value = ''
  }
}

async function renderComposeSession(session: EditorMidiSession, mode: 'tracks' | 'mix') {
  const currentProject = project.value
  const trackId = midiTrackId.value
  if (!currentProject || !trackId || composeBusy.value) return
  composeBusy.value = true
  composeBusyAction.value = mode
  composeRenderProgress.value = { percent: 1, message: '准备渲染' }
  composeError.value = ''
  try {
    await saveProject()
    const started = await api.startEditorMidiRender(currentProject.id, trackId, session, { mode })
    if (!started?.ok || !started.job_id) {
      throw new Error(started?.error || '无法启动 MIDI 渲染')
    }
    const jobId = started.job_id
    const deadline = Date.now() + 10 * 60 * 1000
    let result: EditorMidiSessionResult | null = null
    for (;;) {
      await new Promise((resolve) => setTimeout(resolve, 150))
      const status = await api.editorMidiRenderStatus(jobId)
      if (!status?.ok) throw new Error(status?.error || '渲染任务不存在或已过期')
      composeRenderProgress.value = {
        percent: Number(status.progress ?? 0),
        message: status.message || '渲染中…',
      }
      if (status.status === 'done') {
        result = status.result || null
        break
      }
      if (status.status === 'error') {
        throw new Error(status.error || status.message || '渲染失败')
      }
      if (Date.now() > deadline) throw new Error('渲染超时，请重试')
    }
    if (!result?.ok) {
      composeError.value = translateUiText(result?.error || '渲染失败')
      ElMessage.error(composeError.value)
      return
    }
    composeSession.value = session
    if (result.project) applyProject(result.project)
    composePreviewUrl.value = ''
    const clips = Number(result.clips?.length || 0)
    if (mode === 'tracks') {
      ElMessage.success(`已按乐器生成 ${clips} 条音轨，可直接播放或调整音量/效果`)
    } else {
      ElMessage.success('已把编曲混合渲染到当前音轨，可用撤销恢复')
    }
  } catch (err) {
    composeError.value = err instanceof Error ? translateUiText(err.message) : '渲染失败'
    ElMessage.error(composeError.value)
  } finally {
    composeBusy.value = false
    composeBusyAction.value = ''
    composeRenderProgress.value = null
  }
}

async function exportComposeSession(session: EditorMidiSession) {
  const currentProject = project.value
  const trackId = midiTrackId.value
  if (!currentProject || !trackId) return
  composeBusy.value = true
  composeBusyAction.value = 'export'
  composeError.value = ''
  try {
    const result = await api.exportEditorMidiFile(currentProject.id, trackId, session)
    if (result?.cancelled) return
    if (!result?.ok) {
      composeError.value = translateUiText(result?.error || 'MIDI 导出失败')
      ElMessage.error(composeError.value)
      return
    }
    composeSession.value = session
    ElMessage.success(`MIDI 文件已导出：${result.path || ''}`)
  } catch (err) {
    composeError.value = err instanceof Error ? translateUiText(err.message) : 'MIDI 导出失败'
    ElMessage.error(composeError.value)
  } finally {
    composeBusy.value = false
    composeBusyAction.value = ''
  }
}

async function previewComposeSession(session: EditorMidiSession) {
  const currentProject = project.value
  const trackId = midiTrackId.value
  if (!currentProject || !trackId) return
  composePreviewLoading.value = true
  composeBusyAction.value = 'preview'
  composeError.value = ''
  try {
    const result = await api.previewEditorMidiSession(currentProject.id, trackId, session)
    if (!result?.ok) {
      composeError.value = translateUiText(result?.error || '试听渲染失败')
      ElMessage.error(composeError.value)
      return
    }
    composePreviewUrl.value = result.audio || ''
  } catch (err) {
    composeError.value = err instanceof Error ? translateUiText(err.message) : '试听渲染失败'
    ElMessage.error(composeError.value)
  } finally {
    composePreviewLoading.value = false
    composeBusyAction.value = ''
  }
}

async function importComposeSession() {
  const currentProject = project.value
  const trackId = midiTrackId.value
  if (!currentProject || !trackId) return
  composeBusy.value = true
  composeBusyAction.value = 'import'
  composeError.value = ''
  try {
    const result = await api.importEditorMidiFile(currentProject.id, trackId)
    if (result?.cancelled) return
    if (!result?.ok || !result.session) {
      composeError.value = translateUiText(result?.error || 'MIDI 导入失败')
      ElMessage.error(composeError.value)
      return
    }
    composeSession.value = result.session
    composeDuration.value = Math.max(Number(result.duration) || composeDuration.value, 60)
    composeLoaded.value = true
    composePreviewUrl.value = ''
    ElMessage.success(`已导入 ${result.session.parts.length} 个声部，记得点「保存编曲」`)
  } catch (err) {
    composeError.value = err instanceof Error ? translateUiText(err.message) : 'MIDI 导入失败'
    ElMessage.error(composeError.value)
  } finally {
    composeBusy.value = false
    composeBusyAction.value = ''
  }
}

async function loadMidiNotes(refresh: boolean) {
  const currentProject = project.value
  const targetId = midiTargetId.value
  const scope = midiScope.value
  if (!currentProject || !targetId) return
  midiLoading.value = true
  midiError.value = ''
  try {
    await saveProject()
    const result =
      scope === 'track'
        ? await api.getEditorTrackMidi(currentProject.id, targetId, refresh)
        : await api.getEditorClipMidi(currentProject.id, targetId, refresh)
    if (project.value?.id !== currentProject.id || midiTargetId.value !== targetId) return
    midiNotesLoaded.value = true
    if (!result?.ok) {
      midiNotes.value = []
      midiError.value = translateUiText(result?.error || 'MIDI 分析失败')
      if (result?.clip_spans) midiClipSpans.value = result.clip_spans
      return
    }
    midiNotes.value = (result.notes || []).map((note) => {
      const mapped: MidiNote = {
        id: note.id,
        start: Number(note.start) || 0,
        end: Number(note.end) || 0,
        pitch: Number(note.pitch) || 60,
        detune: Number(note.detune) || 0,
      }
      // 音高曲线（滑音/颤音）要跟着一起回来，否则重开编辑器就丢了。
      if (Array.isArray(note.curve) && note.curve.length >= 2) {
        mapped.curve = note.curve.map((point) => ({ t: Number(point.t) || 0, v: Number(point.v) || 0 }))
      }
      return mapped
    })
    midiAnalysis.value = result.analysis || {}
    midiPitchCurve.value = Array.isArray(result.pitch_curve)
      ? result.pitch_curve
          .filter((point): point is [number, number] => Array.isArray(point) && point.length >= 2)
          .map((point) => [Number(point[0]) || 0, Number(point[1]) || 0])
      : []
    midiDuration.value = Number(result.duration) || midiDuration.value
    midiReady.value = result.midi_ready !== false
    if (scope === 'track') {
      midiClipSpans.value = result.clip_spans || midiClipSpans.value
      midiHasAudio.value = midiClipSpans.value.length > 0
    }
  } catch (err) {
    midiNotes.value = []
    midiError.value = err instanceof Error ? translateUiText(err.message) : 'MIDI 分析失败'
  } finally {
    midiLoading.value = false
  }
}

async function refreshMidiNotes() {
  await loadMidiNotes(true)
}

async function saveMidiNotesFromDialog(notes: MidiNote[]) {
  const currentProject = project.value
  const targetId = midiTargetId.value
  if (!currentProject || !targetId) return
  try {
    const result =
      midiScope.value === 'track'
        ? await api.saveEditorTrackMidi(currentProject.id, targetId, notes)
        : await api.saveEditorClipMidi(currentProject.id, targetId, notes)
    if (!result?.ok) {
      ElMessage.error(translateUiText(result?.error || 'MIDI 保存失败'))
      return
    }
    midiNotes.value = notes
    if (result.project) applyProject(result.project)
    ElMessage.success(`MIDI 音符已保存（${notes.length} 个）`)
  } catch (err) {
    ElMessage.error(err instanceof Error ? translateUiText(err.message) : 'MIDI 保存失败')
  }
}

async function applyMidiNotesToAudio(notes: MidiNote[]) {
  const currentProject = project.value
  const targetId = midiTargetId.value
  if (!currentProject || !targetId || midiApplying.value) return
  midiApplying.value = true
  try {
    await saveProject()
    const result =
      midiScope.value === 'track'
        ? await api.applyEditorTrackMidi(currentProject.id, targetId, notes)
        : await api.applyEditorClipMidi(currentProject.id, targetId, notes)
    if (!result?.ok) {
      ElMessage.error(translateUiText(result?.error || '应用 MIDI 到音频失败'))
      if (result?.report) midiAnalysis.value = { ...midiAnalysis.value, ...result.report }
      return
    }
    midiNotes.value = notes
    if (result.project) applyProject(result.project)
    const applied = Number(result.report?.applied_notes || 0)
    const scopeText = midiScope.value === 'track' ? '轨道片段' : '片段'
    ElMessage.success(`已把 ${applied} 个音符应用到${scopeText}音频，可用撤销恢复`)
  } catch (err) {
    ElMessage.error(err instanceof Error ? translateUiText(err.message) : '应用 MIDI 到音频失败')
  } finally {
    midiApplying.value = false
  }
}

async function previewMidiAudio(notes?: MidiNote[]) {
  const currentProject = project.value
  if (!currentProject) return
  if (midiScope.value === 'clip') {
    const clipId = midiTargetId.value
    if (!currentProject || !clipId) return
    composePreviewLoading.value = true
    composePreviewUrl.value = ''
    audioEl.value?.pause()
    try {
      const result = await api.previewEditorClipMidi(currentProject.id, clipId, notes || [])
      if (!result?.ok || !result.audio) {
        ElMessage.error(translateUiText(result?.error || '试听渲染失败'))
        return
      }
      composePreviewUrl.value = result.audio
    } catch (err) {
      ElMessage.error(err instanceof Error ? translateUiText(err.message) : '试听渲染失败')
    } finally {
      composePreviewLoading.value = false
    }
    return
  }
  const track = currentProject.tracks.find((item) => item.id === midiTargetId.value)
  const clips = (track?.clips || []).slice().sort((a, b) => Number(a.start) - Number(b.start))
  if (!clips.length) {
    ElMessage.warning('空白轨道没有音频可试听：把人声/伴奏导入该轨后再试听')
    return
  }
  // 整轨范围：按片段重绘后渲染成一条整轨预览，删掉的音符在试听里就是静音。
  composePreviewLoading.value = true
  composePreviewUrl.value = ''
  audioEl.value?.pause()
  try {
    const result = await api.previewEditorTrackMidi(currentProject.id, midiTargetId.value, notes || [])
    if (!result?.ok || !result.audio) {
      ElMessage.error(translateUiText(result?.error || '试听渲染失败'))
      return
    }
    composePreviewUrl.value = result.audio
  } catch (err) {
    ElMessage.error(err instanceof Error ? translateUiText(err.message) : '试听渲染失败')
  } finally {
    composePreviewLoading.value = false
  }
}

function seekMidiPlayhead(seconds: number) {
  const total = Number(project.value?.duration || 0)
  const target = Math.max(0, total ? Math.min(seconds, total) : seconds)
  playhead.value = target
  if (audioEl.value && playbackMode.value === 'mix') {
    audioEl.value.currentTime = Math.max(0, target)
  }
}

function seekStart() {
  playhead.value = 0
  if (nativeRealtimeReady.value && playbackMode.value === 'mix') {
    nativeSeekRevision.value += 1
    void syncPluginNativeEditor()
    return
  }
  if (audioEl.value && playbackMode.value === 'mix') audioEl.value.currentTime = 0
}
function isActiveAudioEvent(event: Event) {
  return event.currentTarget === audioEl.value
}
function onAudioPause(event: Event) {
  if (!isActiveAudioEvent(event)) return
  if (playbackMode.value === 'clip') stopClipPreviewTicker()
  else if (playbackMode.value === 'mix') stopMixPlayheadTicker()
  if (audioEl.value?.ended) playing.value = false
}
function onAudioPlaying(event: Event) {
  if (!isActiveAudioEvent(event)) return
  playbackBuffering.value = false
  playing.value = true
  if (playbackMode.value === 'clip') startClipPreviewTicker()
  else if (playbackMode.value === 'mix') startMixPlayheadTicker()
}
function onAudioWaiting(event: Event) {
  if (!isActiveAudioEvent(event) || audioEl.value?.paused) return
  playbackBuffering.value = true
}
function onAudioError(event: Event) {
  if (!isActiveAudioEvent(event)) return
  stopClipPreviewTicker()
  stopMixPlayheadTicker()
  playbackBuffering.value = false
  playing.value = false
  if (playbackMode.value === 'clip') {
    clipPlaybackClipId = ''
    clipPreviewPosition.value = 0
    playbackMode.value = 'none'
  }
}
function onAudioEnded(event: Event) {
  if (!isActiveAudioEvent(event)) return
  const endedMode = playbackMode.value
  stopClipPreviewTicker()
  stopMixPlayheadTicker()
  cancelScheduledLiveMixRefresh()
  clipPlaybackClipId = ''
  clipPreviewPosition.value = 0
  previewing.value = false
  playbackBuffering.value = false
  playing.value = false
  if (endedMode === 'clip') playbackMode.value = 'none'
  if (endedMode === 'mix' && project.value) playhead.value = project.value.duration
}
function onAudioTimeUpdate(event: Event) {
  if (!isActiveAudioEvent(event)) return
  const el = audioEl.value
  if (!el) return
  if (playbackMode.value === 'clip') {
    clipPreviewPosition.value = Math.max(0, el.currentTime)
    return
  }
  if (playbackMode.value !== 'mix' || timelineSeeking.value) return
  playhead.value = clamp(el.currentTime, 0, project.value?.duration || el.currentTime)
  followPlayheadIntoView()
}

async function loadWaveforms() {
  if (!project.value) return
  if (deferredWaveformTimer) {
    clearTimeout(deferredWaveformTimer)
    deferredWaveformTimer = null
  }
  const selectedId = selected.value?.clipId
  const entries = project.value.tracks.flatMap((track) =>
    track.clips.map((clip) => ({ clip, audible: !track.mute && !clip.mute })),
  )
  const clips = entries.map((entry) => entry.clip)
  const projectId = project.value.id
  const needed = new Set(clips.map((clip) => waveformKey(clip)))
  // Zooming or editing changes the key. Drop queued work for old keys so a
  // large project cannot spend its worker budget rendering obsolete waveforms.
  for (let index = waveformQueue.length - 1; index >= 0; index -= 1) {
    const task = waveformQueue[index]
    if (!task || task.projectId !== projectId || !needed.has(task.key)) {
      waveformQueue.splice(index, 1)
      if (task) {
        waveformLoading.delete(task.key)
        task.resolve()
      }
    }
  }

  const scrollLeft = scrollEl.value?.scrollLeft || 0
  const viewportWidth = Math.max(320, (scrollEl.value?.clientWidth || 960) - TRACK_LABEL_WIDTH)
  const visibleStart = Math.max(0, scrollLeft / zoom.value)
  const visibleEnd = visibleStart + viewportWidth / zoom.value
  const priority = entries
    .filter(({ clip, audible }) => (
      clip.id === selectedId
      || (audible && clip.end >= visibleStart && clip.start <= visibleEnd)
    ))
    .sort((a, b) => Number(b.clip.id === selectedId) - Number(a.clip.id === selectedId))
    .slice(0, 10)
    .map((entry) => entry.clip)
  const priorityIds = new Set(priority.map((clip) => clip.id))
  priority.forEach((clip) => { void loadWaveform(clip) })

  const deferred = entries
    .filter(({ clip }) => !priorityIds.has(clip.id) && !waveformMap.value[waveformKey(clip)]?.length)
    .sort((a, b) => Number(b.audible) - Number(a.audible))
    .map((entry) => entry.clip)
  scheduleDeferredWaveforms(projectId, deferred)
}

function scheduleDeferredWaveforms(projectId: string, clips: EditorClip[], index = 0) {
  if (index >= clips.length) return
  deferredWaveformTimer = setTimeout(() => {
    deferredWaveformTimer = null
    if (project.value?.id !== projectId) return
    clips.slice(index, index + 2).forEach((clip) => { void loadWaveform(clip) })
    scheduleDeferredWaveforms(projectId, clips, index + 2)
  }, index === 0 ? 1800 : 320)
}

function waveformCacheForProject(value: EditorProject) {
  const result: Record<string, number[]> = {}
  const cached = Object.values(value.waveform_cache || {}) as Array<{
    clip_id?: string
    bins?: number
    peaks?: number[]
  }>
  // 工程里的波形缓存是「片段 × 柱数」的二维组合，直接对片段线性 find 是
  // O(片段数 × 缓存条数)。先按 clip_id|bins 建索引，再逐片段 O(1) 命中。
  const byClipBins = new Map<string, number[]>()
  for (const item of cached) {
    if (!item || typeof item.clip_id !== 'string') continue
    if (!Array.isArray(item.peaks) || item.peaks.length === 0) continue
    const cacheKey = `${item.clip_id}|${Number(item.bins)}`
    if (!byClipBins.has(cacheKey)) byClipBins.set(cacheKey, item.peaks)
  }
  for (const track of value.tracks || []) {
    for (const clip of track.clips || []) {
      const peaks = byClipBins.get(`${clip.id}|${waveformBins(clip)}`)
      if (peaks) result[waveformKey(clip)] = peaks
    }
  }
  return result
}

function dropWaveformKey(key: string) {
  if (!project.value || !key) return
  if (waveformMap.value[key]) {
    waveformMap.value = { ...waveformMap.value }
    delete waveformMap.value[key]
  }
  waveformLoading.delete(key)
  for (let index = waveformQueue.length - 1; index >= 0; index -= 1) {
    const task = waveformQueue[index]
    if (!task || task.projectId !== project.value.id || task.key !== key) continue
    waveformQueue.splice(index, 1)
    waveformLoading.delete(task.key)
    task.resolve()
  }
}

function loadWaveform(input: EditorClip | string, force = false): Promise<void> {
  if (!project.value) return Promise.resolve()
  const clip = typeof input === 'string' ? findClipById(input) : input
  if (!clip) return Promise.resolve()
  const key = waveformKey(clip)
  if (force) {
    dropWaveformKey(key)
  }
  if (waveformMap.value[key]?.length || waveformLoading.has(key)) return Promise.resolve()
  waveformLoading.add(key)
  const projectId = project.value.id
  return new Promise((resolve) => {
    waveformQueue.push({ clip, key, projectId, resolve })
    void drainWaveformQueue()
  })
}

async function refreshSelectedClipWaveform() {
  const clip = selectedClip.value
  if (!project.value || !clip) return
  await loadWaveform(clip, true)
}
async function drainWaveformQueue() {
  while (waveformWorkers < MAX_WAVEFORM_WORKERS && waveformQueue.length) {
    const task = waveformQueue.shift()
    if (!task) return
    waveformWorkers += 1
    void (async () => {
      try {
        if (project.value?.id === task.projectId) {
          const wf = await api.getEditorWaveform(task.projectId, task.clip.id, waveformBins(task.clip))
          if (wf.ok && wf.peaks.length && project.value?.id === task.projectId && waveformKey(task.clip) === task.key) {
            waveformMap.value = { ...waveformMap.value, [task.key]: wf.peaks }
          }
        }
      } finally {
        waveformLoading.delete(task.key)
        waveformWorkers -= 1
        task.resolve()
        void drainWaveformQueue()
      }
    })()
  }
}

watch(zoom, () => {
  if (waveformZoomTimer) clearTimeout(waveformZoomTimer)
  waveformZoomTimer = setTimeout(() => {
    waveformZoomTimer = null
    void loadWaveforms()
  }, 140)
})

watch(
  [
    rerunPitch,
    rerunFormantShift,
    rerunF0Method,
    rerunIndexRate,
    rerunRmsMix,
    rerunDiffusionRatio,
    rerunDevice,
    rerunProtect,
    rerunFilterRadius,
    rerunRvcVersion,
    rerunReferenceAudio,
    rerunManualParamsEnabled,
    rerunSpeaker,
    rerunHighPitchGuardRounds,
    rerunF0FilterThreshold,
    rerunHighPitchGuard,
    rerunEnhanceEnabled,
    rerunEnhanceLevel,
    rerunPitchCorrection,
    rerunTimingAlignment,
    rerunTimbreFocus,
    rerunAiEq,
    rerunAiCompressor,
    rerunAiExciter,
    rerunStereoWidth,
    rerunLoudnessEnvelope,
  ],
  () => {
    try {
      localStorage.setItem(
        RERUN_PREFS_KEY,
        JSON.stringify({
          pitch: rerunPitch.value,
          formantShift: rerunFormantShift.value,
          f0Method: rerunF0Method.value,
          indexRate: rerunIndexRate.value,
          rmsMix: rerunRmsMix.value,
          diffusionRatio: rerunDiffusionRatio.value,
          device: rerunDevice.value,
          protect: rerunProtect.value,
          filterRadius: rerunFilterRadius.value,
          rvcVersion: rerunRvcVersion.value,
          referenceAudio: rerunReferenceAudio.value,
          manualParamsEnabled: rerunManualParamsEnabled.value,
          speaker: rerunSpeaker.value,
          highPitchGuardRounds: rerunHighPitchGuardRounds.value,
          f0FilterThreshold: rerunF0FilterThreshold.value,
          autoHighPitchGuard: rerunHighPitchGuard.value,
          enhanceEnabled: rerunEnhanceEnabled.value,
          enhanceLevel: rerunEnhanceLevel.value,
          pitchCorrection: rerunPitchCorrection.value,
          timingAlignment: rerunTimingAlignment.value,
          timbreFocus: rerunTimbreFocus.value,
          aiEq: rerunAiEq.value,
          aiCompressor: rerunAiCompressor.value,
          aiExciter: rerunAiExciter.value,
          stereoWidth: rerunStereoWidth.value,
          loudnessEnvelope: rerunLoudnessEnvelope.value,
        }),
      )
    } catch {
      /* ignore */
    }
  },
)

watch(deviceOptions, (options) => {
  if (!options.some((item) => item.value === rerunDevice.value)) {
    rerunDevice.value = 'auto'
  }
})
watch(rerunF0Methods, () => {
  rerunF0Method.value = normalizeF0Method(selectedRerunFramework.value, rerunF0Method.value)
})
watch([rerunModelId, rerunSpeakerOptions], ([id, options]) => {
  if (id && !options.includes(rerunSpeaker.value)) rerunSpeaker.value = ''
})

function calcDuration(p: EditorProject) {
  return Math.max(0.05, ...p.tracks.flatMap((t) => t.clips.map((c) => c.end || 0)))
}
function fmtTime(seconds: number) {
  const s = Math.max(0, Math.floor(seconds || 0))
  const m = Math.floor(s / 60)
  const rest = s % 60
  return `${m}:${String(rest).padStart(2, '0')}`
}
function fmtTick(seconds: number) {
  return fmtTime(seconds)
}
function secondsTooltip(value: number) {
  return `${Number(value || 0).toFixed(2)}s`
}
function dbTooltip(value: number) {
  return `${Math.round(Number(value || 0))} dB`
}
function round(value: number | undefined) {
  return Number(value || 0).toFixed(2)
}
function roundTime(value: number) {
  return Number(value.toFixed(3))
}
function clamp(v: number, min: number, max: number) {
  return Math.max(min, Math.min(max, v))
}
function makeId(prefix: string) {
  return prefix + Math.random().toString(36).slice(2, 9) + Date.now().toString(36)
}
function fadeStyle(seconds: number | undefined, clip: EditorClip) {
  const clipWidth = Math.max(30, (clip.end - clip.start) * zoom.value)
  const width = Math.min(clipWidth / 2, Math.max(0, Number(seconds || 0) * zoom.value))
  return { width: `${width}px` }
}
function onKey(e: KeyboardEvent) {
  if (!project.value || isTextEditingTarget(e.target)) return
  // MIDI 子编辑器打开时，全局快捷键（尤其是空格）交给它自己处理，避免主编辑器也同时播放。
  if (midiDialogOpen.value) return
  const key = e.key.toLowerCase()
  const command = e.ctrlKey || e.metaKey
  if (key === 'escape') {
    if (contextMenu.value.visible) {
      e.preventDefault()
      closeContextMenu()
    } else if (clearClipSelection()) {
      e.preventDefault()
    } else if (selected.value || effectRoleId.value) {
      e.preventDefault()
      clearEditorSelection()
    }
  } else if (command && e.shiftKey && key === 'a') {
    e.preventDefault()
    clearEditorSelection()
  } else if (!command && e.code === 'Space') {
    e.preventDefault()
    void playMix()
  } else if (!e.isComposing && isDeleteShortcut(e)) {
    // Delete 与 Backspace 都删除选中片段：两个键都不会误伤文本输入框
    // （文本框内的删除在上面 isTextEditingTarget 已经提前返回）。
    e.preventDefault()
    deleteSelectedClip()
  } else if (command && key === 'z' && e.shiftKey) {
    e.preventDefault()
    redo()
  } else if (command && key === 'z') {
    e.preventDefault()
    undo()
  } else if (command && key === 'y') {
    e.preventDefault()
    redo()
  } else if (command && key === 'k') {
    e.preventDefault()
    void splitAtPlayhead()
  } else if (command && key === 'c') {
    e.preventDefault()
    if (selectedClip.value) void copySelectedClipAudio()
    else if (selectedTrack.value) void copySelectedTrackAudio()
  } else if (command && key === 'v') {
    e.preventDefault()
    void pasteAudioToSelectedTrack()
  }
}

/**
 * 数值输入框里按 Enter 视为「提交」：主动失焦，把键盘还给时间轴。
 * 否则改完片段起止/偏移后焦点还在 input 里，紧接着按 Delete 只会删数字，
 * 表现得就像删除片段的快捷键失效。
 */
function onEditorEnter(event: KeyboardEvent) {
  const target = event.target
  if (!(target instanceof HTMLInputElement) || target.type !== 'number') return
  target.blur()
}

watch(
  () => [route.query.project, route.query.work] as const,
  ([projectId, workId]) => {
    if (typeof projectId === 'string' && projectId) {
      void loadProjectRoute('project', projectId)
    } else if (typeof workId === 'string' && workId) {
      void loadProjectRoute('work', workId)
    }
  },
)

onMounted(() => {
  window.addEventListener('keydown', onKey)
  window.addEventListener('blur', stopTimelinePointer)
  window.addEventListener('blur', closeContextMenu)
  window.addEventListener('resize', closeContextMenu)
  window.addEventListener('pointerdown', onWindowPointerDown, true)
  try { followPlayhead.value = localStorage.getItem('xb-editor-follow-playhead') !== '0' } catch { /* ignore */ }
  loadInitial()
})
onUnmounted(() => {
  cancelScheduledLiveMixRefresh()
  stopClipPreviewTicker()
  stopMixPlayheadTicker()
  if (liveControlSaveTimer) clearTimeout(liveControlSaveTimer)
  resetAudioPlayer(audioPrimaryEl.value)
  resetAudioPlayer(audioSecondaryEl.value)
  stopPluginStateSync()
  void closePluginNativeEditor()
  window.removeEventListener('keydown', onKey)
  window.removeEventListener('blur', stopTimelinePointer)
  window.removeEventListener('blur', closeContextMenu)
  window.removeEventListener('resize', closeContextMenu)
  window.removeEventListener('pointerdown', onWindowPointerDown, true)
  window.removeEventListener('pointermove', onDragMove)
  window.removeEventListener('pointermove', onTimelinePointerMove)
  window.removeEventListener('pointerup', stopTimelinePointer)
  window.removeEventListener('pointercancel', stopTimelinePointer)
  if (programmaticScrollFrame) cancelAnimationFrame(programmaticScrollFrame)
  if (clipStopTimer) clearTimeout(clipStopTimer)
  if (waveformZoomTimer) clearTimeout(waveformZoomTimer)
  if (deferredWaveformTimer) clearTimeout(deferredWaveformTimer)
  if (visibleWaveformTimer) clearTimeout(visibleWaveformTimer)
  if (rerunPollTimer) clearInterval(rerunPollTimer)
})
</script>

<style scoped>
.editor-page {
  width: 100%;
  max-width: none;
  margin: 0;
  padding: 18px 20px 40px;
  min-height: calc(100vh - 72px);
}
.editor-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 18px;
  margin-bottom: 20px;
  flex-wrap: wrap;
}
.editor-heading {
  flex: 0 0 auto;
  min-width: max-content;
}
.eyebrow {
  margin: 0 0 8px;
  color: var(--xb-primary);
  font-family: ui-monospace, 'SFMono-Regular', Menlo, monospace;
  font-size: 13px;
}
.editor-head h1 {
  margin: 0;
  font-size: clamp(26px, 2.2vw, 32px);
  font-weight: 800;
  line-height: 1.15;
  white-space: nowrap;
}
.head-actions {
  display: flex;
  flex: 1 1 900px;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  justify-content: flex-end;
  min-width: 0;
}
.action-group {
  display: flex;
  align-items: center;
  gap: 6px;
  flex: 0 0 auto;
}
.action-group + .action-group {
  padding-left: 10px;
  border-left: 1px solid var(--xb-border);
}
.head-actions :deep(.el-button) {
  height: 34px;
  padding: 7px 12px;
  font-size: 12px;
}
.head-actions :deep(.el-button + .el-button) {
  margin-left: 0;
}
.head-actions :deep(.icon-action) {
  width: 34px;
  padding: 0;
}
.action-label {
  display: none;
}
:global(html[data-locale='zh-CN'] .editor-head .icon-action),
:global(html[data-locale='en-US'] .editor-head .icon-action) {
  width: auto;
  padding: 0 12px;
}
:global(html[data-locale='zh-CN'] .editor-head .icon-action .action-label),
:global(html[data-locale='en-US'] .editor-head .icon-action .action-label) {
  display: inline;
  margin-left: 5px;
}
.glass {
  background: var(--xb-panel);
  border: 1px solid var(--xb-border);
  backdrop-filter: blur(16px);
}
.cta-btn {
  background: linear-gradient(135deg, var(--xb-primary), var(--xb-primary-2)) !important;
  border: none !important;
  color: var(--xb-on-primary) !important;
  font-weight: 700;
}
.editor-play-btn {
  min-width: 96px;
  justify-content: center;
}
.editor-play-btn :deep(.el-icon) {
  width: 1em;
  height: 1em;
  flex: 0 0 1em;
}
.ghost-btn {
  background: rgba(var(--xb-fill-rgb), 0.04) !important;
  border: 1px solid var(--xb-border) !important;
  color: var(--xb-text) !important;
  font-weight: 600;
}
.danger-btn {
  background: rgba(var(--xb-accent-rgb), 0.08) !important;
  border: 1px solid rgba(var(--xb-accent-rgb), 0.42) !important;
  color: var(--xb-accent) !important;
  font-weight: 700;
}
.editor-shell {
  display: flex;
  align-items: flex-start;
  gap: 14px;
}
.inspector {
  flex: 0 0 auto;
  position: sticky;
  top: 18px;
  width: clamp(340px, 27vw, 400px);
  min-width: 0;
  max-height: calc(100vh - 36px);
  border-radius: 8px;
  padding: 18px;
  container-type: inline-size;
  overflow: auto;
  scrollbar-gutter: stable;
  transition: width 0.24s ease, padding 0.24s ease, opacity 0.18s ease, border-width 0.18s ease;
  will-change: width;
}
.editor-shell.inspector-closed {
  gap: 0;
}
.editor-shell.inspector-closed .inspector {
  width: 0;
  padding-left: 0;
  padding-right: 0;
  border-width: 0;
  opacity: 0;
  overflow: hidden;
  pointer-events: none;
  scrollbar-gutter: auto;
}
.timeline {
  flex: 1 1 auto;
  min-width: 0;
}
.inspector-drawer-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin: -2px 0 14px;
  padding-bottom: 10px;
  border-bottom: 1px solid var(--xb-border);
  color: var(--xb-text);
  font-size: 12px;
  font-weight: 800;
}
.inspector-close {
  width: 28px;
  height: 28px;
  flex: 0 0 28px;
  display: grid;
  place-items: center;
  border: 1px solid var(--xb-border);
  border-radius: 8px;
  background: rgba(var(--xb-fill-rgb), 0.04);
  color: var(--xb-text);
  cursor: pointer;
}
.inspector-close:hover {
  border-color: rgba(var(--xb-primary-rgb), 0.5);
  color: var(--xb-primary);
}
.project-block label,
.stem-box label,
.rerun-box label {
  display: block;
  color: var(--xb-muted);
  font-size: 12px;
  margin-bottom: 8px;
}
.title-input,
.field-grid input,
.stem-box input,
.stem-box select,
.lyric-input,
.rerun-box select,
.effects-box input {
  width: 100%;
  height: 36px;
  border-radius: 8px;
  border: 1px solid var(--xb-border);
  background: rgba(var(--xb-fill-rgb), 0.05);
  color: var(--xb-text);
  padding: 0 10px;
  outline: none;
}
.title-input:focus,
.field-grid input:focus,
.stem-box input:focus,
.stem-box select:focus,
.lyric-input:focus,
.rerun-box select:focus {
  border-color: var(--xb-primary);
}
.rerun-box select {
  color-scheme: dark;
}
.rerun-box select option {
  background-color: var(--xb-bg-2);
  color: var(--xb-text);
}
.rerun-target-row {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 8px;
}
.rerun-target-row > span {
  flex: 0 0 40px;
  color: var(--xb-muted);
  font-size: 12px;
}
.rerun-target-row :deep(.el-select) {
  flex: 1 1 0;
  min-width: 0;
}
.rerun-target-row :deep(.el-select__wrapper) {
  min-height: 34px;
  padding: 0 10px;
  border-radius: 8px;
  background: rgba(var(--xb-fill-rgb), 0.06);
  box-shadow: 0 0 0 1px var(--xb-border) inset;
  font-size: 12px;
}
.rerun-target-row :deep(.el-select__wrapper.is-focused) {
  box-shadow: 0 0 0 1px var(--xb-primary) inset;
}
.rerun-target-row :deep(.el-select__placeholder) {
  color: var(--xb-text);
}
.rerun-scope-note {
  margin: 0 0 10px;
  color: var(--xb-muted);
  font-size: 11px;
  line-height: 1.5;
}
.project-meta {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  margin-top: 10px;
  color: var(--xb-muted);
  font-size: 12px;
}
.project-meta span {
  padding: 4px 8px;
  border-radius: 7px;
  background: rgba(var(--xb-fill-rgb), 0.05);
}
.tool-block,
.role-block,
.template-block,
.clip-block {
  margin-top: 18px;
  padding-top: 18px;
  border-top: 1px solid var(--xb-border);
}
.tool-row,
.slider-row,
.channel-row,
.role-row {
  display: grid;
  grid-template-columns: 66px minmax(0, 1fr);
  align-items: center;
  gap: 10px;
  min-height: 38px;
  color: var(--xb-muted);
  font-size: 13px;
}
.stretch-control,
.volume-control {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 44px;
  align-items: center;
  gap: 8px;
}
.stretch-control b,
.volume-control b {
  color: var(--xb-primary);
  font-size: 11px;
  text-align: right;
  font-variant-numeric: tabular-nums;
}
.track-volume-row {
  margin: 2px 0 10px;
}
.channel-row,
.role-row {
  margin-top: 12px;
}
.role-row select {
  width: 100%;
  height: 34px;
  border-radius: 8px;
  border: 1px solid var(--xb-border);
  background: rgba(var(--xb-fill-rgb), 0.05);
  color: var(--xb-text);
  padding: 0 10px;
  outline: none;
}
.role-row select:focus {
  border-color: var(--xb-primary);
}
.role-row select:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}
.channel-segment {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 4px;
  padding: 4px;
  border: 1px solid var(--xb-border);
  border-radius: 8px;
  background: rgba(var(--xb-fill-rgb), 0.04);
}
.channel-segment button {
  height: 28px;
  border: none;
  border-radius: 6px;
  background: transparent;
  color: var(--xb-muted);
  font: inherit;
  font-weight: 800;
  cursor: pointer;
}
.channel-segment button:hover,
.channel-segment button.active {
  color: var(--xb-on-primary);
  background: var(--xb-brand-gradient);
}
.clip-title {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 12px;
  font-weight: 700;
}
.clip-title span {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.clip-title-actions {
  display: flex;
  flex: 0 0 auto;
  gap: 5px;
}
.clip-title button,
.clip-actions button,
.transport button,
.track-label button,
.edit-tools button {
  width: 32px;
  height: 32px;
  border: 1px solid var(--xb-border);
  border-radius: 8px;
  background: rgba(var(--xb-fill-rgb), 0.04);
  color: var(--xb-muted);
  display: inline-grid;
  place-items: center;
  cursor: pointer;
}
.clip-title button.active,
.clip-actions button.active,
.transport button.active,
.track-label button.active {
  color: var(--xb-primary);
  border-color: var(--xb-primary);
  background: rgba(var(--xb-primary-rgb), 0.12);
}
.clip-actions button:disabled,
.transport button:disabled,
.edit-tools button:disabled,
.track-label button:disabled {
  opacity: 0.42;
  cursor: not-allowed;
}
.clip-actions button.danger {
  color: var(--xb-accent);
}
.track-label button.danger {
  color: var(--xb-accent);
}
.field-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  grid-template-rows: auto 38px;
  column-gap: 8px;
  row-gap: 5px;
  color: var(--xb-muted);
  font-size: 12px;
}
.field-grid label:nth-of-type(1),
.field-grid input:nth-of-type(1) { grid-column: 1; }
.field-grid label:nth-of-type(2),
.field-grid input:nth-of-type(2) { grid-column: 2; }
.field-grid label:nth-of-type(3),
.field-grid input:nth-of-type(3) { grid-column: 3; }
.field-grid label { grid-row: 1; }
.field-grid input { grid-row: 2; min-width: 0; }
.clip-actions {
  display: grid;
  grid-template-columns: repeat(7, minmax(32px, 1fr));
  gap: 6px;
  margin-top: 12px;
}
.clip-actions button { width: 100%; }
.clip-panel {
  display: grid;
  gap: 10px;
  margin-top: 12px;
}
.inspector-tabs {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 4px;
  padding: 4px;
  border: 1px solid var(--xb-border);
  border-radius: 8px;
  background: rgba(var(--xb-fill-rgb), 0.04);
}
.inspector-tabs button {
  min-width: 0;
  height: 30px;
  border: none;
  border-radius: 6px;
  background: transparent;
  color: var(--xb-muted);
  font: inherit;
  font-size: 12px;
  font-weight: 800;
  cursor: pointer;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
@container (max-width: 350px) {
  .inspector-tabs {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}
.inspector-tabs button.active,
.inspector-tabs button:hover {
  color: var(--xb-on-primary);
  background: var(--xb-brand-gradient);
}
.inspector-tabs button:disabled {
  opacity: 0.38;
  cursor: not-allowed;
}
.stem-box,
.rerun-box,
.effects-box {
  display: grid;
  gap: 10px;
  margin-top: 18px;
}
.stem-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.stem-head label { margin: 0; }
.stem-engine-badge {
  padding: 3px 7px;
  border: 1px solid rgba(var(--xb-primary-rgb), .3);
  border-radius: 999px;
  color: var(--xb-primary);
  background: rgba(var(--xb-primary-rgb), .1);
  font-size: 10px;
  font-weight: 800;
}
.editor-separation-panel {
  display: grid;
  gap: 8px;
  padding: 10px;
  border: 1px solid rgba(var(--xb-primary-rgb), .16);
  border-radius: 9px;
  background: rgba(var(--xb-fill-rgb), .025);
}
.editor-separation-label,
.editor-field-head {
  color: var(--xb-muted);
  font-size: 11px;
  font-weight: 700;
}
.editor-separation-engines {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 6px;
}
.editor-separation-engines button {
  min-width: 0;
  height: 34px;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 0 8px;
  border: 1px solid var(--xb-border);
  border-radius: 7px;
  background: rgba(var(--xb-fill-rgb), .025);
  color: var(--xb-muted);
  font: inherit;
  font-size: 12px;
  font-weight: 800;
  cursor: pointer;
}
.editor-separation-engines button:hover,
.editor-separation-engines button.active {
  border-color: var(--xb-primary);
  color: var(--xb-primary);
  background: rgba(var(--xb-primary-rgb), .1);
}
.editor-separation-engines button small {
  margin-left: auto;
  color: var(--xb-muted);
  font-size: 10px;
  font-weight: 500;
}
.editor-separation-engines button.active small { color: var(--xb-primary); }
.editor-engine-mark {
  width: 19px;
  height: 19px;
  display: inline-grid;
  place-items: center;
  border-radius: 5px;
  color: var(--xb-on-primary);
  background: var(--xb-brand-gradient);
  font-size: 10px;
  font-weight: 900;
}
.editor-separation-field {
  display: grid;
  gap: 6px;
  padding-top: 2px;
}
.editor-field-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.editor-field-head a {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  color: var(--xb-primary);
  font-size: 11px;
  text-decoration: none;
}
.editor-field-head a:hover { color: var(--xb-text); }
.editor-separation-field select { height: 32px; font-size: 12px; }
.editor-separation-field :deep(.el-select) { width: 100%; }
.editor-separation-field :deep(.el-select__wrapper) { min-height: 32px; font-size: 12px; }
.editor-pymss-model-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 5px 8px;
  color: var(--xb-muted);
  font-size: 10px;
  line-height: 1.35;
}
.editor-pymss-model-meta span {
  padding: 3px 7px;
  border: 1px solid rgba(var(--xb-primary-rgb), .18);
  border-radius: 999px;
  background: rgba(var(--xb-primary-rgb), .045);
}
.editor-separation-status {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: var(--xb-muted);
  font-size: 11px;
  line-height: 1.35;
}
.editor-separation-status.ready { color: var(--xb-success); }
.editor-separation-status i {
  width: 6px;
  height: 6px;
  flex: 0 0 auto;
  border-radius: 50%;
  background: currentColor;
}
.editor-harmony-toggle {
  display: flex;
  align-items: center;
  gap: 7px;
  min-width: 0;
  margin-top: 2px;
  color: var(--xb-text);
  font-size: 12px;
  font-weight: 700;
  cursor: pointer;
}
.editor-harmony-toggle input {
  width: 15px;
  height: 15px;
  flex: 0 0 auto;
  margin: 0;
  accent-color: var(--xb-primary);
}
.editor-harmony-toggle small {
  margin-left: auto;
  color: var(--xb-muted);
  font-size: 10px;
  font-weight: 500;
}
.editor-separation-hint {
  color: var(--xb-muted);
  font-size: 11px;
  line-height: 1.4;
}
.harmony-field {
  padding-top: 8px;
  border-top: 1px solid rgba(var(--xb-primary-rgb), .12);
}
.clip-block .stem-box,
.clip-block .rerun-box,
.clip-block .effects-box {
  margin-top: 12px;
}
.effect-scope-segment {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 4px;
  padding: 4px;
  border: 1px solid var(--xb-border);
  border-radius: 8px;
  background: rgba(var(--xb-fill-rgb), 0.04);
}
.effect-scope-segment button {
  min-width: 0;
  height: 30px;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: var(--xb-muted);
  font: inherit;
  font-size: 12px;
  font-weight: 800;
  cursor: pointer;
}
.effect-scope-segment button b {
  margin-left: 3px;
  color: currentColor;
  font-size: 10px;
}
.effect-scope-segment button:hover,
.effect-scope-segment button.active {
  color: var(--xb-on-primary);
  background: var(--xb-brand-gradient);
}
.effect-scope-segment button:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}
.effect-scope-target {
  min-width: 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 8px 10px;
  border-left: 3px solid var(--xb-primary);
  background: rgba(var(--xb-primary-rgb), 0.07);
  color: var(--xb-muted);
  font-size: 11px;
}
.effect-scope-target b {
  min-width: 0;
  overflow: hidden;
  color: var(--xb-text);
  text-overflow: ellipsis;
  white-space: nowrap;
}
.effects-section-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  min-height: 28px;
}
.effects-section-head label {
  margin: 0;
  color: var(--xb-muted);
  font-size: 12px;
}
.effect-add-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 6px;
}
.effect-add-grid button,
.effect-add-wide,
.effect-item-head button,
.envelope-point button,
.plugin-path-row button {
  height: 30px;
  border: 1px solid var(--xb-border);
  border-radius: 8px;
  background: rgba(var(--xb-fill-rgb), 0.04);
  color: var(--xb-muted);
  display: inline-grid;
  place-items: center;
  cursor: pointer;
}
.effect-add-grid button,
.effect-add-wide {
  grid-auto-flow: column;
  justify-content: center;
  gap: 5px;
  min-width: 0;
  padding: 0 8px;
  font-size: 12px;
  font-weight: 800;
}
.effect-add-grid button span,
.effect-add-wide span {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.effect-add-grid button:not(:disabled):hover,
.effect-add-wide:not(:disabled):hover,
.effect-item-head button:not(:disabled):hover,
.envelope-point button:not(:disabled):hover,
.effect-item-head button.active {
  color: var(--xb-primary);
  border-color: var(--xb-primary);
}
.effect-add-grid button:disabled,
.effect-add-wide:disabled,
.effect-item-head button:disabled,
.envelope-point button:disabled,
.plugin-path-row button:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}
.effect-rack,
.envelope-list {
  display: grid;
  gap: 8px;
}
.effect-rack-empty {
  padding: 14px 10px;
  border: 1px dashed var(--xb-border);
  border-radius: 8px;
  color: var(--xb-muted);
  font-size: 11px;
  text-align: center;
}
.effect-item {
  position: relative;
  overflow: hidden;
  display: grid;
  gap: 8px;
  padding: 10px;
  border: 1px solid var(--xb-border);
  border-radius: 8px;
  background: rgba(var(--xb-fill-rgb), 0.035);
}
.effect-item.plugin-opening {
  border-color: rgba(var(--xb-primary-rgb), 0.55);
  background: rgba(var(--xb-primary-rgb), 0.055);
}
.effect-item.plugin-opening::after {
  content: '';
  position: absolute;
  top: 0;
  left: 0;
  z-index: 2;
  width: 38%;
  height: 2px;
  border-radius: 0 999px 999px 0;
  background: var(--xb-brand-gradient);
  box-shadow: 0 0 10px rgba(var(--xb-primary-rgb), 0.55);
  animation: plugin-opening-progress 1.05s ease-in-out infinite;
  pointer-events: none;
}
.effect-add-wide .spin {
  animation: editor-spin 0.8s linear infinite;
}
@keyframes plugin-opening-progress {
  0% { transform: translateX(-110%); }
  55% { transform: translateX(115%); }
  100% { transform: translateX(285%); }
}
.effect-item-head {
  display: grid;
  grid-template-columns: 30px minmax(0, 1fr) 30px;
  align-items: center;
  gap: 8px;
}
.effect-item-head span {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 12px;
  font-weight: 800;
}
.effect-item-head button.danger,
.envelope-point button {
  color: var(--xb-accent);
}
.effect-control {
  display: grid;
  gap: 5px;
}
.effect-control-label {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  color: var(--xb-muted);
  font-size: 12px;
}
.effect-control-label b,
.envelope-point b {
  color: var(--xb-text);
  font-family: ui-monospace, 'SFMono-Regular', Menlo, monospace;
  font-size: 12px;
}
.effect-control input[type='range'],
.envelope-point input[type='range'] {
  width: 100%;
}
.plugin-fields {
  display: grid;
  gap: 8px;
}
.plugin-parameters {
  display: grid;
  gap: 6px;
  padding: 8px;
  border: 1px solid var(--xb-border);
  border-radius: 8px;
  background: rgba(var(--xb-fill-rgb), 0.025);
}
.plugin-parameters-head {
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--xb-muted);
  font-size: 11px;
}
.plugin-parameters-head > span:first-child {
  color: var(--xb-text);
  font-weight: 600;
}
.plugin-parameters-status {
  margin-left: auto;
  font-size: 10px;
}
.plugin-parameters-head button {
  margin-left: auto;
  padding: 2px 6px;
  border: 1px solid var(--xb-border);
  border-radius: 6px;
  background: transparent;
  color: var(--xb-muted);
  font-size: 10px;
  cursor: pointer;
}
.plugin-parameters-head button:hover {
  color: var(--xb-text);
}
.plugin-parameter-list {
  display: grid;
  gap: 7px;
  max-height: 280px;
  overflow-y: auto;
  padding-right: 3px;
  scrollbar-width: thin;
}
.plugin-parameter-row {
  display: grid;
  gap: 3px;
}
.plugin-parameter-label {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  min-width: 0;
  color: var(--xb-muted);
  font-size: 11px;
}
.plugin-parameter-label span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.plugin-parameter-label b {
  flex: 0 0 auto;
  color: var(--xb-text);
  font-family: ui-monospace, 'SFMono-Regular', Menlo, monospace;
  font-size: 11px;
  font-weight: 500;
}
.plugin-parameter-row input[type='range'] {
  width: 100%;
  margin: 0;
}
.plugin-parameters-empty {
  padding: 4px 0;
  color: var(--xb-muted);
  font-size: 10px;
  line-height: 1.4;
}
.plugin-library-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 30px;
  gap: 6px;
  align-items: center;
}
.vst3-select {
  width: 100%;
  min-width: 0;
}
.vst3-select :deep(.el-select__wrapper) {
  min-height: 30px;
  border-radius: 8px;
  padding-inline: 9px;
}
.plugin-library-row button {
  width: 30px;
  height: 30px;
  padding: 0;
  border: 1px solid var(--xb-border);
  border-radius: 8px;
  background: rgba(var(--xb-fill-rgb), 0.04);
  color: var(--xb-muted);
  display: inline-grid;
  place-items: center;
  cursor: pointer;
}
.plugin-library-row button:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}
:global(.editor-vst3-select-popper.el-popper) {
  overflow: hidden;
  border: 1px solid var(--xb-border) !important;
  border-radius: 8px !important;
  background: color-mix(in srgb, var(--xb-bg-2) 96%, transparent) !important;
  box-shadow: 0 16px 40px rgba(var(--xb-bg-rgb), 0.38), 0 0 0 1px rgba(var(--xb-primary-rgb), 0.08) !important;
  backdrop-filter: blur(18px);
}
:global(.editor-vst3-select-popper .el-select-dropdown__wrap) {
  max-height: 360px;
  padding-block: 5px;
}
:global(.editor-vst3-select-popper .el-select-group__title) {
  height: 30px;
  padding: 6px 12px 4px;
  color: var(--xb-muted) !important;
  font-size: 11px;
  font-weight: 800;
  line-height: 20px;
  letter-spacing: 0;
}
:global(.editor-vst3-select-popper .el-select-group__wrap:not(:last-of-type)::after) {
  left: 10px;
  right: 10px;
  background: var(--xb-border);
}
:global(.editor-vst3-select-popper .el-select-dropdown__item) {
  width: calc(100% - 12px);
  height: 34px;
  margin: 2px 6px;
  padding: 0 10px;
  border-radius: 6px;
  line-height: 34px;
  font-size: 13px;
}
:global(.editor-vst3-select-popper .el-select-dropdown__item.hover),
:global(.editor-vst3-select-popper .el-select-dropdown__item:hover) {
  color: var(--xb-primary) !important;
  background: rgba(var(--xb-primary-rgb), 0.11) !important;
}
:global(.editor-vst3-select-popper .el-select-dropdown__item.is-selected) {
  color: var(--xb-primary) !important;
  background: rgba(var(--xb-primary-rgb), 0.17) !important;
  font-weight: 800;
}
.plugin-path-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 30px;
  gap: 6px;
  align-items: center;
}
.plugin-path-row button {
  width: 30px;
  padding: 0;
}
.envelope-point {
  display: grid;
  grid-template-columns: 64px minmax(0, 1fr) 44px 30px;
  align-items: center;
  gap: 6px;
}
.envelope-point input[type='number'] {
  height: 30px;
  padding: 0 6px;
  font-size: 12px;
}
.lyric-source-tabs {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 4px;
  padding: 4px;
  border: 1px solid var(--xb-border);
  border-radius: 8px;
  background: rgba(var(--xb-fill-rgb), 0.04);
}
.lyric-source-tabs button {
  height: 28px;
  border: none;
  border-radius: 6px;
  background: transparent;
  color: var(--xb-muted);
  font: inherit;
  font-weight: 800;
  cursor: pointer;
}
.lyric-source-tabs button.active,
.lyric-source-tabs button:hover {
  color: var(--xb-on-primary);
  background: var(--xb-brand-gradient);
}
.lyric-api-panel,
.lyric-file-panel {
  display: grid;
  gap: 8px;
}
.lyric-api-row {
  display: grid;
  grid-template-columns: 72px minmax(0, 1fr);
  gap: 8px;
}
.lyric-file-name {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--xb-muted);
  font-size: 12px;
}
.lyric-input {
  height: auto;
  min-height: 92px;
  resize: vertical;
  padding: 10px;
  line-height: 1.5;
  font-family: ui-monospace, 'SFMono-Regular', Menlo, monospace;
}
.lyric-controls {
  display: grid;
  grid-template-columns: 104px minmax(0, 1fr);
  gap: 8px;
  align-items: center;
}
:global(html[data-locale='en-US'] .editor-separation-engines button),
:global(html[data-locale='ja-JP'] .editor-separation-engines button) {
  height: auto;
  min-height: 38px;
}
:global(html[data-locale='en-US'] .editor-harmony-toggle),
:global(html[data-locale='ja-JP'] .editor-harmony-toggle) {
  flex-wrap: wrap;
  line-height: 1.4;
}
:global(html[data-locale='en-US'] .editor-harmony-toggle small),
:global(html[data-locale='ja-JP'] .editor-harmony-toggle small) {
  flex-basis: 100%;
  margin-left: 22px;
}
:global(html[data-locale='en-US'] .lyric-source-tabs button) { font-size: 12px; }
:global(html[data-locale='ja-JP'] .lyric-source-tabs button) { font-size: 11.5px; }
:global(html[data-locale='en-US'] .lyric-controls) { grid-template-columns: 116px minmax(0, 1fr); }
:global(html[data-locale='ja-JP'] .lyric-controls) { grid-template-columns: 124px minmax(0, 1fr); }
:global(html[data-locale='en-US'] .lyric-input) { line-height: 1.55; }
:global(html[data-locale='ja-JP'] .lyric-input) { line-height: 1.7; }
.rerun-param-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  color: var(--xb-primary);
  font-size: 12px;
  font-weight: 800;
}
.editor-manual-switch {
  margin-left: auto;
  display: inline-flex;
  align-items: center;
  gap: 7px;
  padding: 6px 8px;
  border: 1px solid color-mix(in srgb, var(--xb-primary) 30%, var(--xb-border));
  border-radius: 8px;
  background: color-mix(in srgb, var(--xb-primary) 7%, transparent);
  color: var(--xb-text);
  font-size: 11px;
  font-weight: 600;
  white-space: nowrap;
}
.editor-manual-switch input { accent-color: var(--xb-primary); }
.editor-manual-switch small { color: var(--xb-muted); font-weight: 500; }
.rerun-param-head button {
  width: 28px;
  height: 28px;
  border: 1px solid var(--xb-border);
  border-radius: 8px;
  background: rgba(var(--xb-fill-rgb), 0.04);
  color: var(--xb-muted);
  display: inline-grid;
  place-items: center;
  cursor: pointer;
}
.rerun-param-head button:hover {
  color: var(--xb-primary);
  border-color: var(--xb-primary);
}
.rerun-params {
  display: grid;
  gap: 10px;
  padding: 10px;
  border: 1px solid var(--xb-border);
  border-radius: 8px;
  background: rgba(var(--xb-fill-rgb), 0.035);
}
.rerun-param {
  display: grid;
  gap: 6px;
}
.advanced-rerun-param {
  padding: 9px 10px;
  border: 1px solid color-mix(in srgb, var(--xb-primary) 28%, var(--xb-border));
  border-left: 3px solid var(--xb-primary);
  border-radius: 7px;
  background: color-mix(in srgb, var(--xb-primary) 6%, transparent);
}
.rerun-param-label {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  color: var(--xb-muted);
  font-size: 12px;
}
.rerun-param-label b {
  color: var(--xb-text);
  font-family: ui-monospace, 'SFMono-Regular', Menlo, monospace;
}
.rerun-param input[type='range'] {
  width: 100%;
}
.rerun-path-picker {
  width: 100%;
  height: 30px;
  border: 1px solid var(--xb-border);
  border-radius: 7px;
  background: rgba(var(--xb-fill-rgb), 0.04);
  color: var(--xb-text);
  padding: 0 8px;
  text-align: left;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  cursor: pointer;
}
.rerun-path-picker:hover {
  border-color: rgba(var(--xb-primary-rgb), 0.55);
  background: rgba(var(--xb-primary-rgb), 0.08);
}
.rerun-mini-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
}
.rerun-mini {
  display: grid;
  gap: 5px;
  min-width: 0;
}
.rerun-mini span {
  color: var(--xb-muted);
  font-size: 12px;
}
.rerun-mini select {
  height: 32px;
}
.rerun-enhance-toggle {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 12px;
  padding: 9px 10px;
  border: 1px solid color-mix(in srgb, var(--xb-primary) 22%, var(--xb-border));
  border-left: 3px solid var(--xb-primary);
  border-radius: 7px;
  background: color-mix(in srgb, var(--xb-primary) 5%, transparent);
  cursor: pointer;
  font-size: 13px;
  color: var(--xb-text);
  user-select: none;
}
.rerun-enhance-toggle input {
  width: 16px;
  height: 16px;
  cursor: pointer;
  accent-color: var(--xb-accent, #00f0ff);
}
.high-pitch-toggle small {
  margin-left: auto;
  color: var(--xb-muted);
  font-size: 11px;
  font-weight: 500;
}
.rerun-enhance-level {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
  margin-top: 8px;
}
.rerun-enhance-level .enhance-level {
  height: 32px;
  border: 1px solid var(--xb-border, rgba(255, 255, 255, 0.12));
  background: transparent;
  color: var(--xb-muted);
  border-radius: 8px;
  cursor: pointer;
  font-size: 12px;
  transition: all 0.15s ease;
}
.rerun-enhance-level .enhance-level.active {
  border-color: var(--xb-accent, #00f0ff);
  color: var(--xb-accent, #00f0ff);
  background: rgba(0, 240, 255, 0.08);
}
.rerun-enhance-controls {
  display: grid;
  gap: 8px;
  margin-top: 10px;
}
.rerun-hint {
  color: var(--xb-warn);
  font-size: 12px;
  line-height: 1.5;
}
.rerun-progress {
  display: grid;
  gap: 6px;
  margin-top: 10px;
  padding: 9px;
  border: 1px solid var(--xb-border);
  border-radius: 7px;
  background: rgba(var(--xb-fill-rgb), .04);
}
.rerun-progress-head {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  color: var(--xb-muted);
  font-size: 11px;
}
.rerun-progress-head b { color: var(--xb-primary); }
.rerun-progress-track {
  height: 5px;
  overflow: hidden;
  border-radius: 4px;
  background: rgba(var(--xb-fill-rgb), .12);
}
.rerun-progress-track i {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: var(--xb-primary);
  transition: width .25s ease;
}
.rerun-log {
  max-height: 120px;
  margin: 2px 0 0;
  overflow: auto;
  color: var(--xb-muted);
  font: 10px/1.5 ui-monospace, SFMono-Regular, Consolas, monospace;
  white-space: pre-wrap;
}
.mini {
  width: 100%;
}
.tool-block .mini {
  margin-top: 10px;
}
.empty-side {
  min-height: 220px;
  display: grid;
  place-items: center;
  color: var(--xb-muted);
  gap: 8px;
}
.empty-side .el-icon {
  font-size: 26px;
}
.timeline {
  border-radius: 6px;
  overflow: hidden;
  min-height: 640px;
}
.timeline-top {
  min-height: 52px;
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  align-items: center;
  gap: 7px;
  padding: 9px 16px 8px;
  border-bottom: 1px solid var(--xb-border);
}
.timeline-main-tools {
  display: flex;
  align-items: center;
  gap: 14px;
  min-width: 0;
  overflow-x: auto;
  overflow-y: hidden;
  scrollbar-width: none;
}
.timeline-main-tools::-webkit-scrollbar {
  display: none;
}
.transport {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: 0 0 auto;
}
.transport > button:nth-child(2) {
  width: 32px;
  min-width: 32px;
  flex: 0 0 32px;
}
.transport > button:nth-child(2) .el-icon {
  width: 16px;
  height: 16px;
  flex: 0 0 16px;
}
.transport span {
  min-width: 48px;
  color: var(--xb-primary);
  font-family: ui-monospace, 'SFMono-Regular', Menlo, monospace;
  font-variant-numeric: tabular-nums;
}
.editor-head .spin,
.transport .spin { animation: editor-spin 0.9s linear infinite; }
@keyframes editor-spin { to { transform: rotate(360deg); } }
.edit-tools {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: 0 0 auto;
  flex-wrap: nowrap;
}
.edit-tools .split-btn {
  width: auto;
  min-width: 72px;
  height: 32px;
  padding: 0 10px;
  flex: 0 0 auto;
  grid-auto-flow: column;
  gap: 6px;
  font-weight: 700;
  white-space: nowrap;
}
.edit-tools .split-btn:not(:disabled):hover {
  color: var(--xb-primary);
  border-color: var(--xb-primary);
}
.xf-badge {
  height: 24px;
  padding: 0 8px;
  display: inline-flex;
  align-items: center;
  border-radius: 999px;
  background: rgba(var(--xb-primary-rgb), 0.1);
  color: var(--xb-primary);
  font-size: 12px;
  font-weight: 800;
  font-family: ui-monospace, 'SFMono-Regular', Menlo, monospace;
}
.render-path {
  width: 100%;
  min-width: 0;
  max-width: none;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--xb-muted);
  font-size: 12px;
}
.timeline-scroll {
  position: relative;
  overflow-x: auto;
  overflow-y: auto;
  max-height: min(720px, calc(100vh - 250px));
  scrollbar-gutter: stable;
  scrollbar-width: thin;
  scrollbar-color: rgba(var(--xb-primary-rgb), 0.38) transparent;
}
.timeline-scroll::-webkit-scrollbar {
  width: 8px;
  height: 8px;
}
.timeline-scroll::-webkit-scrollbar-track {
  background: transparent;
}
.timeline-scroll::-webkit-scrollbar-thumb {
  border: 2px solid transparent;
  border-radius: 999px;
  background: rgba(var(--xb-primary-rgb), 0.38);
  background-clip: padding-box;
}
.timeline-scroll:hover::-webkit-scrollbar-thumb {
  background: rgba(var(--xb-primary-rgb), 0.62);
  background-clip: padding-box;
}
.timeline-scroll::-webkit-scrollbar-corner {
  background: transparent;
}
.editor-context-menu {
  position: fixed;
  z-index: 4000;
  width: 230px;
  padding: 6px;
  border: 1px solid var(--xb-border);
  border-radius: 7px;
  background: color-mix(in srgb, var(--xb-bg-2) 96%, transparent);
  box-shadow: 0 14px 38px rgba(0, 0, 0, 0.28);
  backdrop-filter: blur(18px);
}
.editor-context-menu button {
  width: 100%;
  height: 34px;
  display: grid;
  grid-template-columns: 22px minmax(0, 1fr) auto;
  align-items: center;
  gap: 8px;
  padding: 0 9px;
  border: 0;
  border-radius: 5px;
  background: transparent;
  color: var(--xb-text);
  font: inherit;
  font-size: 13px;
  text-align: left;
  cursor: pointer;
}
.editor-context-menu button:hover:not(:disabled),
.editor-context-menu button:focus-visible {
  outline: none;
  color: var(--xb-primary);
  background: rgba(var(--xb-primary-rgb), 0.12);
}
.editor-context-menu button:disabled {
  opacity: 0.42;
  cursor: not-allowed;
}
.editor-context-menu button.danger { color: var(--xb-accent); }
.editor-context-menu button span {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.editor-context-menu kbd {
  color: var(--xb-muted);
  font-family: ui-monospace, 'SFMono-Regular', Menlo, monospace;
  font-size: 10px;
  font-weight: 500;
}
.context-separator {
  display: block;
  height: 1px;
  margin: 5px 4px;
  background: var(--xb-border);
}
.ruler {
  position: sticky;
  top: 0;
  z-index: 6;
  height: 42px;
  margin-left: 160px;
  background: rgba(var(--xb-bg-rgb), 0.92);
  border-bottom: 1px solid var(--xb-border);
}
.tick {
  position: absolute;
  top: 0;
  height: 42px;
  padding-left: 6px;
  border-left: 1px solid rgba(var(--xb-primary-rgb), 0.18);
  color: var(--xb-muted);
  font-size: 11px;
  line-height: 24px;
  user-select: none;
}
.playhead {
  position: absolute;
  top: 0;
  left: 0;
  bottom: -900px;
  width: 2px;
  background: var(--xb-accent);
  box-shadow: 0 0 10px rgba(var(--xb-accent-rgb), 0.7);
  pointer-events: none;
  will-change: transform;
}
.tracks {
  position: relative;
}
.track-row {
  display: grid;
  grid-template-columns: 160px minmax(0, 1fr);
  min-height: 72px;
  border-bottom: 1px solid rgba(var(--xb-fill-rgb), 0.07);
}
.track-row.selected {
  background: rgba(var(--xb-primary-rgb), 0.035);
}
.track-row.selected .track-label {
  box-shadow: inset 3px 0 0 var(--xb-primary);
}
.track-label {
  position: sticky;
  left: 0;
  z-index: 4;
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  grid-template-rows: 20px 24px;
  align-items: center;
  gap: 4px;
  padding: 8px;
  background: var(--xb-bg-2);
  border-right: 1px solid var(--xb-border);
  overflow: hidden;
}
.track-label button {
  width: 24px;
  height: 24px;
  grid-row: 2;
  border-radius: 6px;
  font-size: 13px;
}
.track-label button:nth-of-type(1) {
  grid-column: 1;
}
.track-label button:nth-of-type(2) {
  grid-column: 2;
}
.track-label button:nth-of-type(3) {
  grid-column: 3;
}
.track-label button:nth-of-type(4) {
  grid-column: 4;
}
.track-label button:nth-of-type(5) {
  grid-column: 5;
}
.track-label .track-fx-btn {
  width: 100%;
  min-width: 0;
  height: 20px;
  grid-column: 5;
  grid-row: 1;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 1px;
  justify-self: end;
  padding: 0 2px;
  color: var(--xb-primary);
  font-size: 9px;
  font-weight: 900;
}
.track-fx-btn b {
  font-size: 9px;
}
.track-name {
  display: flex;
  align-items: center;
  gap: 5px;
  grid-column: 1 / 5;
  grid-row: 1;
  min-width: 0;
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--xb-text);
  font-size: 12px;
  font-weight: 800;
  line-height: 20px;
}
.track-name-text {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.track-name-input {
  grid-column: 1 / 5;
  grid-row: 1;
  width: 100%;
  min-width: 0;
  height: 22px;
  padding: 0 5px;
  border: 1px solid var(--xb-primary);
  border-radius: 4px;
  outline: none;
  background: rgba(var(--xb-fill-rgb), 0.1);
  color: var(--xb-text);
  font: inherit;
  font-size: 12px;
  font-weight: 800;
}
.track-role-dot {
  width: 8px;
  height: 8px;
  flex: 0 0 auto;
  border-radius: 999px;
  background: var(--role-color);
  box-shadow: 0 0 8px color-mix(in srgb, var(--role-color) 55%, transparent);
}
.track-lane {
  position: relative;
  min-height: 72px;
  background-image: linear-gradient(90deg, rgba(var(--xb-fill-rgb), 0.04) 1px, transparent 1px);
  background-size: 64px 100%;
}
.clip {
  position: absolute;
  top: 10px;
  height: 52px;
  min-width: 30px;
  border-radius: 6px;
  border: 1px solid rgba(var(--xb-primary-rgb), 0.42);
  background: rgba(var(--xb-primary-rgb), 0.18);
  color: var(--xb-text);
  overflow: hidden;
  cursor: grab;
  user-select: none;
}
.clip:active {
  cursor: grabbing;
}
.clip.bgm {
  border-color: rgba(var(--xb-success-rgb), 0.45);
  background: rgba(var(--xb-success-rgb), 0.18);
}
.clip.ai {
  border-color: rgba(var(--xb-accent-rgb), 0.48);
  background: rgba(var(--xb-accent-rgb), 0.18);
}
.clip.effect {
  border-color: rgba(var(--xb-warn-rgb), 0.48);
  background: rgba(var(--xb-warn-rgb), 0.14);
}
.clip.has-role {
  border-color: color-mix(in srgb, var(--clip-role) 58%, var(--xb-border));
  background: color-mix(in srgb, var(--clip-role) 18%, transparent);
}
.clip.selected {
  border-color: var(--xb-primary);
  box-shadow: 0 0 0 1px var(--xb-primary), 0 0 18px rgba(var(--xb-primary-rgb), 0.25);
}
.clip.clip-previewing {
  border-color: var(--xb-warn);
  box-shadow: 0 0 0 1px var(--xb-warn), 0 0 18px rgba(var(--xb-warn-rgb), 0.3);
}
.clip-preview-playhead {
  position: absolute;
  top: 0;
  bottom: 0;
  z-index: 5;
  width: 2px;
  margin-left: -1px;
  background: var(--xb-warn);
  box-shadow: 0 0 8px rgba(var(--xb-warn-rgb), 0.9);
  pointer-events: none;
}
.clip-preview-playhead::before {
  content: '';
  position: absolute;
  top: 0;
  left: 50%;
  width: 0;
  height: 0;
  border-left: 5px solid transparent;
  border-right: 5px solid transparent;
  border-top: 6px solid var(--xb-warn);
  transform: translateX(-50%);
}
.clip.muted {
  opacity: 0.42;
}
.clip.locked {
  cursor: default;
}
.wave {
  position: absolute;
  inset: 5px 0;
  opacity: 0.72;
  z-index: 1;
  pointer-events: none;
}
.fade-guide {
  position: absolute;
  top: 0;
  bottom: 0;
  pointer-events: none;
  z-index: 2;
}
.fade-in {
  left: 0;
  background: linear-gradient(90deg, rgba(var(--xb-primary-rgb), 0.48), transparent);
  clip-path: polygon(0 100%, 100% 0, 100% 100%);
}
.fade-out {
  right: 0;
  background: linear-gradient(270deg, rgba(var(--xb-primary-rgb), 0.48), transparent);
  clip-path: polygon(0 0, 100% 100%, 0 100%);
}
.channel-pill {
  position: absolute;
  top: 4px;
  right: 10px;
  z-index: 3;
  min-width: 18px;
  height: 18px;
  padding: 0 5px;
  border-radius: 999px;
  background: rgba(var(--xb-accent-rgb), 0.18);
  color: var(--xb-accent);
  font-size: 11px;
  font-weight: 900;
  line-height: 18px;
  text-align: center;
}
.role-pill {
  position: absolute;
  top: 4px;
  left: 10px;
  z-index: 3;
  max-width: calc(100% - 52px);
  height: 18px;
  padding: 0 7px;
  border-radius: 999px;
  background: color-mix(in srgb, var(--role-color) 16%, var(--xb-bg));
  color: var(--role-color);
  border: 1px solid color-mix(in srgb, var(--role-color) 42%, transparent);
  font-size: 11px;
  font-weight: 900;
  line-height: 16px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.clip-name {
  position: absolute;
  left: 12px;
  right: 12px;
  bottom: 5px;
  z-index: 3;
  font-size: 12px;
  font-weight: 700;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.handle {
  position: absolute;
  top: 0;
  bottom: 0;
  width: 8px;
  border: none;
  background: transparent;
  cursor: ew-resize;
  z-index: 4;
}
.handle.left {
  left: 0;
}
.handle.right {
  right: 0;
}
.empty-state {
  min-height: 430px;
  border-radius: 6px;
  display: grid;
  place-items: center;
  align-content: center;
  gap: 16px;
  color: var(--xb-muted);
}
.empty-state .el-icon {
  font-size: 42px;
  color: var(--xb-primary);
}
.editor-loading-state .spin {
  animation: editor-spin 0.9s linear infinite;
}
.empty-state p {
  margin: 0;
  font-size: 16px;
  font-weight: 700;
  color: var(--xb-text);
}
@media (max-width: 1080px) {
  .editor-head {
    align-items: stretch;
    flex-direction: column;
  }
  .head-actions {
    flex-basis: auto;
    width: 100%;
    justify-content: flex-start;
  }
  .action-group {
    flex-wrap: wrap;
  }
  .action-group + .action-group {
    padding-left: 0;
    border-left: 0;
  }
  .editor-shell {
    grid-template-columns: 1fr;
  }
  .inspector {
    min-height: 0;
  }
  .rerun-param-head { flex-wrap: wrap; }
  .editor-manual-switch { width: 100%; margin-left: 0; justify-content: space-between; white-space: normal; }
}
@media (max-width: 760px) {
  .editor-page {
    padding-inline: 10px;
  }
  .editor-shell {
    display: block;
  }
  .inspector {
    position: fixed;
    left: 0;
    top: 0;
    bottom: 0;
    z-index: 35;
    width: min(400px, 100vw);
    max-height: none;
    border-radius: 0;
    padding: 14px;
  }
  .editor-shell.inspector-closed .inspector {
    width: 0;
    padding-left: 0;
    padding-right: 0;
  }
  .inspector-tabs button {
    font-size: 11px;
  }
  .tool-row,
  .slider-row,
  .channel-row,
  .role-row {
    grid-template-columns: 82px minmax(0, 1fr);
  }
  .timeline-top {
    gap: 7px;
    padding-block: 8px;
  }
  .timeline-main-tools {
    gap: 10px;
  }
}
.ai-entry-btn {
  border-color: rgba(var(--xb-primary-rgb), 0.45) !important;
  color: var(--xb-primary) !important;
}
.ai-entry-btn :deep(svg) {
  color: var(--xb-primary);
}
.inspector-entry-btn.active {
  border-color: rgba(var(--xb-primary-rgb), 0.45) !important;
  color: var(--xb-primary) !important;
}
.editor-body {
  display: flex;
  align-items: flex-start;
  gap: 0;
}
.editor-main {
  flex: 1 1 auto;
  min-width: 0;
}
.ai-dock {
  flex: 0 0 440px;
  width: 440px;
  margin-left: 14px;
  height: calc(100vh - 190px);
  min-height: 520px;
  max-height: 920px;
  position: sticky;
  top: 18px;
  overflow: hidden;
  border: 1px solid var(--xb-border);
  border-radius: 8px;
  background: linear-gradient(160deg, rgba(var(--xb-bg-rgb), 0.98), rgba(var(--xb-bg-rgb), 0.9));
  backdrop-filter: blur(18px);
  box-shadow: 0 18px 55px rgba(0, 0, 0, 0.18);
  transition: flex-basis 0.24s ease, width 0.24s ease, opacity 0.18s ease, border-width 0.18s ease;
}
.ai-dock.closed {
  flex-basis: 0;
  width: 0;
  margin-left: 0;
  opacity: 0;
  pointer-events: none;
  border-width: 0;
}
.editor-body.ai-maximized .editor-main {
  display: none;
}
.ai-dock.maximized {
  flex: 1 1 100%;
  width: 100%;
  max-width: 100%;
  height: calc(100vh - 190px);
  max-height: none;
  margin-left: 0;
}
.ai-dock .ai-panel {
  height: 100%;
}
@media (max-width: 1280px) {
  .editor-body {
    display: block;
  }
  .ai-dock {
    position: fixed;
    right: 0;
    top: 64px;
    bottom: 0;
    z-index: 2000;
    width: min(440px, 100vw);
    height: auto;
    min-height: 0;
    max-height: none;
    margin-left: 0;
    border-radius: 0;
  }
  .ai-dock.maximized {
    top: 64px;
    width: 100vw;
    height: calc(100vh - 64px);
  }
  .ai-dock.closed {
    width: 0;
  }
}
</style>
