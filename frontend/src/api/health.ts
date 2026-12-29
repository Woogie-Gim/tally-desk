export interface Health {
  status: 'ok'
  version: string
}

export async function fetchHealth(signal?: AbortSignal): Promise<Health> {
  const response = await fetch('/api/health', { signal })
  if (!response.ok) {
    throw new Error(`상태 확인 실패: ${response.status}`)
  }
  return (await response.json()) as Health
}
