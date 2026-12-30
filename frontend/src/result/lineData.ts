import type { Field, Item, Mode } from '../api/types'
import { RATE_PROBLEMS } from '../labels'
import { formatNumber, formatSigned } from './format'

/** 표에서 한 줄로 보여주는 양쪽 값 */
export interface Line {
  name: string
  before: string
  after: string
  // 한쪽에만 있거나 짝이 정해지지 않아 견줄 수 없으면 null
  status: Field['status'] | null
  difference: string
  note: string
}

const EMPTY_LINE: Line = {
  name: '',
  before: '',
  after: '',
  status: null,
  difference: '',
  note: '',
}

export function fieldLine(field: Field, dayDiff: number | null = null): Line {
  const { left_column, right_column, before, after, status, amount_diff, rate } = field
  let note = ''
  if (rate?.percent != null) note = `${formatSigned(rate.percent)}%`
  else if (rate?.problem) note = `인상률 계산 불가: ${RATE_PROBLEMS[rate.problem]}`
  let difference = status === 'different' && amount_diff !== null ? formatSigned(amount_diff) : ''
  if (dayDiff) difference = `${dayDiff > 0 ? '+' : ''}${dayDiff}일`
  return {
    name: left_column === right_column ? left_column : `${left_column} / ${right_column}`,
    before,
    after,
    status,
    difference,
    note: status === 'different' ? note : '',
  }
}

export function itemLines(item: Item, mode: Mode): Line[] {
  const { category, left_amount, right_amount } = item
  if (category === null || category === 'review') return []
  if (category === 'left_only' || category === 'right_only') {
    const side = category === 'left_only' ? 'before' : 'after'
    if (mode === 'sums') {
      const amount = left_amount ?? right_amount
      return [{ ...EMPTY_LINE, name: '합계', [side]: amount === null ? '' : formatNumber(amount) }]
    }
    return item.other_values.map(({ name, value }) => ({ ...EMPTY_LINE, name, [side]: value }))
  }
  const lines = item.fields.map((field, index) =>
    // 금액 대조에서 날짜는 항상 첫 줄
    fieldLine(field, mode === 'amounts' && index === 0 ? item.day_diff : null),
  )
  const showsAmount = item.fields.some((field) => field.amount_diff !== null)
  if (mode !== 'changes' && !showsAmount && left_amount !== null && right_amount !== null) {
    const same = category === 'match' && !Number(item.amount_diff)
    lines.push({
      ...EMPTY_LINE,
      name: mode === 'sums' ? '합계' : '금액',
      before: formatNumber(left_amount),
      after: formatNumber(right_amount),
      status: same ? 'same' : 'different',
      difference: same || item.amount_diff === null ? '' : formatSigned(item.amount_diff),
    })
  }
  return lines
}
