"""Loopback-only transport for the bundled incident UI and its workspace."""

import errno
import json
import os
import sqlite3
import secrets
import tempfile
from contextlib import closing
from time import monotonic
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from lab_json import decode_json
from .store import Workspace, Conflict
from .recovery import Recovery
from .trail import Trail


STATIC = Path(__file__).with_name("static")
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".woff2": "font/woff2", ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml"}


def dashboard(iam, recovery, verification=False, trail=None):
    """Project saved state only. Never send training records or resource identifiers here."""
    def summary(state, mode, phase):
        return dict(mode=mode, phase=phase, attempt=state["attempt"],
                    edited=state["revision"] > 0,
                    recheck=bool(state.get("needsReview") or (state["history"] and not state["report"])),
                    score=state["report"]["score"] if state["report"] else None)

    mode = "aws" if "console" in iam else "verify" if verification else "local"
    env = iam.get("console") or iam.get("live") or {}
    return {
        **({"trail": dict(summary(trail, "local", "local"), seed=trail["seed"])} if trail else {}),
        "iam": dict(summary(iam, mode, env.get("phase", "idle")), seed=iam["seed"]),
        "s3": summary(recovery, recovery["mode"], recovery["env"]["phase"]),
    }


def make_server(workspace, port=0, *, aws=None, console=False, recovery_aws=None, demo=False):
    if demo and (aws or console or recovery_aws):
        raise ValueError("Demo practice is offline only.")
    # A fresh browser namespace keeps a reused loopback port from resuming a prior visit.
    demo_id = secrets.token_hex(12) if demo else None
    if recovery_aws:
        from .live import check_options
        check_options(*recovery_aws)
    if aws:
        from .live import check_options
        check_options(*aws)
    if not 0 <= port <= 65535:
        raise ValueError("Choose a port between 0 and 65535.")
    if not (STATIC / "index.html").is_file():
        raise ValueError("Build the incident UI with npm ci and npm run build in web/.")
    # Keep the page and its hashed assets from the same build for the server lifetime.
    # A contributor rebuilding the client must not break a learner's next navigation.
    files = {}
    for path in STATIC.rglob("*"):
        if path.is_file() and path.suffix in TYPES and path.resolve().is_relative_to(STATIC.resolve()):
            body = path.read_bytes()
            if demo_id and path == STATIC / "index.html":
                body = body.replace(b"<html ", f'<html data-demo="{demo_id}" '.encode(), 1)
            files["/" + path.relative_to(STATIC).as_posix()] = (body, TYPES[path.suffix])
    for route in ("/", "/iam-001", "/s3-003", "/trail-001"):
        files[route] = files["/index.html"]
    trail = Trail(workspace, demo=demo)
    recovery = Recovery(workspace, recovery_aws, demo=demo)
    fixed = None if demo else os.environ.get("CDL_CASE_SEED")
    seed = int(fixed) if fixed else None
    if console:
        if not aws:
            raise ValueError("Console mode requires a named AWS profile and region.")
        from .console import ConsoleWorkspace
        store = ConsoleWorkspace(workspace, aws, seed=seed)
    else:
        store = Workspace(workspace, seed=seed)
    # A port can be reused for unrelated workspaces. Scope browser recovery to
    # this persistent local workspace, without exposing a filesystem path.
    workspace_id = None
    if not (aws or recovery_aws):
        with closing(sqlite3.connect(store.db)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS browser_scope (id INTEGER PRIMARY KEY, token TEXT NOT NULL)")
            db.execute("INSERT OR IGNORE INTO browser_scope VALUES (1, ?)", (secrets.token_hex(16),))
            workspace_id = db.execute("SELECT token FROM browser_scope WHERE id=1").fetchone()[0]

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def respond(self, status, value, mime="application/json"):
            body = value if isinstance(value, bytes) else json.dumps(value).encode()
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            if workspace_id and self.path.startswith("/api/"):
                self.send_header("X-Lab-Workspace", workspace_id)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'; "
                             "base-uri 'none'; object-src 'none'; form-action 'none'")
            self.end_headers()
            self.wfile.write(body)

        @property
        def host(self):
            return f"127.0.0.1:{self.server.server_port}"

        def do_GET(self):
            if self.headers.get("Host") != self.host:
                return self.respond(403, {"error": "Use the printed local address."})
            if self.path in files:
                return self.respond(200, *files[self.path])
            if self.path == "/api/trail":
                try:
                    return self.respond(200, trail.view(trail.state()))
                except (sqlite3.Error, OSError, ValueError, KeyError):
                    return self.respond(503, {"error": "Could not read the audit workspace."})
            if self.path == "/api/dashboard":
                try:
                    return self.respond(200, dashboard(store.state(), recovery.view(), bool(aws), trail.state()))
                except (sqlite3.Error, OSError, ValueError, KeyError):
                    return self.respond(503, {"error": "Could not read the saved attempts."})
            if self.path == "/api/recovery":
                return self.respond(200, recovery.view())
            if self.path == "/api/incident":
                state = store.state()
                case = dict(store.case_for(state["seed"]))
                case.pop("policyIds", None)
                return self.respond(200, {"case": case, "state": state,
                                          "awsRegion": aws[1] if aws else None})
            self.respond(404, {"error": "Unknown page."})

        def do_POST(self):
            if self.headers.get("Host") != self.host or self.headers.get("Origin") != "http://" + self.host:
                return self.respond(403, {"error": "Use the local incident page."})
            if self.path not in ("/api/trail", "/api/recovery", "/api/save", "/api/validate", "/api/restart", "/api/live", "/api/console", "/api/preflight", "/api/desk"):
                return self.respond(404, {"error": "Unknown action."})
            if self.headers.get_content_type() != "application/json":
                return self.respond(415, {"error": "Send a JSON object."})
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 32768:
                    # Drain a bounded overrun before closing to avoid a TCP reset masking the 413 on Windows.
                    if 32768 < size <= 65536:
                        self.connection.settimeout(2)
                        try:
                            self.rfile.read(size)
                        except OSError:
                            pass
                    return self.respond(413, {"error": "The incident draft has an invalid size."})
                # Consume the bounded body before rejecting a disabled endpoint on Windows.
                body = self.rfile.read(size)
                scope = self.headers.get("X-Lab-Workspace")
                if scope is not None and scope != workspace_id:
                    raise Conflict("This server opened a different workspace. Reopen the original workspace.")
                if self.path in ("/api/console", "/api/preflight", "/api/desk") and not console:
                    return self.respond(403, {"error": "Console practice is disabled."})
                if self.path == "/api/live" and (not aws or console):
                    return self.respond(403, {"error": "AWS verification is disabled."})
                data = decode_json(body, "incident draft")
                if self.path == "/api/trail":
                    return self.respond(200, trail.action(data))
                if self.path == "/api/recovery":
                    return self.respond(200, recovery.action(data))
                if self.path == "/api/desk":
                    return self.respond(200, store.desk_links(data))
                if self.path == "/api/preflight":
                    return self.respond(200, store.preflight())
                if self.path == "/api/console":
                    return self.respond(202, store.start(data))
                if self.path == "/api/live":
                    from .live import start
                    return self.respond(202, start(store, aws, data))
                self.respond(200, store.update(self.path[5:], data))
            except Conflict as exc:
                self.respond(409, {"error": str(exc)})
            except ValueError as exc:
                self.respond(400, {"error": str(exc)})
            except (OSError, sqlite3.Error):
                self.respond(500, {"error": "Workspace unavailable. Check directory permissions and retry."})

    class Server(ThreadingHTTPServer):
        next_check = 0

        def service_actions(self):
            if console and monotonic() >= self.next_check:
                self.next_check = monotonic() + 5
                try:
                    store.expire()
                except (Conflict, sqlite3.OperationalError):
                    pass  # Retry after an in-flight grade or timer change.

    try:
        server = Server(("127.0.0.1", port), Handler)
    except OSError as exc:
        if port and (exc.errno in (errno.EADDRINUSE, errno.EACCES) or getattr(exc, "winerror", None) == 10013):
            raise ValueError(f"Port {port} is busy or unavailable. Choose another port or omit --port "
                             "to let BlueDamLab select one.") from exc
        raise
    server.store = store
    return server


