"""Loopback-only transport for the bundled incident UI and its workspace."""

import errno
import json
import os
import re
import sqlite3
import secrets
import tempfile
from contextlib import closing
from time import monotonic
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from lab_json import decode_json
from .demo_reports import MAX_BYTES as DEMO_LIMIT
from .history import review_history
from .review import pair_review, review_download
from .store import READ_ERRORS, Workspace, Conflict, UnreadableAttempt
from .recovery import Recovery
from .trail import Trail


STATIC = Path(__file__).with_name("static")
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".woff2": "font/woff2", ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml"}


def ui_assets(html):
    """Paths referenced by the bundled page, without consulting the filesystem."""
    return [path.decode("ascii") for path in re.findall(rb'(?:href|src)="(/[\w./-]+)"', html)]


def ui_fonts(css):
    return [path.decode("ascii") for path in re.findall(rb'url\(["\x27]?(/[\w./-]+\.woff2)', css)]


def validate_ui(files):
    def contents(path):
        body = files.get(path, (b"",))[0]
        if not body:
            raise ValueError(f"Missing or empty interface file {path}. Extract a complete source ZIP into "
                             "a new folder. For development, run npm ci and npm run build in web/.")
        return body

    assets = ui_assets(contents("/index.html"))
    if not any(path.endswith(".js") for path in assets):
        raise ValueError("No application script in /index.html. Extract a complete source ZIP into a new folder.")
    # A missing font or icon should not prevent access to saved practice.
    # The presenter check requests those optional assets over loopback too.
    for path in assets:
        if path.endswith((".js", ".css")):
            contents(path)


def ui_snapshot():
    """Read a complete page and its assets before opening the workspace."""
    def read_once():
        files = {}
        root = STATIC.resolve()
        for path in STATIC.rglob("*"):
            if path.is_file() and path.suffix in TYPES and path.resolve().is_relative_to(root):
                files["/" + path.relative_to(STATIC).as_posix()] = (path.read_bytes(), TYPES[path.suffix])
        validate_ui(files)
        return files

    try:
        return read_once()
    except (FileNotFoundError, ValueError):
        # The local build can publish a new index between reading the page
        # and its assets. Re-read once, then report a genuinely broken build.
        return read_once()


def decode_download(raw, label):
    # Keep the original JSON text so duplicate keys are caught by the same
    # decoder as the CLI. Never store reports or open paths from the browser.
    if not isinstance(raw, str) or len(raw) > 262144 or len(raw.encode("utf-8")) > 262144:
        raise ValueError(f"Choose a {label} report up to 256 KiB or review larger files in the CLI.")
    try:
        return decode_json(raw, label)
    except ValueError as exc:
        raise ValueError(f"Invalid JSON in the {label} report. Choose a complete, unedited download.") from exc


def compare_downloads(data):
    if not isinstance(data, dict) or set(data) != {"baseline", "current"}:
        raise ValueError("Choose two downloaded JSON reports.")
    return pair_review(decode_download(data["baseline"], "baseline"), decode_download(data["current"], "current"))


def dashboard(iam, recovery, verification=False, trail=None, *, allow_partial=False):
    """Project saved state only. Never send training records or resource identifiers here."""
    states = {"iam": iam, "s3": recovery}
    if trail is not None:
        states["trail"] = trail
    cards = {}
    for name, source in states.items():
        try:
            state = source() if callable(source) else source
            cards[name] = _progress(name, state, verification)
        except READ_ERRORS:
            # Never hide uncertain cleanup status on AWS-enabled servers.
            if not allow_partial:
                raise
            cards[name] = None
    return cards


def _progress(name, state, verification):
    mode = phase = "local"
    if name == "iam":
        mode = "aws" if "console" in state else "verify" if verification else "local"
        env = state.get("console") or state.get("live") or {}
        phase = env.get("phase", "idle")
    if name == "s3":
        mode, phase = state["mode"], state["env"]["phase"]
    summary = dict(mode=mode, phase=phase, attempt=state["attempt"], edited=state["revision"] > 0,
                   recheck=bool(state.get("needsReview") or (state["history"] and not state["report"])),
                   score=state["report"]["score"] if state["report"] else None)
    if mode == "local":
        summary["revision"] = state["revision"]
        if name == "iam" and state.get("live"):
            # The local reader cannot reproduce an AWS verification.
            summary.update(previousVerification=True, score=None, recheck=False)
    if name != "s3":
        summary["seed"] = state["seed"]
    return summary


