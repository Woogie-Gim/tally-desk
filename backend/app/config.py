"""서버 크기에 맞춰 환경변수로 바꾸는 제한. 기본값은 개발 PC 기준."""

import os
from collections.abc import Mapping
from dataclasses import dataclass, fields

from app.readers.limits import MB, ReadLimits
from app.report.xlsx_file import DEFAULT_MAX_CELLS


@dataclass(frozen=True, slots=True)
class ServerLimits:
    store_mb: int = 300
    file_mb: int = 10
    # xlsx의 압축을 푼 크기
    uncompressed_mb: int = 200
    rows: int = 50_000
    export_cells: int = DEFAULT_MAX_CELLS
    heavy_jobs: int = 2
    # 차례를 기다리는 요청 수와 시간(초). 없으면 제한하지 않음
    waiting_jobs: int | None = None
    wait_seconds: int | None = None

    @property
    def read(self) -> ReadLimits:
        return ReadLimits(self.file_mb * MB, self.uncompressed_mb * MB, self.rows)


# 필드와 환경변수 이름
ENV_NAMES = {
    "store_mb": "TALLYDESK_STORE_MB",
    "file_mb": "TALLYDESK_MAX_FILE_MB",
    "uncompressed_mb": "TALLYDESK_MAX_UNCOMPRESSED_MB",
    "rows": "TALLYDESK_MAX_ROWS",
    "export_cells": "TALLYDESK_MAX_EXPORT_CELLS",
    "heavy_jobs": "TALLYDESK_MAX_HEAVY_JOBS",
    "waiting_jobs": "TALLYDESK_MAX_WAITING_JOBS",
    "wait_seconds": "TALLYDESK_MAX_WAIT_SECONDS",
}


def load_limits(environ: Mapping[str, str] = os.environ) -> ServerLimits:
    """잘못된 값으로 조용히 뜨지 않도록 시작할 때 바로 멈춤."""
    values = {}
    for field in fields(ServerLimits):
        name = ENV_NAMES[field.name]
        text = environ.get(name, "").strip()
        if not text:
            continue
        if not (text.isascii() and text.isdigit() and int(text) > 0):
            raise ValueError(f"{name} 환경변수는 1 이상의 정수여야 함")
        values[field.name] = int(text)
    return ServerLimits(**values)
