import { act, renderHook } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import { usePolling } from './useResource'

it('waits for a pending request to finish before scheduling another poll', () => {
  vi.useFakeTimers()
  const reload = vi.fn()
  try {
    const { rerender, unmount } = renderHook(({ loading }) => usePolling(true, reload, loading), {
      initialProps: { loading: true },
    })
    act(() => { vi.advanceTimersByTime(5000) })
    expect(reload).not.toHaveBeenCalled()
    rerender({ loading: false })
    act(() => { vi.advanceTimersByTime(1800) })
    expect(reload).toHaveBeenCalledTimes(1)
    rerender({ loading: true })
    act(() => { vi.advanceTimersByTime(5000) })
    expect(reload).toHaveBeenCalledTimes(1)
    unmount()
  } finally {
    vi.useRealTimers()
  }
})
