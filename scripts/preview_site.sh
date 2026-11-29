#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

info() {
  echo "[preview] $*"
}

if [ -f ".env.local" ]; then
  info "Loading environment variables from .env.local."
  set -a
  . "./.env.local"
  set +a
else
  info "No .env.local found; using exported environment variables only."
fi

PORT="${PORT:-${CONDUCTOR_PORT:-8000}}"
BIND="${PREVIEW_BIND:-127.0.0.1}"
MODE="${1:-offline}"
if [ "$MODE" = "demo" ]; then
  shift
  OUTPUT_DIR="${OPEN_PARLAMENT_PREVIEW_OUTPUT_DIR:-.context/demo}"
  PID_FILE="${OPEN_PARLAMENT_PREVIEW_PID_FILE:-.context/demo-server.pid}"
  LOG_FILE="${OPEN_PARLAMENT_PREVIEW_LOG_FILE:-.context/demo-server.log}"
else
  OUTPUT_DIR="${OPEN_PARLAMENT_PREVIEW_OUTPUT_DIR:-.context/site}"
  PID_FILE="${OPEN_PARLAMENT_PREVIEW_PID_FILE:-.context/site-server.pid}"
  LOG_FILE="${OPEN_PARLAMENT_PREVIEW_LOG_FILE:-.context/site-server.log}"
fi
URL="http://localhost:${PORT}/"

usage() {
  cat <<'EOF'
Usage:
  scripts/preview_site.sh [render options]
  scripts/preview_site.sh demo
  scripts/preview_site.sh update [fetch/build options]
  scripts/preview_site.sh stop

Default mode renders the site from cached files in .context/site/data
and never calls the DIP API. Use "update" when you explicitly want to fetch or
refresh DIP data before serving the preview.

Examples:
  scripts/preview_site.sh demo
  scripts/preview_site.sh
  scripts/preview_site.sh update --limit 2 --detail-limit 2
  scripts/preview_site.sh update --enrich aw-profiles
  scripts/preview_site.sh update --no-votes
  scripts/preview_site.sh update --enrich all --summary-mode auto
EOF
}

server_running() {
  [ -f "$PID_FILE" ] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null
}

stop_server() {
  if server_running; then
    kill "$(cat "$PID_FILE")" 2>/dev/null || true
    echo "Vorschau-Server gestoppt (Port ${PORT})."
  else
    echo "Kein laufender Vorschau-Server gefunden."
  fi
  rm -f "$PID_FILE"
}

# `stop` tears down the background server when you are done for the day.
if [ "${1:-}" = "stop" ]; then
  stop_server
  exit 0
fi

if [ "${1:-}" = "-h" ] || [ "${1:-}" = "--help" ]; then
  usage
  exit 0
fi

BUILD_ARGS=(--output-dir "$OUTPUT_DIR")
BUILD_PROGRAM=(python3 scripts/build_site.py)
if [ "$MODE" = "demo" ]; then
  info "Demo mode enabled; building the committed fixture without network access or API keys."
  BUILD_PROGRAM=(python3 scripts/build_demo_site.py)
  BUILD_ARGS+=("$@")
elif [ "${1:-}" = "update" ] || [ "${1:-}" = "refresh" ] || [ "${1:-}" = "fetch" ]; then
  shift
  if [ "${1:-}" != "-h" ] && [ "${1:-}" != "--help" ] && [ -z "${DIP_API_KEY:-}" ]; then
    echo "error: DIP_API_KEY is not set. Add it to .env.local or export it before running update." >&2
    exit 1
  fi
  info "Update mode enabled; fetching fresh DIP data before serving the preview."
  BUILD_ARGS+=("$@")
else
  info "Offline mode enabled; rendering from cached files without calling the DIP API."
  BUILD_ARGS+=(--offline "$@")
fi

if [ "${1:-}" = "-h" ] || [ "${1:-}" = "--help" ]; then
  "${BUILD_PROGRAM[@]}" "${BUILD_ARGS[@]}"
  exit 0
fi

# 1. Rebuild the static site in place. The build overwrites files individually
#    and never wipes the directory, so a running server keeps serving safely.
info "Building static preview into ${OUTPUT_DIR}."
"${BUILD_PROGRAM[@]}" "${BUILD_ARGS[@]}"
info "Static preview build finished."

# 2. Ensure the static file server is up. http.server reads from disk on every
#    request, so it only ever needs to start once — never restart it to refresh.
if server_running; then
  info "Background preview server is already running with PID $(cat "$PID_FILE")."
  echo "Vorschau aktualisiert: ${URL} — Seite im Browser neu laden (Cmd-R)."
else
  info "Starting background preview server on ${BIND}:${PORT}."
  mkdir -p "$(dirname "$PID_FILE")" "$(dirname "$LOG_FILE")"
  info "Server output will be written to ${LOG_FILE}."
  nohup python3 -m http.server "$PORT" --bind "$BIND" --directory "$OUTPUT_DIR" >"$LOG_FILE" 2>&1 &
  echo $! >"$PID_FILE"
  info "Background preview server started with PID $(cat "$PID_FILE")."
  disown 2>/dev/null || true
  echo "Bundestag-Puls-Vorschau läuft auf ${URL}"
  echo "Stoppen mit: scripts/preview_site.sh stop"
  if command -v open >/dev/null 2>&1 && [ "${OPEN_BROWSER:-1}" != "0" ]; then
    info "Opening ${URL} in the default browser."
    open "$URL" || true
  else
    info "Browser auto-open skipped; open ${URL} manually."
  fi
fi
