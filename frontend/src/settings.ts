import type { AmountSource, ColumnPair, Settings } from './api/types'

/** 입력 중인 숫자는 글자 그대로 들고 있다가 실행할 때 바꿈 */
export interface Draft extends Omit<Settings, 'day_tolerance'> {
  day_tolerance: string
}

export const isAmount = (text: string) => /^\d{1,15}(\.\d{1,10})?$/.test(text.trim())
export const isDays = (text: string) => /^\d{1,3}$/.test(text.trim()) && Number(text) <= 366

export function toDraft(settings: Settings): Draft {
  return { ...settings, day_tolerance: String(settings.day_tolerance) }
}

/** 실행할 수 있는 설정으로 바꾸거나, 부족한 점을 문장으로 반환 */
export function toSettings(draft: Draft): Settings | string {
  const { mode } = draft
  if (mode !== 'amounts') {
    if (draft.keys.length === 0) return '기준 열을 하나 이상 추가해 주세요.'
    if (draft.keys.some((pair) => !pair.left || !pair.right)) {
      return '기준 열의 양쪽 열을 모두 골라 주세요.'
    }
  }
  if (mode === 'changes') {
    if (draft.values.length === 0) return '비교할 열을 하나 이상 추가해 주세요.'
    if (draft.values.some((pair) => !pair.left || !pair.right)) {
      return '비교할 열의 양쪽 열을 모두 골라 주세요.'
    }
  }
  if (mode === 'amounts' || mode === 'sums') {
    for (const source of [draft.amount.left, draft.amount.right]) {
      if (source === null || Object.values(source).includes('')) {
        return '양쪽 파일의 금액 열을 모두 골라 주세요.'
      }
      if (source.type === 'split' && source.deposit === source.withdrawal) {
        return '입금 열과 출금 열을 서로 다르게 골라 주세요.'
      }
    }
  }
  if (mode === 'amounts') {
    if (!draft.date.left || !draft.date.right) return '양쪽 파일의 날짜 열을 모두 골라 주세요.'
    if (!draft.partner.left !== !draft.partner.right) {
      return '거래처 열은 양쪽 모두 고르거나 모두 사용 안 함으로 두세요.'
    }
    if (!isAmount(draft.amount_tolerance)) return '금액 허용 오차에 0 이상의 숫자를 적어 주세요.'
    if (!isDays(draft.day_tolerance)) return '날짜 허용 일수에 0부터 366까지의 정수를 적어 주세요.'
  }
  return {
    ...draft,
    amount_tolerance: draft.amount_tolerance.trim(),
    day_tolerance: Number(draft.day_tolerance),
  }
}

/** 아직 다 고르지 않은 칸을 빼고 서버에 보낼 수 있는 모양으로 바꿈 */
export function toPrevious(draft: Draft): Settings {
  // 한쪽만 고른 짝은 보내서 빈 쪽을 추천받음
  const started = (pair: ColumnPair) => pair.left !== '' || pair.right !== ''
  const amount = (source: AmountSource | null) =>
    source && !Object.values(source).includes('') ? source : null
  return {
    ...draft,
    keys: draft.keys.filter(started),
    values: draft.values.filter(started),
    amount: { left: amount(draft.amount.left), right: amount(draft.amount.right) },
    amount_tolerance: isAmount(draft.amount_tolerance) ? draft.amount_tolerance.trim() : '0',
    day_tolerance: isDays(draft.day_tolerance) ? Number(draft.day_tolerance) : 0,
  }
}
