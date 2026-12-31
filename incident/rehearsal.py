"""Rehearse the published walkthroughs against a disposable loopback server."""

from contextlib import closing, contextmanager
from http.client import HTTPConnection, HTTPException
from io import BytesIO
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from threading import Thread
from zipfile import BadZipFile, ZipFile

from .demo_review import review_bundle
from .reopen import open_snapshot
from .server import make_server, ui_assets, ui_fonts


def require(ok, message):
    if not ok:
        raise ValueError("Demo check failed. " + message)


def request_demo(port):
    host = f"127.0.0.1:{port}"
    workspace = None

    def request(path, data=None):
        nonlocal workspace
        headers = {"Origin": "http://" + host}
        if data is not None:
            require(workspace, "The local workspace was not identified.")
            headers.update({"Content-Type": "application/json", "X-Lab-Workspace": workspace})
        with closing(HTTPConnection("127.0.0.1", port, timeout=10)) as connection:
            if data is None:
                connection.request("GET", path)
            else:
                connection.request("POST", path, json.dumps(data), headers)
            response = connection.getresponse()
            body = response.read()
            require(response.status == 200 and body, f"Could not load {path} (HTTP {response.status}). "
                    "Check the extracted files and try again.")
            if not path.startswith("/api/"):
                return body
            token = response.getheader("X-Lab-Workspace")
            require(token and (workspace is None or token == workspace), "The local workspace changed.")
            workspace = token
            if path == "/api/demo-reports":
                require(response.getheader("Content-Type") == "application/zip", "Expected a ZIP of demo reports.")
                return body
            return json.loads(body)

    return request


def check_ui(request):
    home = request("/")
    require(b"data-demo=" in home, "Expected the temporary demo page.")
    for route in ("/iam-001", "/s3-003", "/trail-001", "/kms-001"):
        require(request(route) == home, f"Unexpected page for {route}.")
    assets = ui_assets(home)
    for suffix in (".js", ".css", ".svg"):
        require(any(name.endswith(suffix) for name in assets), "Incomplete page. Extract a fresh copy.")
    for name in assets:
        body = request(name)
        if name.endswith(".css"):
            for font in ui_fonts(body):
                request(font)
    cards = request("/api/dashboard")
    require(set(cards) == {"iam", "s3", "trail", "kms"} and
            all(c["mode"] == "local" and c["score"] is None and not c["edited"] for c in cards.values()),
            "Expected four blank local incidents.")
    print("[PASS] Local pages, bundled assets and four fresh incidents")


def check_pair(request, scenario, before, after, scores):
    downloads = {}
    for label, view in (("baseline", before), ("current", after)):
        record = dict(view, scenario=scenario, mode="local")
        if scenario == "s3-003":
            record["schema"] = "bluedamlab.s3.v1"
        if scenario == "trail-001":
            record["schema"] = "bluedamlab.trail.v2"
        if scenario == "kms-001":
            record["schema"] = "bluedamlab.kms.v1"
        downloads[label] = json.dumps(record)
    replay = request("/api/review", dict(report=downloads["current"]))
    require(replay["status"] == "reviewed" and replay["comparison"]["matches"]
            and replay["score"] == sum(row["points"] for row in replay["checks"]) == scores[1],
            f"{scenario.upper()} single report did not reproduce the local checks.")
    result = request("/api/compare", downloads)
    require(result["status"] == "verified" and (result["before"], result["after"]) == scores,
            f"{scenario.upper()} replay did not match the walkthrough.")
    field = {"iam-001": "Policies for Release operator", "s3-003": "Removed versions",
             "trail-001": "Object ARN starts with", "kms-001": "Recovery match"}[scenario]
    require([edit["name"] for edit in result.get("edits", [])] == [field],
            f"{scenario.upper()} did not identify the submitted change.")
    selection = dict(scenario=scenario, attempt=after["attempt"])
    history = request("/api/history", selection)
    expected = [(view["revision"], view["report"]["score"]) for view in (after, before)]
    require(history["skipped"] == 0 and
            [(row["revision"], row["score"]) for row in history["checks"][:2]] == expected,
            f"{scenario.upper()} did not list both saved checks.")
    latest, previous = history["checks"][:2]
    explained = request("/api/history", dict(selection, explain=latest["revision"]))
    identity = explained.pop("saved")
    require(identity == dict(attempt=after["attempt"], revision=latest["revision"], checked=latest["checked"])
            and explained == replay, f"{scenario.upper()} history and report explanations disagree.")
    saved = request("/api/history", dict(selection, baseline=before["revision"], current=after["revision"],
                                         listed=[previous, latest]))
    require(saved == result, f"{scenario.upper()} history and downloaded reports disagree.")
    return result


