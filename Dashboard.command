#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/Library/Frameworks/Python.framework/Versions/3.12/bin:$PATH"
export NO_PROXY=localhost,127.0.0.1
export SMARTOPS_API_URL=http://127.0.0.1:18743
py=.venv/bin/python
if [[ ! -x "$py" ]]; then python3.12 -m venv .venv; fi
"$py" -m pip install --disable-pip-version-check -q -r requirements.txt
if [[ "${1:-}" != "--ollama" && -f "$HOME/.ollama/models/manifests/registry.ollama.ai/library/qwen2.5/7b" ]]; then
  if ! "$py" -c 'import llama_cpp' 2>/dev/null; then
    if [[ -d /Library/Developer/CommandLineTools/SDKs/MacOSX26.5.sdk ]]; then
      export SDKROOT=/Library/Developer/CommandLineTools/SDKs/MacOSX26.5.sdk
    fi
    CMAKE_ARGS="-DGGML_METAL=OFF -DGGML_NATIVE=OFF -DGGML_OPENMP=OFF" CMAKE_BUILD_PARALLEL_LEVEL=5 "$py" -m pip install -r requirements-cpu.txt
  fi
  export SMARTOPS_GGUF=auto
  echo 'Qwen 2.5 7B • CPU'
else
  unset SMARTOPS_GGUF
  echo 'Ollama • Yerel servis kapalıysa kurallı mod kullanılır.'
fi
"$py" -m uvicorn frontend.web:app --host 127.0.0.1 --port 18743 &
pid=$!
trap 'kill "$pid" 2>/dev/null || true' EXIT
for i in {1..30}; do
  if curl -sf "$SMARTOPS_API_URL/health" >/dev/null; then break; fi
  sleep 1
done
kill -0 "$pid" && curl -fsS "$SMARTOPS_API_URL/health" >/dev/null || exit 1
"$py" -m streamlit run frontend/app.py --server.address 127.0.0.1 --server.port 18501 --browser.gatherUsageStats false
