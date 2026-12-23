#!/usr/bin/env bash
# Run only the embedding server, using the BGE-M3 weights tested with Aristotle.
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
cache="$PWD/.local/bge/models/blobs"
model=daec91ffb5dd0c27411bd71f29932917c49cf529a641d0168496c3a501e3062c
license=a406579cd136771c705c521db86ca7d60a6f3de7c9b5460e6193a2df27861bde
server="${LLAMA_SERVER:-/Applications/Ollama.app/Contents/Resources/llama-server}"
if [[ ! -x "$server" ]]; then
    server="$(command -v llama-server)" || { echo '请安装 llama-server 或设置 LLAMA_SERVER 可执行文件路径。' >&2; exit 1; }
fi
mkdir -p "$cache"
check_blob() {
    printf '%s  %s\n' "$1" "$2" | shasum -a 256 -c - >/dev/null
}
ensure_blob() {
    local file="$cache/sha256-$1"
    if [[ -f "$file" ]]; then
        check_blob "$1" "$file"
        return
    fi
    if [[ "$2" != --download ]]; then
        echo '本地缺少模型文件。首次安装请运行 bash scripts/serve_bge.sh --download' >&2
        exit 1
    fi
    tmp="$(mktemp "$cache/bge.XXXXXXXX")"
    trap 'rm -f "$tmp"' EXIT
    curl --proto '=https' -fsSL --connect-timeout 15 --max-time 900 --retry 2 \
        "https://registry.ollama.ai/v2/library/bge-m3/blobs/sha256:$1" -o "$tmp"
    check_blob "$1" "$tmp"
    mv "$tmp" "$file"
    trap - EXIT
}
ensure_blob "$license" "${1:-}"
ensure_blob "$model" "${1:-}"
exec "$server" --model "$cache/sha256-$model" --host 127.0.0.1 --port 11435 \
    --alias bge-m3:latest --device none --gpu-layers 0 --no-op-offload --fit off \
    --no-webui --offline --embedding -c 4096 -np 1 -b 2048 -ub 2048 --threads 4
