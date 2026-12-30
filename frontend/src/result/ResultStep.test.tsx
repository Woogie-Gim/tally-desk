import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { beforeEach, expect, test, vi } from 'vitest'
import type { Detail, Item, ItemQuery, MoneyTotals, ResultInfo } from '../api/types'
import { makeItem, makeLine, makeResult } from '../test/results'
import { formatNumber, formatShare, formatSigned } from './format'
import { ResultStep } from './ResultStep'

type ItemsBody = { result_id: string; query: ItemQuery; offset: number; limit: number }
let items: (body: ItemsBody) => Response
let detail: (body: { index: number; offset: number; issues: boolean }) => Response
let asked: ItemsBody[]
let exported: unknown[]
let file: () => Response

const page = (list: Item[], total = list.length) => Response.json({ total, items: list })
const failure = (code: string, status: number) =>
  Response.json({ error: { code, message: '원인', solution: '해결' } }, { status })

beforeEach(() => {
  asked = []
  exported = []
  file = () => failure('unexpected', 500)
  items = () => page([])
  detail = () => failure('unexpected', 500)
  vi.stubGlobal('fetch', async (path: string, init: RequestInit) => {
    const body = JSON.parse(init.body as string)
    if (path === '/api/results/detail') return detail(body)
    if (path === '/api/results/export') {
      exported.push(body)
      return file()
    }
    expect(path).toBe('/api/results/items')
    asked.push(body)
    return items(body)
  })
})

const onCompareAgain = vi.fn()
const onUploadAgain = vi.fn()

function show(result: ResultInfo) {
  render(
    <ResultStep result={result} onCompareAgain={onCompareAgain} onUploadAgain={onUploadAgain} />,
  )
}

const table = () => within(screen.getByRole('table', { name: '비교 결과' }))
const lastQuery = () => asked.at(-1)?.query

const money = (column: string, net = '300', change: Partial<MoneyTotals> = {}): MoneyTotals => ({
  column,
  word: '금액',
  lines: [
    { label: '순 차이', value: net, signed: true },
    { label: '증가 합계', value: '500', signed: true },
    { label: '지난달에만 있는 금액', value: '1234567.5', signed: false },
  ],
  unknown: 0,
  ...change,
})

test('숫자는 부호와 쉼표를 붙이고 큰 수도 그대로 보여준다', () => {
  expect(formatNumber('-1234567.89')).toBe('-1,234,567.89')
  expect(formatNumber('123')).toBe('123')
  expect(formatNumber('9007199254740993000')).toBe('9,007,199,254,740,993,000')
  expect(formatSigned('1000')).toBe('+1,000')
  expect(formatSigned('0')).toBe('0')
  expect(formatSigned('-5')).toBe('-5')
  expect(formatShare(1, 50_000)).toBe('0.1% 미만')
  expect(formatShare(49_999, 50_000)).toBe('99.9%')
  expect(formatShare(1, 3)).toBe('33.3%')
})

test('비교 방식에 없는 카드는 숨기고 파일 이름을 쓴다', () => {
  show(makeResult({ mode: 'roster', counts: { match: 3, left_only: 1 } }))

  const cards = within(screen.getByRole('group', { name: '분류별 건수' }))
  expect(cards.getAllByRole('button').map((card) => card.textContent)).toEqual([
    '전체4건',
    '= 일치3건',
    '◀ 지난달에만 있음1건',
    '▶ 이번 달에만 있음0건',
  ])
  expect(screen.queryByRole('region', { name: '금액 차이' })).not.toBeInTheDocument()
  expect(screen.getByText(/지난달 1,210행, 이번 달 1,205행/)).toBeInTheDocument()
})

test('금액은 열별로 보여주고 대표 열을 바꿀 수 있다', () => {
  show(
    makeResult({
      counts: { changed: 1, review: 2 },
      issues: 1,
      issue_rows: 3,
      money: [money('기본급', '-7', { unknown: 4 }), money('실지급액')],
      main_money: 1,
    }),
  )
  const card = within(screen.getByRole('region', { name: '금액 차이' }))
  const values = () => card.getAllByRole('definition').map((node) => node.textContent)

  expect(values()).toEqual(['+300', '+500', '1,234,567.5'])
  expect(card.getByText(/뺀 것: 확인 필요 2건, 데이터 문제 3행\./)).toBeInTheDocument()
  fireEvent.change(card.getByLabelText('기준 열'), { target: { value: '0' } })

  expect(values()[0]).toBe('-7')
  expect(card.getByText(/금액을 알 수 없는 4건/)).toBeInTheDocument()
})

