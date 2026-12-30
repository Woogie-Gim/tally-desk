import type { ColumnInfo, ColumnKind, ColumnPair, Side } from '../api/types'
import { KINDS } from '../labels'
import { ColumnSelect } from './ColumnSelect'

interface Props {
  title: string
  description: string
  // 화면 읽기 프로그램에서 줄을 구분할 이름
  itemName: string
  pairs: ColumnPair[]
  columns: Record<Side, ColumnInfo[]>
  labels: Record<Side, string>
  onChange: (pairs: ColumnPair[]) => void
}

export function PairEditor(props: Props) {
  const { title, description, itemName, pairs, columns, labels, onChange } = props

  function update(index: number, change: Partial<ColumnPair>) {
    onChange(pairs.map((pair, i) => (i === index ? { ...pair, ...change } : pair)))
  }

  function add() {
    const unused = (side: Side) =>
      columns[side].find(({ name }) => !pairs.some((pair) => pair[side] === name))?.name ?? ''
    onChange([...pairs, { left: unused('left'), right: unused('right'), kind: 'text' }])
  }

  return (
    <section className="panel" aria-label={title}>
      <h3>{title}</h3>
      <p className="hint">{description}</p>
      {pairs.length === 0 && <p>아직 고른 열이 없습니다.</p>}
      {pairs.map((pair, index) => {
        const name = `${itemName} ${index + 1}`
        return (
          <div className="pair-row" key={index} role="group" aria-label={name}>
            {(['left', 'right'] as const).map((side) => (
              <label key={side}>
                <span>{labels[side]}</span>
                <ColumnSelect
                  label={`${name} ${labels[side]}`}
                  columns={columns[side]}
                  value={pair[side]}
                  onChange={(value) => update(index, { [side]: value ?? '' })}
                />
              </label>
            ))}
            <label>
              <span>열 종류</span>
              <select
                aria-label={`${name} 열 종류`}
                value={pair.kind}
                onChange={(event) => update(index, { kind: event.target.value as ColumnKind })}
              >
                {KINDS.map((item) => (
                  <option key={item.kind} value={item.kind}>
                    {item.name}
                  </option>
                ))}
              </select>
            </label>
            <button
              type="button"
              aria-label={`${name} 삭제`}
              onClick={() => onChange(pairs.filter((_, i) => i !== index))}
            >
              삭제
            </button>
          </div>
        )
      })}
      <button type="button" onClick={add}>
        {itemName} 추가
      </button>
    </section>
  )
}
