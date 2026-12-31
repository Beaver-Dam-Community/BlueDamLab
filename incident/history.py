"""Replay verified grades within one local attempt without editing it."""

import sqlite3
from contextlib import closing
from functools import lru_cache

from lab_json import canonical, decode_json
from .review import compare_grade, pair_review, recalculate, review_download
from .store import (Conflict, UnreadableAttempt, history_offset, read_database, same_submission, saved_record,
                    valid_check_time, valid_position)


def record_grade(db, record):
    """Store the inputs and outcome, never a recursive copy of the score history.

    S3, TRAIL and KMS call this inside their existing grade transaction. IAM already
    stores both halves of a validation and needs no additional copy.
    """
    db.execute("""CREATE TABLE IF NOT EXISTS local_reports (
        attempt INTEGER NOT NULL, revision INTEGER NOT NULL, data TEXT NOT NULL,
        PRIMARY KEY (attempt, revision))""")
    try:
        db.execute("INSERT INTO local_reports(attempt, revision, data) VALUES (?,?,?)",
                   (record["attempt"], record["revision"], canonical(record).decode("ascii")))
    except sqlite3.IntegrityError as exc:
        raise Conflict("A saved grade already uses this revision. No changes were saved. "
                       "Preserve this workspace and start a new attempt.") from exc


def _position(db, store, scenario, *, number=None):
    if scenario != "iam-001":
        return store._read(db, number=number)
    # Reading the entire IAM debrief would grade and decode the history twice.
    attempt, revision, draft, submitted = store._attempt(db, number=number)
    return dict(attempt=attempt, revision=revision, seed=store._seed(db, attempt),
                submission=draft if submitted else None)


def _has_reports(db):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='local_reports'").fetchone()


def restore_positions(db, state):
    """Keep known gaps at their original positions. Never substitute a score."""
    rows = state["history"]
    if not state["revision"] or not _has_reports(db):
        return state
    # A rewound attempt can have newer report files. They are outside this
    # snapshot and must not change its history or next batch number.
    scope = " FROM local_reports WHERE attempt=? AND revision BETWEEN 1 AND ? AND typeof(revision)='integer'"
    params = (state["attempt"], state["revision"])
    count = db.execute("SELECT COUNT(*)" + scope, params).fetchone()[0]
    if count <= len(rows):
        return state
    links = [row.get("revision") if isinstance(row, dict) else None for row in rows]
    if any(type(link) is not int for link in links) or links != sorted(set(links)):
        return state  # Earlier summaries can lack revision links.
    revisions = [rev for rev, in db.execute("SELECT revision" + scope + " ORDER BY revision", params)]
    known = dict(zip(links, rows))
    if known.keys() <= set(revisions):
        state["history"] = [known.get(rev, {"revision": rev}) for rev in revisions]
    return state


# Keep IAM live verifications out of both the attempt picker and check list.
_LOCAL = """NOT EXISTS (
    SELECT 1 FROM aws_check AS a WHERE a.attempt=v.attempt AND a.revision=v.revision)"""


def _earlier(db, scenario, active):
    """Offer attempt numbers only. Replay grades only when the learner selects one."""
    if scenario == "iam-001":
        sql = "SELECT DISTINCT v.attempt FROM validation AS v JOIN attempt AS t ON t.id=v.attempt"
        condition = f" AND {_LOCAL}"
    elif _has_reports(db):
        table = "runs" if scenario == "s3-003" else "shifts"
        sql = f"SELECT DISTINCT v.attempt FROM local_reports AS v JOIN {table} AS t ON t.id=v.attempt"
        condition = ""
    else:
        return []
    rows = db.execute(sql + " WHERE v.attempt > 0 AND v.attempt < ?" + condition +
                      " ORDER BY v.attempt DESC", (active,))
    return [number for (number,) in rows if valid_position(number, 0)]


def _rows(db, scenario, attempt, revisions):
    scope = {0: "", 1: " AND revision=?", 2: " AND revision IN (?, ?)"}[len(revisions)]
    params = (attempt, *revisions)
    if scenario == "iam-001":
        yield from db.execute("SELECT revision,draft,report,created FROM validation AS v "
                              f"WHERE attempt=? AND {_LOCAL}" + scope + " ORDER BY revision DESC", params)
    elif _has_reports(db):
        yield from db.execute("""SELECT revision,data FROM local_reports
            WHERE attempt=?""" + scope + " ORDER BY revision DESC", params)


