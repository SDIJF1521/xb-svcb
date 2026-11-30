<template>
  <div v-if="streaming" class="ai-markdown ai-markdown-streaming is-streaming">{{ content }}</div>
  <div v-else class="ai-markdown" v-html="html" />
</template>

<script setup lang="ts">
import { computed } from 'vue'
import MarkdownIt from 'markdown-it'

const props = withDefaults(
  defineProps<{
    content: string
    streaming?: boolean
  }>(),
  { streaming: false },
)

// html:false 会转义原始 HTML；图片禁用，链接只允许 http(s)/mailto。
const md = new MarkdownIt({
  html: false,
  linkify: true,
  breaks: true,
  typographer: false,
})
md.disable('image')
const defaultLinkOpen = md.renderer.rules.link_open
md.renderer.rules.link_open = (tokens, index, options, env, self) => {
  const token = tokens[index]
  const href = token?.attrGet('href') || ''
  if (token && /^(https?:|mailto:)/i.test(href)) {
    token.attrSet('target', '_blank')
    token.attrSet('rel', 'noopener noreferrer')
  }
  if (defaultLinkOpen) return defaultLinkOpen(tokens, index, options, env, self)
  return self.renderToken(tokens, index, options)
}

const cache = new Map<string, string>()
const CACHE_LIMIT = 120

const html = computed(() => {
  if (props.streaming || !props.content) return ''
  const cached = cache.get(props.content)
  if (cached !== undefined) return cached
  const rendered = md.render(props.content)
  cache.set(props.content, rendered)
  if (cache.size > CACHE_LIMIT) {
    const oldest = cache.keys().next().value
    if (oldest !== undefined) cache.delete(oldest)
  }
  return rendered
})
</script>

<style scoped>
.ai-markdown {
  min-width: 0;
  overflow-wrap: anywhere;
  line-height: 1.55;
}
.ai-markdown-streaming {
  white-space: pre-wrap;
}
.ai-markdown.is-streaming::after {
  content: '▍';
  margin-left: 1px;
  color: var(--xb-primary);
  animation: ai-caret-blink 0.9s steps(2, start) infinite;
}
.ai-markdown :deep(> :first-child) {
  margin-top: 0;
}
.ai-markdown :deep(> :last-child) {
  margin-bottom: 0;
}
.ai-markdown :deep(p) {
  margin: 0 0 8px;
}
.ai-markdown :deep(h1),
.ai-markdown :deep(h2),
.ai-markdown :deep(h3),
.ai-markdown :deep(h4) {
  margin: 10px 0 6px;
  color: var(--xb-text);
  line-height: 1.3;
}
.ai-markdown :deep(h1) { font-size: 16px; }
.ai-markdown :deep(h2) { font-size: 15px; }
.ai-markdown :deep(h3) { font-size: 14px; }
.ai-markdown :deep(h4) { font-size: 13px; }
.ai-markdown :deep(ul),
.ai-markdown :deep(ol) {
  margin: 4px 0 8px;
  padding-left: 20px;
}
.ai-markdown :deep(li) {
  margin: 2px 0;
}
.ai-markdown :deep(li > p) {
  margin: 0;
}
.ai-markdown :deep(code) {
  padding: 1px 4px;
  border: 1px solid var(--xb-border);
  border-radius: 4px;
  background: rgba(var(--xb-fill-rgb), 0.06);
  font-family: ui-monospace, 'SFMono-Regular', Menlo, monospace;
  font-size: 0.88em;
}
.ai-markdown :deep(pre) {
  max-width: 100%;
  margin: 6px 0 8px;
  padding: 8px 10px;
  overflow-x: auto;
  border: 1px solid var(--xb-border);
  border-radius: 7px;
  background: rgba(var(--xb-fill-rgb), 0.05);
  scrollbar-width: thin;
}
.ai-markdown :deep(pre code) {
  padding: 0;
  border: 0;
  background: transparent;
  font-size: 10.5px;
  line-height: 1.5;
}
.ai-markdown :deep(blockquote) {
  margin: 6px 0;
  padding: 2px 0 2px 10px;
  border-left: 2px solid var(--xb-primary);
  color: var(--xb-muted);
}
.ai-markdown :deep(a) {
  color: var(--xb-primary);
  text-decoration: underline;
  text-underline-offset: 2px;
}
.ai-markdown :deep(hr) {
  margin: 10px 0;
  border: 0;
  border-top: 1px solid var(--xb-border);
}
.ai-markdown :deep(table) {
  display: block;
  max-width: 100%;
  margin: 6px 0;
  overflow-x: auto;
  border-collapse: collapse;
  font-size: 10.5px;
}
.ai-markdown :deep(th),
.ai-markdown :deep(td) {
  padding: 4px 7px;
  border: 1px solid var(--xb-border);
  text-align: left;
}
.ai-markdown :deep(th) {
  background: rgba(var(--xb-fill-rgb), 0.055);
}
@keyframes ai-caret-blink {
  0%, 45% { opacity: 1; }
  46%, 100% { opacity: 0; }
}
@media (prefers-reduced-motion: reduce) {
  .ai-markdown.is-streaming::after {
    animation: none;
  }
}
</style>
