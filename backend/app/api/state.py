from dataclasses import dataclass
from typing import Annotated

import httpx2
from fastapi import Depends, Request

from app.store import MemoryStore
from app.worker import HeavyWorker


@dataclass(slots=True)
class AppState:
    store: MemoryStore
    worker: HeavyWorker
    http: httpx2.AsyncClient


def get_state(request: Request) -> AppState:
    return request.app.state.tallydesk


State = Annotated[AppState, Depends(get_state)]
