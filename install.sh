#!/bin/sh
# =============================================================================
#  the-hunter  ·  installer
#  POSIX sh (dash-safe). Local tarball install. Pretty ANSI output, no deps.
#
#  usage:
#    curl -fsSL https://raw.githubusercontent.com/rezagiovanni/the-hunter/dev/install.sh | sh
#    (or, offline) HUNTER_SRC=/path/to/the-hunter.tar.gz sh install.sh
#    optional overrides: HUNTER_HOME=/custom/path BIN_DIR=/custom/bin PORT=8082
#                        HUNTER_BRANCH=dev HUNTER_REPO=owner/repo
# =============================================================================
set -eu

HUNTER_HOME="${HUNTER_HOME:-$HOME/.local/share/the-hunter}"
BIN_DIR="${BIN_DIR:-$HOME/.local/bin}"
NAME="hunter"
PORT="${PORT:-8082}"
SRC_TARBALL="${HUNTER_SRC:-}"
BRANCH="${HUNTER_BRANCH:-dev}"
REPO_SLUG="${HUNTER_REPO:-rezagiovanni/the-hunter}"

# ---------------------------------------------------------------------------
# palette  (POSIX/dash-safe: build ESC via printf; $'...' is NOT portable)
# ---------------------------------------------------------------------------
ESC=$(printf '\033')
if [ -t 1 ]; then
  R="${ESC}[0m";  B="${ESC}[1m";   DIM="${ESC}[2m"
  RED="${ESC}[31m"; GRN="${ESC}[32m"; YEL="${ESC}[33m"; BLU="${ESC}[34m"
  MAG="${ESC}[35m"; CYN="${ESC}[36m"; WHT="${ESC}[97m"; GRAY="${ESC}[90m"
  C1="${ESC}[38;5;39m"; C2="${ESC}[38;5;213m"; C3="${ESC}[38;5;51m"
else
  R='' B='' DIM='' RED='' GRN='' YEL='' BLU='' MAG='' CYN='' WHT='' GRAY=''
  C1='' C2='' C3=''
fi

ok()    { printf '  %s✔%s %s\n' "$GRN" "$R" "$*"; }
warn()  { printf '  %s!%s %s\n' "$YEL" "$R" "$*" >&2; }
err()   { printf '  %s✘%s %s\n' "$RED" "$R" "$*" >&2; }
note()  { printf '    %s%s%s\n' "$DIM" "$*" "$R"; }
stage() { printf '\n  %s◆ %s%s\n' "$CYN" "$1" "$R"; }

# genuine spinner on a single line (background loop)
SPIN_PID=""; SPIN_ON=0
spinner_on() {
  SPIN_ON=1
  (
    _i=0; _ch='|/-\\'
    while [ "$SPIN_ON" = "1" ]; do
      _c=$(printf '%s' "$_ch" | cut -c $(( (_i % 4) + 1 )))
      printf '\r  %s%s%s  %sworking%s' "$CYN" "$_c" "$R" "$DIM" "$R"
      sleep 0.12; _i=$((_i + 1))
    done
  ) >/dev/null 2>&1 &
  SPIN_PID=$!
}
spinner_off() {
  SPIN_ON=0
  if [ -n "$SPIN_PID" ]; then kill "$SPIN_PID" 2>/dev/null || true; wait "$SPIN_PID" 2>/dev/null || true; SPIN_PID=""; fi
  printf '\r\033[K'
}

# progress bar (in place on tty; inline line when piped)
progress() { # progress LABEL PERCENT [final]
  _label=$1; _pct=$2; _final=${3:-}
  case "$_pct" in ''|*[!0-9]*) _pct=0;; esac
  [ "$_pct" -gt 100 ] && _pct=100
  _w=22; _f=$(( _pct * _w / 100 )); _e=$(( _w - _f ))
  _fill=$(printf '%*s' "$_f"  '' | tr ' ' '#')
  _empt=$(printf '%*s' "$_e"  '' | tr ' ' '-')
  if [ -t 1 ] && [ -z "$_final" ]; then
    printf '  %s %s%s%s %s%d%%%s\r' "$DIM" "$BLU" "$_fill$_empt" "$R" "$YEL" "$_pct" "$R"
  elif [ -n "$_final" ]; then
    printf '  %s %s%s%s %s%d%%%s\n' "$DIM" "$BLU" "$_fill$_empt" "$R" "$GRN" "$_pct" "$R"
  else
    printf '  %s %s%s%s %s%d%%%s\n' "$DIM" "$BLU" "$_fill$_empt" "$R" "$YEL" "$_pct" "$R"
  fi
  return 0
}

TMP=""
cleanup() { [ -n "${TMP:-}" ] && rm -rf "$TMP"; }
trap cleanup EXIT INT TERM

