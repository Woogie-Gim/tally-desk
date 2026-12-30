import type {
  ErrorBody,
  Mode,
  Preview,
  ResultInfo,
  Settings,
  SourceInfo,
  TableRef,
  Template,
} from './types'

/** 원인과 해결 방법을 함께 담은 오류 */
export class ApiError extends Error {
  readonly code: string
  readonly solution: string

  constructor({ code, message, solution }: ErrorBody) {
    super(message)
    this.code = code
    this.solution = solution
  }
}

const UNREACHABLE: ErrorBody = {
  code: 'unreachable',
  message: '서버에 연결할 수 없습니다.',
  solution: '인터넷 연결을 확인하고 잠시 뒤 다시 시도해 주세요.',
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(`/api${path}`, init)
  } catch (error) {
    if (init?.signal?.aborted) throw error
    throw new ApiError(UNREACHABLE)
  }
  if (!response.ok) {
    // 프록시나 게이트웨이 오류는 JSON이 아닐 수 있음
    const body = (await response.json().catch(() => null)) as { error?: ErrorBody } | null
    throw new ApiError(body?.error ?? UNREACHABLE)
  }
  return (response.status === 204 ? undefined : await response.json()) as T
}

function post<T>(path: string, body: unknown, signal?: AbortSignal): Promise<T> {
  return request<T>(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    signal,
  })
}

export const MAX_FILE_BYTES = 10 * 1024 * 1024

export function toApiError(error: unknown): ApiError {
  return error instanceof ApiError ? error : new ApiError(UNREACHABLE)
}

export function fetchTemplates(signal?: AbortSignal): Promise<Template[]> {
  return request('/templates', { signal })
}

export async function uploadFile(file: File, signal?: AbortSignal): Promise<SourceInfo> {
  // 서버도 다시 확인하지만 큰 파일을 보내기 전에 바로 알림
  if (!/\.(xlsx|csv)$/i.test(file.name)) {
    throw new ApiError({
      code: 'unsupported_format',
      message: 'xlsx와 csv가 아닌 파일입니다.',
      solution: '엑셀에서 xlsx 형식으로 저장한 뒤 올려 주세요.',
    })
  }
  if (file.size > MAX_FILE_BYTES) {
    throw new ApiError({
      code: 'file_too_large',
      message: '파일이 10MB를 넘습니다.',
      solution: '필요한 시트나 기간만 남겨 다시 저장해 주세요.',
    })
  }
  return request('/sources/file', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/octet-stream',
      'X-Filename': encodeURIComponent(file.name),
    },
    body: file,
    signal,
  })
}

export function loadGoogleSheet(url: string, signal?: AbortSignal): Promise<SourceInfo> {
  return post('/sources/google-sheet', { url }, signal)
}

export function fetchPreview(
  sourceId: string,
  sheet: string,
  headerRow: number | null,
  signal?: AbortSignal,
): Promise<Preview> {
  return post(`/sources/${sourceId}/preview`, { sheet, header_row: headerRow }, signal)
}

export function suggestSettings(
  body: { left: TableRef; right: TableRef; mode: Mode; template_id: string | null },
  signal?: AbortSignal,
): Promise<Settings> {
  return post('/settings/suggest', body, signal)
}

export function runCompare(
  body: { left: TableRef; right: TableRef; settings: Settings },
  signal?: AbortSignal,
): Promise<ResultInfo> {
  return post('/results', body, signal)
}

/** 더 쓰지 않는 자료를 서버에서 바로 지움. 실패해도 30분 뒤 지워지므로 알리지 않음 */
export function discard(kind: 'sources' | 'results', id: string): void {
  request(`/${kind}/${id}`, { method: 'DELETE' }).catch(() => undefined)
}
