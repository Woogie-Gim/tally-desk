import { memo } from 'react'
import type { Category, Item, Mode, Side } from '../api/types'
import { reasonOf } from '../labels'
import { CategoryMark } from './CategoryMark'
import { ItemDetail } from './ItemDetail'
import { Lines } from './Lines'
import { itemLines } from './lineData'

interface Props {
  item: Item
  position: number
  resultId: string
  mode: Mode
  names: Record<Side, string>
  categories: Record<Category, string>
  open: boolean
  onToggle: (index: number) => void
  onExpired: () => void
}

function rowNumbers(numbers: number[], count: number): string {
  if (count === 0) return '-'
  const rest = count - numbers.length
  return numbers.join(', ') + (rest > 0 ? ` 외 ${rest.toLocaleString()}행` : '')
}

/** 스크롤할 때 이미 그린 줄은 다시 그리지 않음 */
export const ItemRow = memo(function ItemRow(props: Props) {
  const { item, position, mode, names, categories, open, onToggle } = props
  const { category } = item
  const lines = itemLines(item, mode)
  const reason = reasonOf(item)
  const rows = item.left_count + item.right_count
  return (
    <>
      <div className="item" role="row" aria-rowindex={position + 2}>
        <div role="cell" className="item-category">
          {category ? <CategoryMark category={category} /> : <span className="mark">!</span>}{' '}
          {category ? categories[category] : '데이터 문제'}
          {item.partner_mismatch && <span className="tag">거래처명 다름</span>}
        </div>
        <div role="cell" className="item-key">
          {item.key || <span className="hint">(비어 있음)</span>}
        </div>
        <div role="cell" className="item-number" data-side={`${names.left} 행`}>
          {rowNumbers(item.left_numbers, item.left_count)}
        </div>
        <div role="cell" className="item-number" data-side={`${names.right} 행`}>
          {rowNumbers(item.right_numbers, item.right_count)}
        </div>
        <div role="cell" className="item-lines">
          {reason && <p>{reason}</p>}
          <Lines lines={lines} names={names} />
          {!reason && lines.length === 0 && (
            <span className="hint">
              {category === 'match' ? '비교한 값이 모두 같습니다.' : '다른 값이 없습니다.'}
            </span>
          )}
        </div>
        <div role="cell" className="item-toggle">
          <button
            type="button"
            aria-expanded={open}
            aria-label={`${item.key || '비어 있는 항목'} 원본 ${rows}행 ${open ? '접기' : '펼치기'}`}
            onClick={() => onToggle(item.index)}
          >
            {open ? '접기' : '원본'}
          </button>
        </div>
      </div>
      {open && (
        <div role="row">
          <div role="cell" aria-colspan={6}>
            <ItemDetail
              resultId={props.resultId}
              issues={category === null}
              index={item.index}
              names={names}
              onExpired={props.onExpired}
            />
          </div>
        </div>
      )}
    </>
  )
})
