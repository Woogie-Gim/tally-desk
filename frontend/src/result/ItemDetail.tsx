import { useEffect, useState } from 'react'
import { fetchDetail, isExpired, toApiError, type ApiError } from '../api/client'
import type { Detail, Side, SideRows } from '../api/types'
import { Busy } from '../components/Busy'
import { ErrorNotice } from '../components/ErrorNotice'
import { Lines } from './Lines'
import { fieldLine } from './lineData'

interface Props {
  resultId: string
  issues: boolean
  index: number
  names: Record<Side, string>
  onExpired: () => void
}

const SIDES = ['left', 'right'] as const

const append = (old: SideRows, next: SideRows): SideRows => ({
  ...old,
  rows: [...old.rows, ...next.rows],
})

/** 펼친 항목. 견준 열 전체와 원본 행을 보여주고 많으면 나눠 받음 */
export function ItemDetail({ resultId, issues, index, names, onExpired }: Props) {
  const [detail, setDetail] = useState<Detail | null>(null)
  const [offset, setOffset] = useState(0)
  const [attempt, setAttempt] = useState(0)
  const [error, setError] = useState<ApiError | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    fetchDetail(resultId, issues, index, offset, controller.signal)
      .then((next) =>
        setDetail((old) =>
          old && offset > 0
            ? { ...old, left: append(old.left, next.left), right: append(old.right, next.right) }
            : next,
        ),
      )
      .catch((caught) => {
        if (controller.signal.aborted) return
        const failed = toApiError(caught)
        if (isExpired(failed)) onExpired()
        else setError(failed)
      })
    return () => controller.abort()
  }, [resultId, issues, index, offset, attempt, onExpired])

  const loaded = detail ? Math.max(detail.left.rows.length, detail.right.rows.length) : 0
  const total = detail ? Math.max(detail.left.total, detail.right.total) : 0
  return (
    <div className="detail">
      {detail && detail.fields.length > 0 && (
        <section aria-label="비교한 열">
          <h4>비교한 열</h4>
          <Lines lines={detail.fields.map((field) => fieldLine(field))} names={names} />
        </section>
      )}
      {detail &&
        SIDES.filter((side) => detail[side].total > 0).map((side) => (
          <RawRows key={side} name={names[side]} side={detail[side]} />
        ))}
      {error && (
        <ErrorNotice error={error}>
          <button
            type="button"
            onClick={() => {
              setError(null)
              setAttempt(attempt + 1)
            }}
          >
            다시 시도
          </button>
        </ErrorNotice>
      )}
      {!error && (!detail || loaded <= offset) && <Busy>원본 행을 불러오는 중</Busy>}
      {!error && detail && loaded > offset && loaded < total && (
        <button type="button" onClick={() => setOffset(loaded)}>
          원본 행 더 보기 ({loaded.toLocaleString()} / {total.toLocaleString()})
        </button>
      )}
    </div>
  )
}

function RawRows({ name, side }: { name: string; side: SideRows }) {
  return (
    <section aria-label={`${name} 원본 행`}>
      <h4>
        {name} 원본 {side.total.toLocaleString()}행
      </h4>
      <div className="table-scroll" tabIndex={0} role="group" aria-label={`${name} 원본 행 표`}>
        <table>
          <thead>
            <tr>
              <th scope="col">행</th>
              {side.columns.map((column) => (
                <td key={column} role="columnheader">
                  {column}
                </td>
              ))}
            </tr>
          </thead>
          <tbody>
            {side.rows.map((row) => (
              <tr key={row.number}>
                <th scope="row">{row.number}</th>
                {side.columns.map((column, index) => (
                  <td key={column}>{row.values[index]}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}
