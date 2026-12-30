import type {
  Category,
  ColumnKind,
  Item,
  Mode,
  RateProblem,
  ReviewReason,
  Rules,
  Side,
  SourceInfo,
} from './api/types'

export const MODES: { mode: Mode; name: string; description: string }[] = [
  {
    mode: 'changes',
    name: '변경 비교',
    description: '기준 열로 행을 맞춰 추가, 삭제, 수정된 칸을 찾습니다.',
  },
  {
    mode: 'roster',
    name: '명단 대조',
    description: '양쪽에 모두 있는지, 한쪽에만 있는지 나눕니다.',
  },
  {
    mode: 'amounts',
    name: '금액 대조',
    description: '금액과 날짜가 허용 범위 안인 행을 1대1로 맞춥니다.',
  },
  {
    mode: 'sums',
    name: '합산 대조',
    description: '기준 열로 묶은 합계를 비교합니다.',
  },
]

export const MODE_NAMES = Object.fromEntries(MODES.map(({ mode, name }) => [mode, name])) as Record<
  Mode,
  string
>

export const KINDS: { kind: ColumnKind; name: string }[] = [
  { kind: 'text', name: '글자' },
  { kind: 'code', name: '코드 (앞자리 0 유지)' },
  { kind: 'amount', name: '금액, 수량' },
  { kind: 'date', name: '날짜' },
  { kind: 'id_number', name: '전화, 계좌, 사업자번호' },
]

export const RULES: { rule: keyof Rules; name: string; example: string }[] = [
  { rule: 'whitespace', name: '공백 정리', example: '앞뒤 공백과 이어진 공백을 하나로 봅니다' },
  { rule: 'width', name: '전각과 반각 통일', example: 'ＡＢＣ와 ABC를 같게 봅니다' },
  { rule: 'amount', name: '금액 표기 통일', example: '1,000원과 1000, (500)과 -500을 같게 봅니다' },
  { rule: 'date', name: '날짜 표기 통일', example: '2026.1.5와 2026-01-05를 같게 봅니다' },
  { rule: 'id_hyphen', name: '번호의 하이픈 제거', example: '전화, 계좌, 사업자번호에만 씁니다' },
  { rule: 'company', name: '주식회사 표기 통일', example: '㈜와 (주), 주식회사를 같게 봅니다' },
  {
    rule: 'dash_zero',
    name: '- 만 적힌 금액을 0으로 보기',
    example: '끄면 해석할 수 없는 값으로 봅니다',
  },
]

/** 방식마다 실제로 나올 수 있는 분류만 표시 */
export const MODE_CATEGORIES: Record<Mode, Category[]> = {
  changes: ['match', 'changed', 'left_only', 'right_only'],
  roster: ['match', 'left_only', 'right_only'],
  amounts: ['match', 'left_only', 'right_only', 'review'],
  sums: ['match', 'changed', 'left_only', 'right_only', 'review'],
}

/** 색을 구별하지 못해도 알 수 있도록 분류마다 다른 기호를 함께 표시 */
export const CATEGORY_ICONS: Record<Category, string> = {
  match: '=',
  changed: '≠',
  left_only: '◀',
  right_only: '▶',
  review: '?',
}

export function categoryNames(mode: Mode, names: Record<Side, string>): Record<Category, string> {
  return {
    match: '일치',
    changed: mode === 'sums' ? '합계 다름' : '변경',
    left_only: `${names.left}에만 있음`,
    right_only: `${names.right}에만 있음`,
    review: '확인 필요',
  }
}

/** 템플릿이 없을 때 결과에 쓸 이름. 두 파일 이름이 같으면 어느 쪽인지 덧붙임 */
export function sourceNames(left: SourceInfo, right: SourceInfo): Record<Side, string> {
  const name = ({ label }: SourceInfo) => label.replace(/\.(xlsx|csv)$/i, '') || label
  const names = { left: name(left), right: name(right) }
  return names.left === names.right
    ? { left: `${names.left} (왼쪽)`, right: `${names.right} (오른쪽)` }
    : names
}

const REVIEW_REASONS: Record<ReviewReason, string> = {
  same_rows: '금액과 날짜가 같은 행이 여러 건이라 어느 것끼리 짝인지 정할 수 없습니다.',
  date_name_conflict:
    '날짜가 가장 가까운 후보와 거래처명이 가장 비슷한 후보가 서로 달라 하나로 정하지 않았습니다.',
  no_clear_winner: '금액과 날짜가 맞는 후보가 여러 건이라 하나를 고를 수 없습니다.',
  incomplete_sum: '금액을 알 수 없는 행이 섞여 있어 합계를 확정할 수 없습니다.',
}

export const RATE_PROBLEMS: Record<RateProblem, string> = {
  previous_zero: '이전 값이 0입니다',
  previous_blank: '이전 값이 비어 있습니다',
  new_blank: '새 값이 비어 있습니다',
  not_number: '숫자가 아닌 값이 있습니다',
}

/** 확인 필요나 데이터 문제로 나눈 이유. 해당하지 않으면 null */
export function reasonOf(item: Item): string | null {
  if (item.review_reason) return REVIEW_REASONS[item.review_reason]
  const columns = item.issue_columns.join(', ')
  switch (item.issue) {
    case 'blank_key':
      return `${columns} 값이 비어 있어 짝을 찾을 수 없습니다.`
    case 'duplicate_key':
      return `${columns} 값이 같은 행이 여러 번 나와 어느 행끼리 비교할지 정할 수 없습니다.`
    case 'invalid_value':
      return `${columns} 값이 비었거나 금액, 날짜로 읽을 수 없습니다.`
    case 'both_amounts':
      return `${columns}에 모두 금액이 있어 들어온 돈인지 나간 돈인지 알 수 없습니다.`
    case 'no_amount':
      return `${columns}이 모두 비었거나 0입니다.`
    default:
      return null
  }
}
