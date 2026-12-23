#!/usr/bin/env bash
set -euo pipefail
MODEL="${1:-qwen3:8b}"
PREFIX="${OLLAMA_PREFIX:-$HOME/ollama}"
export OLLAMA_MODELS="${OLLAMA_MODELS:-$PREFIX/models}"
export OLLAMA_HOST="${OLLAMA_HOST:-127.0.0.1:11434}"
mkdir -p "$PREFIX" "$OLLAMA_MODELS"

if ! command -v ollama >/dev/null 2>&1 && [ ! -x "$PREFIX/bin/ollama" ]; then
  ARCH="$(uname -m)"; case "$ARCH" in x86_64) ARCH=amd64;; aarch64|arm64) ARCH=arm64;; esac
  URL_BASE="https://ollama.com/download/ollama-linux-$ARCH"
  cd "$PREFIX"
  if curl -fsSL -o ollama.tar.zst "$URL_BASE.tar.zst"; then
    if command -v zstd >/dev/null 2>&1; then
      zstd -d -f ollama.tar.zst -o ollama.tar
      tar -xf ollama.tar
    else
      pip install --user -q zstandard
      python3 - <<'PY'
import tarfile
import zstandard
with open("ollama.tar.zst", "rb") as raw:
    with zstandard.ZstdDecompressor().stream_reader(raw) as stream:
        tarfile.open(fileobj=stream, mode="r|").extractall(".")
PY
    fi
    rm -f ollama.tar ollama.tar.zst
  elif curl -fsSL -o ollama.tgz "$URL_BASE.tgz"; then
    tar -xzf ollama.tgz
  else
    echo "Download failed. Install Ollama by hand, or ask the cluster admin which Ollama or vLLM endpoint exists." >&2
    exit 1
  fi
fi
BIN="$(command -v ollama || echo "$PREFIX/bin/ollama")"

if ! curl -fsS "http://$OLLAMA_HOST/api/version" >/dev/null 2>&1; then
  nohup "$BIN" serve > "$PREFIX/serve.log" 2>&1 &
  for _ in $(seq 1 30); do
    curl -fsS "http://$OLLAMA_HOST/api/version" >/dev/null 2>&1 && break
    sleep 1
  done
fi
"$BIN" pull "$MODEL"
echo "Ollama is ready. Use: export OLLAMA_HOST=$OLLAMA_HOST"
curl -s "http://$OLLAMA_HOST/api/chat" -d "{\"model\":\"$MODEL\",\"messages\":[{\"role\":\"user\",\"content\":\"Reply with the word ok.\"}],\"stream\":false,\"think\":false,\"options\":{\"num_predict\":8}}"
echo
