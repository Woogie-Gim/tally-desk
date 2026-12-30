import type { ColumnInfo } from '../api/types'

interface Props {
  label: string
  columns: ColumnInfo[]
  value: string | null
  emptyText?: string
  onChange: (value: string | null) => void
}

export function ColumnSelect({ label, columns, value, emptyText = '열 선택', onChange }: Props) {
  return (
    <select
      aria-label={label}
      value={value ?? ''}
      onChange={(event) => onChange(event.target.value || null)}
    >
      <option value="">{emptyText}</option>
      {columns.map(({ name, uncalculated_rows }) => (
        <option key={name} value={name}>
          {uncalculated_rows > 0 ? `${name} (계산값 없는 수식 있음)` : name}
        </option>
      ))}
    </select>
  )
}