def _local_record(scenario, attempt, shift, revision, raw):
    record = decode_json(raw, "local report")
    seed = record["replay"]["seed"] if scenario == "s3-003" else record["seed"]
    if (record["scenario"] != scenario or type(record["attempt"]) is not int
            or record["attempt"] != attempt or type(record["revision"]) is not int
            or record["revision"] != revision or type(seed) is not int or seed != shift):
        raise ValueError("The saved report belongs to a different attempt.")
    return record


def _check_time(scenario, record, checked):
    if not valid_check_time(checked):
        raise ValueError("Invalid local check time.")
    if scenario == "s3-003" and checked != record["report"]["inventory"]["observed"]:
        raise ValueError("The local inventory time differs from the check time.")


def _kms_batches(scenario, state):
    """Bind a check to its batch when the attempt still has reliable positions.

    A new demo can start above batch one. Edits consume revisions but no
    batches. If the original positions are unknown, standalone replays still
    work for recovery without guessing a position from an incomplete archive.
    """
    rows = state.get("history")
    if scenario != "kms-001" or not rows:
        return {}
    offset = history_offset(state)
    if offset is None:
        return {}
    first = state.get("batchOffset", 0) + offset + 1
    if first + len(rows) - 1 != state.get("batch"):
        return {}
    numbers = {}
    previous = 0
    for batch, row in enumerate(rows, first):
        revision = row.get("revision") if isinstance(row, dict) else None
        if type(revision) is not int:
            continue
        if not previous < revision <= state["revision"]:
            return {}
        numbers[revision] = batch
        previous = revision
    return numbers


def _check_batch(expected, actual):
    if expected is not None and expected != actual:
        raise ValueError("The saved verification batch differs from this check.")


class PriorChecks:
    """Cross-check older debrief rows against the archived submission, when available."""

    def __init__(self, scenario):
        self.scenario = scenario
        # Re-read the archive and the summary on every request. Cache only
        # deterministic replays for this store, keyed by the exact saved data.
        self._cached = lru_cache(maxsize=128)(self._breakdown)

    def _breakdown(self, attempt, seed, revision, raw):
        record = _local_record(self.scenario, attempt, seed, revision, raw)
        grade = record["report"]
        checked = grade["checked"]
        _check_time(self.scenario, record, checked)
        result = recalculate(record)
        if not compare_grade(record, result)["matches"]:
            raise ValueError("Saved grade differs from replay.")
        points = {check["name"]: check["points"] for check in result["checks"]}
        if self.scenario in ("trail-001", "kms-001"):
            points = list(points.values())
        return checked, result["score"], points, record.get("batch")

    def replay(self, state, revision, raw, *, distance, batch=None):
        # Scanning more entries than the LRU holds would evict each result
        # just before the next read. Only admit the most recent window.
        recent = distance < self._cached.cache_parameters()["maxsize"]
        replay = self._cached if recent and isinstance(raw, str) and len(raw) <= 65536 else self._breakdown
        checked, score, points, actual = replay(state["attempt"], state["seed"], revision, raw)
        _check_batch(batch, actual)
        return checked, score, points

    def verified(self, db, state):
        rows = state["history"]
        # The newest grade is checked separately against the current inputs.
        end = len(rows) - int(state["report"] is not None)
        if end <= 0:
            return state
        if not _has_reports(db):
            if self.scenario == "kms-001":
                return dict(state, history=[None] * end + rows[end:])
            return state
        records = dict(db.execute("""SELECT revision,data FROM local_reports
            WHERE attempt=? AND revision<? ORDER BY revision""", (state["attempt"], state["revision"])))
        # Older workspaces have no revision links. Infer a position only if
        # the entire earlier history is present. Never invent a missing check.
        order = list(records) if len(records) == end else None
        batches = _kms_batches(self.scenario, state)
        visible = rows.copy()
        for i in range(end):
            row = rows[i]
            if not isinstance(row, dict) or "unreadableHistory" in row:
                continue
            # Every KMS check was archived at creation. Its summary alone is never proof.
            if self.scenario == "kms-001" and "revision" not in row:
                visible[i] = None
                continue
            revision = row.get("revision", order[i] if order else None)
            if revision is None:
                continue
            if type(revision) is not int or not 0 < revision < state["revision"] or (order and order[i] != revision):
                visible[i] = None
                continue
            if revision not in records:
                if self.scenario == "kms-001":
                    visible[i] = None
                continue  # A legacy summary can survive without the archive.
            raw = records[revision]
            try:
                checked, score, points = self.replay(state, revision, raw, distance=end - 1 - i,
                                                     batch=batches.get(revision))
                if row.get("score") != score or row.get("checked") != checked or row.get("points", points) != points:
                    visible[i] = None
            except (KeyError, ValueError, TypeError):
                visible[i] = None
        # local_history hides invalid rows without renumbering the survivors.
        # Never persist the filtered list over the original records.
        return dict(state, history=visible)


