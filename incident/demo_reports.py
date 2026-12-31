"""Collect replayable checks from the active attempts of a disposable demo."""

from io import BytesIO
from zipfile import ZipFile

from lab_json import canonical
from .history import demo_copies


# Limit the response while it is still in memory. Large demos can use
# Workspace history to download individual reports from the same attempt.
GUIDE = "BlueDamLab-demo-guide.txt"
MAX_BYTES = 8 * 1024 * 1024
TOO_LARGE = "These reports exceed 8 MiB. Download individual checks from Workspace history."


def check_kms_batches(batches):
    """A complete demo lists consecutive grades newest first, even after reopening.

    An edit advances the revision only. A fresh demo from a saved report
    can start at any positive batch, including one greater than its revision.
    """
    for newer, older in zip(batches, batches[1:]):
        if newer != older + 1:
            raise ValueError("Expected consecutive KMS-001 verification batches. "
                             "Check the original demo ZIP or review individual JSON reports.")


def demo_reports(stores, positions):
    """Return one in-memory ZIP. Never include an earlier attempt or an ungraded draft."""
    if not isinstance(positions, dict) or positions.keys() != stores.keys():
        raise ValueError("Select all current demo attempts.")
    files = []
    kms_batches = []
    output = BytesIO()
    with ZipFile(output, "w") as archive:
        for scenario in ("s3-003", "iam-001", "trail-001", "kms-001"):
            if scenario not in stores:
                continue
            for copy in demo_copies(stores[scenario], scenario, positions[scenario]):
                if scenario == "kms-001":
                    kms_batches.append(copy["batch"])
                score = copy["report"]["score"]
                name = f'{scenario}-local-replay-a{copy["attempt"]}-r{copy["revision"]}-score{score}.json'
                archive.writestr(name, canonical(copy) + b"\n")
                files.append(name)
                if output.tell() > MAX_BYTES:
                    raise ValueError(TOO_LARGE)
        check_kms_batches(kms_batches)
        if not files:
            raise ValueError("Run a check in this demo before downloading reports.")
        archive.writestr(GUIDE, _guide(files))
    if output.tell() > MAX_BYTES:
        raise ValueError(TOO_LARGE)
    return output.getvalue()


def _guide(files):
    example = files[0]
    return f"""BlueDamLab | Demo reports

These files contain graded answers from the active attempts at download time.
They omit previous attempts, ungraded edits and browser notes.
Keep this folder private if you entered personal text in your answers.

Open a terminal in the BlueDamLab folder containing lab.py.
Review the whole ZIP before extracting it. Use the actual path to your ZIP.
  python lab.py review "demo-reports.zip" --compare

Every grade is checked. Completion depends on the latest check in each
included incident. An unfinished exercise can still have an accurate score.
In the dashboard, choose Compare saved reports, Downloaded files and Review ZIP.
With three or more checks, compare the last two repairs as well as the first
and latest to see what changed in the final step.

Continue all included incidents in a temporary demo without extracting the ZIP
  python lab.py demo --from-report "demo-reports.zip"

Each incident starts from its latest graded submission. Keep this ZIP to
compare earlier checks. The new demo starts a separate history.

For the commands below, extract the ZIP and use the path to a JSON file.

Check a report offline
  python lab.py review "{example}" --compare

Try a different repair in a temporary demo
  python lab.py demo --from-report "{example}"

Compare two reports in the dashboard
  Choose Compare saved reports, then Downloaded files.
  Pick two revisions of one incident and attempt. Use the lower revision as
  Baseline report and the higher one as Current report. Choose Compare grades.

Each report was replayed locally. This does not establish authorship or AWS state.
The list groups the reports by incident, newest check first.

""" + "\n".join(files) + "\n"
