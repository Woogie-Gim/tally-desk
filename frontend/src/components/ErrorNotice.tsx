import type { ReactNode } from 'react'

interface Props {
  error: { message: string; solution: string }
  children?: ReactNode
}

/** 색만으로 구분하지 않도록 오류 글자를 함께 표시 */
export function ErrorNotice({ error, children }: Props) {
  return (
    <div className="notice notice-error" role="alert">
      <p>
        <strong>오류: {error.message}</strong>
      </p>
      <p>해결 방법: {error.solution}</p>
      {children}
    </div>
  )
}
