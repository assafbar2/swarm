#!/bin/sh
# venv in the repo. Do not pip-install into system Python.
# No sqlite → /setup. Do not auto-hatch.
set -e
cd "$(dirname "$0")"
min_ver="$(tr -d '[:space:]' < .python-version)"
is_ok() {
  "$1" -c "import sys; want=tuple(int(x) for x in '$min_ver'.split('.')[:2]); sys.exit(0 if sys.version_info[:2] >= want else 1)" 2>/dev/null
}
if [ -d .venv ] && ! is_ok .venv/bin/python; then
  echo "The .venv is older than Python $min_ver. Rebuilding it."
  rm -rf .venv
fi
if [ ! -d .venv ]; then
  py=""
  for c in python3 "python$min_ver" python3.14 python3.13 python3.12; do
    if command -v "$c" >/dev/null 2>&1 && is_ok "$c"; then
      py="$c"
      break
    fi
  done
  if [ -z "$py" ]; then
    echo "Swarm needs Python $min_ver+. Install it (Mac: brew install python), or run with Docker: docker compose up" >&2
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
