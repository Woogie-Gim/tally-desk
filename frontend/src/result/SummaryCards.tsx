import type { ResultInfo } from '../api/types'
import { MODE_CATEGORIES } from '../labels'
import { CategoryMark } from './CategoryMark'
import type { Filter } from './filter'
import { formatNumber, formatSigned } from './format'

interface Props {
  result: ResultInfo
  filter: Filter
  money: number
  onFilter: (filter: Filter) => void
  onMoney: (index: number) => void
}

export function SummaryCards(props: Props) {
  const { result, filter, onFilter } = props
  const { summary, categories } = result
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

function MoneyCard({ result, money, onMoney }: Props) {
  const { summary, names } = result
  const totals = result.money[money]
  if (!totals) return null
  const { word } = totals
  const excluded = [
    summary.counts.review > 0 && `확인 필요 ${summary.counts.review.toLocaleString()}건`,
    summary.issue_rows > 0 && `데이터 문제 ${summary.issue_rows.toLocaleString()}행`,
    totals.unknown > 0 && `${word}을 알 수 없는 ${totals.unknown.toLocaleString()}건`,
  ].filter(Boolean)
  return (
    <section className="panel money" aria-label={`${word} 차이`}>
      <div className="money-head">
        <h3>{word} 차이</h3>
        {result.money.length > 1 ? (
          <label>
            기준 열{' '}
            <select value={money} onChange={(event) => onMoney(Number(event.target.value))}>
              {result.money.map(({ column }, index) => (
                <option key={index} value={index}>
                  {column}
                </option>
              ))}
            </select>
          </label>
        ) : (
          <span className="hint">{totals.column}</span>
        )}
      </div>
      <dl>
        {totals.lines.map(({ label, value, signed }, index) => (
          <div key={label} className={index === 0 ? 'money-net' : undefined}>
            <dt>{label}</dt>
            <dd>{signed ? formatSigned(value) : formatNumber(value)}</dd>
          </div>
        ))}
      </dl>
      <p className="hint">
        차이는 짝이 맞은 항목의 {names.right} {word}에서 {names.left} {word}을 뺀 값입니다.
        {excluded.length > 0 && ` 합계에서 뺀 것: ${excluded.join(', ')}.`}
      </p>
    </section>
  )
}
