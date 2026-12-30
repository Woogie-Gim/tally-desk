import type { Category, ResultInfo, Side } from '../api/types'
import { MODE_CATEGORIES } from '../labels'

interface Props {
  result: ResultInfo
  labels: Record<Side, string>
}

/** 3-2단계에서 정식 결과 화면으로 바꿀 임시 화면. 분류별 건수만 표시 */
export function ResultStep({ result, labels }: Props) {
  const { summary } = result
  const names: Record<Category, string> = {
    match: '일치',
    changed: result.mode === 'sums' ? '합계 다름' : '변경',
    left_only: `${labels.left}에만 있음`,
    right_only: `${labels.right}에만 있음`,
    review: '확인 필요',
  }
  return (
    <>
      <dl className="counts" aria-label="분류별 건수">
        <div className="count-total">
          <dt>전체</dt>
          <dd>{summary.total.toLocaleString()}건</dd>
        </div>
        {MODE_CATEGORIES[result.mode].map((category) => (
          <div key={category}>
            <dt>{names[category]}</dt>
            <dd>{summary.counts[category].toLocaleString()}건</dd>
          </div>
        ))}
      </dl>
      {summary.issue_rows > 0 && (
        <p className="notice notice-warning">
          <strong>데이터 문제 {summary.issue_rows.toLocaleString()}행:</strong> 기준 값이 비었거나
          중복되고, 금액이나 날짜를 알 수 없는 행입니다. 전체 건수에는 넣지 않았습니다.
        </p>
      )}
      {summary.partner_mismatches > 0 && (
        <p className="notice notice-warning">
          <strong>거래처명 다름 {summary.partner_mismatches.toLocaleString()}건:</strong> 금액과
          날짜로 맞췄지만 거래처명이 많이 다릅니다. 일치에 포함되어 있습니다.
        </p>
      )}
      <p className="hint">
        입력 데이터: {labels.left} {summary.left_rows.toLocaleString()}행, {labels.right}{' '}
        {summary.right_rows.toLocaleString()}행
      </p>
      <p className="hint">상세 표는 다음 단계에서 추가합니다.</p>
    </>
  )
}