def _report(scenario, state, row, *, batch=None):
    revision = row[0]
    if type(revision) is not int or not 0 < revision <= state["revision"]:
        raise ValueError("Invalid saved revision.")
    if scenario == "iam-001":
        _, raw, grade, created = row
        if revision == state["revision"] and not same_submission(state["submission"], raw):
            raise ValueError("The submitted answers differ from this revision.")
        return dict(scenario=scenario, mode="local", seed=state["seed"], attempt=state["attempt"],
                    revision=revision, draft=decode_json(raw, "submitted answers"),
                    report=decode_json(grade, "validation")), created
    record = _local_record(scenario, state["attempt"], state["seed"], revision, row[1])
    _check_batch(batch, record.get("batch"))
    if revision == state["revision"]:
        if scenario == "s3-003":
            inputs = ("copies", "removed", "choice", "event")
            saved = record["replay"]
        else:
            inputs = ("batch", "draft")
            saved = record
        if any(canonical(state[k]) != canonical(saved[k]) for k in inputs):
            raise ValueError("The archived evidence differs from this revision.")
    return record, record["report"]["checked"]


def current_submission_matches(db, scenario, state):
    """Cross-check the current local inputs in the same read transaction.

    A legacy check may only have a grade in the attempt. In that case the
    ordinary deterministic replay is still available, without an archive.
    """
    if state["report"] is None:
        return True
    row = next(_rows(db, scenario, state["attempt"], (state["revision"],)), None)
    if row is None:
        return scenario != "kms-001"
    try:
        record, _ = _report(scenario, state, row)
        if scenario == "kms-001":
            return (canonical(record["report"]) == canonical(state["report"])
                    and compare_grade(record, recalculate(record))["matches"])
    except (KeyError, ValueError, TypeError):
        return False
    return True


def _replay_copy(record, checked):
    """Export the minimum evidence needed for a fresh offline replay."""
    if not compare_grade(record, recalculate(record))["matches"]:
        raise ValueError("Saved grade differs from replay.")
    fields = {
        "iam-001": ("seed", "draft"),
        "s3-003": ("schema", "receipt", "signed", "events", "versions", "replay"),
        "trail-001": ("schema", "seed", "batch", "draft"),
        "kms-001": ("schema", "seed", "batch", "draft"),
    }[record["scenario"]]
    keys = ("scenario", "mode", "attempt", "revision", "report", *fields)
    copy = {key: record[key] for key in keys}
    copy["replayCopy"] = {"source": "workspace-history", "checked": checked}
    return {"status": "verified", "copy": copy}


def _archive_position(db, store, scenario, table, number):
    """Recover the check boundary if a saved draft fails validation."""
    try:
        return _position(db, store, scenario, number=number), False
    except UnreadableAttempt:
        if scenario == "iam-001":
            # IAM already reads counters separately from the draft text.
            raise
        raw = db.execute(f"SELECT data FROM {table} WHERE id=?", (number,)).fetchone()[0]
        with saved_record(raw, row_id=number) as saved:
            seed = saved["seed"]
            if type(seed) is not int:
                raise ValueError("Invalid shift.")
            return dict(attempt=number, revision=saved["revision"], seed=seed), True