def make_server(workspace, port=0, *, aws=None, console=False, recovery_aws=None, demo=False,
                reopened=None, worksheet=False):
    if worksheet and (not demo or reopened):
        raise ValueError("A worksheet needs its own offline demo.")
    from_zip = isinstance(reopened, tuple)
    if reopened is not None:
        cases = reopened if from_zip else (reopened,)
        if (not demo or not cases or any(case not in ("s3-003", "iam-001", "trail-001") for case in cases)
                or len(cases) != len(set(cases))):
            raise ValueError("A reopened incident belongs to an offline demo.")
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
    # Keep the page and its hashed assets from the same build for the server lifetime.
    # A contributor rebuilding the client must not break a learner's next navigation.
    files = ui_snapshot()
    if demo_id:
        body, mime = files["/index.html"]
        origin = ""
        if reopened:
            origin = f' data-reopened="{" ".join(cases)}"'
            if from_zip:
                origin += ' data-bundle="true"'
        if worksheet:
            origin = ' data-worksheet="true"'
        body = body.replace(b"<html ", f'<html data-demo="{demo_id}"{origin} '.encode(), 1)
        files["/index.html"] = (body, mime)
    for route in ("/", "/iam-001", "/s3-003", "/trail-001"):
        files[route] = files["/index.html"]
    examples = {}
    if worksheet:
        from .worksheet import prepare_worksheet
        examples = prepare_worksheet(workspace)
        files["/handout"] = files["/index.html"]
        # The two visible history rows may be later repairs if a check is
        # unreadable. Identify B by the revision actually graded at startup.
        for scenario, example in examples.items():
            page, mime = files["/" + scenario]
            revision = example["card"]["current"]
            marker = f'<html data-worksheet-revision="{revision}" '.encode()
            files["/" + scenario] = (page.replace(b"<html ", marker, 1), mime)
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
        store = Workspace(workspace, seed=seed, demo=demo)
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
                if demo_id:
                    self.send_header("X-Lab-Demo", demo_id)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'; "
                             "base-uri 'none'; object-src 'none'; form-action 'none'")
            try:
                self.end_headers()
                self.wfile.write(body)
            except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
                # A tab can leave after a save or grade has committed. A second
                # response cannot reach it and would misreport a workspace error.
                self.close_connection = True

        @property
        def host(self):
            return f"127.0.0.1:{self.server.server_port}"

        def do_GET(self):
            if self.headers.get("Host") != self.host:
                return self.respond(403, {"error": "Use the printed local address."})
            if self.path in files:
                return self.respond(200, *files[self.path])
            try:
                if self.path == "/api/handout" and examples:
                    # Capture only original, verified examples. Never read the
                    # learner's subsequent edits or the current attempt here.
                    result = examples
                elif self.path == "/api/progress" and workspace_id and not demo:
                    if self.headers.get("X-Lab-Workspace") != workspace_id:
                        return self.respond(409, {"error": "Open the original local workspace."})
                    from .catalog import progress_download
                    result = progress_download(workspace)
                elif self.path == "/api/dashboard":
                    result = dashboard(store.state, recovery.view, bool(aws), trail.state,
                                       allow_partial=bool(workspace_id))
                elif self.path == "/api/trail":
                    result = trail.view(trail.state())
                elif self.path == "/api/recovery":
                    result = recovery.view()
                elif self.path == "/api/incident":
                    state = store.state()
                    case = dict(store.case_for(state["seed"]))
                    case.pop("policyIds", None)
                    result = {"case": case, "state": state, "awsRegion": aws[1] if aws else None}
                else:
                    result = None
            except READ_ERRORS:
                return self.respond(503, {"error": "Could not read the saved attempt. Keep the original workspace."})
            if result is None:
                return self.respond(404, {"error": "Unknown page."})
            self.respond(200, result)

        def do_POST(self):
            if self.headers.get("Host") != self.host or self.headers.get("Origin") != "http://" + self.host:
                return self.respond(403, {"error": "Use the local incident page."})
            if self.path not in ("/api/compare", "/api/review", "/api/history", "/api/demo-reports",
                                 "/api/trail", "/api/recovery", "/api/save", "/api/validate", "/api/restart", "/api/live", "/api/console", "/api/preflight", "/api/desk"):
                return self.respond(404, {"error": "Unknown action."})
            bundle = self.path == "/api/review" and self.headers.get_content_type() == "application/zip"
            if not bundle and self.headers.get_content_type() != "application/json":
                return self.respond(415, {"error": "Send a JSON object."})
            try:
                size = int(self.headers.get("Content-Length", "0"))
                reviewing = self.path in ("/api/compare", "/api/review")
                limit = DEMO_LIMIT if bundle else (1048576 if reviewing else 32768)
                if not 0 < size <= limit:
                    # Drain a bounded overrun before closing to avoid a TCP reset masking the 413 on Windows.
                    if limit < size <= 2 * limit:
                        self.connection.settimeout(2)
                        try:
                            self.rfile.read(size)
                        except OSError:
                            pass
                    message = ("Choose an original demo ZIP up to 8 MiB." if bundle
                               else "Choose smaller JSON reports or use the CLI." if reviewing
                               else "The incident draft has an invalid size.")
                    return self.respond(413, {"error": message})
                # Consume the bounded body before rejecting a disabled endpoint on Windows.
                body = self.rfile.read(size)
                scope = self.headers.get("X-Lab-Workspace")
                if scope is not None and scope != workspace_id:
                    raise Conflict("This server opened a different workspace. Reopen the original workspace.")
                if self.path in ("/api/console", "/api/preflight", "/api/desk") and not console:
                    return self.respond(403, {"error": "Console practice is disabled."})
                if self.path == "/api/live" and (not aws or console):
                    return self.respond(403, {"error": "AWS verification is disabled."})
                if self.path == "/api/demo-reports":
                    if not demo or not workspace_id or not scope:
                        return self.respond(403, {"error": "Open a temporary demo to download demo reports."})
                    from .demo_reports import demo_reports
                    stores = {"iam-001": store, "s3-003": recovery, "trail-001": trail}
                    archive = demo_reports(stores, decode_json(body, "demo attempts"))
                    return self.respond(200, archive, "application/zip")
                if self.path == "/api/history":
                    if not workspace_id or not scope:
                        return self.respond(403, {"error": "Check history is available only in the current local workspace."})
                    stores = {"iam-001": store, "s3-003": recovery, "trail-001": trail}
                    selection = decode_json(body, "check selection")
                    result = review_history(stores, selection, allow_earlier=not demo)
                    if examples and result.get("attempt") == 1 and "checks" in result:
                        card = examples[result["scenario"]]["card"]
                        available = {item["revision"]: item["score"] for item in result["checks"]}
                        if all(available.get(card[key]) == card["score"] for key in ("baseline", "current")):
                            result["worksheet"] = card
                    return self.respond(200, result)
                if self.path == "/api/review":
                    if not workspace_id or not scope:
                        return self.respond(403, {"error": "Review a report from a local practice dashboard."})
                    if bundle:
                        from .demo_review import review_bundle
                        return self.respond(200, review_bundle(body, comparisons=True))
                    item = decode_json(body, "download")
                    if not isinstance(item, dict) or set(item) != {"report"}:
                        raise ValueError("Choose one downloaded JSON report.")
                    return self.respond(200, review_download(decode_download(item["report"], "saved")))
                if self.path == "/api/compare":
                    return self.respond(200, compare_downloads(decode_json(body, "report pair")))
                data = decode_json(body, "incident draft")
                repeat = isinstance(data, dict) and "sameShift" in data
                if repeat:
                    if not workspace_id or not scope:
                        return self.respond(403, {"error": "Repeat a shift in the current local workspace."})
                    restarting = self.path == "/api/restart" or (
                        self.path in ("/api/trail", "/api/recovery") and data.get("action") == "restart")
                    if data.pop("sameShift") is not True or not restarting:
                        raise ValueError("Choose Repeat this shift when starting a new attempt.")
                if self.path == "/api/trail":
                    return self.respond(200, trail.action(data, same_shift=repeat))
                if self.path == "/api/recovery":
                    return self.respond(200, recovery.action(data, same_shift=repeat))
                if self.path == "/api/desk":
                    return self.respond(200, store.desk_links(data))
                if self.path == "/api/preflight":
                    return self.respond(200, store.preflight())
                if self.path == "/api/console":
                    return self.respond(202, store.start(data))
                if self.path == "/api/live":
                    from .live import start
                    return self.respond(202, start(store, aws, data))
                self.respond(200, store.update(self.path[5:], data, same_shift=repeat))
            except Conflict as exc:
                self.respond(409, {"error": str(exc)})
            except UnreadableAttempt as exc:
                self.respond(503, {"error": str(exc)})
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


