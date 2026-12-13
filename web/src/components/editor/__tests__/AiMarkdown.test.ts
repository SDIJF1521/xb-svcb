import { describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'

import AiMarkdown from '../AiMarkdown.vue'

describe('AiMarkdown', () => {
  it('renders the safe markdown subset used by AI replies', async () => {
    const wrapper = mount(AiMarkdown, {
      props: {
        content: '## 处理结果\n\n- **降噪**\n- `Pro-Q 4`\n\n```js\nconsole.log(1)\n```',
      },
    })
    await flushPromises()
    const html = wrapper.html()
    expect(html).toContain('<h2>处理结果</h2>')
    expect(html).toContain('<strong>降噪</strong>')
    expect(html).toContain('<code>Pro-Q 4</code>')
    expect(html).toContain('<pre><code class="language-js">')
  })

  it('renders tables and code blocks', async () => {
    const wrapper = mount(AiMarkdown, {
      props: {
        content: '| 对象 | 响度 |\n| --- | --- |\n| BGM | -10.1 LUFS |',
      },
    })
    await flushPromises()
    const html = wrapper.html()
    expect(html).toContain('<table>')
    expect(html).toContain('<th>对象</th>')
    expect(html).toContain('<td>BGM</td>')
  })

  it('does not execute raw HTML or unsafe links', async () => {
    const wrapper = mount(AiMarkdown, {
      props: {
        content: '<script>alert(1)</script>\n\n[bad](javascript:alert(1))',
      },
    })
    await flushPromises()
    const html = wrapper.html()
    expect(html).not.toContain('<script>')
    expect(html).not.toContain('href="javascript:')
  })

  it('uses plain text while streaming and markdown after completion', async () => {
    const wrapper = mount(AiMarkdown, {
      props: { content: '**粗体**', streaming: true },
    })
    expect(wrapper.text()).toContain('**粗体**')
    expect(wrapper.find('strong').exists()).toBe(false)

    await wrapper.setProps({ streaming: false })
    await flushPromises()
    expect(wrapper.find('strong').text()).toBe('粗体')
  })
})
