import type { AmountSource, ColumnInfo } from '../api/types'
import { ColumnSelect } from './ColumnSelect'

interface Props {
  label: string
  columns: ColumnInfo[]
  value: AmountSource | null
  onChange: (value: AmountSource) => void
}

/** 아직 고르지 않은 열은 빈 문자열로 둠 */
export function AmountEditor({ label, columns, value, onChange }: Props) {
  const source = value ?? { type: 'single', column: '' }
  return (
    <fieldset>
      <legend>{label} 금액</legend>
      <div className="inline">
        <label className="choice">
          <input
            type="radio"
            checked={source.type === 'single'}
            onChange={() => onChange({ type: 'single', column: '' })}
          />
          금액 한 열
        </label>
        <label className="choice">
          <input
            type="radio"
            checked={source.type === 'split'}
            onChange={() => onChange({ type: 'split', deposit: '', withdrawal: '' })}
          />
          입금과 출금 두 열
        </label>
      </div>
      {source.type === 'single' ? (
        <label>
          <span>금액 열</span>
          <ColumnSelect
            label={`${label} 금액 열`}
            columns={columns}
            value={source.column}
            onChange={(column) => onChange({ type: 'single', column: column ?? '' })}
          />
        </label>
      ) : (
        <>
          <div className="fields">
            <label>
              <span>입금 (장부는 차변)</span>
              <ColumnSelect
                label={`${label} 입금 열`}
                columns={columns}
                value={source.deposit}
                onChange={(deposit) => onChange({ ...source, deposit: deposit ?? '' })}
              />
            </label>
            <label>
              <span>출금 (장부는 대변)</span>
              <ColumnSelect
                label={`${label} 출금 열`}
                columns={columns}
                value={source.withdrawal}
                onChange={(withdrawal) => onChange({ ...source, withdrawal: withdrawal ?? '' })}
              />
            </label>
          </div>
          <p className="hint">입금에서 출금을 뺀 금액으로 비교합니다.</p>
        </>
      )}
    </fieldset>
  )
}
