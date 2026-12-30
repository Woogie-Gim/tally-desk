import { useEffect, useState } from 'react'
import { fetchTemplates, sampleUrl, toApiError, type ApiError } from '../api/client'
import type { Mode, Side, Template } from '../api/types'
import { Busy } from '../components/Busy'
import { ErrorNotice } from '../components/ErrorNotice'
import { MODES, MODE_NAMES } from '../labels'

export interface Method {
  mode: Mode
  templateId: string | null
  name: string
  labels: Record<Side, string>
  terms: Record<Side, [string, string]>
}

interface Props {
  method: Method | null
  // 샘플을 불러오는 동안에는 고를 수 없음
  disabled: boolean
  onSelect: (method: Method) => void
  onTry: (method: Method) => void
}

const DEFAULT_LABELS = { left: '왼쪽 파일', right: '오른쪽 파일' }
const DEFAULT_TERMS: Method['terms'] = { left: ['입금', '출금'], right: ['입금', '출금'] }

function toMethod(template: Template): Method {
  return {
    mode: template.mode,
    templateId: template.id,
    name: template.name,
    labels: { left: template.left_label, right: template.right_label },
    terms: { left: template.left_terms, right: template.right_terms },
  }
}

export function MethodStep({ method, disabled, onSelect, onTry }: Props) {
  const [templates, setTemplates] = useState<Template[] | null>(null)
  const [error, setError] = useState<ApiError | null>(null)
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    fetchTemplates(controller.signal)
      .then((loaded) => {
        setTemplates(loaded)
        setError(null)
      })
      .catch((caught) => {
        if (!controller.signal.aborted) setError(toApiError(caught))
      })
    return () => controller.abort()
  }, [attempt])

  return (
    <>
      <section aria-label="템플릿으로 시작">
        <h3>템플릿으로 시작</h3>
        <p className="hint">
          업무를 고르면 비교 방식과 열이 미리 채워집니다. 파일이 없어도 샘플로 결과까지 바로 볼 수
          있습니다.
        </p>
        {!templates && !error && <Busy>템플릿 불러오는 중</Busy>}
        {error && (
          <ErrorNotice error={error}>
            <button type="button" onClick={() => setAttempt(attempt + 1)}>
              다시 시도
            </button>
          </ErrorNotice>
        )}
        <div className="cards">
          {templates?.map((template) => (
            <div key={template.id} className="template" role="group" aria-label={template.name}>
              <button
                type="button"
                className="card"
                aria-pressed={method?.templateId === template.id}
                disabled={disabled}
                onClick={() => onSelect(toMethod(template))}
              >
                <strong>{template.name}</strong>
                <span>{template.description}</span>
                <span className="tag">{MODE_NAMES[template.mode]}</span>
              </button>
              {template.left_sample && template.right_sample && (
                <div className="sample">
                  <button
                    type="button"
                    disabled={disabled}
                    onClick={() => onTry(toMethod(template))}
                  >
                    샘플로 체험하기
                  </button>
                  <details>
                    <summary>샘플 파일 받기</summary>
                    <ul>
                      <li>
                        <a href={sampleUrl(template.id, 'left')} download={template.left_sample}>
                          {template.left_sample}
                        </a>
                      </li>
                      <li>
                        <a href={sampleUrl(template.id, 'right')} download={template.right_sample}>
                          {template.right_sample}
                        </a>
                      </li>
                    </ul>
                  </details>
                </div>
              )}
            </div>
          ))}
        </div>
      </section>
      <section aria-label="비교 방식 직접 선택">
        <h3>비교 방식 직접 선택</h3>
        <div className="cards">
          {MODES.map(({ mode, name, description }) => (
            <button
              key={mode}
              type="button"
              className="card"
              aria-pressed={method?.templateId === null && method.mode === mode}
              disabled={disabled}
              onClick={() =>
                onSelect({
                  mode,
                  templateId: null,
                  name,
                  labels: DEFAULT_LABELS,
                  terms: DEFAULT_TERMS,
                })
              }
            >
              <strong>{name}</strong>
              <span>{description}</span>
            </button>
          ))}
        </div>
      </section>
    </>
  )
}
