import type { Line, Side } from '../api/types'

const STATUS = { same: '같음', notation: '표기만 다름', different: '값 다름' }

interface Props {
  lines: Line[]
  names: Record<Side, string>
}

/** 열마다 이전 값과 새 값을 나란히 보여줌. 바뀐 칸은 배경과 굵기, 글자로 구분 */
export function Lines({ lines, names }: Props) {
  return lines.map((line, index) => (
    <div
      key={index}
      className={`line line-${line.status ?? 'single'}${line.numeric ? ' line-numeric' : ''}`}
    >
      <span className="line-name">
        {line.name}
        {line.status !== null && line.status !== 'same' && (
          <span className="line-status">{STATUS[line.status]}</span>
        )}
      </span>
      <Value side={names.left} text={line.before} />
      <Value side={names.right} text={line.after} />
      <span className="line-difference">
        {line.difference}
        {line.note && <span className="hint">{line.note}</span>}
      </span>
    </div>
  ))
}

function Value({ side, text }: { side: string; text: string }) {
  return (
    <span className="line-value" data-side={side} title={text}>
      {text === '' ? <span className="hint">(없음)</span> : text}
    </span>
  )
}
