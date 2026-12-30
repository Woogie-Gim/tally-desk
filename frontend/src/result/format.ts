/** 서버가 보낸 숫자 문자열에 천 단위 쉼표를 붙임. 큰 수가 깨지지 않도록 숫자로 바꾸지 않음 */
export function formatNumber(text: string): string {
  const [whole = '', decimals] = text.split('.')
  const grouped = whole.replace(/\B(?=(\d{3})+$)/g, ',')
  return decimals === undefined ? grouped : `${grouped}.${decimals}`
}

/** 늘었는지 줄었는지 바로 보이도록 양수에도 부호를 붙임 */
export function formatSigned(text: string): string {
  return text.startsWith('-') || /^[0.]+$/.test(text)
    ? formatNumber(text)
    : `+${formatNumber(text)}`
}

/** 0건이나 전부가 아닌데 0%나 100%로 보이지 않게 함 */
export function formatShare(count: number, total: number): string {
  if (count === 0 || total === 0) return '0%'
  if (count === total) return '100%'
  const percent = (count / total) * 100
  if (percent < 0.1) return '0.1% 미만'
  return `${Math.min(99.9, percent).toFixed(1)}%`
}
