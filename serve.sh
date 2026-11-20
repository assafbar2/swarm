#!/bin/sh
# venv in the repo. Do not pip-install into system Python.
# No sqlite → /setup. Do not auto-hatch.
set -e
cd "$(dirname "$0")"
want="$(tr -d '[:space:]' < .python-version)"
is_want() {
  "$1" -c "import sys; sys.exit('%d.%d' % sys.version_info[:2] != '$want')" 2>/dev/null
}
if [ -d .venv ] && ! is_want .venv/bin/python; then
  echo "The .venv is not Python $want. Rebuilding it."
  rm -rf .venv
fi
if [ ! -d .venv ]; then
  py=""
  for c in "python$want" python3; do
    if command -v "$c" >/dev/null 2>&1 && is_want "$c"; then
      py="$c"
      break
    fi
  done
  if [ -z "$py" ]; then
    echo "Swarm needs Python $want. Install it (Mac: brew install python@$want), or run with Docker: docker compose up" >&2
    exit 1
  fi
  "$py" -m venv .venv
fi
# shellcheck disable=SC1091
. .venv/bin/activate
python -m pip install -q -r requirements.txt
if [ -f .env ]; then
  set -a
  # gitignored. OPENROUTER_API_KEY lives here, not in the repo.
  . ./.env
  set +a
fi
export PYTHONPATH="$(pwd)"
exec python -m swarm serve --host 127.0.0.1 --port 8765 "$@"
