import assert from 'node:assert/strict'
import { mkdtemp, mkdir, readFile, rm, writeFile } from 'node:fs/promises'
import { join } from 'node:path'
import { tmpdir } from 'node:os'
import test from 'node:test'

import { packPlugin, plugin, validateManifest, validatePluginDirectory } from '../index.mjs'

async function zipEntryNames(path) {
  const data = await readFile(path)
  let end = -1
  for (let index = data.length - 22; index >= Math.max(0, data.length - 65557); index -= 1) {
    if (data.readUInt32LE(index) === 0x06054b50) { end = index; break }
  }
  assert.notEqual(end, -1, 'ZIP end record exists')
  const count = data.readUInt16LE(end + 10)
  let offset = data.readUInt32LE(end + 16)
  const names = []
  for (let index = 0; index < count; index += 1) {
    assert.equal(data.readUInt32LE(offset), 0x02014b50)
    const size = 46 + data.readUInt16LE(offset + 28) + data.readUInt16LE(offset + 30) + data.readUInt16LE(offset + 32)
    names.push(data.toString('utf8', offset + 46, offset + 46 + data.readUInt16LE(offset + 28)))
    offset += size
  }
  return names
}

test('validator rejects Python actions on frontend-only plugins', () => {
  const definition = plugin('com.example.frontend', 'Frontend')
    .pythonAction('run', 'Run', 'run')

  const result = validateManifest(definition)
  assert.equal(result.ok, false)
  assert.match(result.errors.join('\n'), /Python 动作只能用于/)
})

test('validator rejects absolute Python and frontend entries', () => {
  const pythonResult = validateManifest(
    plugin('com.example.python', 'Python').python('C:/outside.py'),
  )
  const frontendResult = validateManifest(
    plugin('com.example.frontend', 'Frontend').frontend('\\outside\\index.html'),
  )

  assert.equal(pythonResult.ok, false)
  assert.equal(frontendResult.ok, false)
})

test('validator rejects ambiguous relative runtime paths', () => {
  const result = validateManifest(
    plugin('com.example.paths', 'Paths')
      .hybrid('backend\\.\\plugin.py', { requirements: 'deps//requirements.txt' })
      .frontendEntry('dist/./index.html'),
  )

  assert.equal(result.ok, false)
  assert.match(result.errors.join('\n'), /Python 插件必须提供/)
  assert.match(result.errors.join('\n'), /python\.requirements/)
  assert.match(result.errors.join('\n'), /frontend\.entry/)
})

test('directory validator catches missing runtime files before packaging', async () => {
  const directory = await mkdtemp(join(tmpdir(), 'xb-sdk-test-'))
  try {
    const manifest = plugin('com.example.hybrid', 'Hybrid')
      .hybrid('plugin.py', { requirements: 'requirements.txt', vendor: 'deps/vendor' })
      .frontendEntry('dist/frontend/index.html')
      .build()
    await writeFile(join(directory, 'xb-svcb-plugin.json'), JSON.stringify(manifest), 'utf8')

    const result = await validatePluginDirectory(directory)
    assert.equal(result.ok, false)
    assert.match(result.errors.join('\n'), /Python 入口不存在/)
    assert.match(result.errors.join('\n'), /requirements 文件不存在/)
    assert.match(result.errors.join('\n'), /前端入口不存在/)
    assert.doesNotMatch(result.errors.join('\n'), /vendor 不存在/)
  } finally {
    await rm(directory, { recursive: true, force: true })
  }
})

test('directory validator rejects frontend builds with relative script assets', async () => {
  const directory = await mkdtemp(join(tmpdir(), 'xb-sdk-test-'))
  try {
    const manifest = plugin('com.example.hybrid', 'Hybrid')
      .hybrid('plugin.py')
      .frontendEntry('dist/frontend/index.html')
      .build()
    await mkdir(join(directory, 'dist/frontend'), { recursive: true })
    await writeFile(join(directory, 'plugin.py'), 'pass\n', 'utf8')
    await writeFile(
      join(directory, 'dist/frontend/index.html'),
      '<script type="module" src="./assets/index.js"></script>',
      'utf8',
    )
    await writeFile(join(directory, 'xb-svcb-plugin.json'), JSON.stringify(manifest), 'utf8')

    const result = await validatePluginDirectory(directory)
    assert.equal(result.ok, false)
    assert.match(result.errors.join('\n'), /vite-plugin-singlefile/)
  } finally {
    await rm(directory, { recursive: true, force: true })
  }
})

