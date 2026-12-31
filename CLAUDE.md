# TallyDesk

엑셀, CSV, 구글시트 두 개를 비교해 리포트로 저장하는 사무용 웹 도구.

새 세션에서는 이 파일, `docs/spec.md`(요구사항 원문), `docs/progress.md`(진행 상황)를 먼저 읽고 이어서 진행한다. 구조와 설계 이유는 `docs/design.md`에 있다.

## 현재 단계

5단계와 7단계(README) 완료. 순서를 바꿔 남은 것은 6단계 PDF와 PNG 저장, E2E 테스트, 5만 행 성능 측정(사용자 확인 후 시작). 끝나면 README를 갱신한다.

## 작업 규칙

- 단계 순서대로 진행하고, 단계가 끝나면 멈춰서 결과와 확인 방법을 알린다
- 커밋은 의미 단위로 main에 직접 한다. push는 절대 하지 않는다
- 커밋 전에 아래 검사를 모두 통과시킨다
- 코드 주석은 한국어 간결체로 쓴다
- UI 문구와 문서는 한국어로 쓰고 가운뎃점 문자는 쓰지 않는다
- AI API와 유료 서비스는 쓰지 않는다
- 요구사항이 바뀌면 `docs/spec.md`도 함께 수정하고 커밋한다
- 단계가 끝날 때마다 `docs/progress.md`와 위의 현재 단계를 갱신한다

## 명령어

Docker(저장소 루트에서 실행). 배포 설정은 `docs/deploy.md`

- 빌드: `docker build -t tallydesk .`
- 배포 값으로 실행: `docker run --rm -p 127.0.0.1:8080:8000 --env-file deploy/render.env --memory=512m --memory-swap=512m tallydesk`
- 확인: `sh deploy/smoke.sh http://127.0.0.1:8080`

백엔드(`backend/`에서 실행)

- 설치: `uv sync`
- 실행: `uv run uvicorn app.main:app --reload --port 8000`
- 테스트: `uv run pytest`
- 린트: `uv run ruff check .`, `uv run ruff format --check .`
- 샘플 다시 만들기: `uv run python -m scripts.make_samples`

프론트엔드(`frontend/`에서 실행)

- 설치: `npm ci`
- 실행: `npm run dev` (http://localhost:5173, `/api`는 8000번 포트로 전달)
- 테스트: `npm test`
- 린트: `npm run lint`, `npm run format:check`
- 타입 검사와 빌드: `npm run build`
