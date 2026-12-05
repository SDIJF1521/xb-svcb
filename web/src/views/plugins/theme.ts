import { THEME_CSS_VARIABLES } from '@/stores/theme'

export const PLUGIN_THEME_VARIABLES = [
  ...THEME_CSS_VARIABLES.filter((name) => name !== '--xb-custom-bg-image'),
  '--xb-font',
]

export function readPluginThemeVariables(root: HTMLElement = document.documentElement): Record<string, string> {
  const styles = window.getComputedStyle(root)
  const variables: Record<string, string> = {}
  for (const name of PLUGIN_THEME_VARIABLES) {
    const value = styles.getPropertyValue(name).trim()
    if (value) variables[name] = value
  }
  return variables
}
