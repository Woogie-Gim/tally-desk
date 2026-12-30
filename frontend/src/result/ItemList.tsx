import { useVirtualizer } from '@tanstack/react-virtual'
import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import { fetchItems, isExpired, toApiError, type ApiError } from '../api/client'
import type { Category, Item, ItemQuery, Mode, Side } from '../api/types'
import { Busy } from '../components/Busy'
import { ErrorNotice } from '../components/ErrorNotice'
import { ItemRow } from './ItemRow'

const PAGE_SIZE = 100
// 보이는 쪽에서 이만큼 떨어진 쪽은 버려 브라우저 메모리를 일정하게 유지
const KEEP_PAGES = 10
// 빠르게 스크롤하며 지나치는 쪽은 요청하지 않음
const SETTLE_MS = 80

interface Props {
  resultId: string
  mode: Mode
  query: ItemQuery
  names: Record<Side, string>
  categories: Record<Category, string>
  empty: ReactNode
  onTotal: (total: number) => void
  onExpired: () => void
}

/** 조건이 바뀌면 key로 새로 만들어 쪽과 스크롤, 펼침을 초기화 */
export function ItemList(props: Props) {
  const { resultId, query, onTotal, onExpired } = props
  const scroller = useRef<HTMLDivElement>(null)
  const loading = useRef(new Map<number, AbortController>())
  const current = useRef(0)
  const [total, setTotal] = useState<number | null>(null)
  const [pages, setPages] = useState<ReadonlyMap<number, Item[]>>(new Map())
  const [opened, setOpened] = useState<ReadonlySet<number>>(new Set())
  const [error, setError] = useState<ApiError | null>(null)
  // React Compiler를 쓰지 않으므로 가상 스크롤의 함수가 매번 바뀌어도 문제없음
  // eslint-disable-next-line react-hooks/incompatible-library
  const virtualizer = useVirtualizer({
    count: total ?? 0,
    getScrollElement: () => scroller.current,
    estimateSize: () => 64,
    overscan: 8,
  })
  const rows = virtualizer.getVirtualItems()
  const firstPage = Math.floor((rows[0]?.index ?? 0) / PAGE_SIZE)
  const lastPage = Math.floor((rows.at(-1)?.index ?? 0) / PAGE_SIZE)

  const load = useCallback(
    (page: number) => {
      if (loading.current.has(page)) return
      const controller = new AbortController()
      loading.current.set(page, controller)
      fetchItems(resultId, query, page * PAGE_SIZE, PAGE_SIZE, controller.signal)
        .then((loaded) => {
          setTotal(loaded.total)
          onTotal(loaded.total)
          setPages((old) => {
            const near = [...old].filter(
              ([number]) => Math.abs(number - current.current) <= KEEP_PAGES,
            )
            return new Map([...near, [page, loaded.items]])
          })
        })
        .catch((caught) => {
          if (controller.signal.aborted) return
          const failed = toApiError(caught)
          if (isExpired(failed)) onExpired()
          else setError(failed)
        })
        .finally(() => {
          if (loading.current.get(page) === controller) loading.current.delete(page)
        })
    },
    [resultId, query, onTotal, onExpired],
  )

  useEffect(() => {
    const running = loading.current
    return () => {
      running.forEach((controller) => controller.abort())
      running.clear()
    }
  }, [])

  useEffect(() => {
    current.current = firstPage
    if (error) return
    const missing: number[] = []
    for (let page = firstPage; page <= lastPage; page++) if (!pages.has(page)) missing.push(page)
    if (missing.length === 0) return
    const timer = setTimeout(() => missing.forEach(load), total === null ? 0 : SETTLE_MS)
    return () => clearTimeout(timer)
  }, [firstPage, lastPage, pages, total, error, load])

  const toggle = useCallback((index: number) => {
    setOpened((old) => {
      const next = new Set(old)
      if (!next.delete(index)) next.add(index)
      return next
    })
  }, [])

  return (
    <>
      {error && (
        <ErrorNotice error={error}>
          <button type="button" onClick={() => setError(null)}>
            다시 시도
          </button>
        </ErrorNotice>
      )}
      <div ref={scroller} className="item-scroll" tabIndex={0} role="rowgroup" aria-label="항목">
        {total === null && !error && <Busy>항목을 불러오는 중</Busy>}
        {total === 0 && <div className="item-empty">{props.empty}</div>}
        <div style={{ height: virtualizer.getTotalSize(), position: 'relative' }}>
          <div style={{ transform: `translateY(${rows[0]?.start ?? 0}px)` }}>
            {rows.map(({ index }) => {
              const item = pages.get(Math.floor(index / PAGE_SIZE))?.[index % PAGE_SIZE]
              return (
                <div
                  key={index}
                  ref={virtualizer.measureElement}
                  data-index={index}
                  className="item-wrap"
                >
                  {item ? (
                    <ItemRow
                      item={item}
                      position={index}
                      resultId={resultId}
                      mode={props.mode}
                      names={props.names}
                      categories={props.categories}
                      open={opened.has(item.index)}
                      onToggle={toggle}
                      onExpired={onExpired}
                    />
                  ) : (
                    <p className="item-loading">불러오는 중</p>
                  )}
                </div>
              )
            })}
          </div>
        </div>
      </div>
    </>
  )
}