test('처음에는 일치를 뺀 항목을 보여주고 카드와 차트로 거른다', async () => {
  show(makeResult({ counts: { match: 8, changed: 1, left_only: 1 } }))
  await waitFor(() => expect(asked).toHaveLength(1))
  expect(lastQuery()).toMatchObject({
    issues: false,
    categories: ['changed', 'left_only', 'right_only'],
    sort: 'priority',
  })

  fireEvent.click(screen.getByRole('button', { name: /일치8건/ }))
  await waitFor(() => expect(lastQuery()?.categories).toEqual(['match']))
  expect(screen.getByLabelText('보기')).toHaveValue('match')

  const chart = within(screen.getByRole('region', { name: '분류별 비율' }))
  fireEvent.click(chart.getByRole('button', { name: '변경 1건, 10.0%' }))
  await waitFor(() => expect(lastQuery()?.categories).toEqual(['changed']))
  expect(screen.getByRole('button', { name: /변경1건/ })).toHaveAttribute('aria-pressed', 'true')
})

test('카드를 누르면 검색과 열 조건을 지워 건수가 카드와 같아진다', async () => {
  show(makeResult({ counts: { changed: 5 }, value_columns: [{ left: '단가', right: '단가' }] }))

  fireEvent.change(screen.getByLabelText('바뀐 열'), { target: { value: '0' } })
  fireEvent.change(screen.getByLabelText('검색'), { target: { value: ' 한빛 ' } })
  await waitFor(() => expect(lastQuery()).toMatchObject({ search: '한빛', changed_column: 0 }))
  fireEvent.click(screen.getByRole('button', { name: /변경5건/ }))

  await waitFor(() => expect(lastQuery()).toMatchObject({ search: '', changed_column: null }))
  expect(screen.getByLabelText('검색')).toHaveValue('')
})

test('제목을 누르면 정렬하고 다시 누르면 순서를 뒤집는다', async () => {
  show(makeResult({ counts: { changed: 1 }, money: [money('단가')] }))

  fireEvent.click(table().getByRole('button', { name: /기준 값/ }))
  await waitFor(() => expect(lastQuery()).toMatchObject({ sort: 'key', descending: false }))
  fireEvent.click(table().getByRole('button', { name: /기준 값/ }))
  await waitFor(() => expect(lastQuery()).toMatchObject({ sort: 'key', descending: true }))
  expect(table().getByRole('columnheader', { name: /기준 값/ })).toHaveAttribute(
    'aria-sort',
    'descending',
  )
  fireEvent.change(screen.getByLabelText('정렬'), { target: { value: 'difference' } })
  await waitFor(() => expect(lastQuery()).toMatchObject({ sort: 'difference', descending: false }))
})

test('바뀐 값과 인상률, 표기만 다른 원본 값, 한쪽에만 있는 값을 보여준다', async () => {
  items = () =>
    page([
      makeItem({
        lines: [
          makeLine({ note: '+10.00%' }),
          makeLine({
            name: '거래처 / 업체',
            before: '㈜한빛',
            after: '주식회사 한빛',
            status: 'notation',
            numeric: false,
          }),
        ],
      }),
      makeItem({
        index: 1,
        key: 'B-1',
        category: 'left_only',
        right_numbers: [],
        right_count: 0,
        lines: [makeLine({ name: '품명', before: '볼펜', after: '', status: null })],
      }),
    ])
  show(makeResult({ counts: { changed: 1, left_only: 1 } }))

  const changed = within((await table().findByText('A-1')).closest('[role=row]') as HTMLElement)
  const cells = changed.getAllByRole('cell').map((cell) => cell.textContent)
  expect(cells.slice(0, 4)).toEqual(['≠ 변경', 'A-1', '2', '3'])
  expect(changed.getByText('+10.00%')).toBeInTheDocument()
  expect(changed.getByText('1,100').closest('.line')).toHaveClass('line-numeric')
  expect(changed.getByText('거래처 / 업체')).toHaveTextContent('표기만 다름')
  expect(changed.getByText('㈜한빛')).toBeInTheDocument()
  expect(changed.getByText('주식회사 한빛')).toBeInTheDocument()

  const single = within(table().getByText('B-1').closest('[role=row]') as HTMLElement)
  expect(single.getByText('◀').parentElement).toHaveTextContent('지난달에만 있음')
  expect(single.getByText('볼펜')).toBeInTheDocument()
  expect(single.getByText('(없음)')).toBeInTheDocument()
})

