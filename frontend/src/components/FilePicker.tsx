import { useEffect, useId, useRef, useState, type DragEvent } from 'react'
import { ApiError, loadGoogleSheet, toApiError, uploadFile } from '../api/client'
import type { Limits, SourceInfo } from '../api/types'
import { Busy } from './Busy'
import { ErrorNotice } from './ErrorNotice'

interface Props {
  label: string
  source: SourceInfo | null
  // 아직 받지 못했으면 null. 이때는 서버가 크기를 확인함
  limits: Limits | null
  onLoad: (source: SourceInfo) => void
}

export function FilePicker({ label, source, limits, onLoad }: Props) {
  const inputRef = useRef<HTMLInputElement>(null)
  const running = useRef<AbortController | null>(null)
  const urlId = useId()
  const [url, setUrl] = useState('')
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState<ApiError | null>(null)
  const [dragging, setDragging] = useState(false)

  useEffect(() => () => running.current?.abort(), [])

  async function load(message: string, start: (signal: AbortSignal) => Promise<SourceInfo>) {
    // 늦게 끝난 이전 요청이 새 파일을 덮어쓰지 않게 취소
    running.current?.abort()
    const controller = new AbortController()
    running.current = controller
    setBusy(message)
    setError(null)
    try {
      const loaded = await start(controller.signal)
      if (!controller.signal.aborted) onLoad(loaded)
    } catch (caught) {
      if (!controller.signal.aborted) setError(toApiError(caught))
    } finally {
      if (running.current === controller) setBusy(null)
    }
  }

  function pick(files: FileList | File[] | null) {
    const [file, extra] = Array.from(files ?? [])
    if (extra) {
      setError(
        new ApiError({
          code: 'too_many_files',
          message: '파일을 여러 개 놓았습니다.',
          solution: '왼쪽과 오른쪽 칸에 파일을 하나씩 놓아 주세요.',
        }),
      )
    } else if (file) {
      void load(`${file.name} 읽는 중`, (signal) => uploadFile(file, limits, signal))
    }
  }

  function drop(event: DragEvent) {
    event.preventDefault()
    setDragging(false)
    pick(event.dataTransfer.files)
  }

  return (
    <section className="panel" aria-label={label}>
      <h3>{label}</h3>
      <div
        className={dragging ? 'dropzone dropzone-active' : 'dropzone'}
        data-testid={`drop-${label}`}
        onDragOver={(event) => {
          event.preventDefault()
          setDragging(true)
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={drop}
      >
        <p>여기에 파일을 끌어다 놓거나</p>
        <button type="button" onClick={() => inputRef.current?.click()}>
          파일 고르기
        </button>
        <input
          ref={inputRef}
          type="file"
          accept=".xlsx,.csv"
          aria-label={`${label} 파일`}
          hidden
          onChange={(event) => {
            pick(event.target.files)
            // 같은 파일을 고쳐 다시 골라도 반응하도록 비움
            event.target.value = ''
          }}
        />
        <p className="hint">
          xlsx, csv
          {limits &&
            ` / 파일마다 ${limits.max_file_mb}MB, ${limits.max_rows.toLocaleString()}행까지`}
        </p>
      </div>
      <form
        className="sheet-form"
        onSubmit={(event) => {
          event.preventDefault()
          void load('구글시트 불러오는 중', (signal) => loadGoogleSheet(url, signal))
        }}
      >
        <label htmlFor={urlId}>또는 구글시트 주소</label>
        <div className="inline">
          <input
            id={urlId}
            type="text"
            inputMode="url"
            value={url}
            placeholder="https://docs.google.com/spreadsheets/d/..."
            onChange={(event) => setUrl(event.target.value)}
          />
          <button type="submit" disabled={!url.trim()}>
            불러오기
          </button>
        </div>
        <p className="hint">링크가 있는 모든 사용자에게 공개된 시트만 불러올 수 있습니다.</p>
      </form>
      {busy && <Busy>{busy}</Busy>}
      {error && <ErrorNotice error={error} />}
      {source && !busy && (
        <p className="loaded" role="status">
          <span aria-hidden="true">✓</span> 읽기 완료: {source.label}
          {source.preview.problem === null &&
            ` (데이터 ${source.preview.data_rows.toLocaleString()}행)`}
        </p>
      )}
    </section>
  )
}
