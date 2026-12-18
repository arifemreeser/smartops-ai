#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/Library/Frameworks/Python.framework/Versions/3.12/bin:$PATH"
export OLLAMA_HOST=127.0.0.1:11434
export SMARTOPS_MODEL=qwen2.5:7b
export NO_PROXY=localhost,127.0.0.1
if [[ "${1:-}" == "--demo" ]]; then
  exec python3 sohbet.py --demo
fi
echo "1/4 • Python ortamı ve LangGraph"
if [[ ! -x .venv/bin/python ]]; then
  if command -v python3.12 >/dev/null; then python3.12 -m venv .venv
  else python3 -m venv .venv; fi
fi
py=.venv/bin/python
"$py" -m pip install --disable-pip-version-check -q -r requirements.txt
"$py" -m unittest -v
echo "2/4 • Ollama"
if ! command -v ollama >/dev/null; then
  brew install ollama
fi
ready() { curl -fsS --max-time 3 http://127.0.0.1:11434/api/version >/dev/null 2>&1; }
if ! ready; then
  ollama serve > .venv/ollama.log 2>&1 &
  server_pid=$!
  trap 'kill "$server_pid" 2>/dev/null || true' EXIT
  for i in {1..30}; do
    if ready; then break; fi
    sleep 1
  done
  if ! ready; then tail .venv/ollama.log; exit 1; fi
fi
echo "3/4 • Qwen 2.5 7B (ilk indirme 4,7 GB)"
if ! ollama show "$SMARTOPS_MODEL" >/dev/null 2>&1; then
  ollama pull "$SMARTOPS_MODEL"
fi
echo "4/4 • Canlı araç seçimi ve sohbet"
"$py" sohbet.py