def check_s3(request):
    view = request("/api/recovery")

    def act(action, value=""):
        nonlocal view
        view = request("/api/recovery", dict(action=action, value=value, attempt=view["attempt"],
                                             revision=view["revision"]))
        return view

    act("cite", "EV-004")
    act("choose", "r01")
    initial = act("grade")
    act("copy", "local-r03")
    wrong = act("grade")
    act("copy", "local-r01")
    repaired = act("grade")
    act("remove", "local-r03")
    loss = act("grade")
    result = check_pair(request, "s3-003", repaired, loss, (100, 80))
    require(initial["report"]["score"] == 50 and wrong["report"]["score"] == 60 and
            result["dispatch"] == [True, True] and result["onlyInBaseline"] == ["local-r03"],
            "S3-003 did not distinguish dispatch from original version preservation.")
    positions = {"s3-003": [1, loss["revision"]], "iam-001": [1, 0], "trail-001": [1, 0], "kms-001": [1, 0]}
    bundle = review_bundle(request("/api/demo-reports", positions), comparisons=True)
    require(bundle["status"] == "verified" and bundle["total"] == 4 and not bundle["passed"],
            "The first demo ZIP should include all four recovery checks.")
    recovery = bundle["incidents"][0]
    require(recovery["lastChange"] == result and recovery["comparison"]["before"] == 50
            and recovery["comparison"]["after"] == 80,
            "The demo ZIP should show the final 20-point loss separately from the overall gain.")
    print("[PASS] S3-003    50 -> 60 -> 100 -> 80   Dispatch works after an original is lost")


def check_iam(request):
    first = request("/api/incident")["state"]
    draft = dict(first["draft"], event="EV-004", sources=["shift-handover", "access-desk"],
                 citations=["CM-02", "CM-03"], guardrail="matrix")
    draft["policy"]["policies"]["shift-handover"] = ["view-status"]
    partial = request("/api/validate", dict(attempt=1, revision=0, draft=draft))
    draft["policy"]["assignments"]["release-operator"].remove("access-desk")
    repaired = request("/api/validate", dict(attempt=1, revision=partial["revision"], draft=draft))
    result = check_pair(request, "iam-001", partial, repaired, (80, 100))
    require(len(result["access"]) == 1 and result["access"][0]["after"] == "deny",
            "IAM-001 did not remove the remaining permission.")
    print("[PASS] IAM-001   80 -> 100               One remaining grant removed")


def check_trail(request):
    first = request("/api/trail")
    draft = dict(first["draft"], event="EV-103", cause="read", read=True, prefix=first["target"][:-1])
    wide = request("/api/trail", dict(action="grade", attempt=1, revision=0, draft=draft))
    draft["prefix"] = first["target"]
    repaired = request("/api/trail", dict(action="grade", attempt=1, revision=wide["revision"], draft=draft))
    result = check_pair(request, "trail-001", wide, repaired, (70, 100))
    require(result["batches"] == [1, 2] and result["coverage"] == [
        dict(actor="Archivist", operation="GetObject", before="overcollected", after="excluded")],
        "TRAIL-001 did not exclude the archive on the second check.")
    print("[PASS] TRAIL-001 70 -> 100               Archive excluded in the next batch")


def check_kms(request):
    first = request("/api/kms")
    draft = dict(first["draft"], event="KR-103", grant="legacy", legacy=False, kind=True, match="equals")
    strict = request("/api/kms", dict(action="grade", attempt=1, revision=0, draft=draft))
    draft["match"] = "subset"
    repaired = request("/api/kms", dict(action="grade", attempt=1, revision=strict["revision"], draft=draft))
    result = check_pair(request, "kms-001", strict, repaired, (85, 100))
    require(result["batches"] == [1, 2] and result["keyUsage"] == [
        dict(label="Incremental restore", expected="Opened", before="Denied", after="Opened",
             previousGrants=[], currentGrants=["Recovery"])],
        "KMS-001 did not reopen just the incremental backup.")
    print("[PASS] KMS-001   85 -> 100               Incremental restore works and the manifest stays closed")


def starting_points(request):
    iam = request("/api/incident")
    s3 = request("/api/recovery")
    audit = request("/api/trail")
    key = request("/api/kms")
    return (iam["case"], iam["state"]["draft"],
            s3["receipt"], s3["objects"], s3["events"], s3["replay"],
            audit["baseline"], audit["target"], audit["draft"],
            key["baseline"], key["alias"], key["draft"])


def repeat_shifts(request, expected):
    """Check a second visitor can start from the same evidence without prior answers."""
    for path, options in (("incident", {}), ("recovery", {"action": "restart", "value": "confirm"}),
                          ("trail", {"action": "restart", "draft": None}),
                          ("kms", {"action": "restart", "draft": None})):
        saved = request("/api/" + path)
        if path == "incident":
            saved = saved["state"]
        payload = dict(options, attempt=saved["attempt"], revision=saved["revision"], sameShift=True)
        fresh = request("/api/restart" if path == "incident" else "/api/" + path, payload)
        require(fresh["attempt"] == 2 and fresh["revision"] == 0 and fresh["report"] is None
                and not fresh["history"], "A repeated shift carried over an earlier grade.")
    require(starting_points(request) == expected, "A repeated shift changed the starting evidence or answers.")


