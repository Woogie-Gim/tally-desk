import type { Category, ItemQuery, ResultInfo, SortKey } from '../api/types'
import { MODE_CATEGORIES } from '../labels'

/** todo는 일치를 뺀 확인할 항목. mismatch는 거래처명 다름, issues는 데이터 문제 */
export type Filter = 'todo' | 'all' | Category | 'mismatch' | 'issues'

export interface View {
  filter: Filter
  // 이 비교 열이 바뀐 항목만
  changedColumn: number | null
  search: string
  sort: SortKey
  descending: boolean
}

export const FIRST_VIEW: View = {
  filter: 'todo',
  changedColumn: null,
  search: '',
  sort: 'priority',
  descending: false,
}

export function filterCount({ summary }: ResultInfo, filter: Filter): number {
  switch (filter) {
    case 'todo':
      return summary.total - summary.counts.match
    case 'all':
      return summary.total
    case 'mismatch':
      return summary.partner_mismatches
    case 'issues':
      return summary.issues
    default:
      return summary.counts[filter]
  }
}

/** 바뀐 열로 거를 수 있는 보기 */
export const canFilterColumn = (filter: Filter) =>
  filter === 'todo' || filter === 'all' || filter === 'changed'

export function toQuery(result: ResultInfo, view: View, money: number): ItemQuery {
  const { filter } = view
  const all = MODE_CATEGORIES[result.mode]
  const categories =
    filter === 'todo'
      ? all.filter((category) => category !== 'match')
      : filter === 'all' || filter === 'mismatch' || filter === 'issues'
        ? all
        : [filter]
  return {
    issues: filter === 'issues',
    categories,
    partner_mismatch: filter === 'mismatch',
    changed_column: canFilterColumn(filter) ? view.changedColumn : null,
    search: view.search.trim(),
    sort: view.sort,
    descending: view.descending,
    money_column: money,
  }
}
