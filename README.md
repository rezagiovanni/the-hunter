# 🎯 The Hunter

A small, dependency-free toolkit for connecting to the **Indodax Trade API 2.0 (TAPI v2)**.

It ships two pieces:

- **`hunter`** — a POSIX shell CLI (`bin/hunter`) to log in, log out, check status and manage the webapp.
- **`webapp`** — a login-gated dashboard served on **http://localhost:8082** (Python stdlib only: `http.server`, `urllib`, `hmac`).

Your API key and secret are stored locally in `~/.local/share/the-hunter/session.json` with mode `600`. They are never printed or logged.

## Features

- Log in with an Indodax TAPI v2 API key + secret (hidden input in the terminal, masked fields in the browser).
- Credentials are checked against `api.indodax.com` before being saved.
- Persistent session: once logged in, the webapp opens straight to the dashboard (no re-login).
- Dashboard shows the live **IDR balance** (from `GET /api/v2/account`) and the **BTCIDR price** (from `GET /api/v2/ticker/price`).
- Data is fetched per page request — nothing polls in the background; refresh the page to update.
- Runs as a `systemd --user` service and starts automatically on boot.

## Requirements

- Linux (or any OS with POSIX `sh`, `tar`, `curl` and Python 3)
- Python 3.9+ (stdlib only, no `pip install` needed)

## Install from GitHub

One line:

```sh
curl -fsSL https://raw.githubusercontent.com/rezagiovanni/the-hunter/dev/install.sh | sh
```

`install.sh` downloads the source tarball from GitHub itself when `HUNTER_SRC` isn't set, so that's all you need. It installs to `~/.local/share/the-hunter`, links `hunter` into `~/.local/bin`, and starts the webapp on :8082.

Useful overrides (prefix the command with them):

| Variable | Default | Meaning |
| --- | --- | --- |
| `HUNTER_SRC` | *(downloaded)* | install from a local tarball instead (offline) |
| `HUNTER_BRANCH` | `dev` | branch to download |
| `HUNTER_REPO` | `rezagiovanni/the-hunter` | repo to download |
| `HUNTER_HOME` | `~/.local/share/the-hunter` | install dir |
| `BIN_DIR` | `~/.local/bin` | where the `hunter` link goes |
| `PORT` | `8082` | webapp port |

### Install from a local checkout

```sh
tar --exclude=.git --exclude=__pycache__ -czf /tmp/the-hunter-local.tar.gz \
  install.sh bin auth.py webapp.py README.md LICENSE
HUNTER_SRC=/tmp/the-hunter-local.tar.gz sh install.sh
```

## Usage

```sh
hunter              # menu: different options when logged in vs logged out
hunter login        # enter API key + secret (hidden), verify, save session
hunter status       # show current login state
hunter logout       # clear the saved session
hunter webapp       # webapp status|start|stop|restart
hunter uninstall    # stop the webapp and remove the install (prompts)
hunter help         # full command list
```

Then open **http://localhost:8082**:

- not logged in → login page
- logged in → dashboard (account, IDR balance, BTCIDR price)

## Getting an API key

Create a dedicated **TAPI v2** key at <https://indodax.com/trade_api>. Existing legacy TAPI keys cannot be reused for v2. Reading-only permission is enough for this app.

## Project layout

```
bin/hunter     CLI launcher
auth.py        TAPI v2 signing, session storage, CLI (login/logout/status)
webapp.py      HTTP dashboard (login-gated, stdlib only)
install.sh     installer (copies files, links CLI, starts the service)
LICENSE        MIT
```

## Security notes

- Session file is `600` and lives in `~/.local/share/the-hunter/`.
- The webapp binds `0.0.0.0:8082` by default; anyone on your network can reach the page. Set `--host 127.0.0.1` (or run on a trusted network) if that matters to you.

## License

MIT © Reza Giovanni
