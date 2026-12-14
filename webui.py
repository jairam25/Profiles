"""iggrab web — the local browser UI.

A tiny Flask app bound to 127.0.0.1 only. The terminal prints a
token-URL on startup; the browser stores the token as a cookie, so
foreign pages cannot drive the local server. One download runs at a
time (Instagram rate limits); a second request while one is running
gets a 409.
"""

from __future__ import annotations

import secrets
import threading
import webbrowser
from collections import deque
from pathlib import Path

from flask import Flask, jsonify, request, send_file
from werkzeug.exceptions import HTTPException

from .engine import Engine, _human

TOKEN = secrets.token_urlsafe(16)
_LOG_LINES = 200
_log: deque[str] = deque(maxlen=_LOG_LINES)
_state_lock = threading.Lock()
_state = {"running": False, "last": None}


def _log_line(msg: str) -> None:
    _log.append(msg)


def create_app(engine: Engine) -> Flask:
    app = Flask(__name__)
    app.static_folder = None

    # ------------------------------------------------------------- auth
    @app.before_request
    def _check_token():
        if request.path in ("/", "/index.html"):
            return None  # the landing page itself sets the cookie via token param
        sent = request.cookies.get("iggrab_token")
        if not request.args.get("token") and sent != TOKEN:
            return jsonify(error="unauthorized"), 401
        return None

    # ------------------------------------------------------------- pages
    @app.get("/")
    def index():
        if request.args.get("token") == TOKEN:
            resp = send_file(Path(__file__).parent / "webui.html")
            resp.set_cookie("iggrab_token", TOKEN, httponly=True, samesite="Lax")
            return resp
        return send_file(Path(__file__).parent / "webui.html")

    # ------------------------------------------------------------- APIs
    @app.get("/api/state")
    def state():
        return jsonify(running=_state["running"], last=_state["last"],
                       log=list(_log))

    @app.post("/api/login")
    def login():
        data = request.get_json(force=True)
        username = (data.get("username") or "").strip()
        password = data.get("password") or ""
        code = data.get("code") or ""
        if not username or not password:
            return jsonify(error="username and password required"), 400
        try:
            import instaloader
            from instaloader import BadCredentialsException, TwoFactorAuthRequiredException

            from . import session as session_mod
            if code:
                engine.loader.context.two_factor_login(code)
                session_mod.save_session(engine.loader, username)
                _log_line(f"2FA login ok as {username}")
                return jsonify(ok=True, username=username)
            engine.loader.context.login(user=username, passwd=password)
            session_mod.save_session(engine.loader, username)
            _log_line(f"logged in as {username}")
            return jsonify(ok=True, username=username)
        except TwoFactorAuthRequiredException:
            return jsonify(error="2fa_required"), 401
        except (BadCredentialsException, instaloader.ConnectionException) as err:
            _log_line(f"login failed: {err}")
            return jsonify(error=str(err)), 401
        except Exception as err:
            return jsonify(error=str(err)), 500

    @app.post("/api/logout")
    def logout():
        from . import session as session_mod
        session_mod.delete_session()
        return jsonify(ok=True)

    @app.get("/api/whoami")
    def whoami():
        from . import session as session_mod
        user = session_mod.load_session(engine.loader)
        return jsonify(username=user)

    @app.post("/api/download")
    def download():
        data = request.get_json(force=True)
        ref = (data.get("ref") or "").strip()
        skip = set(data.get("skip") or [])
        from . import urls as urls_mod
        from .engine import ALL_SECTIONS
        try:
            username = urls_mod.parse_profile_ref(ref)
        except urls_mod.NotAProfileLink as err:
            return jsonify(error=str(err)), 400
        with _state_lock:
            if _state["running"]:
                return jsonify(error="a download is already running"), 409
            _state["running"] = True

        def work():
            sections = tuple(s for s in ALL_SECTIONS if s not in skip)
            _log_line(f"start {username} — sections: {', '.join(sections)}")
            report = engine.download_profile(username, sections=sections)
            with _state_lock:
                _state["running"] = False
                _state["last"] = {
                    "username": report.username,
                    "error": report.error or "",
                    "total_files": report.total_files,
                    "total_size": report.total_size,
                    "human": _human(report.total_size),
                    "sections": [{"name": s.name, "files": s.files,
                                   "size": s.size, "human": s.human_size}
                                  for s in report.sections],
                }
            _log_line("done" if not report.error else f"error: {report.error}")

        threading.Thread(target=work, daemon=True).start()
        return jsonify(ok=True, username=username)

    # ---------------------------------------------------- file browsing
    @app.get("/api/tree")
    def tree():
        out_root = Path(engine.out_root)
        result = {}
        if out_root.exists():
            for child in sorted(out_root.iterdir()):
                if child.is_dir():
                    result[child.name] = {
                        "files": sum(1 for _ in child.rglob("*") if _.is_file()),
                        "size": sum(p.stat().st_size for p in child.rglob("*")
                                    if p.is_file()),
                    }
        return jsonify(profiles=result)

    # error → JSON (not HTML error pages)
    @app.errorhandler(HTTPException)
    def _json_errors(err):
        return jsonify(error=err.description), err.code

    return app


def serve(engine: Engine, host: str = "127.0.0.1", port: int = 8820,
          open_browser: bool = True) -> int:
    app = create_app(engine)
    url = f"http://{host}:{port}/?token={TOKEN}"
    print(f"iggrab web UI → {url}")
    print("The server binds to 127.0.0.1 only — nothing on your network can reach it.")
    if open_browser:
        webbrowser.open(url)
    app.run(host=host, port=port, debug=False)
    return 0
