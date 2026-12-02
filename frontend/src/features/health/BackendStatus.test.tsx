import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { BackendStatus } from './BackendStatus'
import { HealthProvider } from './HealthProvider'

afterEach(cleanup)

it('shows loading, handles a failed health check and connects after retry', async () => {
  const fetch = vi.fn()
    .mockRejectedValueOnce(new TypeError('Failed to fetch'))
    .mockResolvedValueOnce(Response.json({ status: 'ok', service: 'nexusrag-api', version: '0.1.0' }))
  vi.stubGlobal('fetch', fetch)

  render(<HealthProvider><BackendStatus /></HealthProvider>)
  const status = within(screen.getByRole('status'))
  expect(status.getByText('Checking backend…')).toBeTruthy()
  expect(screen.getByRole<HTMLButtonElement>('button', { name: 'Check again' }).disabled).toBe(true)

  await status.findByText('Connection failed')
  fireEvent.click(screen.getByRole('button', { name: 'Retry' }))

  await status.findByText('Connected')
  expect(status.getByText('nexusrag-api · v0.1.0')).toBeTruthy()
  expect(fetch).toHaveBeenCalledTimes(2)
})
