#!/usr/bin/env bash
# Run from the existing Aristotle checkout after stopping code/start.sh with Ctrl+C.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
die() { echo "$*" >&2; exit 1; }
[[ -f compose.yaml && -f code/start.sh && -f .env ]] || die '请从原项目根目录运行，保留原 .env。'
[[ -z $(git status --porcelain --untracked-files=no) ]] || die '存在未提交的已跟踪改动，请先检查 git status。'
[[ $(git branch --show-current) == codex/server ]] || die '请先切换到 codex/server。'
[[ $(git rev-parse HEAD) == $(git rev-parse origin/codex/server) ]] || die '请先核对本地提交并执行 git pull --ff-only origin codex/server。'
git log -1 --oneline
uv sync --locked --python 3.12
py=.venv/bin/python
digest=145862e916c2ce8a4bc9e0e9e35cfc5fcabfdaafafa80e7a6869a6f749d55629
summary=$("$py" -m aristotle_backend.bank_release)
echo "$summary"
"$py" -c 'import json,sys
s=json.load(sys.stdin)
if (s["dataset"],s["points"],s["questions"],s["digest"]) != ("408-course-v1",203,4872,sys.argv[1]):
    sys.exit("题包已改变，请重新核对。")' "$digest" <<< "$summary"
compose_cmd() {
  if docker compose version >/dev/null 2>&1; then
    docker compose "$@"
  else
    sed '/^name:/d' compose.yaml | docker-compose -p "${COMPOSE_PROJECT_NAME:-aristotle}" -f - "$@"
  fi
}
cid=$(compose_cmd ps -q postgres)
[[ -n "$cid" && $(docker inspect -f '{{.State.Health.Status}}' "$cid") == healthy ]] || die '原 PostgreSQL 容器未运行或未就绪，请检查原项目和容器，不要重建卷。'
sql="select current_database() || ':' || extract(epoch from pg_postmaster_start_time())::text"
actual=$(docker exec "$cid" sh -c 'psql -XAt -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "$1"' sh "$sql")
expected=$("$py" - "$sql" <<'PY'
import sys
from sqlalchemy import create_engine
from aristotle_backend.config import database_url
with create_engine(database_url()).connect() as conn:
    print(conn.exec_driver_sql(sys.argv[1]).scalar_one())
PY
)
[[ -n "$actual" && "$actual" == "$expected" ]] || die '应用和备份指向不同的数据库，已停止。'
mkdir -p "$HOME/aristotle-backups"
dir=$(mktemp -d "$HOME/aristotle-backups/$(date +%Y%m%d-%H%M%S)-XXXXXX")
docker exec "$cid" sh -c 'exec pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$dir/before.dump"
test -s "$dir/before.dump"
docker exec -i "$cid" pg_restore -l < "$dir/before.dump" > "$dir/contents.txt"
test -s "$dir/contents.txt"
echo "数据库 ${actual%%:*}，备份文件 $dir/before.dump，已检查归档目录。"
read -r -p '确认已停应用，迁移并发布以上题包？输入 APPLY 继续，其他输入退出：' answer
[[ "$answer" == APPLY ]] || exit 0
"$py" -m aristotle_backend.migrations
"$py" -m aristotle_backend.bank_release --apply "$digest" | tee "$dir/release.json"
"$py" -c 'import json,sys
if json.load(sys.stdin)["ready"] != 203: sys.exit("就绪数量异常，请核对。")' < "$dir/release.json"
echo '203 个知识点已就绪，即将构建并启动服务。'
exec bash code/start.sh --server
