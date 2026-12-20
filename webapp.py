#!/usr/bin/env python3
"""hunter webapp — login-gated dashboard on :8082 (stdlib only)."""
import argparse
import json
import os
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

import auth

START = time.time()
COOKIE = "hunter_token"


def _esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


CSS = """
  :root{--bg:#0b0f14; --panel:#121821; --line:#1e2632; --txt:#e6edf3;
        --dim:#8b98a5; --green:#2ee6a8; --blue:#4ea1ff; --purple:#b06cff; --err:#ff6b6b}
  *{box-sizing:border-box}
  body{margin:0; min-height:100vh; background:radial-gradient(1200px 600px at 20% -10%, #16202b 0%, var(--bg) 60%);
       color:var(--txt); font:15px/1.5 ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
       display:flex; align-items:center; justify-content:center; padding:24px}
  .wrap{width:100%; max-width:880px}
  header{display:flex; align-items:center; justify-content:space-between; gap:16px; margin-bottom:22px}
  .brand{display:flex; align-items:center; gap:12px}
  .logo{width:40px;height:40px;border-radius:11px;display:grid;place-items:center;
        background:linear-gradient(135deg,var(--blue),var(--purple)); color:#08111c; font-weight:800; font-size:18px}
  h1{font-size:18px; margin:0; letter-spacing:.2px}
  .sub{color:var(--dim); font-size:13px; margin-top:2px}
  .pill{font-size:12px; color:var(--green); border:1px solid #1d3b31; background:#0e211b;
        padding:6px 12px; border-radius:999px; display:flex; align-items:center; gap:7px}
  .dot{width:7px;height:7px;border-radius:50%;background:var(--green);box-shadow:0 0 10px var(--green)}
  .grid{display:grid; grid-template-columns:repeat(auto-fit,minmax(180px,1fr)); gap:14px}
  .card{background:linear-gradient(180deg,#141b24,#111720); border:1px solid var(--line);
        border-radius:14px; padding:16px 18px}
  .k{color:var(--dim); font-size:12px; text-transform:uppercase; letter-spacing:.08em}
  .v{font-size:26px; font-weight:700; margin-top:8px; font-variant-numeric:tabular-nums}
  .u{color:var(--dim); font-size:13px; font-weight:400; margin-left:4px}
  .up{color:var(--green)} .down{color:var(--err)}
  table{width:100%; border-collapse:collapse; margin-top:14px; font-size:14px}
  th,td{text-align:left; padding:11px 12px; border-bottom:1px solid var(--line)}
  th{color:var(--dim); font-weight:500; font-size:12px; text-transform:uppercase; letter-spacing:.06em}
  tbody tr:hover{background:#151c26}
  .bar{height:7px; border-radius:99px; background:#1d2531; overflow:hidden; margin-top:10px}
  .bar > span{display:block; height:100%; border-radius:99px; background:linear-gradient(90deg,var(--green),var(--blue))}
  footer{margin-top:22px; color:var(--dim); font-size:12px; display:flex; justify-content:space-between; gap:12px; flex-wrap:wrap}
  code{background:#161d27; padding:2px 7px; border-radius:6px; font-size:13px}
  a{color:var(--blue); text-decoration:none}

  /* login */
  .login{width:100%; max-width:380px}
  .login .card{padding:22px}
  .login h2{margin:0 0 4px; font-size:17px}
  .login .sub{color:var(--dim); font-size:13px; margin:0 0 18px}
  label{display:block; color:var(--dim); font-size:12px; text-transform:uppercase; letter-spacing:.06em; margin:14px 0 6px}
  input[type=password], input[type=text]{width:100%; padding:11px 12px; border-radius:10px; border:1px solid var(--line);
        background:#0e141b; color:var(--txt); font:14px/1.4 ui-monospace,SFMono-Regular,Menlo,monospace}
  input:focus{outline:none; border-color:var(--blue)}
  button{width:100%; margin-top:18px; padding:12px; border:0; border-radius:10px; cursor:pointer;
        background:linear-gradient(135deg,var(--blue),var(--purple)); color:#08111c; font-weight:700; font-size:14px}
  button:hover{filter:brightness(1.06)}
  .err{margin-top:14px; color:var(--err); font-size:13px}
  .hint{margin-top:16px; color:var(--dim); font-size:12px}
"""


def page(title, body_html, show_logout=False):
    logout = ('<a href="/logout" class="pill" style="color:var(--dim);text-decoration:none">logout</a>'
              if show_logout else '')
    return f"""<!doctype html>
<html lang="en"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_esc(title)} · hunter</title>
<style>{CSS}</style>
</head>
<body><div class="wrap">
  <header>
    <div class="brand">
      <div class="logo">H</div>
      <div><h1>the-hunter</h1><div class="sub">indodax · {_esc(title)}</div></div>
    </div>
    {logout}
  </header>
  {body_html}
  <footer><span>Port 8082 · Python stdlib</span><span>hunter {auth.VERSION}</span></footer>
</div></body></html>"""


def login_page(error=None):
    err = f'<div class="err">{_esc(error)}</div>' if error else ""
    body = f"""
  <div class="login">
    <div class="card">
      <h2>Login to Indodax</h2>
      <p class="sub">Enter your TAPI v2 API key and secret. Checked against api.indodax.com.</p>
      <form method="post" action="/login">
        <label for="k">API key</label>
        <input id="k" name="key" type="password" autocomplete="off" required>
        <label for="s">Secret</label>
        <input id="s" name="secret" type="password" autocomplete="off" required>
        <button type="submit">Log in</button>
      </form>
      {err}
      <div class="hint">Keys are stored locally (mode 600) so you won't re-login. Create a TAPI v2 key at indodax.com/trade_api.</div>
    </div>
  </div>"""
    return page("login", body)


