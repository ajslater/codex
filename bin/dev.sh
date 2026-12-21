#!/usr/bin/env bash
# Start the Codex development stack: Granian (backend) + Vite (frontend) in one terminal.
# Streams prefixed logs from both servers; Ctrl+C tears everything down.
#
# Granian listens on [server] port in $CODEX_CONFIG_DIR/codex.toml (the
# config dir defaults to ./config, the port to 9810) and Vite on $VITE_PORT
# (default 5173). If either port is taken, this says by whom and starts
# nothing.
#
# A second stack beside a running one needs its own ports:
#   - its own config dir (and so its own database), whose codex.toml has
#       [server]
#       port = 9811
#     and the same url_path_prefix as this checkout's config/codex.toml,
#     because Vite reads its base path from that file;
#   - its own Vite port:
#       CODEX_CONFIG_DIR=/path/to/config2 VITE_PORT=5174 bin/dev.sh
set -euo pipefail

script_dir="$(cd "$(dirname "$0")" && pwd)"
repo_root="$(cd "$script_dir/.." && pwd)"
cd "$repo_root"

# Print who listens on a port, one line per process, and succeed if anyone
# does. Without lsof it finds no one, and a clash fails later at bind time.
port_in_use() {
  local name=$1 port=$2 pids pid cwd
  pids=$(lsof -nP -t -iTCP:"$port" -sTCP:LISTEN 2>/dev/null) || return 1
  while read -r pid; do
    cwd=$(lsof -a -p "$pid" -d cwd -Fn 2>/dev/null | sed -n 's/^n//p') || true
    echo "[dev] port $port ($name) is in use by pid $pid in ${cwd:-an unknown directory}"
  done <<<"$pids"
}

# The ports as codex itself reads them (codex/run.py binds GRANIAN_PORT).
ports=$(uv run python3 -c 'from codex.settings import CODEX_CONFIG_TOML, GRANIAN_PORT, VITE_PORT
print(GRANIAN_PORT, VITE_PORT, CODEX_CONFIG_TOML)')
read -r backend_port vite_port config_toml <<<"$ports"
taken=""
port_in_use Granian "$backend_port" && taken=1
port_in_use Vite "$vite_port" && taken=1
if [[ -n $taken ]]; then
  echo "[dev] nothing started. To run beside it, set other ports: [server] port in $config_toml and VITE_PORT (see bin/dev.sh)"
  exit 1
fi
export VITE_PORT="$vite_port"

backend_pgid=""
frontend_pgid=""

kill_group() {
  local name=$1 pgid=$2
  if [[ -z $pgid ]] || ! kill -0 -- "-$pgid" 2>/dev/null; then
    echo "[dev] $name already stopped"
    return 0
  fi
  echo "[dev] stopping $name (pgrp $pgid)"
  kill -TERM -- "-$pgid" 2>/dev/null || true
  for _ in 1 2 3 4 5 6 7 8 9 10; do
    if ! kill -0 -- "-$pgid" 2>/dev/null; then
      echo "[dev] $name stopped"
      return 0
    fi
    sleep 0.2
  done
  echo "[dev] $name ignored SIGTERM, sending SIGKILL"
  kill -KILL -- "-$pgid" 2>/dev/null || true
  sleep 0.2
  if kill -0 -- "-$pgid" 2>/dev/null; then
    echo "[dev] WARNING: $name still running after SIGKILL — run 'pgrep -fl granian|vite'"
  else
    echo "[dev] $name stopped"
  fi
}

cleanup() {
  trap - EXIT INT TERM
  echo
  echo "[dev] shutting down"
  kill_group "backend" "$backend_pgid"
  kill_group "frontend" "$frontend_pgid"
  wait 2>/dev/null || true
  echo "[dev] all stopped"
}
trap cleanup EXIT INT TERM

prefix() {
  local tag=$1
  while IFS= read -r line; do
    printf '[%s] %s\n' "$tag" "$line"
  done
}

run_backend() {
  export DEBUG="${DEBUG:-1}"
  export PYTHONDEBUG=1
  export PYTHONDEVMODE="$DEBUG"
  export PYTHONDONTWRITEBYTECODE=1
  export PYTHONPATH="${PYTHONPATH:-}:$repo_root"
  export PYTHONWARNINGS=always
  export DJANGO_SETTINGS_MODULE=codex.settings
  uv run python3 ./codex/run.py 2>&1 | prefix backend
}

run_frontend() {
  cd "$repo_root/frontend"
  bun run dev 2>&1 | prefix frontend
}

# Enable job control so each backgrounded job gets its own process group,
# which lets us SIGTERM the whole subtree (uv→python, bun→node, prefix).
# Without this, bash also auto-ignores SIGINT in background jobs, so Ctrl+C
# wouldn't reach Granian or Vite at all.
set -m

echo "[dev] starting Granian on http://localhost:$backend_port"
run_backend &
backend_pgid=$!

echo "[dev] starting Vite on http://localhost:$vite_port"
run_frontend &
frontend_pgid=$!

set +m

wait -n
