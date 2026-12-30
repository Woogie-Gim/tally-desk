import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { beforeEach, expect, test, vi } from 'vitest'
import type { ItemPage, Preview, Settings, SourceInfo } from './api/types'
import { App } from './App'
import { makeResult } from './test/results'

const TEMPLATES = [
  {
    id: 'bank-ledger',
    name: '통장과 장부',
    description: '금액과 날짜로 맞춥니다.',
    mode: 'amounts',
    left_label: '통장',
    right_label: '장부',
    left_terms: ['입금', '출금'],
    right_terms: ['차변', '대변'],
    left_sample: '통장_샘플.xlsx',
    right_sample: '장부_샘플.csv',
  },
]

function preview(columns: string[], change: Partial<Preview> = {}): Preview {
  return {
    sheet: '1월',
    header_row: 1,
    guessed_header_row: 1,
    columns: columns.map((name) => ({ name, uncalculated_rows: 0 })),
    data_rows: 3,
    rows: [
      { number: 1, values: columns },
      { number: 2, values: columns.map(() => '값') },
    ],
    warnings: [],
    problem: null,
    ...change,
  }
}

function source(id: string, columns: string[], change: Partial<Preview> = {}): SourceInfo {
  return {
    id,
    origin: 'file',
    label: `${id}.xlsx`,
    format: 'xlsx',
    sheets: ['1월', '2월'],
    expires_in: 1800,
    preview: preview(columns, change),
  }
}

const SETTINGS: Settings = {
  mode: 'amounts',
  keys: [],
  values: [],
  amount: {
    left: { type: 'split', deposit: '입금', withdrawal: '출금' },
    right: { type: 'single', column: '금액' },
  },
  date: { left: '일자', right: '일자' },
  partner: { left: null, right: null },
  rules: {
    whitespace: true,
    width: true,
    amount: true,
    date: true,
    id_hyphen: true,
    company: true,
    dash_zero: false,
  },
  amount_tolerance: '0',
  day_tolerance: 3,
  change_rate: false,
}

const RESULT = makeResult({
  mode: 'amounts',
  names: { left: '통장', right: '장부' },
  categories: {
    match: '일치',
    changed: '변경',
    left_only: '통장에만 있음',
    right_only: '장부에만 있음',
    review: '확인 필요',
  },
  counts: { match: 1200, left_only: 1, right_only: 2, review: 1 },
  issue_rows: 5,
  issues: 4,
  partner_mismatches: 7,
})

const failure = (code: string, status = 422) =>
  Response.json({ error: { code, message: `${code} 원인`, solution: `${code} 해결` } }, { status })

type Answer = (body: unknown, init: RequestInit) => Response | Promise<Response>
let answers: Record<string, Answer>
let calls: { path: string; method: string; body: unknown }[]

beforeEach(() => {
  calls = []
  const uploads = [
    source('left', ['일자', '입금', '출금', '금액']),
    source('right', ['일자', '금액']),
  ]
  answers = {
    'GET /api/templates': () => Response.json(TEMPLATES),
    'GET /api/limits': () =>
      Response.json({ max_file_mb: 3, max_rows: 7000, max_export_cells: 90_000 }),
    'POST /api/sources/file': () => Response.json(uploads.shift()),
    'POST /api/settings/suggest': () => Response.json(SETTINGS),
    'POST /api/results': () => Response.json(RESULT),
    'POST /api/results/items': () => Response.json({ total: 0, items: [] } satisfies ItemPage),
    'POST /api/results/discard': () => new Response(null, { status: 204 }),
    'POST /api/sources/discard': () => new Response(null, { status: 204 }),
  }
  vi.stubGlobal('fetch', async (path: string, init: RequestInit = {}) => {
    const method = init.method ?? 'GET'
    const body = typeof init.body === 'string' ? JSON.parse(init.body) : init.body
    calls.push({ path, method, body })
    const answer = answers[`${method} ${path}`]
    if (!answer) throw new Error(`준비하지 않은 요청 ${method} ${path}`)
    return answer(body, init)
  })
})

const click = (name: string | RegExp) => fireEvent.click(screen.getByRole('button', { name }))
const next = () => click('다음')
const sent = (path: string) => calls.filter((call) => call.path === path).map((call) => call.body)
const file = (name = 'a.xlsx') => new File(['내용'], name)

function choose(label: string, picked: File) {
  fireEvent.change(screen.getByLabelText(`${label} 파일`), { target: { files: [picked] } })
}

async function goToFiles() {
  render(<App />)
  fireEvent.click(await screen.findByRole('button', { name: /^통장과 장부/ }))
  next()
}

