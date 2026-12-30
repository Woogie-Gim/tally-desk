import type { Category } from '../api/types'
import { CATEGORY_ICONS } from '../labels'

/** 분류 색과 기호. 이름은 옆에 글자로 따로 적음 */
export function CategoryMark({ category }: { category: Category }) {
  return (
    <span className={`mark mark-${category}`} aria-hidden="true">
      {CATEGORY_ICONS[category]}
    </span>
  )
}
