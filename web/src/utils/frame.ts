/**
 * 把高频回调（pointermove / scroll / resize）合并成「每帧最多执行一次」。
 *
 * 指针事件在高回报率鼠标或高刷新率屏幕上可以到 120~1000Hz，而浏览器一帧只
 * 需要（也只能）呈现一个位置。逐事件执行会让 Vue 每次事件都跑一遍组件更新，
 * 主线程被无谓地占满；合并到 `requestAnimationFrame` 后，一帧只更新一次，
 * 松手时用 `flush()` 补上最后一帧，保证最终状态不丢。
 */
export interface FrameTask<Args extends unknown[]> {
  /** 记录最新参数；同一帧内多次调用只保留最后一次。 */
  schedule(...args: Args): void
  /** 立即执行尚未执行的回调（例如 pointerup 结束时）。 */
  flush(): void
  /** 丢弃尚未执行的回调。 */
  cancel(): void
  /** 是否有等待执行的回调。 */
  readonly pending: boolean
}

type FrameScheduler = (callback: FrameRequestCallback) => number
type FrameCanceller = (handle: number) => void

export function createFrameTask<Args extends unknown[]>(
  callback: (...args: Args) => void,
  scheduleFrame: FrameScheduler = requestAnimationFrame,
  cancelFrame: FrameCanceller = cancelAnimationFrame,
): FrameTask<Args> {
  let handle = 0
  let latest: Args | null = null

  const run = () => {
    handle = 0
    const args = latest
    latest = null
    if (args) callback(...args)
  }

  return {
    schedule(...args: Args) {
      latest = args
      if (handle) return
      handle = scheduleFrame(() => run())
    },
    flush() {
      if (!handle) return
      cancelFrame(handle)
      run()
    },
    cancel() {
      if (handle) cancelFrame(handle)
      handle = 0
      latest = null
    },
    get pending() {
      return handle !== 0
    },
  }
}
