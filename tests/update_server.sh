#!/usr/bin/env bash
# Keep all Git, PostgreSQL, migration and startup operations inside a disposable fixture.
set -euo pipefail
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp"/{code,bin,.venv/bin}
cp code/update-aristotle-server.sh "$tmp/code/"
.venv/bin/python -m aristotle_backend.bank_release > "$tmp/summary"
export REAL_PY="$PWD/.venv/bin/python"
cd "$tmp"
touch .env compose.yaml
export HOME="$tmp" PATH="$tmp/bin:$PATH"
printf '%s\n' 'echo "start $1" >> actions' > code/start.sh
cat > bin/git <<'EOF'
#!/usr/bin/env bash
case "$1" in
  branch) echo codex/server ;;
  rev-parse) echo test-commit ;;
  log|status) exit 0 ;;
  *) exit 1 ;;
esac
EOF
printf '#!/usr/bin/env bash\nexit 0\n' > bin/uv
cat > bin/docker <<'EOF'
#!/usr/bin/env bash
case "$*" in
  'compose version') exit 0 ;;
  'compose ps -q postgres') echo test-container ;;
  inspect*) echo healthy ;;
  *psql*) echo db:1 ;;
  *pg_dump*) [[ $MODE != fail ]] || exit 2; echo backup ;;
  *pg_restore*) grep backup ;;
  *) exit 1 ;;
esac
EOF
cat > .venv/bin/python <<'EOF'
#!/usr/bin/env bash
case "$1" in
  -c) exec "$REAL_PY" "$@" ;;
  -) echo "${APP_DATABASE:-db:1}" ;;
  -m)
    if [[ $2 == aristotle_backend.migrations ]]; then
      echo migrate >> actions
    elif [[ $3 == --apply ]]; then
      echo publish >> actions
      echo '{"ready":203}'
    else
      cat summary
    fi ;;
  *) exit 1 ;;
esac
EOF
chmod +x bin/* .venv/bin/python
if APP_DATABASE=other:1 MODE=normal bash code/update-aristotle-server.sh <<< APPLY; then exit 1; fi
[[ ! -e actions && ! -d aristotle-backups ]]
if MODE=fail bash code/update-aristotle-server.sh <<< APPLY; then exit 1; fi
[[ ! -e actions ]]
MODE=normal bash code/update-aristotle-server.sh <<< cancel
[[ ! -e actions ]]
MODE=normal bash code/update-aristotle-server.sh <<< APPLY
diff -u <(printf 'migrate\npublish\nstart --server\n') actions