def serve_demo(port=0):
    with tempfile.TemporaryDirectory(prefix="bluedamlab-demo-") as temp:
        return serve(Path(temp), port, demo=True)


def serve(workspace, port=0, *, aws=None, console=False, recovery=False, recovery_aws=None, iam=False,
          demo=False, audit=False):
    try:
        server = make_server(workspace, port, aws=aws, console=console, recovery_aws=recovery_aws, demo=demo)
    except (sqlite3.Error, FileExistsError, NotADirectoryError, PermissionError) as exc:
        if demo:
            raise ValueError("Cannot open the temporary demo. Check that the temporary folder is writable.") from exc
        if aws or recovery_aws:
            raise ValueError("Cannot open the training workspace. Preserve .lab and restore access to the "
                             "original folder before resuming or cleaning up AWS resources.") from exc
        raise ValueError("Cannot open the practice workspace. Keep the existing .lab folder and check "
                         "directory permissions. To start separately, choose a new writable folder with "
                         "python lab.py --workspace ../practice-two web.") from exc
    with server:
        route = "trail-001" if audit else "s3-003" if recovery else "iam-001" if iam or aws else ""
        print(f"Open http://127.0.0.1:{server.server_port}/{route}", flush=True)
        if demo:
            print("BlueDamLab | Offline demo. Choose S3-003. Download reports before stopping. "
                  "Ctrl+C discards the temporary workspace.", flush=True)
        elif recovery_aws:
            print("S3-003 | AWS console practice. End the bucket before exiting.", flush=True)
        elif console:
            print(f"IAM-001 | AWS console practice | {aws[1]} | End the lab in the UI to delete the stack.", flush=True)
        elif aws:
            print(f"IAM-001 | Optional billable AWS checks | {aws[1]}", flush=True)
        else:
            print("BlueDamLab | Local practice. No AWS account required.", flush=True)
        print("Press Ctrl+C to stop.", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            if console:
                env = server.store.state()["console"]
                if env["phase"] not in ("idle", "deleted"):
                    print(f"Reopen this workspace to end {env['stack']} in {env['region']}.", flush=True)
    return 0