def recover_checks(store, scenario, attempt=None, revision=None):
    """List archived grades or return a specific copy in one read-only transaction.

    Each attempt stands alone. A broken current attempt cannot hide an older
    one. When only the counters survive, never claim a match at the damaged
    revision itself.
    """
    if attempt is not None and not valid_position(attempt, 0):
        raise ValueError("Choose a positive attempt number.")
    if revision is not None and (not valid_position(attempt, revision) or revision == 0):
        raise ValueError("Choose an attempt and a submitted revision.")
    table = {"iam-001": "attempt", "s3-003": "runs", "trail-001": "shifts", "kms-001": "shifts"}[scenario]
    result = {"checks": [], "skipped": 0, "unavailable": [], "partial": []}
    with closing(read_database(store.db)) as db:
        db.execute("BEGIN")
        if attempt is None:
            numbers = [row[0] for row in db.execute(f"SELECT id FROM {table} ORDER BY id DESC")]
        else:
            numbers = [row[0] for row in db.execute(f"SELECT id FROM {table} WHERE id=?", (attempt,))]
            if not numbers:
                raise ValueError("That saved attempt is unavailable.")
        for number in numbers:
            if not valid_position(number, 0):
                result["skipped"] += 1
                continue
            try:
                state, limited = _archive_position(db, store, scenario, table, number)
            except UnreadableAttempt:
                result["unavailable"].append(number)
                continue
            if limited:
                result["partial"].append(number)
            batches = _kms_batches(scenario, state)
            requested = () if revision is None else (revision,)
            for row in _rows(db, scenario, number, requested):
                if limited and row[0] == state["revision"]:
                    result["skipped"] += 1
                    continue
                try:
                    record, checked = _report(scenario, state, row, batch=batches.get(row[0]))
                    _check_time(scenario, record, checked)
                    copy = _replay_copy(record, checked)["copy"]
                except (KeyError, ValueError, TypeError, IndexError, AttributeError):
                    result["skipped"] += 1
                    continue
                if revision is not None:
                    return copy
                result["checks"].append(dict(attempt=number, revision=row[0], checked=checked,
                                             score=copy["report"]["score"]))
    if revision is not None:
        raise ValueError("That check cannot be verified. List available local reports before exporting.")
    return result


def demo_copies(store, scenario, position):
    """Yield verified reports for only the attempt displayed in the temporary demo."""
    if not isinstance(position, list) or len(position) != 2 or not valid_position(*position):
        raise ValueError("Choose the current demo attempts.")
    attempt, revision = position
    with closing(read_database(store.db)) as db:
        db.execute("BEGIN")
        state = _position(db, store, scenario)
        if (state["attempt"], state["revision"]) != (attempt, revision):
            raise Conflict("Demo progress changed. Check the refreshed incident cards and download again.")
        seen = []
        for row in _rows(db, scenario, attempt, ()):
            try:
                record, checked = _report(scenario, state, row)
                _check_time(scenario, record, checked)
                copy = _replay_copy(record, checked)["copy"]
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError(f"A saved {scenario.upper()} check could not be replayed. "
                                 "Use Workspace history to download verified checks individually.") from exc
            seen.append(row[0])
            yield copy
        # Demo workspaces are new. Their grade summaries always have links.
        if scenario == "iam-001":
            complete = state["submission"] is None or revision in seen
        else:
            links = [entry.get("revision") if isinstance(entry, dict) else None for entry in state["history"]]
            complete = links == seen[::-1] and all(type(value) is int for value in links)
        if not complete:
            raise ValueError(f"The saved {scenario.upper()} checks are incomplete. "
                             "Download available checks from Workspace history.")


