<template>
  <svg
    class="clip-waveform"
    width="100%"
    height="100%"
    :viewBox="viewBox"
    preserveAspectRatio="none"
    aria-hidden="true"
    focusable="false"
  >
    <path v-if="paths.bars" class="clip-waveform-bars" :d="paths.bars" />
    <path v-if="paths.faint" class="clip-waveform-bars faint" :d="paths.faint" />
  </svg>
</template>

<script setup lang="ts">
// 片段波形：整段峰值压成 1~2 条 path，避免「一根柱子一个 <i>」带来的数千个节点。
import { computed } from 'vue'
import { buildWaveformPaths, waveformViewBox } from '@/utils/waveformPath'

const props = defineProps<{
  peaks: number[]
}>()

const viewBox = computed(() => waveformViewBox(props.peaks))
const paths = computed(() => buildWaveformPaths(props.peaks))
</script>

<style scoped>
/*
 * 必须显式写死宽高（同时给 svg 加 width/height="100%" 属性）。
 * SVG 是替换元素：只写 inset 时浏览器会按 viewBox 宽高比推高度，
 * 而 viewBox 宽度 = 柱数 × 2（柱数上限 4096），长片段会被推得比 42px 高很多，
 * 波形就会上下溢出、被片段裁掉，看起来「波形不完整」。
 */
.clip-waveform {
  position: absolute;
  inset: 0;
  display: block;
  width: 100%;
  height: 100%;
  fill: currentColor;
  pointer-events: none;
}

.clip-waveform-bars {
  fill: currentColor;
}

.clip-waveform-bars.faint {
  opacity: 0.28;
}
</style>