@contextmanager
def rehearsal_server(root, port, *, worksheet=False, reopened=None):
    """Serve one isolated rehearsal at a time, including on a fixed presentation port."""
    with make_server(root, port, demo=True, worksheet=worksheet, reopened=reopened) as server:
        worker = Thread(target=server.serve_forever, args=(0.05,), daemon=True)
        worker.start()
        try:
            yield request_demo(server.server_port)
        finally:
            server.shutdown()
            worker.join()


def check_demo_reports(request, handout):
    """Replay the downloaded files without extracting them or trusting the ZIP names."""
    positions = {case: [1, example["card"]["current"]] for case, example in handout.items()}
    raw = request("/api/demo-reports", positions)
    message = "The demo ZIP is incomplete. Check all eight worksheet reports."
    try:
        with ZipFile(BytesIO(raw)) as archive:
            require(len(archive.namelist()) == 9, message)
            guide = archive.read("BlueDamLab-demo-guide.txt").decode("utf-8")
            for scenario, example in handout.items():
                card = example["card"]
                files = {}
                for key in ("baseline", "current"):
                    name = f'{scenario}-local-replay-a1-r{card[key]}-score{card["score"]}.json'
                    require(name in guide, message)
                    files[key] = archive.read(name).decode("utf-8")
                require(request("/api/compare", files) == example["pair"],
                        f"{scenario.upper()} reports in the demo ZIP disagree with the worksheet.")
        summary = review_bundle(raw)
        require(summary["status"] == "verified" and summary["total"] == 8 and not summary["passed"],
                "The demo ZIP should contain eight reproducible grades with work left to do.")
    except (BadZipFile, KeyError, UnicodeError) as exc:
        raise ValueError("Demo check failed. " + message) from exc
    return raw


def check_worksheet(request):
    """Verify what a browser receives for the paper handout and interactive examples."""
    page = request("/handout")
    require(b'data-worksheet="true"' in page and page == request("/"),
            "Could not load the worksheet handout.")
    handout = request("/api/handout")
    scores = {"s3-003": 60, "iam-001": 80, "trail-001": 50, "kms-001": 85}
    require(set(handout) == set(scores), "Expected four worksheet examples.")
    pairs = {}
    for scenario, score in scores.items():
        selection = dict(scenario=scenario, attempt=1)
        history = request("/api/history", selection)
        card = history.get("worksheet")
        require(card and not history["skipped"] and [row["score"] for row in history["checks"]] == [score, score],
                f"{scenario.upper()} worksheet grades are unavailable.")
        marker = f'data-worksheet-revision="{card["current"]}"'.encode()
        require(marker in request("/" + scenario), f"{scenario.upper()} worksheet cannot identify repair B.")
        pair = request("/api/history", dict(selection, baseline=card["baseline"], current=card["current"]))
        require(pair["status"] == "verified" and handout[scenario] == dict(pair=pair, card=card),
                f"{scenario.upper()} handout and worksheet checks disagree.")
        pairs[scenario] = pair
    require([item["differences"] for item in pairs["s3-003"]["registers"]] == [["dock"], ["dock", "seal"]],
            "The worksheet register copies no longer differ as printed.")
    iam = pairs["iam-001"]
    require(not iam["access"] and {c["role"]: c["required"] for c in iam["retained"]} ==
            {"release-operator": "deny", "access-owner": "allow"} and
            all(c["after"] == ["access-desk"] for c in iam["retained"]),
            "The worksheet no longer has one remaining grant for both roles.")
    require(pairs["trail-001"]["coverage"] == [
        dict(actor="Intake", operation="PutObject", before="recorded", after="missing"),
        dict(actor="Reviewer", operation="PutObject", before="missing", after="recorded")],
        "The worksheet no longer shifts the audit gap between the two writes.")
    usage = pairs["kms-001"]["keyUsage"]
    require([(r["label"], r["before"], r["after"]) for r in usage] ==
            [("Incremental restore", "Opened", "Denied"), ("Other record type", "Opened", "Denied")],
            "The worksheet no longer trades manifest access for a failed incremental restore.")
    return check_demo_reports(request, handout)