test('directory validator rejects relative CSS asset URLs', async () => {
  const directory = await mkdtemp(join(tmpdir(), 'xb-sdk-test-'))
  try {
    const manifest = plugin('com.example.styles', 'Styles')
      .frontend('index.html')
      .build()
    await writeFile(join(directory, 'index.html'), '<style>body{background:url("./background.png")}</style>', 'utf8')
    await writeFile(join(directory, 'xb-svcb-plugin.json'), JSON.stringify(manifest), 'utf8')

    const result = await validatePluginDirectory(directory)
    assert.equal(result.ok, false)
    assert.match(result.errors.join('\n'), /\.\/background\.png/)
  } finally {
    await rm(directory, { recursive: true, force: true })
  }
})

test('Python plugins default to host-managed isolated environments', () => {
  const definition = plugin('com.example.isolated', 'Isolated').python('plugin.py')
  assert.equal(definition.build().python.environment, 'isolated')

  const legacy = plugin('com.example.legacy', 'Legacy').python('plugin.py', { vendor: 'deps/vendor' })
  assert.equal(legacy.build().python.environment, 'bundled')
  const explicit = plugin('com.example.explicit', 'Explicit').python('plugin.py', {
    environment: 'isolated',
    vendor: 'deps/vendor',
  })
  assert.equal(explicit.build().python.environment, 'isolated')

  const invalid = validateManifest(
    plugin('com.example.shared', 'Shared').python('plugin.py', { environment: 'shared' }),
  )
  assert.equal(invalid.ok, false)
  assert.match(invalid.errors.join('\n'), /isolated 或 bundled/)
})

test('directory validator rejects attempts to replace the host Python SDK', async () => {
  const directory = await mkdtemp(join(tmpdir(), 'xb-sdk-test-'))
  try {
    const manifest = plugin('com.example.sdk-dependency', 'SDK dependency')
      .python('plugin.py', { requirements: 'requirements.txt' })
      .build()
    await writeFile(join(directory, 'plugin.py'), 'pass\n', 'utf8')
    await writeFile(join(directory, 'requirements.txt'), 'xb-svcb-plugin-sdk==0.1.0\n', 'utf8')
    await writeFile(join(directory, 'xb-svcb-plugin.json'), JSON.stringify(manifest), 'utf8')

    const result = await validatePluginDirectory(directory)
    assert.equal(result.ok, false)
    assert.match(result.errors.join('\n'), /SDK 由宿主提供/)
  } finally {
    await rm(directory, { recursive: true, force: true })
  }
})

test('isolated packaging keeps requirements but neither installs nor bundles vendor dependencies', async () => {
  const directory = await mkdtemp(join(tmpdir(), 'xb-sdk-test-'))
  try {
    const manifest = plugin('com.example.managed-pack', 'Managed pack')
      .python('plugin.py', { requirements: 'requirements.txt' })
      .build()
    await mkdir(join(directory, 'vendor'), { recursive: true })
    await writeFile(join(directory, 'plugin.py'), 'pass\n', 'utf8')
    await writeFile(join(directory, 'requirements.txt'), 'not-downloaded-during-pack==1.0.0\n', 'utf8')
    await writeFile(join(directory, 'vendor', 'legacy.py'), 'VALUE = "legacy"\n', 'utf8')
    await writeFile(join(directory, 'xb-svcb-plugin.json'), JSON.stringify(manifest), 'utf8')

    const output = await packPlugin(directory, `${directory} package.xbplugin`)
    const entries = await zipEntryNames(output)
    assert.ok(entries.includes('plugin.py'))
    assert.ok(entries.includes('requirements.txt'))
    assert.ok(entries.includes('xb-svcb-plugin.json'))
    assert.equal(entries.some(name => name.startsWith('vendor/')), false, entries.join(', '))
  } finally {
    await rm(directory, { recursive: true, force: true })
    await rm(`${directory} package.xbplugin`, { force: true })
  }
})

