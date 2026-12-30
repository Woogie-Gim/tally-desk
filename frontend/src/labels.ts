import type { Category, ColumnKind, Mode, Rules } from './api/types'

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
