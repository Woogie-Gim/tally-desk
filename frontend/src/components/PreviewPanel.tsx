import { useEffect, useRef, useState } from 'react'
import { fetchPreview, isExpired, toApiError, type ApiError } from '../api/client'
import type { Preview, SourceInfo } from '../api/types'
import { Busy } from './Busy'
import { ErrorNotice } from './ErrorNotice'

interface Props {
  label: string
  source: SourceInfo
  onBusy: (busy: boolean) => void
  onChange: (preview: Preview) => void
  onExpired: () => void
}

export function PreviewPanel({ label, source, onBusy, onChange, onExpired }: Props) {
  const { preview } = source
  const running = useRef<AbortController | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<ApiError | null>(null)
  const [headerText, setHeaderText] = useState<string | null>(null)
  const width = Math.max(1, ...preview.rows.map((row) => row.values.length))

  useEffect(() => () => running.current?.abort(), [])

  async function reload(sheet: string, headerRow: number | null) {
    running.current?.abort()
    const controller = new AbortController()
    running.current = controller
    setBusy(true)
    onBusy(true)
    setError(null)
    try {
      const next = await fetchPreview(source.id, sheet, headerRow, controller.signal)
      if (!controller.signal.aborted) onChange(next)
    } catch (caught) {
      if (!controller.signal.aborted) setError(toApiError(caught))
    } finally {
      if (running.current === controller) {
        setBusy(false)
        onBusy(false)
        setHeaderText(null)
      }
    }
  }

  function applyHeaderText() {
    const value = Number(headerText)
    if (headerText && Number.isInteger(value) && value > 0 && value !== preview.header_row) {
      void reload(preview.sheet, value)
    } else {
      setHeaderText(null)
    }
  }

  const expired = isExpired(error)
  return (
    <section className="panel" aria-label={`${label} 미리보기`}>
      <h3>
        {label} <span className="hint">{source.label}</span>
      </h3>
      <div className="fields">
        <label>
          시트
          <select
            value={preview.sheet}
            disabled={busy || source.sheets.length < 2}
            onChange={(event) => void reload(event.target.value, null)}
          >
            {source.sheets.map((name) => (
              <option key={name}>{name}</option>
            ))}
          </select>
        </label>
        <label>
          헤더 행 번호
          <input
            type="number"
            min={1}
            value={headerText ?? preview.header_row ?? ''}
            disabled={busy || preview.header_row === null}
            onChange={(event) => setHeaderText(event.target.value)}
            onBlur={applyHeaderText}
            onKeyDown={(event) => event.key === 'Enter' && applyHeaderText()}
          />
        </label>
      </div>
      {source.origin === 'google_sheet' && (
        <p className="notice notice-warning">
          <strong>구글시트 안내:</strong> 시트 화면에 보이는 값으로 불러옵니다. 반올림해 표시한
          금액은 원래 값과 다를 수 있으니, 정확한 비교가 필요하면 표시 자릿수를 늘리거나 xlsx로
          내려받아 올려 주세요.
        </p>
      )}
      {preview.guessed_header_row !== null && (
        <p className="hint">
          {preview.header_row === preview.guessed_header_row
            ? `${preview.guessed_header_row}행을 열 이름으로 추정했습니다. 다르면 표에서 행 번호를 눌러 바꿔 주세요.`
            : `직접 고른 헤더 행입니다. 추정한 행은 ${preview.guessed_header_row}행입니다.`}
        </p>
      )}
      {busy && <Busy>미리보기 바꾸는 중</Busy>}
      {error && (
        <ErrorNotice error={error}>
          {expired && (
            <button type="button" onClick={onExpired}>
              파일 다시 올리기
            </button>
          )}
        </ErrorNotice>
      )}
      {preview.problem && !error && <ErrorNotice error={preview.problem} />}
      {preview.warnings.map((warning) => (
        <p key={warning} className="notice notice-warning">
          <strong>주의:</strong> {warning}
        </p>
      ))}
      {preview.rows.length > 0 && (
        <>
          <div className="table-scroll" tabIndex={0} role="group" aria-label={`${label} 상위 20행`}>
            <table>
              <tbody>
                {preview.rows.map((row) => {
                  const isHeader = row.number === preview.header_row
                  return (
                    <tr key={row.number} className={isHeader ? 'header-row' : undefined}>
                      <th scope="row">
                        <button
                          type="button"
                          className="row-number"
                          aria-pressed={isHeader}
                          aria-label={`${row.number}행을 헤더로 사용`}
                          disabled={busy}
                          onClick={() => !isHeader && void reload(preview.sheet, row.number)}
                        >
                          {row.number}
                          {isHeader && ' 헤더'}
                        </button>
                      </th>
                      {Array.from({ length: width }, (_, index) => (
                        <td key={index}>{row.values[index]}</td>
                      ))}
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
          <p className="hint">
            내용이 있는 상위 {preview.rows.length}행을 표시합니다. 데이터는 모두{' '}
            {preview.data_rows.toLocaleString()}행입니다.
          </p>
        </>
      )}
    </section>
  )
}
