import type { Category, ResultInfo } from '../api/types'
import { CATEGORY_ICONS, MODE_CATEGORIES } from '../labels'
import { CategoryMark } from './CategoryMark'
import type { Filter } from './filter'
import { formatShare } from './format'

interface Props {
  result: ResultInfo
  categories: Record<Category, string>
  filter: Filter
  onFilter: (filter: Filter) => void
}

/** 분류별 비율을 막대 하나로 표시. 적은 분류도 누를 수 있게 최소 너비를 둠 */
export function ShareChart({ result, categories, filter, onFilter }: Props) {
  const { total, counts } = result.summary
  if (total === 0) return null
  const shown = MODE_CATEGORIES[result.mode].filter((category) => counts[category] > 0)
  const describe = (category: Category) =>
    `${categories[category]} ${counts[category].toLocaleString()}건, ${formatShare(counts[category], total)}`
  return (
    <section className="panel" aria-label="분류별 비율">
      <h3>분류별 비율</h3>
      <div className="share-bar">
        {shown.map((category) => (
          // 같은 기능의 버튼이 아래 범례에 있어 키보드와 화면 읽기에서는 건너뜀
          <button
            key={category}
            type="button"
            tabIndex={-1}
            aria-hidden="true"
            className={`share share-${category}`}
            data-active={filter === category}
            data-tip={describe(category)}
            style={{ flexGrow: counts[category] }}
            onClick={() => onFilter(category)}
          >
            {counts[category] / total >= 0.06 && CATEGORY_ICONS[category]}
          </button>
        ))}
      </div>
      <ul className="legend">
        {shown.map((category) => (
          <li key={category}>
            <button
              type="button"
              aria-pressed={filter === category}
              aria-label={describe(category)}
              onClick={() => onFilter(category)}
            >
              <CategoryMark category={category} /> {categories[category]}{' '}
              <strong>{formatShare(counts[category], total)}</strong>
            </button>
          </li>
        ))}
      </ul>
    </section>
  )
}
