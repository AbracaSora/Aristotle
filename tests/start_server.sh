#!/usr/bin/env bash
# Exercise preflight failures without opening ports or touching the user's database.
set -euo pipefail
cd "$(dirname "$0")/.."
bash -n code/start.sh
bash code/start.sh --help | grep -F '0.0.0.0:5173'
expect_failure() {
  local expected=$1 output
  shift
  if output=$("$@" 2>&1); then
    echo '预期启动检查失败，实际成功' >&2
    exit 1
  fi
  grep -F "$expected" <<<"$output"
}
expect_failure 'PORT' env PORT=65536 bash code/start.sh
expect_failure '用法' bash code/start.sh --unknown
(
  docker() { [[ $1 == info ]]; }
  docker-compose() { return 1; }
  export -f docker docker-compose
  expect_failure '缺少 Docker Compose' bash code/start.sh
)
