# 진행 상황

| 단계 | 내용 | 상태 |
| --- | --- | --- |
| 1 | 문서, 프로젝트 구조, 린트와 테스트 환경, 상태 확인 API | 완료 |
| 2 | 파일 읽기, 표기 통일, 비교 방식 4가지, 단위 테스트 | 대기 |
| 3 | 업로드, 구글시트, 미리보기, 열 매칭, 템플릿, 결과 화면 | 대기 |
| 4 | 엑셀과 CSV 저장, 샘플 데이터와 체험하기 버튼 | 대기 |
| 5 | Dockerfile, GitHub Actions, 배포 호출 | 대기 |
| 6 | PDF와 PNG 저장, E2E 테스트, 5만 행 성능 측정 | 대기 |
| 7 | README | 대기 |

## 1단계 완료 내용

- 문서 4종: `CLAUDE.md`, `docs/spec.md`, `docs/design.md`, `docs/progress.md`
- 백엔드: FastAPI 앱, 상태 확인 API `GET /api/health`, Ruff와 pytest 설정
- 프론트엔드: React와 TypeScript와 Vite 구성, 서버 상태를 보여주는 임시 첫 화면, ESLint와 Prettier와 Vitest 설정
- 저장소: `.gitignore`, 줄바꿈을 LF로 통일하는 `.gitattributes`

## 남은 일

- 2단계: pandas와 openpyxl을 추가하고 파일 읽기, 표기 통일, 비교 함수를 순수 함수로 구현
- 임시 첫 화면은 3단계에서 업로드 화면으로 교체
- Playwright는 E2E 테스트를 만드는 6단계에서 설치

## 알려진 문제

- 없음
