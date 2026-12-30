import { useEffect, useMemo, useState, type ReactNode } from 'react'
import type { Category, ResultInfo, Side, SortKey } from '../api/types'
import { MODE_CATEGORIES } from '../labels'
import { canFilterColumn, filterCount, toQuery, type Filter, type View } from './filter'
import { ItemList } from './ItemList'

const SEARCH_DELAY_MS = 300

interface Props {
  result: ResultInfo
  names: Record<Side, string>
  categories: Record<Category, string>
  view: View
  money: number
  onChange: (view: View) => void
  onExpired: () => void
}

export function ResultTable(props: Props) {
  const { result, names, categories, view, money, onChange, onExpired } = props
  const { filter } = view
  // 입력하는 동안은 요청하지 않고 멈춘 뒤 검색
  const [search, setSearch] = useState(view.search)
  const [counted, setCounted] = useState<{ key: string; total: number } | null>(null)
  useEffect(() => {
    const timer = setTimeout(() => setSearch(view.search), view.search ? SEARCH_DELAY_MS : 0)
    return () => clearTimeout(timer)
  }, [view.search])

  const key = JSON.stringify(toQuery(result, { ...view, search }, money))
  const query = useMemo(() => JSON.parse(key) as ReturnType<typeof toQuery>, [key])
  const onTotal = useMemo(() => (total: number) => setCounted({ key, total }), [key])
  const total = counted?.key === key ? counted.total : null

  const filters: [Filter, string][] = [
    ['todo', '확인할 항목'],
    ['all', '전체'],
    ...MODE_CATEGORIES[result.mode].map((name): [Filter, string] => [name, categories[name]]),
  ]
  if (result.mode === 'amounts') filters.push(['mismatch', '거래처명 다름'])
  filters.push(['issues', '데이터 문제'])

  const sorts: [SortKey, string][] = [
    ['priority', filter === 'issues' ? '파일 순서' : '확인할 순서'],
    ['key', '기준 값'],
    ['left_row', `${names.left} 행 번호`],
    ['right_row', `${names.right} 행 번호`],
  ]
  if (result.money.length > 0 && filter !== 'issues') sorts.push(['difference', '금액 차이'])

  function sortBy(sort: SortKey) {
    onChange({ ...view, sort, descending: view.sort === sort && !view.descending })
  }

  function header(sort: SortKey, text: string) {
    const active = view.sort === sort
    return (
      <div
        role="columnheader"
        aria-sort={active ? (view.descending ? 'descending' : 'ascending') : 'none'}
      >
        <button type="button" onClick={() => sortBy(sort)}>
          {text}
          <span aria-hidden="true">{active ? (view.descending ? ' ▼' : ' ▲') : ' ↕'}</span>
        </button>
      </div>
    )
  }

  return (
    <section className="panel" aria-label="상세 표">
      <div className="toolbar">
        <label>
          보기
          <select
            value={filter}
            onChange={(event) => {
              const next = event.target.value as Filter
              const sort = next === 'issues' && view.sort === 'difference' ? 'priority' : view.sort
              onChange({ ...view, filter: next, sort })
            }}
          >
            {filters.map(([value, text]) => (
              <option key={value} value={value}>
                {text} {filterCount(result, value).toLocaleString()}건
              </option>
            ))}
          </select>
        </label>
        {result.value_columns.length > 0 && canFilterColumn(filter) && (
          <label>
            바뀐 열
            <select
              value={view.changedColumn ?? ''}
              onChange={(event) =>
                onChange({
                  ...view,
                  changedColumn: event.target.value === '' ? null : Number(event.target.value),
                })
              }
            >
              <option value="">모든 열</option>
              {result.value_columns.map(({ left, right }, index) => (
                <option key={index} value={index}>
                  {left === right ? left : `${left} / ${right}`}
                </option>
              ))}
            </select>
          </label>
        )}
        <label>
          검색
          <input
            type="search"
            maxLength={200}
            placeholder="이름, 번호, 금액"
            value={view.search}
            onChange={(event) => onChange({ ...view, search: event.target.value })}
          />
        </label>
        <label>
          정렬
          <select
            value={view.sort}
            onChange={(event) =>
              onChange({ ...view, sort: event.target.value as SortKey, descending: false })
            }
          >
            {sorts.map(([value, text]) => (
              <option key={value} value={value}>
                {text}
              </option>
            ))}
          </select>
        </label>
        <button
          type="button"
          aria-pressed={view.descending}
          onClick={() => onChange({ ...view, descending: !view.descending })}
        >
          {view.descending ? '▼ 역순' : '▲ 정순'}
        </button>
      </div>
      <p role="status" className="hint">
        {total === null ? '조건에 맞는 항목을 찾는 중' : `${total.toLocaleString()}건 표시`}
      </p>
      <div role="table" aria-label="비교 결과" aria-rowcount={total === null ? -1 : total + 1}>
        <div role="rowgroup" className="item-head">
          <div role="row" className="item">
            {header('priority', '분류')}
            {header('key', '기준 값')}
            {header('left_row', `${names.left} 행`)}
            {header('right_row', `${names.right} 행`)}
            <div role="columnheader" className="line">
              <span>열</span>
              <span>{names.left} 값</span>
              <span>{names.right} 값</span>
              <span>차이</span>
            </div>
            <div role="columnheader">원본</div>
          </div>
        </div>
        <ItemList
          key={key}
          resultId={result.id}
          mode={result.mode}
          query={query}
          names={names}
          categories={categories}
          empty={<Empty {...props} searched={search.trim()} />}
          onTotal={onTotal}
          onExpired={onExpired}
        />
      </div>
    </section>
  )
}

/** 표시할 항목이 없는 까닭을 구분해 알림 */
function Empty({ result, view, searched, onChange }: Props & { searched: string }): ReactNode {
  const { summary } = result
  if (searched || (view.changedColumn !== null && canFilterColumn(view.filter))) {
    return (
      <>
        <p>
          <strong>{searched ? '검색 결과가 없습니다.' : '이 열이 바뀐 항목이 없습니다.'}</strong>
        </p>
        <p>
          {searched
            ? `지금 보기에는 "${searched}"이(가) 들어 있는 행이 없습니다. 검색어를 바꾸거나 보기를 전체로 바꿔 보세요.`
            : '다른 열을 고르거나 조건을 지워 주세요.'}
        </p>
        <button
          type="button"
          onClick={() => onChange({ ...view, search: '', changedColumn: null })}
        >
          조건 지우기
        </button>
      </>
    )
  }
  if (summary.total === 0) {
    return (
      <p>
        <strong>비교한 항목이 없습니다.</strong> 모든 행이 데이터 문제로 빠졌습니다. 보기에서 데이터
        문제를 골라 이유를 확인해 주세요.
      </p>
    )
  }
  if (view.filter === 'todo') {
    return (
      <>
        <p>
          <strong>✓ 차이가 없습니다.</strong> 비교한 {summary.total.toLocaleString()}건이 모두
          일치합니다.
          {summary.issue_rows > 0 &&
            ` 다만 데이터 문제 ${summary.issue_rows.toLocaleString()}행은 비교하지 못했으니 확인해 주세요.`}
        </p>
        <button type="button" onClick={() => onChange({ ...view, filter: 'all' })}>
          일치한 항목 보기
        </button>
      </>
    )
  }
  return <p>이 분류에 해당하는 항목이 없습니다.</p>
}
