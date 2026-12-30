import type { Category, Item, Line, ResultInfo } from '../api/types'

interface Change extends Partial<Omit<ResultInfo, 'summary'>> {
  counts?: Partial<Record<Category, number>>
  issues?: number
  issue_rows?: number
  partner_mismatches?: number
}

export function makeResult(change: Change = {}): ResultInfo {
  const { counts, issues = 0, issue_rows = 0, partner_mismatches = 0, ...rest } = change
  const all = { match: 0, changed: 0, left_only: 0, right_only: 0, review: 0, ...counts }
  return {
    id: 'r1',
    mode: 'changes',
    names: { left: '지난달', right: '이번 달' },
    categories: {
      match: '일치',
      changed: '변경',
      left_only: '지난달에만 있음',
      right_only: '이번 달에만 있음',
      review: '확인 필요',
    },
    summary: {
      total: Object.values(all).reduce((sum, count) => sum + count, 0),
      counts: all,
      issue_rows,
      issues,
      left_rows: 1210,
      right_rows: 1205,
      partner_mismatches,
    },
    money: [],
    main_money: 0,
    value_columns: [],
    expires_in: 1800,
    ...rest,
  }
}

export function makeLine(change: Partial<Line> = {}): Line {
  return {
    name: '단가',
    before: '1,000',
    after: '1,100',
    status: 'different',
    difference: '+100',
    note: '',
    numeric: true,
    ...change,
  }
}

export function makeItem(change: Partial<Item> = {}): Item {
  return {
    index: 0,
    category: 'changed',
    reason: null,
    partner_mismatch: false,
    key: 'A-1',
    left_numbers: [2],
    right_numbers: [3],
    left_count: 1,
    right_count: 1,
    lines: [],
    ...change,
  }
}