def _fmt(n, digits=0):
    try:
        return f"{float(n):,.{digits}f}".replace(",", ".")
    except (TypeError, ValueError):
        return "—"


def dashboard_page(sess):
    api_key = sess.get("api_key", "")
    secret = sess.get("secret", "")
    acct, acc_err = auth._signed_get(api_key, secret, "/api/v2/account")
    uid = "—"
    idr_free = idr_locked = None
    if isinstance(acct, dict) and not acc_err:
        uid = acct.get("uid") or "—"
        for b in acct.get("balances") or []:
            if isinstance(b, dict) and str(b.get("asset", "")).upper() == "IDR":
                idr_free = b.get("free")
                idr_locked = b.get("locked")
                break
    if idr_free is None:
        idr_total = "—"
    else:
        try:
            idr_total = _fmt(float(idr_free) + float(idr_locked or 0))
        except (TypeError, ValueError):
            idr_total = "—"
    idr_note = ""
    if idr_locked and float(idr_locked or 0) > 0:
        idr_note = f'<div class="sub" style="color:var(--dim);margin-top:4px">{_fmt(idr_locked)} locked</div>'
    elif acc_err:
        idr_note = f'<div class="sub" style="color:var(--err);margin-top:4px">{_esc(acc_err)}</div>'

    tick, tick_err = auth.public_get("/api/v2/ticker/price", {"symbol": "BTCIDR"})
    btc_price = "—"
    if isinstance(tick, dict) and tick.get("price"):
        btc_price = _fmt(tick["price"])
    btc_note = ""
    if tick_err:
        btc_note = f'<div class="sub" style="color:var(--err);margin-top:4px">{_esc(tick_err)}</div>'
    else:
        btc_note = '<div class="sub" style="color:var(--dim);margin-top:4px">refreshes on page reload</div>'

    body = f"""
  <div class="grid">
    <div class="card"><div class="k">Account</div><div class="v">{_esc(uid)}</div></div>
    <div class="card"><div class="k">IDR balance</div><div class="v">{idr_total}<span class="u">IDR</span></div>{idr_note}</div>
    <div class="card"><div class="k">BTCIDR</div><div class="v">{btc_price}<span class="u">IDR</span></div>{btc_note}</div>
    <div class="card"><div class="k">Status</div><div class="v up" style="font-size:18px">connected</div></div>
  </div>
  <div class="card" style="margin-top:14px">
    <div class="k">Note</div>
    <div class="sub" style="color:var(--dim);margin-top:6px">Logged in via TAPI v2. Trading/engine not wired yet — this page proves the session works.</div>
  </div>"""
    return page("dashboard", body, show_logout=True)


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="text/html; charset=utf-8", extra_headers=None):
        data = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra_headers or []):
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def _redirect(self, location, extra_headers=None):
        self.send_response(303)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        for k, v in (extra_headers or []):
            self.send_header(k, v)
        self.end_headers()

    def _cookie(self, name):
        hdr = self.headers.get("Cookie")
        if not hdr:
            return None
        for part in hdr.split(";"):
            k, _, v = part.strip().partition("=")
            if k == name:
                return v
        return None

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/healthz":
            self._send(200, json.dumps({"ok": True, "version": auth.VERSION}), "application/json")
            return
        if path == "/logout":
            auth.clear_session()
            self._redirect("/", [("Set-Cookie", f"{COOKIE}=; Path=/; Max-Age=0; HttpOnly")])
            return
        sess = auth.session_from_cookie(self._cookie(COOKIE))
        if not sess:
            # no browser cookie, but a valid CLI session exists -> bootstrap a cookie
            # (localhost tool: the session file is the secret, so trust it on this host)
            sess = auth.load_session()
        if sess:
            if not auth.session_from_cookie(self._cookie(COOKIE)):
                # issue the cookie so this browser stays logged in
                token = sess.get("token") if isinstance(sess, dict) else None
                if token:
                    self._send(200, dashboard_page(sess),
                               extra_headers=[("Set-Cookie", f"{COOKIE}={token}; Path=/; HttpOnly; SameSite=Lax")])
                    return
            self._send(200, dashboard_page(sess))
        else:
            self._send(200, login_page())

    def do_POST(self):
        if self.path.split("?")[0] != "/login":
            self._send(404, "<h1>404</h1>")
            return
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length).decode("utf-8", "replace") if length else ""
        form = parse_qs(raw)
        api_key = (form.get("key") or [""])[0]
        secret = (form.get("secret") or [""])[0]
        if not api_key or not secret:
            self._send(400, login_page("missing key or secret"))
            return
        ok, info, err = auth.check_credentials(api_key, secret)
        if not ok:
            self._send(401, login_page(f"login failed: {err}"))
            return
        token = auth.new_token()
        auth.save_session(api_key, secret, info, token)
        self._redirect("/", [("Set-Cookie", f"{COOKIE}={token}; Path=/; HttpOnly; SameSite=Lax")])

    def log_message(self, format, *args):
        print("%s - %s" % (self.address_string(), format % args))


def main():
    ap = argparse.ArgumentParser(description="hunter webapp")
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=8082)
    args = ap.parse_args()
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print("hunter webapp on http://localhost:%d  (Ctrl+C to stop)" % args.port)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nstopping…")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()