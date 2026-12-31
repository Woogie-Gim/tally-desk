# 배포

Render 무료 웹 서비스에 Docker로 배포한다. GitHub Actions가 검사를 모두 통과한 main 커밋만 배포를 호출한다.

아래 메뉴 이름은 2026년 12월의 Render 문서를 기준으로 적었다. 현재 https://tally-desk.onrender.com 에 배포되어 있다.

## 처음 한 번 설정하는 순서

### 1. 저장소 올리기

main을 GitHub에 push한다. 시크릿이 아직 없으므로 CI는 배포만 건너뛰고 성공으로 끝난다.

### 2. Render에서 웹 서비스 만들기

Render 대시보드에서 New, Web Service를 고르고 저장소를 연결한 뒤 아래처럼 정한다.

| 항목 | 값 |
| --- | --- |
| Language | Docker |
| Branch | main |
| Region | Singapore (고를 수 있는 곳 중 한국에서 가장 가까움) |
| Dockerfile Path | `./Dockerfile` |
| Instance Type | Free |
| Docker Command | 비워 둠 |
| Health Check Path | `/api/health` |
| Auto-Deploy | Off (검사를 통과한 커밋만 배포하려고 끔) |

만드는 화면에 없는 항목은 만든 뒤 Settings에서 바꾼다.

### 3. 환경변수 넣기

Environment에서 Add variable, Import from .env를 고르고 [deploy/render.env](../deploy/render.env)의 내용을 그대로 붙여 넣는다.

| 이름 | 값 | 뜻 |
| --- | --- | --- |
| `TALLYDESK_STORE_MB` | `120` | 자료와 결과를 보관하는 메모리(MB) |
| `TALLYDESK_MAX_FILE_MB` | `5` | 파일 하나의 크기(MB) |
| `TALLYDESK_MAX_UNCOMPRESSED_MB` | `30` | xlsx의 압축을 푼 크기(MB) |
| `TALLYDESK_MAX_ROWS` | `10000` | 파일 하나의 데이터 행 수 |
| `TALLYDESK_MAX_EXPORT_CELLS` | `300000` | 엑셀로 저장하는 칸 수 |
| `TALLYDESK_MAX_HEAVY_JOBS` | `1` | 동시에 처리하는 무거운 작업 수 |
| `TALLYDESK_MAX_WAITING_JOBS` | `4` | 차례를 기다리는 요청 수 |
| `TALLYDESK_MAX_WAIT_SECONDS` | `60` | 차례를 기다리는 시간(초) |

- `PORT`는 넣지 않는다. Render가 정한 값(기본 10000)을 서버가 따른다.
- 빠뜨린 항목은 개발 PC용 기본값으로 돌아가 메모리가 모자랄 수 있다. 1 이상의 정수가 아니면 서버가 시작하지 않고 로그에 이름을 남긴다.
- 값을 정한 근거는 [design.md](design.md)의 배포용 제한에 있다.

### 4. 배포 주소를 GitHub 시크릿에 넣기

1. Render 서비스의 Settings에서 Deploy Hook 주소를 복사한다. 이 주소를 아는 사람은 누구나 배포할 수 있으니 문서나 채팅에 남기지 않는다.
2. GitHub 저장소의 Settings, Secrets and variables, Actions에서 New repository secret을 누른다.
3. 이름은 `RENDER_DEPLOY_HOOK_URL`, 값은 복사한 주소로 저장한다.

주소가 알려졌으면 Render에서 Regenerate hook으로 바꾸고 시크릿도 새 값으로 고친다.

### 5. 배포 확인

1. Actions의 CI를 다시 실행하거나 main에 push하고 Render 배포 호출이 성공하는지 본다. 이 단계는 배포를 요청했는지만 알려주므로 완료는 Render의 Events에서 확인한다.
2. 배포된 주소의 `/api/limits`가 `{"max_file_mb":5,"max_rows":10000,"max_export_cells":300000}`인지 확인한다. 다르면 환경변수가 빠진 것이다.
3. 저장소에서 `sh deploy/smoke.sh https://서비스주소`를 실행하고 첫 화면에서 샘플로 체험하기를 눌러 본다.

## 무료 서비스에서 알아둘 점

- 15분 동안 접속이 없으면 서버가 꺼지고 다음 접속 때 1분쯤 걸려 다시 켜진다. 꺼지거나 다시 시작하거나 배포하면 메모리에 있던 자료와 결과가 30분이 되기 전에도 사라진다. 이때 화면은 파일을 다시 올리라고 안내한다.
- 상태 확인이 5초 안에 응답하지 못하는 일이 60초 이어지면 Render가 서버를 다시 시작한다.
- 한 달 무료 시간은 작업 공간 전체에서 750시간이다.
- 메모리 보관 방식이므로 인스턴스와 워커를 늘리지 않는다.

## 로컬에서 배포와 같은 조건으로 실행

```sh
docker build -t tallydesk .
docker run --rm -p 127.0.0.1:8080:8000 --env-file deploy/render.env --memory=512m --memory-swap=512m --cpus=0.1 tallydesk
sh deploy/smoke.sh http://127.0.0.1:8080
```

측정은 `backend/`에서 `uv run python -m scripts.measure 1000 5000 10000 --env-file ../deploy/render.env`로 다시 할 수 있다.

## 값을 바꿀 때

`deploy/render.env`, 이 문서의 표, Render의 환경변수를 함께 고친다. CI는 `deploy/render.env`로 컨테이너를 띄워 확인하지만 Render의 값은 자동으로 바꾸지 않는다. 메모리나 CPU가 다른 서비스로 옮기면 먼저 다시 측정한다.
