import { describe, expect, it, vi } from 'vitest'
import { createFrameTask } from '../frame'

/** 可控的 rAF 桩：手动推进帧，避免测试依赖真实刷新率。 */
function makeFrameDriver() {
  let nextHandle = 1
  const callbacks = new Map<number, FrameRequestCallback>()
  const request = vi.fn((callback: FrameRequestCallback) => {
    const handle = nextHandle
    nextHandle += 1
    callbacks.set(handle, callback)
    return handle
  })
  const cancel = vi.fn((handle: number) => {
    callbacks.delete(handle)
  })
  const tick = () => {
    const pending = [...callbacks.entries()]
    callbacks.clear()
    pending.forEach(([, callback]) => callback(0))
  }
  return { request, cancel, tick, pending: () => callbacks.size }
}

describe('createFrameTask', () => {
  it('同一帧内多次 schedule 只执行最后一次参数', () => {
    const driver = makeFrameDriver()
    const run = vi.fn()
    const task = createFrameTask(run, driver.request, driver.cancel)

    task.schedule(1)
    task.schedule(2)
    task.schedule(3)
    expect(run).not.toHaveBeenCalled()
    expect(driver.request).toHaveBeenCalledTimes(1)

    driver.tick()
    expect(run).toHaveBeenCalledTimes(1)
    expect(run).toHaveBeenCalledWith(3)
  })

  it('执行完可以继续调度下一帧', () => {
    const driver = makeFrameDriver()
    const run = vi.fn()
    const task = createFrameTask(run, driver.request, driver.cancel)

    task.schedule('a')
    driver.tick()
    task.schedule('b')
    driver.tick()
    expect(run.mock.calls).toEqual([['a'], ['b']])
  })

  it('flush 立即执行挂起的回调，且取消已排队的帧', () => {
    const driver = makeFrameDriver()
    const run = vi.fn()
    const task = createFrameTask(run, driver.request, driver.cancel)

    task.schedule('last')
    expect(task.pending).toBe(true)
    task.flush()
    expect(run).toHaveBeenCalledWith('last')
    expect(driver.cancel).toHaveBeenCalledTimes(1)
    expect(task.pending).toBe(false)

    driver.tick()
    expect(run).toHaveBeenCalledTimes(1)
  })

  it('没有挂起回调时 flush 是空操作', () => {
    const driver = makeFrameDriver()
    const run = vi.fn()
    const task = createFrameTask(run, driver.request, driver.cancel)
    task.flush()
    expect(run).not.toHaveBeenCalled()
    expect(driver.cancel).not.toHaveBeenCalled()
  })

  it('cancel 丢弃挂起的回调', () => {
    const driver = makeFrameDriver()
    const run = vi.fn()
    const task = createFrameTask(run, driver.request, driver.cancel)

    task.schedule('x')
    task.cancel()
    expect(task.pending).toBe(false)
    driver.tick()
    expect(run).not.toHaveBeenCalled()
  })
})
