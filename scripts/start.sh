#!/usr/bin/env bash
# Start Qdrant, llama-server and the web app, all on 127.0.0.1.
# Run setup first: uv run scripts/setup.py
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

[ -f .env ] || { echo ".env missing. Run: uv run scripts/setup.py"; exit 1; }
set -a; . ./.env; set +a
: "${LLAMA_API_KEY:?empty in .env}" "${QDRANT_API_KEY:?empty in .env}"

# --- Qdrant: pinned image digest, loopback port, API key, no extra privileges
QDRANT_IMAGE="qdrant/qdrant:v1.20.3@sha256:688a2aad51c5d5321b475f797ba54d706c712988b80a20d4a56bc70b321f3649"
echo "Starting Qdrant..."
docker rm -f local-llm-qdrant >/dev/null 2>&1 || true
docker run -d --name local-llm-qdrant \
  -p "127.0.0.1:${QDRANT_PORT}:6333" \
  -e "QDRANT__SERVICE__API_KEY=${QDRANT_API_KEY}" \
  -e "QDRANT__TELEMETRY_DISABLED=true" \
  --cap-drop ALL --security-opt no-new-privileges \
  -v "${ROOT}/qdrant_storage:/qdrant/storage" \
  "$QDRANT_IMAGE" >/dev/null

# --- llama-server: loopback, API key, built-in web UI off
SERVER="$(find llama.cpp -type f -name llama-server | head -n1)"
[ -n "$SERVER" ] || { echo "llama-server not found. Run: uv run scripts/setup.py"; exit 1; }
read -r MODEL_FILE CPU_MOE < <(uv run python -c "import sys; sys.path.insert(0,'src'); from config import LLM_MODELS, DEFAULT_MODEL as d; m=LLM_MODELS[d]; print(m['file'], int(m['cpu_moe']))")
# Mixture-of-experts models: keep expert weights in system RAM, the rest on the GPU.
MOE_ARGS=(); [ "$CPU_MOE" = "1" ] && MOE_ARGS=(--cpu-moe)
[ -f "models/$MODEL_FILE" ] || { echo "Model missing. Run: uv run scripts/setup.py --model $LLM_MODEL"; exit 1; }

echo "Starting llama-server ($MODEL_FILE)..."
# llama-server reads LLAMA_API_KEY from the environment (exported from .env above),
# so the key never appears on the command line or in process lists.
"$SERVER" -m "models/$MODEL_FILE" --host 127.0.0.1 --port "$LLAMA_PORT" \
  -c "$LLAMA_CTX_SIZE" -ngl "$LLAMA_GPU_LAYERS" "${MOE_ARGS[@]}" \
  --no-ui --no-slots --cors-origins localhost > llama-server.log 2>&1 &
LLAMA_PID=$!
trap 'kill $LLAMA_PID 2>/dev/null; docker stop local-llm-qdrant >/dev/null' EXIT

echo "Waiting for the model to load..."
for _ in $(seq 120); do
  curl -sf "http://127.0.0.1:${LLAMA_PORT}/health" >/dev/null && break
  sleep 1
done

echo "Open http://127.0.0.1:${APP_PORT}"
uv run uvicorn api:app --app-dir src --host 127.0.0.1 --port "$APP_PORT"
