#!/usr/bin/env python3
"""Indodax TAPI v2 auth + shared session (stdlib only)."""
import hashlib
import hmac
import json
import os
import secrets
import time
import urllib.parse
import urllib.request

BASE = os.environ.get("INDODAX_BASE", "https://api.indodax.com")
ACCOUNT_ENDPOINT = "/api/v2/account"
SESSION = os.path.join(
    os.path.expanduser("~"), ".local", "share", "the-hunter", "session.json"
)


def _sign(secret: str, payload: str) -> str:
    return hmac.new(secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()


# api.indodax.com sits behind Cloudflare and 403s Python's default UA
UA = "hunter/0.1 (+https://indodax.com/trade_api)"
VERSION = "0.1.0"


def _signed_get(api_key: str, secret: str, path: str, params: dict | None = None):
    """GET a signed TAPI v2 endpoint. Returns (data, error)."""
    params = dict(params or {})
    params.setdefault("timestamp", str(int(time.time() * 1000)))
    params.setdefault("recvWindow", "5000")
    query = urllib.parse.urlencode(params)
    sign = _sign(secret, query)
    req = urllib.request.Request(f"{BASE}{path}?{query}", headers={
        "X-APIKEY": api_key,
        "Sign": sign,
        "Accept": "application/json",
        "User-Agent": UA,
    })
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8")), None
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        try:
            j = json.loads(body)
            err = j.get("msg") or j.get("error") or f"HTTP {e.code}"
        except Exception:
            err = f"HTTP {e.code}"
        return None, err
    except Exception as e:
        return None, str(e)


def public_get(path: str, params: dict | None = None):
    """GET a public TAPI v2 endpoint (no auth). Returns (data, error)."""
    url = f"{BASE}{path}"
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={
        "Accept": "application/json",
        "User-Agent": UA,
    })
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read().decode("utf-8")), None
    except urllib.error.HTTPError as e:
        return None, f"HTTP {e.code}"
    except Exception as e:
        return None, str(e)


def check_credentials(api_key: str, secret: str):
    """Call GET /api/v2/account. Returns (ok: bool, info: dict, error: str|None)."""
    timestamp = str(int(time.time() * 1000))
    params = {"timestamp": timestamp, "recvWindow": "5000"}
    query = urllib.parse.urlencode(params)
    sign = _sign(secret, query)
    url = f"{BASE}{ACCOUNT_ENDPOINT}?{query}"
    req = urllib.request.Request(url, headers={
        "X-APIKEY": api_key,
        "Sign": sign,
        "Accept": "application/json",
        # api.indodax.com sits behind Cloudflare and 403s Python's default UA
        "User-Agent": UA,
    })
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        try:
            j = json.loads(body)
            err = j.get("msg") or j.get("error") or f"HTTP {e.code}"
        except Exception:
            err = f"HTTP {e.code}"
        return False, None, err
    except Exception as e:
        return False, None, str(e)

    if not isinstance(data, dict):
        return False, None, "unexpected response from Indodax"

    # v2 errors: {"code": -1002, "msg": "Invalid credentials..."} or {"success":0,"error":...}
    code = data.get("code")
    if code not in (None, 0, 200):
        return False, None, data.get("msg") or data.get("error") or f"error {code}"
    if data.get("success") == 0 and "return" not in data:
        return False, None, data.get("error") or "request failed"
    return True, data, None


def load_session():
    try:
        with open(SESSION, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def save_session(api_key: str, secret: str, info: dict, token: str) -> None:
    os.makedirs(os.path.dirname(SESSION), exist_ok=True)
    data = {
        "token": token,
        "api_key": api_key,
        "secret": secret,
        "account": info,
        "logged_in_at": int(time.time()),
    }
    tmp = SESSION + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f)
    os.replace(tmp, SESSION)


def clear_session() -> None:
    try:
        os.remove(SESSION)
    except OSError:
        pass


def new_token() -> str:
    return secrets.token_hex(16)


def session_from_cookie(cookie_header: str | None):
    """Return the session dict if a hunter_token cookie matches the stored token, else None.

    Accepts either the full 'Cookie' header string or a bare token value.
    """
    if not cookie_header:
        return None
    token = None
    for part in cookie_header.split(";"):
        k, _, v = part.strip().partition("=")
        if k == "hunter_token":
            token = v
            break
    if token is None:
        # caller passed a bare token value
        token = cookie_header.strip()
    if not token:
        return None
    sess = load_session()
    if sess and sess.get("token") == token:
        return sess
    return None


def _cli() -> int:
    import sys
    if len(sys.argv) < 2:
        print("usage: auth.py {login KEY SECRET | logout | status}", file=sys.stderr)
        return 2
    cmd = sys.argv[1]
    if cmd == "logout":
        clear_session()
        print("logged out")
        return 0
    if cmd == "status":
        sess = load_session()
        if not sess:
            print("not logged in")
            return 1
        acc = sess.get("account") or {}
        ret = acc.get("return") or acc
        who = ret.get("name") or ret.get("user_id") or ret.get("uid") or "account"
        print(f"logged in as {who}")
        return 0
    if cmd == "login":
        if len(sys.argv) < 4:
            print("usage: auth.py login KEY SECRET", file=sys.stderr)
            return 2
        api_key, secret = sys.argv[2], sys.argv[3]
        ok, info, err = check_credentials(api_key, secret)
        if not ok:
            print(f"login failed: {err}", file=sys.stderr)
            return 1
        save_session(api_key, secret, info, new_token())
        acc = info.get("return") or info
        who = (acc or {}).get("name") or (acc or {}).get("user_id") or (acc or {}).get("uid") or "account"
        print(f"logged in as {who}")
        return 0
    print(f"auth: unknown command: {cmd}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    import sys
    sys.exit(_cli())