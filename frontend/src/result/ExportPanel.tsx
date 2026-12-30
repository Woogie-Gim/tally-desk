import { useState } from 'react'
import {
  exportResult,
  isExpired,
  toApiError,
  type ApiError,
  type ExportFormat,
} from '../api/client'
import type { ResultInfo } from '../api/types'
import { Busy } from '../components/Busy'
import { ErrorNotice } from '../components/ErrorNotice'

interface Props {
  result: ResultInfo
  maxExportCells?: number
  onExpired: () => void
}

function save(name: string, blob: Blob) {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = name
  link.click()
  // 바로 지우면 저장이 시작되지 않는 브라우저가 있음
  setTimeout(() => URL.revokeObjectURL(url), 60_000)
}

export function ExportPanel({ result, maxExportCells, onExpired }: Props) {
  const [includeMatches, setIncludeMatches] = useState(false)
  const [busy, setBusy] = useState(false)
  const [saved, setSaved] = useState<string | null>(null)
  const [error, setError] = useState<ApiError | null>(null)
  const { counts, partner_mismatches: mismatches } = result.summary
  const { match } = result.categories

  async function run(format: ExportFormat) {
    setBusy(true)
    setSaved(null)
    setError(null)
    try {
      const { name, blob } = await exportResult(result.id, format, includeMatches)
      save(name, blob)
      setSaved(name)
    } catch (caught) {
      const failed = toApiError(caught)
      if (isExpired(failed)) onExpired()
      else setError(failed)
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="panel export" aria-label="결과 저장">
      <h3>결과 저장</h3>
      <p>
        <strong>화면의 필터나 검색과 관계없이 전체 결과를 저장합니다.</strong>
      </p>
      <label className="check">
        <input
          type="checkbox"
          checked={includeMatches}
          disabled={busy}
          onChange={(event) => setIncludeMatches(event.target.checked)}
        />
        {match} 항목 {(counts.match ?? 0).toLocaleString()}건도 포함
      </label>
      {!includeMatches && mismatches > 0 && (
        <p className="hint">
          거래처명 다름 {mismatches.toLocaleString()}건은 {match}에 속하므로 위 칸을 켜야
          저장됩니다.
        </p>
      )}
      <div className="inline">
        <button type="button" className="primary" disabled={busy} onClick={() => void run('xlsx')}>
          엑셀로 저장
        </button>
        <button type="button" disabled={busy} onClick={() => void run('csv')}>
          CSV로 저장
        </button>
      </div>
      <p className="hint">
        CSV를 엑셀에서 바로 열면 사번과 코드의 앞자리 0이 보이지 않을 수 있습니다. 앞자리 0이 있으면
        엑셀로 저장해 주세요.
      </p>
      {maxExportCells !== undefined && (
        <p className="hint">
          엑셀은 행과 열을 곱한 칸 수가 {maxExportCells.toLocaleString()}칸까지 저장됩니다. 넘으면
          CSV로 저장해 주세요.
        </p>
      )}
      {busy && <Busy>파일을 만드는 중입니다. 행이 많으면 시간이 걸릴 수 있습니다.</Busy>}
      {saved && <p role="status">{saved} 파일을 저장했습니다.</p>}
      {error && <ErrorNotice error={error} />}
    </section>
  )
}