async function goToPreview() {
  await goToFiles()
  choose('통장', file())
  await screen.findByText(/읽기 완료: left/)
  choose('장부', file())
  await screen.findByText(/읽기 완료: right/)
  next()
}

async function goToSettings() {
  await goToPreview()
  next()
  await screen.findByLabelText('통장 입금 열')
}

test('템플릿을 골라 파일을 올리고 제안된 설정으로 비교해 건수를 본다', async () => {
  await goToSettings()

  expect(screen.getByLabelText('통장 입금 열')).toHaveValue('입금')
  expect(screen.getByLabelText('장부 금액 열')).toHaveValue('금액')
  expect(screen.getByLabelText('날짜 허용 일수')).toHaveValue('3')
  click('비교 실행')

  const counts = within(await screen.findByLabelText('분류별 건수'))
  expect(counts.getAllByRole('button').map((node) => node.textContent)).toEqual([
    '전체1,204건',
    '= 일치1,200건',
    '◀ 통장에만 있음1건',
    '▶ 장부에만 있음2건',
    '? 확인 필요1건',
  ])
  expect(screen.getByRole('button', { name: /데이터 문제 5행/ })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: /거래처명 다름 7건/ })).toBeInTheDocument()
  expect(screen.getByText(/통장 1,210행/)).toBeInTheDocument()
  expect(sent('/api/settings/suggest')).toEqual([
    {
      left: { source_id: 'left', sheet: '1월', header_row: 1 },
      right: { source_id: 'right', sheet: '1월', header_row: 1 },
      mode: 'amounts',
      template_id: 'bank-ledger',
    },
  ])
  expect(sent('/api/results')).toEqual([
    {
      left: { source_id: 'left', sheet: '1월', header_row: 1 },
      right: { source_id: 'right', sheet: '1월', header_row: 1 },
      template_id: 'bank-ledger',
      settings: SETTINGS,
    },
  ])
})

test('개인정보 안내는 첫 화면에서 모두 보여주고 이후에는 줄여 펼쳐 보게 한다', async () => {
  render(<App />)
  expect(screen.getByText(/최대 1시간쯤 남을 수 있습니다/)).toBeVisible()

  fireEvent.click(await screen.findByRole('button', { name: /^통장과 장부/ }))
  next()

  const summary = screen.getByText(/자세히 보기/)
  expect(summary).toHaveTextContent('실제 개인정보를 올리지 마세요.')
  expect(screen.getByText(/최대 1시간쯤 남을 수 있습니다/)).not.toBeVisible()
  fireEvent.click(summary)
  expect(screen.getByText(/최대 1시간쯤 남을 수 있습니다/)).toBeVisible()
})

test('금액 두 열은 통장과 장부에서 각각 쓰는 말로 부른다', async () => {
  await goToSettings()
  const book = within(screen.getByRole('group', { name: '장부 금액' }))

  fireEvent.click(book.getByLabelText('두 열로 나뉨 (차변, 대변)'))

  expect(screen.getByLabelText('장부 차변 열')).toBeInTheDocument()
  expect(screen.getByLabelText('장부 대변 열')).toBeInTheDocument()
  expect(screen.queryByText(/장부는 차변/)).not.toBeInTheDocument()
})

test('샘플로 체험하기를 한 번 누르면 결과까지 가고 앞 단계의 설정도 볼 수 있다', async () => {
  answers['POST /api/samples/load'] = () =>
    Response.json({
      left: source('s1', ['일자', '입금', '출금']),
      right: source('s2', ['일자', '금액']),
    })
  render(<App />)
  fireEvent.click(await screen.findByRole('button', { name: '샘플로 체험하기' }))
  expect(screen.getByRole('button', { name: /^통장과 장부/ })).toBeDisabled()

  expect(await screen.findByLabelText('분류별 건수')).toBeInTheDocument()
  expect(sent('/api/samples/load')).toEqual([{ template_id: 'bank-ledger' }])
  expect(sent('/api/results')).toEqual([
    {
      left: { source_id: 's1', sheet: '1월', header_row: 1 },
      right: { source_id: 's2', sheet: '1월', header_row: 1 },
      template_id: 'bank-ledger',
      settings: SETTINGS,
    },
  ])
  click('설정 바꿔 다시 비교')
  expect(screen.getByLabelText('통장 입금 열')).toHaveValue('입금')
  // 이미 받은 추천을 쓰므로 다시 묻지 않음
  expect(sent('/api/settings/suggest')).toHaveLength(1)
  click('2. 파일 올리기')
  expect(screen.getByText(/읽기 완료: s1/)).toBeInTheDocument()
})

