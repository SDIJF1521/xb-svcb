import { defineAsyncComponent, defineComponent, h } from 'vue'

/** 解析器加载期间先用纯文本顶住，避免回复区域闪空。 */
const MarkdownFallback = defineComponent({
  name: 'AiMarkdownFallback',
  props: {
    content: { type: String, default: '' },
  },
  setup(props) {
    return () =>
      h(
        'div',
        {
          class: 'ai-markdown ai-markdown-streaming',
          style: 'white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.55;',
        },
        props.content,
      )
  },
})

export const AiMarkdownAsync = defineAsyncComponent({
  loader: () => import('./AiMarkdown.vue'),
  loadingComponent: MarkdownFallback,
  delay: 0,
})