# ---------------------------------------------------------------------------
banner() {
  printf '\n'
  printf '%s\n' "${C1}   ____  __  __                          "
  printf '%s\n' "${C1}  |  _ \\|  \\/  ___   ___ _ __ ___  __ ___  "
  printf '%s\n' "${C2}  | |_) | \\  |/ _ \\ / _ \\ '__/ __|/ \\| __| "
  printf '%s\n' "${C2}  |  _ <| |  | |  | |  | |  |\\__ \\ __| _|  "
  printf '%s\n' "${C3}  |_| \\_\\_| |_|\\___/\\___/|_| |___/_| |___| "
  printf '\n'
  printf '  %slocal installer%s   %s·%s   %son this machine only%s\n' "$DIM" "$R" "$DIM" "$R" "$DIM" "$R"
  printf '  %s\n' "${DIM}────────────────────────────────────────────────────────────${R}"
}

do_checks() {
  stage "environment"
  command -v python3 >/dev/null 2>&1 || { err "python3 is required but not found"; exit 1; }
  ok "python3   $(python3 --version 2>&1 | awk '{print $2}')"
  [ -d "$BIN_DIR" ] || mkdir -p "$BIN_DIR"
  [ -w "$BIN_DIR" ] || { err "cannot write to $BIN_DIR (try BIN_DIR=/writable/bin)"; exit 1; }
  ok "bin dir   $BIN_DIR"
  case ":$PATH:" in
    *":$BIN_DIR:"*) ok "PATH      $BIN_DIR on PATH" ;;
    *) warn "PATH      $BIN_DIR not on PATH ('hunter' may need full path)" ;;
  esac
  if [ -d "$HUNTER_HOME" ]; then note "existing install found (code replaced, data kept)"; else note "clean install (no existing dir)"; fi
}