test('샘플을 불러오지 못하면 알리고 불러온 파일을 지운다', async () => {
  answers['POST /api/samples/load'] = () =>
    Response.json({ left: source('s1', ['일자']), right: source('s2', ['일자']) })
  answers['POST /api/results'] = () => failure('store_full', 503)
  render(<App />)
  fireEvent.click(await screen.findByRole('button', { name: '샘플로 체험하기' }))

  expect(await screen.findByText(/store_full 원인/)).toBeInTheDocument()
  expect(sent('/api/sources/discard')).toEqual([{ source_id: 's1' }, { source_id: 's2' }])
  expect(screen.getByRole('button', { name: '샘플로 체험하기' })).toBeEnabled()
})

test('샘플 원본을 내려받을 수 있다', async () => {
  render(<App />)

  const link = await screen.findByText('장부_샘플.csv')
  expect(link).toHaveAttribute('href', '/api/samples/bank-ledger/right')
  expect(link).toHaveAttribute('download', '장부_샘플.csv')
})

test('끌어다 놓은 파일을 올리고 읽는 중임을 표시한다', async () => {
  let finish: (response: Response) => void = () => undefined
  answers['POST /api/sources/file'] = () => new Promise((resolve) => (finish = resolve))
  await goToFiles()

  fireEvent.drop(screen.getByTestId('drop-통장'), { dataTransfer: { files: [file('통장.csv')] } })

  expect(await screen.findByText('통장.csv 읽는 중')).toBeInTheDocument()
  finish(Response.json(source('left', ['일자'])))
  expect(await screen.findByText(/읽기 완료: left/)).toBeInTheDocument()
  expect(screen.queryByText('통장.csv 읽는 중')).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: '다음' })).toBeDisabled()
})

test('구글시트 주소를 서버에 보내고 오류의 원인과 해결 방법을 표시한다', async () => {
  answers['POST /api/sources/google-sheet'] = () => failure('private_google_sheet')
  await goToFiles()
  const panel = within(screen.getByRole('region', { name: '통장' }))

  fireEvent.change(panel.getByLabelText('또는 구글시트 주소'), { target: { value: '주소' } })
  fireEvent.click(panel.getByRole('button', { name: '불러오기' }))

  const alert = await screen.findByRole('alert')
  expect(alert).toHaveTextContent('오류: private_google_sheet 원인')
  expect(alert).toHaveTextContent('해결 방법: private_google_sheet 해결')
  expect(sent('/api/sources/google-sheet')).toEqual([{ url: '주소' }])
})

test('용량 안내는 서버의 설정값으로 표시한다', async () => {
  await goToFiles()

  expect(screen.getAllByText('xlsx, csv / 파일마다 3MB, 7,000행까지')).toHaveLength(2)
})

test('설정값을 받지 못하면 안내를 비우고 단계를 옮길 때 다시 요청한다', async () => {
  const answer = answers['GET /api/limits'] as Answer
  answers['GET /api/limits'] = () => Promise.reject(new TypeError('network'))
  await goToFiles()
  expect(screen.getAllByText('xlsx, csv')).toHaveLength(2)

  answers['GET /api/limits'] = answer
  click('이전')
  next()
  expect(await screen.findAllByText(/7,000행까지/)).toHaveLength(2)
})

test('너무 큰 파일, 다른 형식, 여러 파일은 보내기 전에 알린다', async () => {
  await goToFiles()
  const big = file('큰파일.xlsx')
  Object.defineProperty(big, 'size', { value: 3 * 1024 * 1024 + 1 })

  choose('통장', big)
  expect(await screen.findByRole('alert')).toHaveTextContent('3MB를 넘습니다')
  choose('통장', file('문서.pdf'))
  await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('xlsx와 csv가 아닌'))
  fireEvent.drop(screen.getByTestId('drop-통장'), { dataTransfer: { files: [file(), file()] } })
  await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('여러 개'))
  expect(sent('/api/sources/file')).toEqual([])
})

test('시트와 헤더 행을 바꾸면 미리보기를 다시 받는다', async () => {
  const requests: unknown[] = []
  answers['POST /api/sources/preview'] = (body) => {
    requests.push(body)
    const { sheet, header_row } = body as { sheet: string; header_row: number | null }
    return Response.json(preview(['일자', '입금'], { sheet, header_row: header_row ?? 1 }))
  }
  await goToPreview()
  const panel = within(screen.getByRole('region', { name: '통장 미리보기' }))

  fireEvent.change(panel.getByLabelText('시트'), { target: { value: '2월' } })
  await waitFor(() => expect(panel.getByLabelText('시트')).toHaveValue('2월'))
  fireEvent.click(panel.getByRole('button', { name: '2행을 헤더로 사용' }))

  await waitFor(() => expect(panel.getByLabelText('헤더 행 번호')).toHaveValue(2))
  expect(requests).toEqual([
    { source_id: 'left', sheet: '2월', header_row: null },
    { source_id: 'left', sheet: '2월', header_row: 2 },
  ])
})

