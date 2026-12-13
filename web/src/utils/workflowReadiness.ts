/**
 * 自定义工作流：运行前的就绪判定（纯函数，便于单测）。
 *
 * 与后端 `domain/workflow_graph.py` 保持一致的结构约定：
 *
 * 1. **保存节点唯一**：一个工作流只能有且仅有一个 `output`；多路成品通过多条连线
 *    接入同一个保存节点来表达，不再并列多个保存节点。
 * 2. **起点节点**：「输入音频」节点可以有多个（人声 / 伴奏分开给、男女声各一段），
 *    每个节点自带源文件（画布在节点里选，不再有任务级的全局选歌），所以每个输入
 *    节点都必须选过文件才能运行。未来接入 SVS（歌词 / 乐谱 → 人声）等生成式模型后，
 *    把它加进 `WORKFLOW_SOURCE_TYPES` 即可，判定逻辑不用改。
 */

import type { WorkflowGraph, WorkflowNode, WorkflowNodeType } from '@/api'

/** 不需要上游音频就能产出音轨的节点类型（与后端 SOURCE_NODE_TYPES 对应）。 */
export const WORKFLOW_SOURCE_TYPES: readonly WorkflowNodeType[] = ['input']

/** 画布里的节点是否属于起点节点。 */
export function isSourceNodeType(type: WorkflowNodeType | string): boolean {
  return (WORKFLOW_SOURCE_TYPES as readonly string[]).includes(String(type || ''))
}

/** 工作流是否含起点节点（当前即「输入音频」）。 */
export function workflowHasSource(graph: Pick<WorkflowGraph, 'nodes'>): boolean {
  return (graph.nodes || []).some((node) => isSourceNodeType(node.type))
}

/** 工作流里的「输入音频」节点。 */
export function workflowInputNodes(graph: Pick<WorkflowGraph, 'nodes'>): WorkflowNode[] {
  return (graph.nodes || []).filter((node) => node.type === 'input')
}

/** 还没选源文件的「输入音频」节点。 */
export function inputNodesMissingSource(graph: Pick<WorkflowGraph, 'nodes'>): WorkflowNode[] {
  return workflowInputNodes(graph).filter(
    (node) => !String((node.params as { source_path?: string })?.source_path || '').trim(),
  )
}

/** 工作流里的保存节点列表（正常为 0 或 1 个）。 */
export function workflowSaveNodes(graph: Pick<WorkflowGraph, 'nodes'>) {
  return (graph.nodes || []).filter((node) => node.type === 'output')
}

/**
 * 运行前还差什么；可以运行时返回 `null`。
 *
 * 返回中文原文，渲染层再用 `translateUiText` 翻译，和项目其余文案一致。
 */
export function workflowRunBlockedReason(graph: WorkflowGraph): string | null {
  const nodes = graph.nodes || []
  const edges = graph.edges || []
  if (!nodes.length) return '工作流还没有任何节点'
  if (!workflowHasSource(graph)) return '工作流缺少起点节点：请添加「输入音频」节点'
  if (inputNodesMissingSource(graph).length) return '有「输入音频」节点还没选择音频文件'

  const saveNodes = workflowSaveNodes(graph)
  if (saveNodes.length === 0) return '请添加「保存」节点'
  if (saveNodes.length > 1) return '一个工作流只能有一个「保存」节点'

  const saveNode = saveNodes[0]!
  if (!edges.some((edge) => edge.to.node === saveNode.id)) {
    return '请把音轨接入「保存」节点'
  }
  const convertMissingModel = nodes.some(
    (node) =>
      node.type === 'convert' && !String((node.params as { model_id?: string })?.model_id || '').trim(),
  )
  if (convertMissingModel) return '有「歌声转换」节点还没选择模型'
  // VST3 节点必须选好插件，否则渲染时无从加载。
  const vst3MissingPlugin = nodes.some(
    (node) =>
      node.type === 'vst3' &&
      !String(
        (node.params as { path?: string; plugin_path?: string })?.path ||
          (node.params as { plugin_path?: string })?.plugin_path ||
          '',
      ).trim(),
  )
  if (vst3MissingPlugin) return '有「VST3 插件」节点还没选择插件'
  return null
}

/** 工作流是否可以直接运行。 */
export function workflowReady(graph: WorkflowGraph): boolean {
  return workflowRunBlockedReason(graph) === null
}
