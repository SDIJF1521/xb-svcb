# 主音频编辑器前端性能说明

本文记录 `web/src/views/editor/editor.vue`（音频编辑工作台）**时间轴**的性能瓶颈、
已落地的改动、实测数据，以及仍然存在的取舍。

编辑器把时间轴直接画在 DOM 里：一条 `.track-row` 一条音轨，一个 `.clip` 一个片段，
播放线是一根绝对定位的 `<i>`。交互式音频编辑器最怕的正是「每帧整树重渲染 + 上千个
小节点」，本次优化集中在这两点。

## 1. 原来的瓶颈

### 1.1 播放线每帧把整棵时间轴重渲染

```html
<!-- 优化前 -->
<i class="playhead" :style="{ left: playhead * zoom + 'px' }"></i>
<span>{{ fmtTime(playhead) }}</span>
```

`playhead` 被模板直接读取，于是它每变一次，Vue 就要重新执行整个页面的渲染函数：
每个音轨的标签、每个片段的 `clipStyle` / 角色色、淡入淡出、波形……全都会重新算一遍，
再逐个节点做 diff。

`startMixPlayheadTicker()` 用 `requestAnimationFrame` 每帧更新 `playhead`（为了播放线
顺滑，不能只靠 `timeupdate` 的 ~4Hz），所以**播放时等于每帧重渲染整个编辑器**。
拖动播放头（`setPlayheadFromPointer`）和片段试听（`clipPreviewPosition`）同样是每帧触发。

### 1.2 波形是「一根柱子一个 `<i>`」

```html
<!-- 优化前 -->
<i v-for="(p, i) in waveformPeaks(clip)" :key="i" :style="waveBarStyle(p)"></i>
```

柱数 `waveformBins()` = 片段像素宽 / 2（32 ~ 4096）。20 个片段在默认缩放下就有
**7680 个柱子节点**；每次重渲染还要为每根柱子新建 `{height, opacity}` 对象。
播放线一动，这 7680 个节点全部参与 diff。

另外两处渲染期的小开销：

* `waveformKey()` 每次渲染对每个片段做两次 `toFixed` + `join`（拼缓存键）；
* 波形没加载好时 `fallbackWaveform()` 每次新建 32~4096 长度数组，引用不稳定，
  子组件/props 无法命中缓存。

### 1.3 指针事件逐事件渲染

拖片段、拖播放头都是 `pointermove` 里直接改数据。高回报率鼠标和高刷屏一帧能发
2~8 个事件，等于一帧渲染 2~8 次，浏览器只显示最后一帧，前面的全是白算。

### 1.4 撤销栈深拷贝波形缓存

`pushHistory()` 对每个历史点 `JSON.parse(JSON.stringify(project))`。工程里的
`waveform_cache` 是「片段 × 缩放档位」的峰值数组，可能几百 KB 到几 MB；
80 个历史点各存一份，内存很容易上到几百 MB。

## 2. 改动

### 2.1 波形改为「每片段一个 SVG」

新增 `web/src/components/editor/ClipWaveform.vue` + `web/src/utils/waveformPath.ts`：

* 整段峰值生成 1 条 `<path>`（接近静音的柱子单独一条 `path`，保留原来的 0.28 不透明度）；
* `viewBox="0 0 柱数*2 42"` + `preserveAspectRatio="none"`，柱宽 1、间距 1，
  缩放时由浏览器按 CSS 宽度拉伸，**不需要重新生成路径**；
* 柱子高度映射、居中方式与旧版一致（`min 2px`、垂直居中、父级 `opacity: .72`）。

节点数从「数百~数千」降到 1 个 SVG（最多 2 条 path），且与片段宽度、缩放级别无关。

> **注意（踩过的坑）：SVG 必须显式写死宽高。** `<svg>` 是替换元素，只给
> `position:absolute; inset:0` 而省略 `width/height` 时，浏览器会按 `viewBox`
> 的宽高比反推高度。柱数有 4096 上限，长片段（例如 3.5 分钟 @ zoom 64 ≈ 13771px）
> 的 `viewBox` 宽只有 8192，推算出的高度会是 70px 而不是 42px —— 波形被撑高、
> 上下溢出片段的 `overflow:hidden`，表现就是「波形不完整、贴着片段上下边缘被切掉」。
> 现在 svg 同时带 `width="100%" height="100%"` 属性和 CSS `width/height:100%`，
> `editor.timeline.test.ts` 会断言这两个属性，防止再次回退。

### 2.2 播放线脱离响应式渲染

* 模板里不再读 `playhead`，改为 `ref="playheadEl"` / `ref="playheadLabelEl"`；
* `syncPlayheadVisual()` 用 `transform: translate3d(x, 0, 0)` 和 `textContent` 直接写 DOM，
  并缓存上一次写入值，重复值不写；
* `watch([playhead, zoom], …, { flush: 'post' })` + `onUpdated()` 兜底：缩放、
  切工程导致节点重建时重新对齐；