test('확인 필요와 데이터 문제의 이유를 문장으로 보여준다', async () => {
  items = ({ query }) =>
    query.issues
      ? page([makeItem({ category: null, reason: '사번 값이 비어 있습니다.', key: '' })])
      : page([makeItem({ category: 'review', reason: '짝을 정할 수 없습니다.' })])
  show(makeResult({ mode: 'amounts', counts: { review: 1 }, issues: 1, issue_rows: 1 }))

  expect(await table().findByText('짝을 정할 수 없습니다.')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: /데이터 문제 1행/ }))
  expect(await table().findByText('사번 값이 비어 있습니다.')).toBeInTheDocument()
})

test('묶음을 펼쳐 원본 행을 보고 더 불러온다', async () => {
  const rows = (from: number, count: number) =>
    Array.from({ length: count }, (_, i) => ({ number: from + i, values: [`값${from + i}`] }))
  items = () => page([makeItem({ category: 'review', index: 7, left_count: 0, right_count: 150 })])
  const requests: unknown[] = []
  detail = (body) => {
    requests.push(body)
    return Response.json({
      fields: [],
      left: { columns: ['코드'], total: 0, rows: [] },
      right: {
        columns: ['코드'],
        total: 150,
        rows: body.offset === 0 ? rows(2, 100) : rows(102, 50),
      },
    } satisfies Detail)
  }
  show(makeResult({ mode: 'sums', counts: { review: 1 } }))

  const toggle = await screen.findByRole('button', { name: 'A-1 원본 150행 펼치기' })
  fireEvent.click(toggle)
  expect(await screen.findByText('값2')).toBeInTheDocument()
  expect(toggle).toHaveAttribute('aria-expanded', 'true')
  fireEvent.click(screen.getByRole('button', { name: '원본 행 더 보기 (100 / 150)' }))
  expect(await screen.findByText('값151')).toBeInTheDocument()
  expect(screen.getByText('값2')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /더 보기/ })).not.toBeInTheDocument()
  expect(requests).toEqual(
    [0, 100].map((offset) => ({ result_id: 'r1', issues: false, index: 7, offset })),
  )
  fireEvent.click(toggle)
  expect(screen.queryByText('값2')).not.toBeInTheDocument()
})

test('결과가 많아도 한 쪽만 받고 화면에 필요한 줄만 그린다', async () => {
  items = ({ offset, limit }) =>
    page(
      Array.from({ length: limit }, (_, i) =>
        makeItem({ index: offset + i, key: `K${offset + i}` }),
      ),
      50_000,
    )
  show(makeResult({ counts: { changed: 50_000 } }))

  await table().findByText('K0')
  expect(screen.getByText('50,000건 표시')).toBeInTheDocument()
  expect(asked).toHaveLength(1)
  expect(asked[0]).toMatchObject({ offset: 0, limit: 100 })
  expect(table().getAllByRole('row').length).toBeLessThan(40)
})

test('차이가 없으면 알리고 일치한 항목을 볼 수 있다', async () => {
  show(makeResult({ counts: { match: 12 }, issues: 1, issue_rows: 2 }))

  expect(await screen.findByText(/차이가 없습니다/)).toBeInTheDocument()
  expect(screen.getByText(/데이터 문제 2행은 비교하지 못했으니/)).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: '일치한 항목 보기' }))
  await waitFor(() => expect(lastQuery()?.categories).toContain('match'))
})

