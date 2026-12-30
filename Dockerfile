# 1. 화면 빌드
FROM node:24-slim AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# 2. 파이썬 의존성. 잠금 파일과 다르면 멈춤
FROM python:3.13-slim AS backend
COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /srv
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --locked --no-dev --no-cache

# 3. 실행 이미지. uv, Node, 테스트는 넣지 않음
FROM python:3.13-slim
# MALLOC_ARENA_MAX: 작업을 되풀이할 때 다 쓴 메모리가 쌓이는 것을 막음(docs/design.md의 측정 참고)
ENV PATH=/srv/.venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    MALLOC_ARENA_MAX=2 \
    TALLYDESK_STATIC_DIR=/srv/static
WORKDIR /srv
RUN useradd --system --no-create-home --shell /usr/sbin/nologin tallydesk
COPY --from=backend /srv/.venv ./.venv
COPY backend/app ./app
COPY --from=frontend /build/dist ./static
RUN python -m compileall -q app
USER tallydesk
EXPOSE 8000
# 자료를 메모리에 두므로 워커는 항상 1개. exec로 종료 신호를 서버가 직접 받음
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