* `.playhead` 从 `left` 改为 `transform`（只触发合成，不触发重排），并加 `will-change`；
* 时间码用 `font-variant-numeric: tabular-nums`，数字变化不再抖宽度；
* 片段试听播放线（`.clip-preview-playhead`）同样改为函数 ref + 命令式写 `left`，
  并把传给 MIDI 子编辑器的 `playhead` 用 `midiDialogOpen` 短路，避免试听时父组件按帧重渲染。

### 2.3 指针事件合并到帧

新增 `web/src/utils/frame.ts`（`createFrameTask`）：同一帧内多次调用只保留最后一次参数，
`flush()` 用于 `pointerup` 时补最后一帧，保证松手位置不丢。

* 拖片段：`onDragMove` → `applyDragMove`（每帧一次）；
* 拖播放头：`onTimelinePointerMove` → `setPlayheadFromPointer`（每帧一次）；
* `followPlayheadIntoView()` 增加 200ms 节流（真正需要滚动只在播放线快出屏时）。

### 2.4 渲染期缓存

* `waveformKey()` 用 `WeakMap<EditorClip, …>` 记住上一次的键，片段内容没变时零分配；
* `fallbackWaveform()` 按柱数缓存数组（上限 64 项），引用稳定，SVG path 不会反复重算；
* `roleById()` 的调用点没变，但 `waveformCacheForProject()` 从「片段 × 缓存条数」的
  `find` 改成先建 `clip_id|bins` 索引再 O(1) 命中。

### 2.5 撤销栈瘦身

* `snapshot({ withWaveformCache: false })`：撤销/重做栈里的历史点不再带 `waveform_cache`
  （用 `JSON.stringify` 的 replacer 跳过，不复制大数组）；
* 从栈里还原时 `restoreHistoryProject()` 把当前工程的波形缓存接回去，
  避免「撤销后保存」把后端已有缓存清空、让所有片段重新解码算峰值；
* 保存到后端（`saveProject`）仍然带完整缓存，行为不变。

## 3. 实测

基准脚本：`web/src/views/editor/__tests__/editor.perf.test.ts`
（jsdom + `@vue/test-utils`，4 音轨 × 5 片段 = 20 个片段，默认缩放 64）。

```bash
cd web
EDITOR_BENCH=1 npx vitest run src/views/editor/__tests__/editor.perf.test.ts
```

| 指标 | 优化前 | 优化后 |
| --- | --- | --- |
| 波形柱子节点 | 7680 | **0**（每片段 1 个 SVG） |
| 时间轴总节点 | 8310 | **670** |
| 播放线单次更新 | 83.55 ms | **1.70 ms** |
| 挂载 20 个片段 | 1114 ms | 535 ms |
| 拖拽 120 个指针事件 | 1871 ms（逐事件渲染 15.59 ms/次） | **53 ms**（每帧一次） |

说明：

* jsdom 没有布局和绘制，绝对数字比真实浏览器小，但**相对比例**能反映主线程开销；
  优化后播放线更新只剩一次 `transform` 写入（`1.70ms` 里还包含 `flushPromises` 的一次
  setTimeout），真实浏览器里基本落在合成线程。
* 拖拽的 53ms 里包含 jsdom 一次 rAF tick（~16ms），实际渲染开销约为优化前单次渲染的量级。

## 4. 验证

* `web/src/views/editor/__tests__/editor.timeline.test.ts`：锁定三条约束——每片段只有
  1 个波形 SVG（最多 2 条 path）；播放线更新只写 `transform`/`textContent`，**组件不重新渲染**
  （用 `translateUiText` 调用次数做渲染探针）；缩放后播放线像素位置仍正确。
* `web/src/utils/__tests__/waveformPath.test.ts`、`frame.test.ts`：路径几何、静音分组、
  rAF 合并/flush/cancel。
* `editor.shortcuts.test.ts` 追加：撤销/重做能恢复片段，且撤销不会丢掉 `waveform_cache`。
* `npm run type-check`、`npm run build` 通过；`npm run test:unit` 除仓库既有的 4 个失败用例外
  （`workflowTitle` 文件名清洗、`MidiEditorDialog` 鼓组 3 例，改动前同样失败）全部通过。

## 5. 取舍与后续

1. **MIDI 子编辑器打开时按帧传 prop**：`MidiEditorDialog` 的 `playhead` 是普通 number prop，
   试听仍会让父组件按帧渲染（受 prop 契约限制）。若后续觉得卡，可把它改成
   `Ref<number>` 或事件接口，让对话框自己订阅。
2. **后端会覆盖波形缓存**：`save_editor_project` 用前端传来的 `waveform_cache` 整体替换
   服务端缓存，而前端只在加载工程时拿到快照；用户缩放多次后再保存，服务端新算出的
   峰值会被旧快照覆盖，下次缩放又要重新解码。建议后端 `save()` 做一次 merge（并配套淘汰策略）。
3. **`waveform_cache` 仍会进入工程 JSON**：保存时完整序列化（撤销栈已剥离）。若缓存继续变大，
   可考虑单独接口、压缩或不随工程回传。
4. **片段数量极大时**：目前仍渲染全部片段，只有波形加载做了「可见优先 + 延迟」。若单个工程
   有几百个片段，下一步应按可视时间窗口做时间轴虚拟化。
