import type { Category, ResultInfo, Side } from '../api/types'
import { MODE_CATEGORIES } from '../labels'
import { CategoryMark } from './CategoryMark'
import type { Filter } from './filter'
import { formatNumber, formatSigned } from './format'

interface Props {
  result: ResultInfo
  names: Record<Side, string>
  categories: Record<Category, string>
  filter: Filter
  money: number
  onFilter: (filter: Filter) => void
  onMoney: (index: number) => void
}

export function SummaryCards(props: Props) {
  const { result, categories, filter, onFilter } = props
  const { summary } = result
  return (
    <>
      <div className="counts" role="group" aria-label="분류별 건수">
        <button
          type="button"
          className="count"
          aria-pressed={filter === 'all'}
          onClick={() => onFilter('all')}
        >
          <span>전체</span>
          <strong>{summary.total.toLocaleString()}건</strong>
        </button>
        {MODE_CATEGORIES[result.mode].map((category) => (
          <button
            key={category}
            type="button"
            className="count"
            aria-pressed={filter === category}
            onClick={() => onFilter(category)}
          >
            <span>
              <CategoryMark category={category} /> {categories[category]}
            </span>
            <strong>{summary.counts[category].toLocaleString()}건</strong>
          </button>
        ))}
      </div>
      {result.money.length > 0 && <MoneyCard {...props} />}
    </>
  )
}

const columnName = ({ left, right }: { left: string; right: string }) =>
  left === right ? left : `${left} / ${right}`

function MoneyCard({ result, names, money, onMoney }: Props) {
  const { summary } = result
  const totals = result.money[money]
  if (!totals) return null
  const excluded = [
    summary.counts.review > 0 && `확인 필요 ${summary.counts.review.toLocaleString()}건`,
    summary.issue_rows > 0 && `데이터 문제 ${summary.issue_rows.toLocaleString()}행`,
    totals.unknown > 0 && `금액을 알 수 없는 ${totals.unknown.toLocaleString()}건`,
  ].filter(Boolean)
  return (
    <section className="panel money" aria-label="금액 차이">
      <div className="money-head">
        <h3>금액 차이</h3>
        {result.money.length > 1 ? (
          <label>
            기준 금액 열{' '}
            <select value={money} onChange={(event) => onMoney(Number(event.target.value))}>
              {result.money.map(({ column }, index) => (
                <option key={index} value={index}>
                  {columnName(column)}
                </option>
              ))}
            </select>
          </label>
        ) : (
          <span className="hint">{columnName(totals.column)}</span>
        )}
      </div>
      <dl>
        <div className="money-net">
          <dt>순 차이</dt>
          <dd>{formatSigned(totals.net)}</dd>
        </div>
        <div>
          <dt>증가 합계</dt>
          <dd>{formatSigned(totals.increase)}</dd>
        </div>
        <div>
          <dt>감소 합계</dt>
          <dd>{formatSigned(totals.decrease)}</dd>
        </div>
        <div>
          <dt>{names.left}에만 있는 금액</dt>
          <dd>{formatNumber(totals.left_only)}</dd>
        </div>
        <div>
          <dt>{names.right}에만 있는 금액</dt>
          <dd>{formatNumber(totals.right_only)}</dd>
        </div>
      </dl>
      <p className="hint">
        차이는 짝이 맞은 항목의 {names.right} 금액에서 {names.left} 금액을 뺀 값입니다.
        {excluded.length > 0 && ` 합계에서 뺀 것: ${excluded.join(', ')}.`}
      </p>
    </section>
  )
}
