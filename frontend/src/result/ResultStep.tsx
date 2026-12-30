import { useCallback, useEffect, useMemo, useState } from 'react'
import type { ResultInfo, Side } from '../api/types'
import { categoryNames } from '../labels'
import { FIRST_VIEW, type Filter } from './filter'
import { ResultTable } from './ResultTable'
import { ShareChart } from './ShareChart'
import { SummaryCards } from './SummaryCards'

interface Props {
  result: ResultInfo
  names: Record<Side, string>
  onCompareAgain: () => void
  onUploadAgain: () => void
}

export function ResultStep(props: Props) {
  const { result, onCompareAgain, onUploadAgain } = props
  const { summary } = result
  const [view, setView] = useState(FIRST_VIEW)
  const [money, setMoney] = useState(result.main_money)
  const [expired, setExpired] = useState(false)
  const [expiresAt] = useState(() => new Date(Date.now() + result.expires_in * 1000))
  const { left, right } = props.names
  // 표의 줄이 매번 다시 그려지지 않도록 이름 객체를 고정
  const names = useMemo(() => ({ left, right }), [left, right])
  const categories = useMemo(() => categoryNames(result.mode, names), [result.mode, names])
  const onExpired = useCallback(() => setExpired(true), [])

  useEffect(() => {
    const timer = setTimeout(onExpired, expiresAt.getTime() - Date.now())
    return () => clearTimeout(timer)
  }, [expiresAt, onExpired])

  if (expired) {
    return (
      <div className="panel" role="alert">
        <h3>결과 보관 시간이 지났습니다</h3>
        <p>
          결과는 비교한 때부터 30분 동안만 보관합니다. 파일을 올린 지 30분이 지나지 않았다면 다시
          비교할 수 있고, 지났다면 파일을 다시 올려 주세요.
        </p>
        <div className="inline">
          <button type="button" onClick={onCompareAgain}>
            설정으로 돌아가 다시 비교
          </button>
          <button type="button" className="primary" onClick={onUploadAgain}>
            파일 다시 올리기
          </button>
        </div>
      </div>
    )
  }

  // 카드에 적힌 건수와 표의 건수가 같도록 다른 조건은 지움
  function show(filter: Filter) {
    const sort = filter === 'issues' && view.sort === 'difference' ? 'priority' : view.sort
    setView({ ...view, filter, sort, search: '', changedColumn: null })
  }

  return (
    <>
      <SummaryCards
        result={result}
        names={names}
        categories={categories}
        filter={view.filter}
        money={money}
        onFilter={show}
        onMoney={setMoney}
      />
      <ShareChart result={result} categories={categories} filter={view.filter} onFilter={show} />
      <div className="extra" role="group" aria-label="보조 정보">
        <span>
          입력 데이터: {names.left} {summary.left_rows.toLocaleString()}행, {names.right}{' '}
          {summary.right_rows.toLocaleString()}행
        </span>
        {summary.issues > 0 ? (
          <button
            type="button"
            aria-pressed={view.filter === 'issues'}
            onClick={() => show('issues')}
          >
            데이터 문제 {summary.issue_rows.toLocaleString()}행 ({summary.issues.toLocaleString()}
            건) 보기
          </button>
        ) : (
          <span>데이터 문제 없음</span>
        )}
        {summary.partner_mismatches > 0 && (
          <button
            type="button"
            aria-pressed={view.filter === 'mismatch'}
            onClick={() => show('mismatch')}
          >
            일치 중 거래처명 다름 {summary.partner_mismatches.toLocaleString()}건 보기
          </button>
        )}
        <span className="hint">
          이 결과는 {expiresAt.toLocaleTimeString('ko-KR', { hour: '2-digit', minute: '2-digit' })}
          까지 볼 수 있습니다.
        </span>
      </div>
      <ResultTable
        result={result}
        names={names}
        categories={categories}
        view={view}
        money={money}
        onChange={setView}
        onExpired={onExpired}
      />
    </>
  )
}
