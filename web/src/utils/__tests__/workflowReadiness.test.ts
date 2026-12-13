import { describe, expect, it } from 'vitest'
import type { WorkflowGraph } from '@/api'
import {
  inputNodesMissingSource,
  isSourceNodeType,
  workflowHasSource,
  workflowInputNodes,
  workflowReady,
  workflowRunBlockedReason,
  workflowSaveNodes,
} from '@/utils/workflowReadiness'

function makeGraph(overrides: Partial<WorkflowGraph> = {}): WorkflowGraph {
  return {
    id: '',
    name: '测试工作流',
    updated_at: '',
    nodes: [
      { id: 'i', type: 'input', x: 0, y: 0, params: { source_path: '/music/song.wav' } },
      { id: 'c', type: 'convert', x: 0, y: 0, params: { model_id: 'mdl_a' } },
      { id: 'o', type: 'output', x: 0, y: 0, params: {} },
    ],
    edges: [
      { id: 'e1', from: { node: 'i', port: 'audio' }, to: { node: 'c', port: 'audio' } },
      { id: 'e2', from: { node: 'c', port: 'audio' }, to: { node: 'o', port: 'audio' } },
    ],
    ...overrides,
  }
}

describe('workflowReadiness', () => {
  it('runs once every input node has its own source file', () => {
    expect(workflowRunBlockedReason(makeGraph())).toBeNull()
    expect(workflowReady(makeGraph())).toBe(true)
  })

  it('supports several input nodes, each with its own file', () => {
    const graph = makeGraph()
    graph.nodes.unshift({
      id: 'i2',
      type: 'input',
      x: 0,
      y: 200,
      params: { source_path: '/music/instrumental.wav' },
    })
    expect(workflowInputNodes(graph).map((node) => node.id)).toEqual(['i2', 'i'])
    expect(inputNodesMissingSource(graph)).toHaveLength(0)
    expect(workflowRunBlockedReason(graph)).toBeNull()
  })

  it('blocks when an input node has no source file', () => {
    const graph = makeGraph({
      nodes: [
        { id: 'i', type: 'input', x: 0, y: 0, params: { source_path: '/music/song.wav' } },
        { id: 'i2', type: 'input', x: 0, y: 200, params: {} },
        { id: 'c', type: 'convert', x: 0, y: 0, params: { model_id: 'mdl_a' } },
        { id: 'o', type: 'output', x: 0, y: 0, params: {} },
      ],
    })
    expect(inputNodesMissingSource(graph).map((node) => node.id)).toEqual(['i2'])
    expect(workflowRunBlockedReason(graph)).toBe('有「输入音频」节点还没选择音频文件')
  })

  it('keeps the input node optional at the graph level', () => {
    expect(workflowHasSource(makeGraph())).toBe(true)
    expect(isSourceNodeType('input')).toBe(true)
    const withoutInput = makeGraph({
      nodes: [{ id: 'o', type: 'output', x: 0, y: 0, params: {} }],
      edges: [],
    })
    expect(workflowHasSource(withoutInput)).toBe(false)
    // 目前只有 input 是起点节点，所以图里没有 input 时仍然缺少起点。
    expect(workflowRunBlockedReason(withoutInput)).toBe(
      '工作流缺少起点节点：请添加「输入音频」节点',
    )
  })

  it('enforces exactly one save node', () => {
    const noSave = makeGraph({
      nodes: [
        { id: 'i', type: 'input', x: 0, y: 0, params: { source_path: '/music/song.wav' } },
      ],
      edges: [],
    })
    expect(workflowRunBlockedReason(noSave)).toBe('请添加「保存」节点')

    const twoSaves = makeGraph()
    twoSaves.nodes = [...twoSaves.nodes, { id: 'o2', type: 'output', x: 0, y: 0, params: {} }]
    expect(workflowSaveNodes(twoSaves)).toHaveLength(2)
    expect(workflowRunBlockedReason(twoSaves)).toBe('一个工作流只能有一个「保存」节点')
  })

  it('requires a track connected to the save node and a model on convert nodes', () => {
    const danglingSave = makeGraph({ edges: [] })
    expect(workflowRunBlockedReason(danglingSave)).toBe('请把音轨接入「保存」节点')

    const missingModel = makeGraph()
    missingModel.nodes = missingModel.nodes.map((node) =>
      node.id === 'c' ? { ...node, params: { model_id: '  ' } } : node,
    )
    expect(workflowRunBlockedReason(missingModel)).toBe('有「歌声转换」节点还没选择模型')
  })

  it('requires a plugin on VST3 nodes', () => {
    const graph = makeGraph({
      nodes: [
        { id: 'i', type: 'input', x: 0, y: 0, params: { source_path: '/music/song.wav' } },
        { id: 'v', type: 'vst3', x: 0, y: 0, params: { path: '' } },
        { id: 'o', type: 'output', x: 0, y: 0, params: {} },
      ],
      edges: [
        { id: 'e1', from: { node: 'i', port: 'audio' }, to: { node: 'v', port: 'audio' } },
        { id: 'e2', from: { node: 'v', port: 'audio' }, to: { node: 'o', port: 'audio' } },
      ],
    })
    expect(workflowRunBlockedReason(graph)).toBe('有「VST3 插件」节点还没选择插件')
    graph.nodes[1]!.params = { path: '/VST3/Pro-Q 4.vst3', parameters: { 0: 0.5 } }
    expect(workflowRunBlockedReason(graph)).toBeNull()
  })

  it('reports an empty canvas before anything else', () => {
    expect(workflowRunBlockedReason(makeGraph({ nodes: [], edges: [] }))).toBe(
      '工作流还没有任何节点',
    )
  })
})