def check_resumed_demo(request):
    """Continue the latest worksheet submissions, then verify the new download."""
    home = request("/")
    require(b'data-bundle="true"' in home and b'data-reopened="s3-003 iam-001 trail-001 kms-001"' in home
            and b"data-worksheet=" not in home, "The reopened ZIP did not start a new demo.")
    dashboard = request("/api/dashboard")
    for key, score in (("s3", 60), ("iam", 80), ("trail", 50), ("kms", 85)):
        state = dashboard[key]
        require((state["attempt"], state["revision"], state["score"]) == (1, 1, score),
                f"Expected one new grade for {key.upper()} after reopening the demo ZIP.")

    # Distinguish A and B by their actual inputs, even when the scores match.
    s3 = request("/api/recovery")
    iam = request("/api/incident")["state"]
    audit = request("/api/trail")
    key = request("/api/kms")
    require([s3["versions"][i]["ref"] for i in s3["replay"]["copies"]] == ["r03", "r02"]
            and iam["draft"]["policy"]["policies"]["shift-handover"] == ["view-status"]
            and audit["batch"] == 2 and audit["draft"]["prefix"] == audit["target"] + "east/signed/"
            and key["batch"] == 2 and key["draft"]["match"] == "equals" and key["draft"]["kind"],
            "The latest graded answers did not survive reopening the demo ZIP.")
    copied = request("/api/recovery", dict(action="copy", value="local-r01", attempt=1, revision=1))
    recovered = request("/api/recovery", dict(action="grade", value="", attempt=1, revision=copied["revision"]))
    assigned = iam["draft"]["policy"]["assignments"]["release-operator"]
    require("access-desk" in assigned, "IAM-001 is missing the remaining permission.")
    assigned.remove("access-desk")
    policy = request("/api/validate", dict(attempt=1, revision=1, draft=iam["draft"]))
    coverage = request("/api/trail", dict(action="grade", attempt=1, revision=1,
                                          draft=dict(audit["draft"], prefix=audit["target"])))
    require(coverage["batch"] == 3, "TRAIL-001 did not continue to the next verification batch.")
    grants = request("/api/kms", dict(action="grade", attempt=1, revision=1,
                                      draft=dict(key["draft"], match="subset")))
    require(grants["batch"] == 3, "KMS-001 did not continue to the next verification batch.")
    positions = {name: [state["attempt"], state["revision"]] for name, state in (
        ("s3-003", recovered), ("iam-001", policy), ("trail-001", coverage), ("kms-001", grants))}
    summary = review_bundle(request("/api/demo-reports", positions))
    require(summary["status"] == "verified" and summary["passed"] and
            [[c["score"] for c in incident["checks"]] for incident in summary["incidents"]]
            == [[60, 100], [80, 100], [50, 100], [85, 100]],
            "The new ZIP must contain four passing repairs and their original starting grades.")


def check_demo(port=0):
    """Exercise only the temporary demo. Never accept a workspace or a remote address."""
    try:
        with TemporaryDirectory(prefix="bluedamlab-rehearsal-") as temp:
            with rehearsal_server(Path(temp), port) as request:
                check_ui(request)
                original = starting_points(request)
                check_s3(request)
                check_iam(request)
                check_trail(request)
                check_kms(request)
                dashboard = request("/api/dashboard")
                require([dashboard[name]["score"] for name in ("s3", "iam", "trail", "kms")] == [80, 100, 100, 100],
                        "The dashboard did not retain all four final grades.")
                repeat_shifts(request, original)
            worksheet = Path(temp) / "worksheet"
            worksheet.mkdir()
            with rehearsal_server(worksheet, port, worksheet=True) as request:
                archive = check_worksheet(request)
            download = Path(temp) / "demo-reports.zip"
            download.write_bytes(archive)
            resumed = Path(temp) / "resumed"
            resumed.mkdir()
            cases = open_snapshot(resumed, download)
            with rehearsal_server(resumed, port, reopened=cases) as request:
                check_resumed_demo(request)
            require(archive == download.read_bytes(), "Reopening the demo changed the original ZIP.")
    except (HTTPException, OSError, sqlite3.Error) as exc:
        raise ValueError("Cannot check the temporary demo. Check local port and temporary folder access.") from exc
    except (KeyError, TypeError, IndexError) as exc:
        raise ValueError("Demo data differs from the walkthrough. Extract a fresh copy and retry.") from exc
    print("[PASS] Four comparisons replayed. Workspace history matched the downloaded reports.")
    print("[PASS] All four shifts repeated with the original evidence and fresh answers.")
    print("[PASS] Worksheet pairs replayed at 60/60, 80/80, 50/50 and 85/85 points.")
    print("[PASS] Handout and interactive worksheet agree on all four comparisons.")
    print("[PASS] All eight reports in the demo ZIP replayed in their original pairs.")
    print("[PASS] Reopened all four latest repairs from ZIP and verified a new ZIP at 100/100 for each.")
    print("[PASS] Temporary servers closed and practice folder untouched.")
    print("Start a fresh walkthrough with python lab.py demo")
    return 0
