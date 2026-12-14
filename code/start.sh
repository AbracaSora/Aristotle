#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077

fail() { echo "$*" >&2; exit 1; }
mode=${1:---server}
case "$mode" in
  --help|-h)
    echo '默认 --server 在 0.0.0.0:5173 提供网页与 API，可用 PORT 覆盖端口。'
    echo '--local 保留本地开发模式。Ctrl+C 停止应用，保留数据库。'
    exit 0 ;;
  --local|--server) ;;
  *) fail '用法：bash code/start.sh [--server|--local]' ;;
esac
(( $# <= 1 )) || fail '只接受一个模式参数'
port=${PORT:-5173}
[[ $port =~ ^[1-9][0-9]{0,4}$ ]] && (( port <= 65535 )) || fail 'PORT 必须为 1 至 65535'

for tool in uv npm docker; do
  command -v "${tool}" >/dev/null || fail "缺少启动依赖：$tool"
done
docker info >/dev/null || fail '请检查 Docker 服务和访问权限。'
if docker compose version >/dev/null 2>&1; then
  compose=(docker compose)
elif [[ $mode == --server ]] && docker-compose version >/dev/null 2>&1; then
  compose=(docker-compose)
else
  fail '缺少 Docker Compose。Ubuntu 系统源安装 docker-compose-v2，Docker 官方源安装 docker-compose-plugin，安装后运行 docker compose version。'
fi
[[ -f .env ]] || cp .env.example .env
frontend=code/frontend
if [[ $mode == --local ]]; then
  if [[ ! -x $frontend/node_modules/.bin/vite ]]; then
    npm --prefix "$frontend" ci --no-audit --no-fund
  fi
  exec uv run --locked --python 3.12 python scripts/run_learning_space.py --api-port 8018 --frontend-port 5173
fi

# Legacy Compose does not understand the top-level name key. Keep the same volume namespace.
run_compose() {
  if [[ ${compose[0]} == docker-compose ]]; then
    sed '/^name:/d' compose.yaml | docker-compose -p "${COMPOSE_PROJECT_NAME:-aristotle}" -f - "$@"
  else
    docker compose "$@"
  fi
}

start_database() {
  run_compose up -d postgres
  local container
  container=$(run_compose ps -q postgres)
  [[ -n $container ]] || fail '没有找到运行中的 PostgreSQL 容器。'
  for ((i=0; i<90; i++)); do
    if [[ $(docker inspect --format '{{.State.Health.Status}}' "$container") == healthy ]]; then
      return 0
    fi
    sleep 1
  done
  fail "PostgreSQL 启动超时，请检查 docker logs $container"
}

uv sync --locked --python 3.12
python_bin=.venv/bin/python
npm --prefix "$frontend" ci --no-audit --no-fund
VITE_API_BASE_URL=/api/v1 npm --prefix "$frontend" run build
start_database
"$python_bin" -m aristotle_backend.migrations

export ARISTOTLE_INLINE_WORKER=0
children=()
stop_services() {
  trap - INT TERM HUP
  for pid in "${children[@]}"; do
    kill -TERM "$pid" 2>/dev/null || true
  done
  wait
}
trap stop_services EXIT
trap 'exit 0' INT TERM HUP
for module in import_worker model_jobs final_tests; do
  "$python_bin" -m "aristotle_backend.$module" &
  children+=("$!")
done
echo "正在启动 http://<服务器公网IP>:$port/ ，请放行 TCP ${port}。"
"$python_bin" -m uvicorn aristotle_backend.release:create_app --factory --host 0.0.0.0 --port "$port" &
children+=("$!")
while true; do
  for pid in "${children[@]}"; do
    kill -0 "$pid" 2>/dev/null || fail "进程 ${pid} 已退出，请检查上方错误和 .local/logs。"
  done
  sleep 1
done