test('비교할 수 없는 시트면 이유를 보여주고 다음으로 넘어가지 못한다', async () => {
  answers['POST /api/sources/preview'] = () =>
    Response.json(
      preview([], {
        problem: { code: 'no_data_rows', message: '데이터가 없습니다.', solution: '바꿔 주세요.' },
      }),
    )
  await goToPreview()
  const panel = within(screen.getByRole('region', { name: '통장 미리보기' }))

  fireEvent.click(panel.getByRole('button', { name: '2행을 헤더로 사용' }))

  expect(await panel.findByRole('alert')).toHaveTextContent('데이터가 없습니다.')
  expect(screen.getByRole('button', { name: '다음' })).toBeDisabled()
})

test('열과 규칙과 허용 범위를 바꾸면 바꾼 값으로 비교한다', async () => {
  await goToSettings()

  fireEvent.click(
    within(screen.getByRole('group', { name: '통장 금액' })).getByLabelText('금액 한 열'),
  )
  expect(screen.getByText(/양쪽 파일의 금액 열을 모두 골라 주세요/)).toBeInTheDocument()
  expect(screen.getByRole('button', { name: '비교 실행' })).toBeDisabled()
  fireEvent.change(screen.getByLabelText('통장 금액 열'), { target: { value: '금액' } })
  fireEvent.click(screen.getByLabelText(/만 적힌 금액을 0으로 보기/))
  fireEvent.change(screen.getByLabelText('금액 허용 오차'), { target: { value: '0.5' } })
  fireEvent.change(screen.getByLabelText('날짜 허용 일수'), { target: { value: '-1' } })
  expect(screen.getByText(/0부터 366까지의 정수/)).toBeInTheDocument()
  fireEvent.change(screen.getByLabelText('날짜 허용 일수'), { target: { value: '1' } })
  click('비교 실행')

  await screen.findByLabelText('분류별 건수')
  expect(sent('/api/results')[0]).toMatchObject({
    settings: {
      amount: { left: { type: 'single', column: '금액' } },
      rules: { dash_zero: true },
      amount_tolerance: '0.5',
      day_tolerance: 1,
    },
  })
})

test('제안된 열 짝을 고치고 더하고 지울 수 있다', async () => {
  answers['POST /api/settings/suggest'] = () =>
    Response.json({
      ...SETTINGS,
      mode: 'changes',
      keys: [{ left: '일자', right: '일자', kind: 'date' }],
      values: [],
    } satisfies Settings)
  render(<App />)
  click(/변경 비교/)
  next()
  choose('왼쪽 파일', file())
  await screen.findByText(/읽기 완료: left/)
  choose('오른쪽 파일', file())
  await screen.findByText(/읽기 완료: right/)
  next()
  next()

  await screen.findByLabelText('기준 열 1 왼쪽 파일')
  fireEvent.change(screen.getByLabelText('기준 열 1 열 종류'), { target: { value: 'code' } })
  click('비교 열 추가')
  click('비교 열 추가')
  click('비교 열 2 삭제')
  fireEvent.change(screen.getByLabelText('비교 열 1 왼쪽 파일'), { target: { value: '입금' } })
  fireEvent.change(screen.getByLabelText('비교 열 1 오른쪽 파일'), { target: { value: '금액' } })
  fireEvent.change(screen.getByLabelText('비교 열 1 열 종류'), { target: { value: 'amount' } })
  click('비교 실행')

  await screen.findByLabelText('분류별 건수')
  expect(sent('/api/results')[0]).toMatchObject({
    settings: {
      keys: [{ left: '일자', right: '일자', kind: 'code' }],
      values: [{ left: '입금', right: '금액', kind: 'amount' }],
    },
  })
})

async function changeHeader() {
  answers['POST /api/sources/preview'] = () =>
    Response.json(preview(['일자', '입금', '출금'], { header_row: 2 }))
  click('이전')
  fireEvent.click(
    within(screen.getByRole('region', { name: '통장 미리보기' })).getByRole('button', {
      name: '2행을 헤더로 사용',
    }),
  )
  await waitFor(() => expect(screen.getByRole('button', { name: '다음' })).toBeEnabled())
  next()
}

