import { useEffect, useRef, useState } from 'react'
import {
  discard,
  fetchLimits,
  isExpired,
  loadSample,
  runCompare,
  suggestSettings,
  toApiError,
  type ApiError,
} from './api/client'
import type { Limits, ResultInfo, Side, SourceInfo, TableRef } from './api/types'
import { Busy } from './components/Busy'
import { ErrorNotice } from './components/ErrorNotice'
import { FilePicker } from './components/FilePicker'
import { PreviewPanel } from './components/PreviewPanel'
import { PrivacyNotice } from './components/PrivacyNotice'
import { ResultStep } from './result/ResultStep'
import { toDraft, toPrevious, toSettings, type Draft } from './settings'
import { MethodStep, type Method } from './steps/MethodStep'
import { SettingsStep } from './steps/SettingsStep'

const STEPS = ['비교 방식', '파일 올리기', '미리보기', '열 설정', '결과'] as const
const SIDES = ['left', 'right'] as const

type Sources = Record<Side, SourceInfo | null>

function tableRef({ id, preview }: SourceInfo): TableRef {
  return { source_id: id, sheet: preview.sheet, header_row: preview.header_row }
}

/** 추천받은 설정과 그때의 조건. 시트나 헤더를 바꾸면 이어 쓸지 판단하는 데 씀 */
interface Suggested {
  key: string
  // 방식과 파일이 같을 때만 설정을 이어 씀
  scope: string
  columns: Record<Side, string[]>
  draft: Draft
}

const columnNames = (source: SourceInfo) => source.preview.columns.map(({ name }) => name)

function makeRequest(method: Method, left: SourceInfo, right: SourceInfo) {
  return {
    left: tableRef(left),
    right: tableRef(right),
    mode: method.mode,
    template_id: method.templateId,
  }
}

const makeScope = (method: Method | null, left: SourceInfo | null, right: SourceInfo | null) =>
  JSON.stringify([method?.mode, method?.templateId, left?.id, right?.id])