do_prepare() {
  stage "source"
  TMP=$(mktemp -d 2>/dev/null || mktemp -d -t hunter)
  if [ -z "$SRC_TARBALL" ]; then
    # no local tarball: one-liner install (curl ... | sh) downloads it from GitHub
    # NOTE: download lives outside $TMP so it can't confuse the inner-dir detection
    SRC_TARBALL=$(mktemp "${TMPDIR:-/tmp}/hunter-src.XXXXXX.tar.gz" 2>/dev/null || mktemp -t hunter-src)
    _url="${HUNTER_TARBALL_URL:-https://codeload.github.com/${REPO_SLUG}/tar.gz/refs/heads/${BRANCH}}"
    note "downloading  $_url"
    curl -fsSL "$_url" -o "$SRC_TARBALL" 2>/dev/null \
      || { err "could not download source from $_url"; note "set HUNTER_SRC=/path/to/tarball to install offline"; exit 1; }
  fi
  [ -f "$SRC_TARBALL" ] || { err "tarball not found: $SRC_TARBALL"; exit 1; }
  ok "tarball   $SRC_TARBALL"

  spinner_on
  sleep 0.6
  tar -xzf "$SRC_TARBALL" -C "$TMP" --exclude=.git 2>/dev/null || { spinner_off; err "extraction failed (not a valid tarball)"; exit 1; }
  spinner_off
  ok "extracted"

  # find install.sh: at $TMP root, or inside a single top-level folder (GitHub tarballs)
  INNER="$TMP"
  if [ ! -f "$INNER/install.sh" ]; then
    for _d in "$TMP"/*/; do
      [ -f "${_d}install.sh" ] && { INNER="${_d%/}"; break; }
    done
  fi
  [ -f "$INNER/install.sh" ] || { err "no install.sh in source"; exit 1; }
  ok "verified  install.sh present"
}

do_install() {
  stage "install"
  BACKUP=""
  if [ -d "$HUNTER_HOME" ]; then
    BACKUP=$(mktemp -d 2>/dev/null || mktemp -d -t hunterbk)
    for _a in model data config.yaml; do
      [ -e "$HUNTER_HOME/$_a" ] && cp -a "$HUNTER_HOME/$_a" "$BACKUP/" 2>/dev/null || true
    done
  fi

  mkdir -p "$HUNTER_HOME"
  progress "copying files" 35; sleep 0.12
  cp -a "$INNER/." "$HUNTER_HOME/"
  progress "copying files" 80; sleep 0.12

  if [ -n "${BACKUP:-}" ]; then
    for _a in model data; do
      [ -e "$BACKUP/$_a" ] && { rm -rf "$HUNTER_HOME/$_a"; cp -a "$BACKUP/$_a" "$HUNTER_HOME/$_a" 2>/dev/null || true; }
    done
    [ -f "$BACKUP/config.yaml" ] && cp -a "$BACKUP/config.yaml" "$HUNTER_HOME/config.yaml" 2>/dev/null || true
  fi
  progress "copying files" 100 final
  ok "code      $HUNTER_HOME"

  # ensure the webapp is present so `hunter serve` works after install
  if [ -f "$INNER/webapp.py" ]; then
    cp -f "$INNER/webapp.py" "$HUNTER_HOME/webapp.py" 2>/dev/null && ok "webapp    $HUNTER_HOME/webapp.py"
  fi

  # refuse to install a half-tree (a stale tarball missing these breaks login/serve)
  for _req in auth.py webapp.py bin/hunter; do
    [ -f "$HUNTER_HOME/$_req" ] || { err "incomplete source: missing $_req in the tarball"; note "rebuild it from the current repo"; exit 1; }
  done
  ok "verified  auth.py webapp.py bin/hunter"
}

do_link() {
  stage "link"
  LAUNCHER="$HUNTER_HOME/bin/hunter"
  if [ ! -f "$LAUNCHER" ]; then
    if [ -f "$HUNTER_HOME/scripts/cli.py" ]; then
      printf '#!/bin/sh\nexec python3 "%s/scripts/cli.py" "$@"\n' "$HUNTER_HOME" > "$LAUNCHER"
      chmod +x "$LAUNCHER"
    else
      err "no launcher (bin/hunter or scripts/cli.py)"; exit 1
    fi
  fi
  progress "symlinking" 50; sleep 0.12
  ln -sf "$LAUNCHER" "$BIN_DIR/$NAME"
  progress "symlinking" 100 final
  ok "$NAME       $BIN_DIR/$NAME"
}

# start the webapp on :$PORT and autostart after reboot via a systemd --user unit.
# falls back to a background process (starts now, no reboot autostart) if systemd --user unusable.
do_service() {
  stage "service"
  _unit="$HOME/.config/systemd/user/hunter-webapp.service"
  _webapp="$HUNTER_HOME/webapp.py"
  [ -f "$_webapp" ] || { warn "webapp.py missing; skipping auto-start"; return 0; }

  if command -v systemctl >/dev/null 2>&1 && systemctl --user is-system-running >/dev/null 2>&1; then
    mkdir -p "$HOME/.config/systemd/user"
    cat > "$_unit" <<EOF
[Unit]
Description=hunter webapp (:${PORT})
After=network.target

[Service]
Type=simple
ExecStart=/usr/bin/python3 "${_webapp}" --port ${PORT}
Restart=on-failure
RestartSec=2

[Install]
WantedBy=default.target
EOF
    if systemctl --user daemon-reload 2>/dev/null \
       && systemctl --user enable hunter-webapp.service >/dev/null 2>&1 \
       && systemctl --user restart hunter-webapp.service >/dev/null 2>&1; then
      ok "webapp   running on :$PORT (systemd --user, autostart on boot)"
      note "unit: ~/.config/systemd/user/hunter-webapp.service"
      note "stop:  systemctl --user stop hunter-webapp.service"
    else
      warn "could not enable service; starting webapp in background instead"
      _start_bg
    fi
  else
    warn "systemd --user not usable; starting webapp in background (no reboot autostart)"
    _start_bg
  fi
}

_start_bg() {
  _log="$HUNTER_HOME/webapp.log"
  _health=$(curl -s --max-time 2 "http://localhost:$PORT/healthz" 2>/dev/null || true)
  if [ -n "$_health" ]; then
    # something already answers /healthz on the port
    case "$_health" in
      *"hunter"*|*"0.1.0"*|*"ok"*)
        ok "webapp   already running on :$PORT (reusing existing)"
        note "log:     $_log"
        note "stop:    pkill -f '${_webapp}'" ;;
      *)
        err "port :$PORT is in use by another service — stop it, then rerun install"
        return 1 ;;
    esac
    return 0
  fi
  # setsid + nohup so it survives the installer terminal closing; log to file for debugging
  ( setsid python3 "$_webapp" --port "$PORT" >>"$_log" 2>&1 < /dev/null & )
  sleep 1.5
  if curl -s -o /dev/null --max-time 2 "http://localhost:$PORT/healthz" 2>/dev/null; then
    ok "webapp   running on :$PORT (background; no reboot autostart)"
    note "log:     $_log"
    note "stop:    pkill -f '${_webapp}'"
  else
    err "webapp failed to start on :$PORT — see $_log"
    [ -s "$_log" ] && tail -n 20 "$_log" | sed 's/^/    /'
    return 1
  fi
}

do_summary() {
  stage "complete"
  printf '\n  %s✔ installed successfully%s\n' "$GRN" "$R"
  printf '\n'
  printf '     %sbin%s  %s\n' "$DIM" "$R" "$BIN_DIR/$NAME"
  printf '     %shome%s  %s\n' "$DIM" "$R" "$HUNTER_HOME"
  printf '\n  %snext%s\n' "$DIM" "$R"
  printf '     %s login%s     first-time: enter Indodax TAPI v2 key/secret\n' "$NAME" "$R"
  printf '     %s logout%s    clear session\n' "$NAME" "$R"
  printf '     %s status%s    show login state\n' "$NAME" "$R"
  printf '     %s uninstall%s   stop + remove later\n' "$NAME" "$R"
  printf '\n  %swebapp%s  http://localhost:%s (running)\n' "$DIM" "$R" "$PORT"
  printf '\n'
}

# login is never forced: run `hunter login` (or open the webapp) when you want to.
do_login_prompt() {
  stage "login"
  note "optional: run '$NAME login' (or open the webapp) to connect Indodax"
}

banner
do_checks
do_prepare
do_install
do_link
do_service
do_login_prompt
do_summary
exit 0