test('고친 설정은 단계를 오가도 남고 헤더를 바꾸면 이전 설정을 보내 이어 쓴다', async () => {
  await goToSettings()
  fireEvent.change(screen.getByLabelText('날짜 허용 일수'), { target: { value: '9' } })
  fireEvent.change(screen.getByLabelText('장부 금액 열'), { target: { value: '일자' } })

  click('이전')
  next()
  expect(screen.getByLabelText('날짜 허용 일수')).toHaveValue('9')
  await changeHeader()

  expect(await screen.findByLabelText('날짜 허용 일수')).toHaveValue('9')
  const requests = sent('/api/settings/suggest')
  expect(requests).toHaveLength(2)
  expect(requests[0]).not.toHaveProperty('previous')
  expect(requests[1]).toMatchObject({
    left: { header_row: 2 },
    previous: {
      settings: { day_tolerance: 9, amount: { right: { type: 'single', column: '일자' } } },
      left_columns: ['일자', '입금', '출금', '금액'],
      right_columns: ['일자', '금액'],
    },
  })
})

test('다 고르지 않은 설정이 있어도 헤더를 바꿀 수 있고 적던 값은 남는다', async () => {
  await goToSettings()
  fireEvent.change(screen.getByLabelText('날짜 허용 일수'), { target: { value: '-1' } })
  fireEvent.click(
    within(screen.getByRole('group', { name: '통장 금액' })).getByLabelText('금액 한 열'),
  )
  await changeHeader()

  expect(await screen.findByLabelText('날짜 허용 일수')).toHaveValue('-1')
  expect(sent('/api/settings/suggest')[1]).toMatchObject({
    previous: { settings: { day_tolerance: 0, amount: { left: null } } },
  })
})

test('구글시트로 불러오면 반올림 안내를 미리보기에 보여준다', async () => {
  answers['POST /api/sources/google-sheet'] = () =>
    Response.json({ ...source('left', ['일자', '금액']), origin: 'google_sheet' })
  await goToFiles()
  const panel = within(screen.getByRole('region', { name: '통장' }))
  fireEvent.change(panel.getByLabelText('또는 구글시트 주소'), { target: { value: '주소' } })
  fireEvent.click(panel.getByRole('button', { name: '불러오기' }))
  await screen.findByText(/읽기 완료: left/)
  answers['POST /api/sources/file'] = () => Response.json(source('right', ['일자', '금액']))
  choose('장부', file())
  await screen.findByText(/읽기 완료: right/)
  next()

  const google = within(screen.getByRole('region', { name: '통장 미리보기' }))
  const excel = within(screen.getByRole('region', { name: '장부 미리보기' }))
  expect(google.getByText(/원래 값과 다를 수 있으니/)).toBeInTheDocument()
  expect(excel.queryByText(/원래 값과 다를 수 있으니/)).not.toBeInTheDocument()
})

test('보관 시간이 지나면 파일을 다시 올리도록 안내한다', async () => {
  answers['POST /api/results'] = () => failure('expired', 410)
  await goToSettings()

  click('비교 실행')
  expect(await screen.findByRole('alert')).toHaveTextContent('expired 해결')
  click('파일 다시 올리기')

  expect(screen.getByRole('heading', { level: 2 })).toHaveTextContent('파일 올리기')
  expect(screen.queryByText(/읽기 완료/)).not.toBeInTheDocument()
})

test('다시 시작하면 서버에 둔 파일과 결과를 지운다', async () => {
  await goToSettings()
  click('비교 실행')
  await screen.findByLabelText('분류별 건수')

  click('처음부터 다시 시작')

  // ID가 접속 로그에 남지 않도록 주소가 아닌 본문으로 보냄
  expect(sent('/api/results/discard')).toEqual([{ result_id: 'r1' }])
  expect(sent('/api/sources/discard')).toEqual([{ source_id: 'left' }, { source_id: 'right' }])
  expect(calls.filter(({ path }) => /r1|left|right/.test(path))).toEqual([])
  expect(await screen.findByRole('button', { name: /^통장과 장부/ })).toBeInTheDocument()
})

test('서버에 연결할 수 없으면 알리고 다시 시도할 수 있다', async () => {
  answers['GET /api/templates'] = () => Promise.reject(new TypeError('network'))
  render(<App />)

  expect(await screen.findByRole('alert')).toHaveTextContent('서버에 연결할 수 없습니다')
  answers['GET /api/templates'] = () => Response.json(TEMPLATES)
  click('다시 시도')

  expect(await screen.findByRole('button', { name: /^통장과 장부/ })).toBeInTheDocument()
  await waitFor(() => expect(screen.queryByRole('alert')).not.toBeInTheDocument())
})