export function App() {
  const [step, setStep] = useState(0)
  const [method, setMethod] = useState<Method | null>(null)
  const [sources, setSources] = useState<Sources>({ left: null, right: null })
  const [previewBusy, setPreviewBusy] = useState({ left: false, right: false })
  const [suggested, setSuggested] = useState<Suggested | null>(null)
  const [result, setResult] = useState<ResultInfo | null>(null)
  const [comparing, setComparing] = useState(false)
  const [trying, setTrying] = useState(false)
  const [error, setError] = useState<ApiError | null>(null)
  const [limits, setLimits] = useState<Limits | null>(null)
  const [attempt, setAttempt] = useState(0)
  const headingRef = useRef<HTMLHeadingElement>(null)
  const firstRender = useRef(true)

  const { left, right } = sources
  const ready =
    left?.preview.problem === null &&
    right?.preview.problem === null &&
    !previewBusy.left &&
    !previewBusy.right
  // 방식, 파일, 시트, 헤더 중 하나라도 바뀌면 열 설정을 새로 맞춤
  const request = method && left && right ? makeRequest(method, left, right) : null
  const requestKey = request && JSON.stringify(request)
  const scope = makeScope(method, left, right)
  const draft = suggested && suggested.key === requestKey ? suggested.draft : null
  const settings = draft && toSettings(draft)
  const reachable = [
    true,
    method !== null,
    method !== null && left !== null && right !== null,
    method !== null && ready,
    result !== null,
  ]

  useEffect(() => {
    // 칸 밖에 놓은 파일을 브라우저가 열어 화면이 사라지는 것을 막음
    const prevent = (event: DragEvent) => event.preventDefault()
    window.addEventListener('dragover', prevent)
    window.addEventListener('drop', prevent)
    return () => {
      window.removeEventListener('dragover', prevent)
      window.removeEventListener('drop', prevent)
    }
  }, [])

  useEffect(() => {
    // 단계가 바뀐 것을 화면 읽기 프로그램도 알 수 있게 제목으로 이동
    if (firstRender.current) firstRender.current = false
    else headingRef.current?.focus()
  }, [step])

  // 받지 못했으면 단계를 옮길 때 다시 요청. 실패해도 진행에는 지장이 없어 알리지 않음
  useEffect(() => {
    if (limits) return
    const controller = new AbortController()
    fetchLimits(controller.signal)
      .then(setLimits)
      .catch(() => undefined)
    return () => controller.abort()
  }, [limits, step])

  const needsSuggestion = step === 3 && draft === null
  useEffect(() => {
    if (!needsSuggestion || !requestKey || !left || !right) return
    const controller = new AbortController()
    // 시트나 헤더만 바뀌었으면 이름이 같은 열의 설정을 유지
    const kept = suggested?.scope === scope ? suggested : null
    const previous = kept && {
      settings: toPrevious(kept.draft),
      left_columns: kept.columns.left,
      right_columns: kept.columns.right,
    }
    const columns = { left: columnNames(left), right: columnNames(right) }
    suggestSettings({ ...JSON.parse(requestKey), ...(previous && { previous }) }, controller.signal)
      .then((loaded) => {
        const draft = toDraft(loaded)
        // 입력하던 허용 범위는 잘못된 값이라도 그대로 보여줌
        if (kept) {
          draft.amount_tolerance = kept.draft.amount_tolerance
          draft.day_tolerance = kept.draft.day_tolerance
        }
        setSuggested({ key: requestKey, scope, columns, draft })
      })
      .catch((caught) => {
        if (!controller.signal.aborted) setError(toApiError(caught))
      })
    return () => controller.abort()
  }, [needsSuggestion, requestKey, scope, left, right, suggested, attempt])

  function clearResult() {
    if (result) discard('results', result.id)
    setResult(null)
  }

  function go(next: number) {
    setError(null)
    setStep(next)
  }

  function updateSource(side: Side, source: SourceInfo | null) {
    clearResult()
    setSources((current) => ({ ...current, [side]: source }))
  }

  function replaceSource(side: Side, source: SourceInfo) {
    const old = sources[side]
    if (old) discard('sources', old.id)
    updateSource(side, source)
  }

  function dropSources() {
    clearResult()
    for (const side of SIDES) {
      const source = sources[side]
      if (source) discard('sources', source.id)
    }
    setSources({ left: null, right: null })
    setPreviewBusy({ left: false, right: false })
    setSuggested(null)
  }

  function uploadAgain() {
    dropSources()
    go(1)
  }

  function restart() {
    dropSources()
    setMethod(null)
    go(0)
  }

  async function compare() {
    if (!request || !settings || typeof settings === 'string') return
    setComparing(true)
    setError(null)
    try {
      const next = await runCompare({
        left: request.left,
        right: request.right,
        template_id: request.template_id,
        settings,
      })
      clearResult()
      setResult(next)
      setStep(4)
    } catch (caught) {
      setError(toApiError(caught))
    } finally {
      setComparing(false)
    }
  }

  /** 샘플 한 쌍을 불러와 추천 설정으로 결과까지 진행. 앞 단계로 돌아가 설정을 볼 수 있음 */
  async function trySample(next: Method) {
    if (!next.templateId) return
    setTrying(true)
    setError(null)
    let loaded: Record<Side, SourceInfo> | null = null
    try {
      loaded = await loadSample(next.templateId)
      const { left, right } = loaded
      const request = makeRequest(next, left, right)
      const settings = await suggestSettings(request)
      const compared = await runCompare({
        left: request.left,
        right: request.right,
        template_id: request.template_id,
        settings,
      })
      dropSources()
      setMethod(next)
      setSources(loaded)
      setSuggested({
        key: JSON.stringify(request),
        scope: makeScope(next, left, right),
        columns: { left: columnNames(left), right: columnNames(right) },
        draft: toDraft(settings),
      })
      setResult(compared)
      setStep(4)
    } catch (caught) {
      // 하던 작업은 그대로 두고 새로 불러온 샘플만 지움
      if (loaded) for (const side of SIDES) discard('sources', loaded[side].id)
      setError(toApiError(caught))
    } finally {
      setTrying(false)
    }
  }

  const labels = method?.labels ?? { left: '왼쪽 파일', right: '오른쪽 파일' }
  const expired = isExpired(error)
  return (
    <>
      <header className="app-header">
        <div>
          <h1>TallyDesk</h1>
          <p>엑셀, CSV, 구글시트 두 개를 비교해 변경, 누락, 금액 차이를 찾습니다.</p>
        </div>
        {method && (
          <button type="button" onClick={restart} disabled={comparing || trying}>
            처음부터 다시 시작
          </button>
        )}
      </header>
      <main>
        <PrivacyNotice compact={step > 0} />
        <nav aria-label="진행 단계">
          <ol className="steps">
            {STEPS.map((name, index) => (
              <li key={name}>
                <button
                  type="button"
                  aria-current={index === step ? 'step' : undefined}
                  disabled={!reachable[index] || comparing || trying}
                  onClick={() => go(index)}
                >
                  {index + 1}. {name}
                </button>
              </li>
            ))}
          </ol>
        </nav>
        <h2 ref={headingRef} tabIndex={-1}>
          {STEPS[step]}
          {method && step > 0 && <span className="tag">{method.name}</span>}
        </h2>

        {step === 0 && (
          <MethodStep
            method={method}
            disabled={trying}
            onTry={(next) => void trySample(next)}
            onSelect={(next) => {
              clearResult()
              setMethod(next)
            }}
          />
        )}
        {step === 1 && (
          <div className="columns">
            {SIDES.map((side) => (
              <FilePicker
                key={side}
                label={labels[side]}
                source={sources[side]}
                limits={limits}
                onLoad={(source) => replaceSource(side, source)}
              />
            ))}
          </div>
        )}
        {step === 2 && left && right && (
          <div className="columns">
            {SIDES.map((side) => {
              const source = side === 'left' ? left : right
              return (
                <PreviewPanel
                  key={source.id}
                  label={labels[side]}
                  source={source}
                  onBusy={(busy) => setPreviewBusy((current) => ({ ...current, [side]: busy }))}
                  onChange={(preview) => updateSource(side, { ...source, preview })}
                  onExpired={uploadAgain}
                />
              )
            })}
          </div>
        )}
        {step === 3 && method && left && right && (
          <>
            {!draft && !error && <Busy>알맞은 열을 찾는 중</Busy>}
            {draft && (
              <fieldset className="plain" disabled={comparing}>
                <SettingsStep
                  draft={draft}
                  columns={{ left: left.preview.columns, right: right.preview.columns }}
                  labels={labels}
                  terms={method.terms}
                  onChange={(next) => {
                    clearResult()
                    if (suggested) setSuggested({ ...suggested, draft: next })
                  }}
                />
              </fieldset>
            )}
          </>
        )}
        {step === 4 && result && left && right && (
          <ResultStep
            key={result.id}
            result={result}
            maxExportCells={limits?.max_export_cells}
            onCompareAgain={() => go(3)}
            onUploadAgain={uploadAgain}
          />
        )}

        {error && (
          <ErrorNotice error={error}>
            {expired ? (
              <button type="button" onClick={uploadAgain}>
                파일 다시 올리기
              </button>
            ) : (
              step === 3 &&
              !draft && (
                <button
                  type="button"
                  onClick={() => {
                    setError(null)
                    setAttempt(attempt + 1)
                  }}
                >
                  다시 시도
                </button>
              )
            )}
          </ErrorNotice>
        )}
        {typeof settings === 'string' && step === 3 && (
          <p className="notice notice-warning">
            <strong>설정 확인:</strong> {settings}
          </p>
        )}
        {trying && <Busy>샘플을 불러와 비교하는 중입니다.</Busy>}
        {comparing && <Busy>비교하는 중입니다. 행이 많으면 시간이 걸릴 수 있습니다.</Busy>}

        <div className="actions">
          {step > 0 && (
            <button type="button" onClick={() => go(step - 1)} disabled={comparing}>
              {step === 4 ? '설정 바꿔 다시 비교' : '이전'}
            </button>
          )}
          {step < 3 && (
            <button
              type="button"
              className="primary"
              disabled={!reachable[step + 1] || trying}
              onClick={() => go(step + 1)}
            >
              다음
            </button>
          )}
          {step === 3 && (
            <button
              type="button"
              className="primary"
              disabled={comparing || !settings || typeof settings === 'string'}
              onClick={() => void compare()}
            >
              비교 실행
            </button>
          )}
        </div>
      </main>
    </>
  )
}
