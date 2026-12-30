export type Mode = 'changes' | 'roster' | 'amounts' | 'sums'
export type Side = 'left' | 'right'
export type ColumnKind = 'text' | 'code' | 'amount' | 'date' | 'id_number'
export type Category = 'match' | 'changed' | 'left_only' | 'right_only' | 'review'

export interface ErrorBody {
  code: string
  message: string
  solution: string
}

/** 서버의 실제 설정값 */
export interface Limits {
  max_file_mb: number
  max_rows: number
  max_export_cells: number
}

export interface Template {
  id: string
  name: string
  description: string
  mode: Mode
  left_label: string
  right_label: string
  // 금액이 두 열일 때 부르는 말. 통장은 입금과 출금, 장부는 차변과 대변
  left_terms: [string, string]
  right_terms: [string, string]
  // 체험용 샘플 파일 이름. 없으면 null
  left_sample: string | null
  right_sample: string | null
}

export interface ColumnInfo {
  name: string
  // 0보다 크면 계산값 없는 수식이 있어 비교에 쓸 수 없음
  uncalculated_rows: number
}

export interface Preview {
  sheet: string
  header_row: number | null
  guessed_header_row: number | null
  columns: ColumnInfo[]
  data_rows: number
  rows: { number: number; values: string[] }[]
  warnings: string[]
  problem: ErrorBody | null
}

export interface SourceInfo {
  id: string
  // 구글시트는 화면에 보이는 값으로 불러와 반올림 안내가 필요
  origin: 'file' | 'google_sheet'
  label: string
  format: string
  sheets: string[]
  expires_in: number
  preview: Preview
}

export interface ColumnPair {
  left: string
  right: string
  kind: ColumnKind
}

export type AmountSource =
  { type: 'single'; column: string } | { type: 'split'; deposit: string; withdrawal: string }

export interface Rules {
  whitespace: boolean
  width: boolean
  amount: boolean
  date: boolean
  id_hyphen: boolean
  company: boolean
  dash_zero: boolean
}

export interface Settings {
  mode: Mode
  keys: ColumnPair[]
  values: ColumnPair[]
  amount: Record<Side, AmountSource | null>
  date: Record<Side, string | null>
  partner: Record<Side, string | null>
  rules: Rules
  // 소수 오차가 없도록 문자열로 주고받음
  amount_tolerance: string
  day_tolerance: number
  // 변경 비교의 금액 열에 인상률 표시
  change_rate: boolean
}

/** 시트나 헤더를 바꾸기 전의 설정과 그때 있던 열 */
export interface PreviousSettings {
  settings: Settings
  left_columns: string[]
  right_columns: string[]
}

export interface TableRef {
  source_id: string
  sheet: string
  header_row: number | null
}

export interface ColumnNames {
  left: string
  right: string
}

/** 이름과 값은 저장 파일과 같도록 서버가 정함. 값은 소수 오차가 없도록 문자열 */
export interface MoneyTotals {
  column: string
  // 금액 또는 수량
  word: string
  // 첫 줄은 항상 순 차이. signed면 양수에도 부호를 붙임
  lines: { label: string; value: string; signed: boolean }[]
  // 금액을 알 수 없어 더하지 못한 항목 수
  unknown: number
}

export interface ResultInfo {
  id: string
  mode: Mode
  names: Record<Side, string>
  categories: Record<Category, string>
  summary: {
    total: number
    counts: Record<Category, number>
    issue_rows: number
    issues: number
    left_rows: number
    right_rows: number
    partner_mismatches: number
  }
  money: MoneyTotals[]
  main_money: number
  value_columns: ColumnNames[]
  expires_in: number
}

export type SortKey = 'priority' | 'left_row' | 'right_row' | 'key' | 'difference'

export interface ItemQuery {
  issues: boolean
  categories: Category[]
  partner_mismatch: boolean
  changed_column: number | null
  search: string
  sort: SortKey
  descending: boolean
  money_column: number
}

/** 표에서 한 줄로 보여주는 양쪽 값 */
export interface Line {
  name: string
  before: string
  after: string
  // notation은 표기만 다르고 같은 값. 견줄 짝이 없으면 null
  status: 'same' | 'notation' | 'different' | null
  difference: string
  note: string
  // 금액이나 수량이라 오른쪽으로 맞춤
  numeric: boolean
}

export interface Item {
  index: number
  // 데이터 문제면 null
  category: Category | null
  // 확인 필요나 데이터 문제로 나눈 이유
  reason: string | null
  partner_mismatch: boolean
  key: string
  // 앞의 행 번호 몇 개. 전체 수는 count
  left_numbers: number[]
  right_numbers: number[]
  left_count: number
  right_count: number
  lines: Line[]
}

export interface ItemPage {
  total: number
  items: Item[]
}

export interface SideRows {
  columns: string[]
  total: number
  rows: { number: number; values: string[] }[]
}

export interface Detail {
  // 견준 열 전체. 값은 원본 그대로
  fields: Line[]
  left: SideRows
  right: SideRows
}
