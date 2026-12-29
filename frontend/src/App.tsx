import { useEffect, useState } from 'react'
import { fetchHealth } from './api/health'

type ServerState = { kind: 'checking' } | { kind: 'ok'; version: string } | { kind: 'error' }

function serverMessage(state: ServerState): string {
  switch (state.kind) {
    case 'checking':
      return '서버 상태 확인 중'
    case 'ok':
      return `서버 정상 (버전 ${state.version})`
    case 'error':
      return '서버에 연결할 수 없습니다'
  }
}

export function App() {
  const [server, setServer] = useState<ServerState>({ kind: 'checking' })

  useEffect(() => {
    const controller = new AbortController()
    fetchHealth(controller.signal)
      .then(({ version }) => setServer({ kind: 'ok', version }))
      .catch(() => {
        // 화면을 떠나며 취소된 요청은 오류로 표시하지 않음
        if (!controller.signal.aborted) setServer({ kind: 'error' })
      })
    return () => controller.abort()
  }, [])

  return (
    <main>
      <h1>TallyDesk</h1>
      <p>엑셀, CSV, 구글시트 두 개를 비교해 변경, 누락, 금액 차이를 찾습니다.</p>
      <p role="status">{serverMessage(server)}</p>
    </main>
  )
}
