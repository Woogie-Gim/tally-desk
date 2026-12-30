import type { ColumnInfo, Side } from '../api/types'
import { AmountEditor } from '../components/AmountEditor'
import { ColumnSelect } from '../components/ColumnSelect'
import { PairEditor } from '../components/PairEditor'
import { RULES } from '../labels'
import { isAmount, isDays, type Draft } from '../settings'

interface Props {
  draft: Draft
  columns: Record<Side, ColumnInfo[]>
  labels: Record<Side, string>
  terms: Record<Side, [string, string]>
  onChange: (draft: Draft) => void
}

const SIDES = ['left', 'right'] as const

export function SettingsStep({ draft, columns, labels, terms, onChange }: Props) {
  const { mode } = draft
  const usesAmount = mode === 'amounts' || mode === 'sums'

  function columnFields(role: 'date' | 'partner', name: string, emptyText?: string) {
    return SIDES.map((side) => (
      <label key={side}>
        <span>{`${labels[side]} ${name}`}</span>
        <ColumnSelect
          label={`${labels[side]} ${name}`}
          columns={columns[side]}
          value={draft[role][side]}
          emptyText={emptyText}
          onChange={(value) => onChange({ ...draft, [role]: { ...draft[role], [side]: value } })}
        />
      </label>
    ))
  }

  return (
    <>
      <p>자동으로 제안한 설정입니다. 맞는지 확인하고 필요하면 바꿔 주세요.</p>
      {mode !== 'amounts' && (
        <PairEditor
          title="기준 열"
          description={
            mode === 'sums'
              ? '값이 같은 행끼리 묶어 합계를 냅니다. 여러 개면 모두 같아야 묶습니다.'
              : '양쪽에서 같은 행을 찾는 열입니다. 여러 개면 모두 같아야 같은 행으로 봅니다.'
          }
          itemName="기준 열"
          pairs={draft.keys}
          columns={columns}
          labels={labels}
          onChange={(keys) => onChange({ ...draft, keys })}
        />
      )}
      {mode === 'changes' && (
        <PairEditor
          title="비교할 열"
          description="같은 행에서 값이 바뀌었는지 볼 열입니다."
          itemName="비교 열"
          pairs={draft.values}
          columns={columns}
          labels={labels}
          onChange={(values) => onChange({ ...draft, values })}
        />
      )}
      {mode === 'changes' && draft.values.some((pair) => pair.kind === 'amount') && (
        <section className="panel" aria-label="인상률">
          <label className="choice">
            <input
              type="checkbox"
              checked={draft.change_rate}
              onChange={(event) => onChange({ ...draft, change_rate: event.target.checked })}
            />
            <span>
              인상률 표시
              <span className="hint">
                바뀐 금액이 이전 값에서 몇 퍼센트 오르거나 내렸는지 함께 보여줍니다
              </span>
            </span>
          </label>
        </section>
      )}
      {usesAmount && (
        <section className="panel" aria-label="금액 열">
          <h3>금액 열</h3>
          <div className="columns">
            {SIDES.map((side) => (
              <AmountEditor
                key={side}
                label={labels[side]}
                terms={terms[side]}
                columns={columns[side]}
                value={draft.amount[side]}
                onChange={(value) =>
                  onChange({ ...draft, amount: { ...draft.amount, [side]: value } })
                }
              />
            ))}
          </div>
        </section>
      )}
      {mode === 'amounts' && (
        <>
          <section className="panel" aria-label="날짜와 거래처">
            <h3>날짜와 거래처</h3>
            <div className="fields">{columnFields('date', '날짜 열')}</div>
            <div className="fields">{columnFields('partner', '거래처 열', '사용 안 함')}</div>
            <p className="hint">거래처는 금액과 날짜가 맞는 후보가 여럿일 때 고르는 데 씁니다.</p>
          </section>
          <section className="panel" aria-label="허용 범위">
            <h3>허용 범위</h3>
            <div className="fields">
              <label>
                <span>금액 허용 오차</span>
                <input
                  type="text"
                  inputMode="decimal"
                  aria-invalid={!isAmount(draft.amount_tolerance)}
                  value={draft.amount_tolerance}
                  onChange={(event) => onChange({ ...draft, amount_tolerance: event.target.value })}
                />
              </label>
              <label>
                <span>날짜 허용 일수</span>
                <input
                  type="text"
                  inputMode="numeric"
                  aria-invalid={!isDays(draft.day_tolerance)}
                  value={draft.day_tolerance}
                  onChange={(event) => onChange({ ...draft, day_tolerance: event.target.value })}
                />
              </label>
            </div>
            <p className="hint">적은 값까지 같은 거래로 봅니다. 0이면 똑같아야 합니다.</p>
          </section>
        </>
      )}
      <section className="panel" aria-label="표기 통일 규칙">
        <h3>표기 통일 규칙</h3>
        <p className="hint">비교할 때만 적용하고 결과에는 원본 값을 보여줍니다.</p>
        <div className="rules">
          {RULES.map(({ rule, name, example }) => (
            <label key={rule} className="choice">
              <input
                type="checkbox"
                checked={draft.rules[rule]}
                onChange={(event) =>
                  onChange({ ...draft, rules: { ...draft.rules, [rule]: event.target.checked } })
                }
              />
              <span>
                {name}
                <span className="hint">{example}</span>
              </span>
            </label>
          ))}
        </div>
      </section>
    </>
  )
}