def serve_demo(port=0, *, report=None, worksheet=False):
    with tempfile.TemporaryDirectory(prefix="bluedamlab-demo-") as temp:
        reopened = None
        if report is not None:
            from .reopen import open_snapshot
            try:
                reopened = open_snapshot(Path(temp), report)
            except sqlite3.Error as exc:
                raise ValueError("Cannot prepare a fresh demo. Check that the temporary folder is writable.") from exc
        return serve(Path(temp), port, demo=True, reopened=reopened, worksheet=worksheet)


def serve(workspace, port=0, *, aws=None, console=False, recovery=False, recovery_aws=None, iam=False,
          demo=False, audit=False, reopened=None, worksheet=False):
    try:
        server = make_server(workspace, port, aws=aws, console=console, recovery_aws=recovery_aws,
                             demo=demo, reopened=reopened, worksheet=worksheet)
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
        from_zip = isinstance(reopened, tuple)
        entry = route if from_zip else reopened or route
        print(f"Open http://127.0.0.1:{server.server_port}/{entry}", flush=True)
        if from_zip:
            cases = ", ".join(case.upper() for case in reopened)
            print(f"BlueDamLab | Reopened from ZIP | {cases}. Each starts at its latest verified check. "
                  "Download new reports before stopping. Ctrl+C discards the temporary workspace.", flush=True)
        elif reopened:
            print(f"BlueDamLab | {reopened.upper()} reopened from a local report. One check in a fresh demo. "
                  "Download new reports before stopping. Ctrl+C discards the temporary workspace.", flush=True)
        elif worksheet:
            print("BlueDamLab | Offline worksheet. Compare two repairs, then improve the second one. "
                  "Download new reports before stopping. Ctrl+C discards the temporary workspace.", flush=True)
        elif demo:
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
