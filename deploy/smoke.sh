#!/bin/sh
# 떠 있는 서버의 상태 확인, 첫 화면, 샘플, 없는 API 경로를 확인
# 사용: sh deploy/smoke.sh http://127.0.0.1:8000
set -eu
base=$1

fail() {
  echo "실패: $1"
  exit 1
}

status() {
  curl -s -o /dev/null -w '%{http_code}' "$@" || true
}

# 느린 CPU에서도 뜰 때까지 최대 2분 기다림
tries=0
until [ "$(status "$base/api/health")" = 200 ]; do
  tries=$((tries + 1))
  [ "$tries" -lt 60 ] || fail '상태 확인에 응답하지 않음'
  sleep 2
done
echo '통과: 상태 확인'

page=$(curl -fsS "$base/") || fail '첫 화면이 열리지 않음'
echo "$page" | grep -q '<div id="root">' || fail '첫 화면의 내용이 다름'
for path in $(echo "$page" | grep -oE '/assets/[^"]+'); do
  [ "$(status "$base$path")" = 200 ] || fail "화면 파일이 없음 $path"
done
echo '통과: 첫 화면과 화면 파일'

[ "$(status -X POST -H 'Content-Type: application/json' \
  -d '{"template_id":"payroll"}' "$base/api/samples/load")" = 200 ] || fail '샘플을 읽지 못함'
[ "$(status "$base/api/samples/payroll/left")" = 200 ] || fail '샘플을 내려받지 못함'
echo '통과: 샘플'

[ "$(status "$base/api/unknown")" = 404 ] || fail '없는 API 경로가 404가 아님'
echo '통과: 없는 API 경로 404'
