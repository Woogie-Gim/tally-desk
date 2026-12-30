export type Mode = 'changes' | 'roster' | 'amounts' | 'sums'
export type Side = 'left' | 'right'
export type ColumnKind = 'text' | 'code' | 'amount' | 'date' | 'id_number'
export type Category = 'match' | 'changed' | 'left_only' | 'right_only' | 'review'

export interface ErrorBody {
  code: string
  message: string
  solution: string
}

export interface Template {
  id: string
  name: string
  description: string
  mode: Mode
  left_label: string
  right_label: string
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
}

export interface TableRef {
  source_id: string
  sheet: string
  header_row: number | null
}

export interface ResultInfo {
  id: string
  mode: Mode
  summary: {
    total: number
    counts: Record<Category, number>
    issue_rows: number
    left_rows: number
    right_rows: number
    partner_mismatches: number
  }
  left_columns: string[]
  right_columns: string[]
  expires_in: number
}