def review_history(stores, request, *, allow_earlier=False):
    """List checks, explain a grade, export a replay copy or compare a pair in one read transaction."""
    if not isinstance(request, dict):
        raise ValueError("Choose a local incident and attempt.")
    earlier = "activeAttempt" in request
    if earlier and not allow_earlier:
        raise ValueError("Earlier attempts are available only in saved local practice.")
    if set(request) - {"activeAttempt"} not in (
            {"scenario", "attempt"}, {"scenario", "attempt", "revision"}, {"scenario", "attempt", "explain"},
            {"scenario", "attempt", "baseline", "current"},
            {"scenario", "attempt", "baseline", "current", "listed"}):
        raise ValueError("Choose a local incident and attempt.")
    scenario, attempt = request["scenario"], request["attempt"]
    if not isinstance(scenario, str) or scenario not in stores or not valid_position(attempt, 0):
        raise ValueError("Choose a local incident and attempt.")
    active = request.get("activeAttempt", attempt)
    if earlier and (not valid_position(active, 0) or attempt >= active):
        raise ValueError("Choose an earlier saved attempt.")
    revisions = tuple(request[k] for k in ("revision", "explain", "baseline", "current") if k in request)
    if not all(type(n) is int and 0 < n < 2**63 for n in revisions):
        raise ValueError("Select an available check.")
    if len(revisions) == 2 and revisions[0] >= revisions[1]:
        raise ValueError("Choose an earlier baseline and a later check.")
    store = stores[scenario]
    summary = dict(scenario=scenario, attempt=attempt, checks=[], skipped=0)
    selected = {}
    listed = {}
    with closing(read_database(store.db)) as db:
        db.execute("BEGIN")
        state = _position(db, store, scenario)
        # A stale request for the former current attempt must still fail.
        # Opening an archive requires an explicit choice and the current ID.
        if state["attempt"] != active:
            raise Conflict("The incident restarted. Reload the dashboard to use the current attempt.")
        if allow_earlier and active > 1 and (earlier or not revisions):
            choices = _earlier(db, scenario, active)
            if earlier:
                if attempt not in choices:
                    raise ValueError("Choose an available earlier attempt.")
                state = _position(db, store, scenario, number=attempt)
            if choices and not revisions:
                summary["earlierAttempts"] = choices
        summary["readRevision"] = state["revision"]
        batches = _kms_batches(scenario, state)
        older = 0
        for row in _rows(db, scenario, attempt, revisions):
            try:
                # The active revision also needs a comparison against the
                # current inputs. Exports and pairs always replay in full.
                if (not revisions and scenario != "iam-001" and store.prior is not None
                        and type(row[0]) is int and 0 < row[0] < state["revision"]):
                    older += 1
                    checked, score, _ = store.prior.replay(state, row[0], row[1], distance=older - 1,
                                                            batch=batches.get(row[0]))
                    summary["checks"].append(dict(revision=row[0], checked=checked, score=score))
                    continue
                record, checked = _report(scenario, state, row, batch=batches.get(row[0]))
                _check_time(scenario, record, checked)
                if "explain" in request:
                    review = review_download(record)
                    if not review["comparison"]["matches"]:
                        raise ValueError("Saved grade differs from replay.")
                    review["saved"] = dict(attempt=attempt, revision=row[0], checked=checked)
                    return review
                if len(revisions) == 1:
                    return _replay_copy(record, checked)
                if revisions:
                    if "listed" in request:
                        listed[row[0]] = dict(revision=row[0], score=record["report"]["score"], checked=checked)
                    selected[row[0]] = record
                    continue
                if scenario == "iam-001":
                    # Cache the deterministic result by shift and exact answers,
                    # but always compare the grade we just read from disk.
                    matches = store._matches_history(state["seed"], row[1], record["report"])
                else:
                    matches = compare_grade(record, recalculate(record))["matches"]
                if not matches:
                    raise ValueError("Saved grade differs from replay.")
                summary["checks"].append(dict(revision=row[0], checked=checked, score=record["report"]["score"]))
            except (ValueError, TypeError, KeyError):
                summary["skipped"] += 1
    if not revisions:
        return summary
    if len(revisions) == 1:
        raise ValueError("This check could not be replayed. Refresh the list and select an available check.")
    if len(selected) != 2:
        raise ValueError("One of the selected checks is unavailable. Refresh the check list.")
    if "listed" in request and canonical(request["listed"]) != canonical([listed[n] for n in revisions]):
        raise ValueError("The selected checks changed. Refresh the list before comparing.")
    return pair_review(selected[revisions[0]], selected[revisions[1]])