test('legacy packaging preserves an implicit default vendor directory', async () => {
  const directory = await mkdtemp(join(tmpdir(), 'xb-sdk-test-'))
  try {
    const manifest = plugin('com.example.legacy-pack', 'Legacy pack')
      .python('plugin.py')
      .build()
    delete manifest.python.environment
    await mkdir(join(directory, 'vendor'), { recursive: true })
    await writeFile(join(directory, 'plugin.py'), 'pass\n', 'utf8')
    await writeFile(join(directory, 'vendor', 'legacy.py'), 'VALUE = "legacy"\n', 'utf8')
    await writeFile(join(directory, 'xb-svcb-plugin.json'), JSON.stringify(manifest), 'utf8')

    const output = await packPlugin(directory)
    const entries = await zipEntryNames(output)
    assert.ok(entries.includes('plugin.py'))
    assert.ok(entries.includes('vendor/legacy.py'))
  } finally {
    await rm(directory, { recursive: true, force: true })
    await rm(`${directory}.xbplugin`, { force: true })
  }
})

test('client completes a host request and enforces timeouts', async () => {
  let listener
  const parent = {
    postMessage(message) {
      if (message.method === 'slow') return
      queueMicrotask(() => listener({
        source: parent,
        data: {
          channel: 'xb-svcb-plugin',
          type: 'response',
          token: 'test-token',
          id: message.id,
          ok: true,
          result: { plugin: { id: 'com.example.frontend' } },
        },
      }))
    },
  }

  globalThis.parent = parent
  globalThis.__XB_SVCB_PLUGIN__ = { token: 'test-token' }
  globalThis.addEventListener = (type, callback) => {
    if (type === 'message') listener = callback
  }

  const { host, isHosted, request } = await import(`../client.mjs?test=${Date.now()}`)
  assert.equal(isHosted(), true)
  assert.deepEqual(await request('getContext'), { plugin: { id: 'com.example.frontend' } })
  let theme
  const stopTheme = host.onThemeChange(snapshot => { theme = snapshot })
  listener({
    source: parent,
    data: {
      channel: 'xb-svcb-plugin',
      type: 'event',
      token: 'test-token',
      name: 'themeChanged',
      payload: { name: 'brand', variables: { '--xb-primary': '#ff4faf' } },
    },
  })
  assert.deepEqual(theme, { name: 'brand', variables: { '--xb-primary': '#ff4faf' } })
  stopTheme()
  listener({
    source: parent,
    data: {
      channel: 'xb-svcb-plugin',
      type: 'event',
      token: 'test-token',
      name: 'themeChanged',
      payload: { name: 'anime', variables: {} },
    },
  })
  assert.equal(theme.name, 'brand')
  await assert.rejects(request('slow', {}, { timeoutMs: 5 }), /调用超时/)

  delete globalThis.parent
  delete globalThis.__XB_SVCB_PLUGIN__
  delete globalThis.addEventListener
})

test('Vue composable exposes reactive host state without requiring a component wrapper', async () => {
  const { usePluginHost } = await import('../vue.mjs')
  const pluginHost = usePluginHost({ loadContext: false })

  assert.equal(pluginHost.hosted.value, false)
  assert.equal(pluginHost.loading.value, false)
  assert.equal(pluginHost.context.value, null)
  assert.equal(typeof pluginHost.runAction, 'function')
  assert.equal(typeof pluginHost.createWork, 'function')
  assert.equal(typeof pluginHost.getStorage, 'function')
  assert.equal(typeof pluginHost.togglePluginFullscreen, 'function')
  assert.equal(typeof pluginHost.openYaohuPlayer, 'function')
})