test('검색 결과가 없으면 조건을 지울 수 있다', async () => {
  items = ({ query }) => page(query.search ? [] : [makeItem()])
  show(makeResult({ counts: { changed: 1 } }))
  await table().findByText('A-1')

  fireEvent.change(screen.getByLabelText('검색'), { target: { value: '없는값' } })
  expect(await screen.findByText('검색 결과가 없습니다.')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: '조건 지우기' }))

  expect(await table().findByText('A-1')).toBeInTheDocument()
})

test('결과가 만료되면 다시 비교하거나 올리도록 안내한다', async () => {
  items = () => failure('expired', 410)
  show(makeResult({ counts: { changed: 1 } }))

  expect(await screen.findByRole('alert')).toHaveTextContent('결과 보관 시간이 지났습니다')
  expect(screen.queryByRole('table')).not.toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: '파일 다시 올리기' }))
  expect(onUploadAgain).toHaveBeenCalledOnce()
})

test('화면을 켜 둔 채 보관 시간이 지나도 만료를 알린다', () => {
  vi.useFakeTimers()
  try {
    show(makeResult({ counts: { changed: 1 }, expires_in: 60 }))
    act(() => vi.advanceTimersByTime(59_000))
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    act(() => vi.advanceTimersByTime(1_000))
    expect(screen.getByRole('alert')).toHaveTextContent('결과 보관 시간이 지났습니다')
  } finally {
    vi.useRealTimers()
  }
})

test('불러오지 못하면 원인을 알리고 다시 시도할 수 있다', async () => {
  items = () => failure('broken', 500)
  show(makeResult({ counts: { changed: 1 } }))

  expect(await screen.findByRole('alert')).toHaveTextContent('해결 방법: 해결')
  items = () => page([makeItem()])
  fireEvent.click(screen.getByRole('button', { name: '다시 시도' }))

  expect(await table().findByText('A-1')).toBeInTheDocument()
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})

test('필터와 관계없이 전체 결과를 서버가 정한 이름으로 저장한다', async () => {
  const downloads: string[] = []
  vi.stubGlobal('URL', { createObjectURL: () => 'blob:1', revokeObjectURL: () => undefined })
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (
    this: HTMLAnchorElement,
  ) {
    downloads.push(this.download)
  })
  const name = 'tallydesk_급여_20260131_092000.xlsx'
  file = () =>
    new Response('내용', {
      headers: {
        'Content-Disposition': `attachment; filename*=UTF-8''${encodeURIComponent(name)}`,
      },
    })
  show(makeResult({ id: 'r1', counts: { match: 5, changed: 1 }, partner_mismatches: 2 }))
  const panel = within(screen.getByRole('region', { name: '결과 저장' }))
  expect(panel.getByText(/필터나 검색과 관계없이 전체 결과를 저장합니다/)).toBeInTheDocument()
  expect(panel.getByText(/거래처명 다름 2건은 일치에 속하므로/)).toBeInTheDocument()

  fireEvent.click(panel.getByRole('button', { name: '엑셀로 저장' }))
  expect(panel.getByRole('button', { name: 'CSV로 저장' })).toBeDisabled()
  expect(await panel.findByText(`${name} 파일을 저장했습니다.`)).toBeInTheDocument()
  fireEvent.click(panel.getByLabelText('일치 항목 5건도 포함'))
  fireEvent.click(panel.getByRole('button', { name: 'CSV로 저장' }))

  await waitFor(() => expect(downloads).toHaveLength(2))
  expect(downloads[0]).toBe(name)
  expect(exported).toEqual([
    { result_id: 'r1', format: 'xlsx', include_matches: false },
    { result_id: 'r1', format: 'csv', include_matches: true },
  ])
})

test('저장하지 못하면 이유를 알리고 만료되면 결과 안내로 바꾼다', async () => {
  file = () => failure('export_too_large', 413)
  show(makeResult({ counts: { changed: 1 } }))
  fireEvent.click(screen.getByRole('button', { name: '엑셀로 저장' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('해결 방법: 해결')

  file = () => failure('expired', 410)
  fireEvent.click(screen.getByRole('button', { name: 'CSV로 저장' }))
  expect(await screen.findByText('결과 보관 시간이 지났습니다')).toBeInTheDocument()
})
