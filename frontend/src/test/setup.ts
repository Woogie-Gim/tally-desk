import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach } from 'vitest'

afterEach(cleanup)

// jsdom은 배치를 계산하지 않아 높이가 0. 가상 스크롤이 줄을 그리도록 높이를 정해 둠
Object.defineProperties(HTMLElement.prototype, {
  clientHeight: { configurable: true, value: 600 },
  offsetHeight: { configurable: true, value: 60 },
})
