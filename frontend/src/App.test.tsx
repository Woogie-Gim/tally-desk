import { render, screen } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import { App } from './App'

test('서버가 정상이면 버전을 표시한다', async () => {
  const fetchMock = vi.fn().mockResolvedValue(Response.json({ status: 'ok', version: '0.1.0' }))
  vi.stubGlobal('fetch', fetchMock)

  render(<App />)

  expect(await screen.findByText('서버 정상 (버전 0.1.0)')).toBeInTheDocument()
  expect(fetchMock).toHaveBeenCalledWith('/api/health', expect.anything())
})

test('서버가 오류를 반환하면 연결 실패를 표시한다', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(null, { status: 503 })))

  render(<App />)

  expect(await screen.findByText('서버에 연결할 수 없습니다')).toBeInTheDocument()
})

test('요청 자체가 실패해도 연결 실패를 표시한다', async () => {
  vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('network')))

  render(<App />)

  expect(await screen.findByText('서버에 연결할 수 없습니다')).toBeInTheDocument()
})
