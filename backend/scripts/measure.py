"""배포 서버와 같은 메모리와 CPU의 컨테이너에서 단계별 시간과 최대 메모리를 잼.

backend/에서 실행: uv run python -m scripts.measure 1000 5000 --env-file ../deploy/render.env
행 수마다 컨테이너를 하나씩 띄워 동시에 잼. CPU가 넉넉한 PC에서는 서로 영향을 주지 않음.
"""

import argparse
import datetime as dt
import io
import json
import subprocess
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote

import httpx2
import xlsxwriter

COLUMNS = ("사번", "성명", "부서", "입사일", "기본급", "수당", "공제", "비고")
KEY = {"left": "사번", "right": "사번", "kind": "code"}
PAIRS = [
    {"left": name, "right": name, "kind": kind}
    for name, kind in (
        ("성명", "text"),
        ("부서", "text"),
        ("입사일", "date"),
        ("기본급", "amount"),
        ("수당", "amount"),
        ("공제", "amount"),
    )
]
CHANGES = {"mode": "changes", "keys": [KEY], "values": PAIRS}
AMOUNTS = {
    "mode": "amounts",
    "amount": {side: {"type": "single", "column": "기본급"} for side in ("left", "right")},
    "date": {"left": "입사일", "right": "입사일"},
    "partner": {"left": "성명", "right": "성명"},
    "amount_tolerance": "10",
    "day_tolerance": 3,
}


def make_file(rows: int, add: int) -> bytes:
    """모든 행의 기본급이 다른 급여대장. 오른쪽은 add만큼 더해 전부 변경으로 나옴."""
    buffer = io.BytesIO()
    with xlsxwriter.Workbook(buffer, {"in_memory": True}) as book:
        sheet, date = book.add_worksheet("1월"), book.add_format({"num_format": "yyyy-mm-dd"})
        sheet.write_row(0, 0, COLUMNS)
        for i in range(rows):
            day = dt.datetime(2015, 1, 1) + dt.timedelta(days=i % 3000)  # noqa: DTZ001
            row = i + 1
            sheet.write_row(row, 0, (f"{i:06}", f"가상직원{i}", f"가상{i % 20}팀"))
            sheet.write_datetime(row, 3, day, date)
            sheet.write_row(row, 4, (2_000_000 + i * 37 + add, i % 900 * 100, i % 700 * 10))
            sheet.write_string(row, 7, f"가상 비고 {i % 500}")
    return buffer.getvalue()


def docker(*args: str) -> str:
    done = subprocess.run(["docker", *args], capture_output=True, text=True, check=True)  # noqa: S603, S607
    return done.stdout.strip()


class Container:
    def __init__(self, image: str, env: list[str]) -> None:
        self.name = f"tallydesk-measure-{uuid.uuid4().hex[:8]}"
        # 스왑까지 쓰면 실제보다 여유 있어 보이므로 같은 값으로 막음
        size = ("--memory=512m", "--memory-swap=512m", "--cpus=0.1")
        docker("run", "-d", "--name", self.name, "-p", "127.0.0.1::8000", *size, *env, image)
        port = docker("port", self.name, "8000").rsplit(":", 1)[1]
        self.http = httpx2.Client(base_url=f"http://127.0.0.1:{port}", timeout=1800)

    def wait_ready(self) -> float:
        started = time.monotonic()
        while time.monotonic() - started < 120:
            try:
                if self.http.get("/api/health").is_success:
                    return time.monotonic() - started
            except httpx2.HTTPError:
                time.sleep(0.2)
        raise TimeoutError

    def peak_mb(self) -> int:
        """마지막으로 물은 뒤 서버 프로세스가 가장 많이 쓴 메모리."""
        script = "grep VmHWM /proc/1/status; echo 5 > /proc/1/clear_refs"
        return int(docker("exec", self.name, "sh", "-c", script).split()[1]) // 1024

    def killed(self) -> bool:
        return docker("inspect", "-f", "{{.State.Running}}", self.name) != "true"

    def remove(self) -> None:
        self.http.close()
        docker("rm", "-f", self.name)


def measure(image: str, env: list[str], rows: int) -> dict:
    files = [make_file(rows, add) for add in (0, 7)]
    box = Container(image, env)
    report: dict = {"rows": rows, "file_kb": len(files[0]) // 1024, "steps": {}}
    slowest = {"seconds": 0.0}
    stop = threading.Event()

    def watch() -> None:
        with httpx2.Client(base_url=box.http.base_url, timeout=60) as http:
            while not stop.wait(0.5):
                started = time.monotonic()
                try:
                    http.get("/api/health")
                except httpx2.HTTPError:
                    pass
                slowest["seconds"] = max(slowest["seconds"], time.monotonic() - started)

    def step(name: str, path: str, **options: object) -> httpx2.Response:
        slowest["seconds"] = 0.0
        started = time.monotonic()
        try:
            response = box.http.post(path, **options)
            seconds = time.monotonic() - started
            response.raise_for_status()
        except httpx2.HTTPStatusError as error:
            report["failed"] = f"{name}: {error.response.json()['error']['message']}"
            raise
        except httpx2.HTTPError:
            time.sleep(1)
            report["failed"] = f"{name}: 메모리 부족으로 종료" if box.killed() else f"{name}: 끊김"
            raise
        report["steps"][name] = {
            "seconds": round(seconds, 1),
            "peak_mb": box.peak_mb(),
            "slowest_health": round(slowest["seconds"], 1),
        }
        return response

    try:
        report["start_seconds"] = round(box.wait_ready(), 1)
        report["idle_mb"] = box.peak_mb()
        watcher = threading.Thread(target=watch, daemon=True)
        watcher.start()
        refs = {}
        for side, name, data in zip(("left", "right"), ("왼쪽", "오른쪽"), files, strict=True):
            headers = {"X-Filename": quote(f"{name}.xlsx")}
            uploaded = step(f"{name} 읽기", "/api/sources/file", content=data, headers=headers)
            refs[side] = {"source_id": uploaded.json()["id"]}
        result = step("변경 비교", "/api/results", json={**refs, "settings": CHANGES}).json()
        assert result["summary"]["counts"]["changed"] == rows  # noqa: S101
        export = {"result_id": result["id"], "include_matches": True}
        step("엑셀 저장", "/api/results/export", json={**export, "format": "xlsx"})
        step("CSV 저장", "/api/results/export", json={**export, "format": "csv"})
        box.http.post("/api/results/discard", json={"result_id": result["id"]})
        step("금액 대조", "/api/results", json={**refs, "settings": AMOUNTS})
    except httpx2.HTTPError:
        pass
    finally:
        stop.set()
        box.remove()
    return report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("rows", type=int, nargs="+")
    parser.add_argument("--image", default="tallydesk")
    parser.add_argument("--env-file")
    parser.add_argument("--env", action="append", default=[], help="이름=값. 여러 번 쓸 수 있음")
    args = parser.parse_args()
    env = ["--env-file", args.env_file] if args.env_file else []
    for value in args.env:
        env += ["-e", value]
    with ThreadPoolExecutor(len(args.rows)) as pool:
        for report in pool.map(lambda rows: measure(args.image, env, rows), args.rows):
            print(json.dumps(report, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
