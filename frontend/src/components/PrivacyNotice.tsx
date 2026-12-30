/** 첫 화면에서는 모두 보여주고 다음 단계부터는 한 줄로 줄여 펼쳐 보게 함 */
export function PrivacyNotice({ compact }: { compact: boolean }) {
  const warning = <strong>실제 개인정보를 올리지 마세요.</strong>
  const details =
    '데모 서비스이므로 가상 데이터만 사용해 주세요. 파일은 서버 메모리에만 두고 올린 때부터 30분 뒤 삭제합니다. ' +
    '비교 결과에는 파일의 값이 들어 있으며 비교한 때부터 30분 뒤 삭제하므로, 파일의 값은 올린 뒤 최대 1시간쯤 남을 수 있습니다. ' +
    '처음부터 다시 시작을 누르면 바로 삭제합니다.'
  if (!compact) {
    return (
      <p className="notice notice-warning">
        {warning} {details}
      </p>
    )
  }
  return (
    <details className="notice notice-warning notice-compact">
      <summary>{warning} 자세히 보기</summary>
      <p>{details}</p>
    </details>
  )
}
