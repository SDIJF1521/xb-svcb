import { describe, expect, it } from 'vitest'

import { readPluginThemeVariables } from '../theme'

describe('plugin theme variables', () => {
  it('shares the current palette without exposing custom background media', () => {
    document.documentElement.style.setProperty('--xb-primary', '  #123456  ')
    document.documentElement.style.setProperty('--xb-custom-bg-image', 'url("data:image/png;base64,secret")')
    document.documentElement.style.setProperty('--xb-font', '"Microsoft YaHei"')

    const variables = readPluginThemeVariables()

    expect(variables['--xb-primary']).toBe('#123456')
    expect(variables['--xb-font']).toBe('"Microsoft YaHei"')
    expect(variables).not.toHaveProperty('--xb-custom-bg-image')
  })
})
