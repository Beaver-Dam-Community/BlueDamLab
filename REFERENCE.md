# Full exercise and command reference

[Choose a browser incident](README.md#choose-a-case) with `python lab.py web`. To recalculate the score from a downloaded incident report, run `python lab.py review report.json --json` with the path to your local download. Use `--compare` to check the recorded grade or `--against baseline.json` to [compare two repairs](docs/grading.md#compare-two-repairs). Exit codes are 0 for resolved, 1 for incomplete, 2 for invalid input and 3 for a saved grade that differs from replay.

To [continue the latest graded answers](docs/demo.md#continue-from-a-demo-zip) from each included incident, use `python lab.py demo --from-report "demo-reports.zip"`. For just one grade, use its local JSON file instead. This starts a new temporary demo after successful verification.

Use `python lab.py review "demo-reports.zip" --compare` with the [original demo download](docs/demo.md#between-visitors). ZIP review always compares every grade. Exit 0 means the latest check passed in each included incident. Exit 1 means all grades match but at least one latest check needs work. Invalid downloads return 2. Any mismatched grade returns 3 and suppresses the completion verdict. Add `--json` for scores grouped by incident in revision order. Use `--against` only with two extracted JSON files.

## Browser incident commands

Run `python lab.py` for a quick menu. See [Check saved progress](README.md#check-saved-progress) for a printable example. With this build the plain text commands follow the four incidents you see in `web`.

| Command after `python lab.py` | Result |
| --- | --- |
| `web kms-001` | Open [The Backup Key](docs/kms-001.md) directly. Use `web` for the dashboard. KMS has only a local browser exercise. |
| `demo kms-001` | Start the same Dispatch case each time in a temporary workspace. Also accepts `iam-001`, `s3-003` and `trail-001`. Use `demo` alone for the dashboard. |
| `demo --from-evidence "case.json"` | Open a [KMS investigation](docs/kms-001.md#start-the-same-shift-without-answers) with its original receipts and no answers. |
| `demo --from-draft "plan.json"` | Continue an [unfinished KMS plan](docs/kms-001.md#pause-before-grading) with no grades. |
| `demo --from-report "report.json"` | Continue a verified grade or the latest check of each incident in a demo ZIP. |
| `demo --worksheet` | Compare two repairs with the same score for each of the four incidents. |
| `demo --check` | Rehearse the offline walkthroughs and exit. |
| `list` or `list --incidents --json` | Incident names, IDs and launch commands. JSON also includes the task and guide path. |
| `status` or `status --incidents --json` | Current saved attempt per incident, score when verified and first incomplete check where available. |
| `status --incidents --html` | Portable summary for offline use. Save the output in a new file. |
| `reports s3-003` | [List verified submissions or recover a JSON copy](docs/grading.md#recover-without-opening-the-lab) from saved local practice. Also accepts `iam-001`, `trail-001` and `kms-001`. |
| `list --classic` or `status --classic` | The core classic worksheet. Use `--all` for every classic worksheet. |

For compatibility, `list --json`, `status --json` and `status --html` still describe classic worksheets. Specify `--incidents` for the browser formats. Place `--workspace DIR` before the command when you used a separate practice folder.

Incident status reads the current saved attempts only. It cannot see unsaved changes, temporary demos or live AWS resources. Exit code 0 means the summary was readable, including unfinished work. Code 2 can mean a saved incident is unavailable. Preserve the workspace and retry. The other incidents still appear.

## AWS console practice

[Set up the operator role](docs/iam-operator.md) before using a live IAM-001 mode. Use `cdl-iam001` as the training profile with that setup.

Run `python lab.py web --aws-console --aws-profile TRAINING_PROFILE --region ap-northeast-2`. This mode persists real resources until you select **End lab**. Follow the [setup and cleanup guide](docs/iam-console.md).

## Classic tools

The rest of this reference describes the classic editor and its independent progress records. Use `python lab.py web --classic` for the original IAM worksheet. Options `--predict-first` and `--edit-workspace` also select the classic editor. Use `python lab.py web --all` for the full catalog, including older records and worksheets.

## Run your first exercise

You need Python 3.9 or later. Run these commands from the repository directory. If your interpreter is named `python3`, use that command in place of `python`. The Easy exercises use the Python standard library and run locally without cloud credentials or an LLM.

```console
python lab.py list --all
python lab.py start s3-001
python lab.py grade s3-001
```

To predict the three outcomes before seeing the grade, open `python lab.py web s3-001 --predict-first`.

The S3 starter passes **2 of 3 checks**. Staff can still read the restricted report. Edit the rules in `.lab/s3-001/settings.json`, then run the grade command again. Running `start` a second time preserves your edits.

If you get stuck, run `python lab.py hint s3-001`. The first prompt points to the failed operation. Use `--step 2` for a more specific clue.

### Practice on your own

Choose an exercise and open the local address printed by its command. From the browser catalog, select **Predict first** to open its worksheet directly.

| Start a prediction worksheet | What you decide |
|---|---|
| `python lab.py web s3-001 --predict-first` | Can staff open each report, and can the batch publish its output? |
| `python lab.py web s3-002 --predict-first` | Who can publish and reopen the nightly output, and who can read the restricted report? |
| `python lab.py web recovery-001 --predict-first` | Which catalog versions will still be visible after publication, removal and recovery? |
| `python lab.py web iam-001 --predict-first` | Which desk can publish a release or update access after overlapping policies are assigned? |
| `python lab.py web retention-001 --predict-first` | Which object families stay available, and which become eligible for their scheduled cleanup? |

Read the settings, choose an outcome for each operation and select **Check predictions**. The worksheet shows how many predictions matched and which business requirements passed. **Open this policy in the editor** lets you change the same settings. In the editor and exported grades for these exercises, expand **Show a hint** under a failed requirement for two levels of help.

After checking your three predictions in the reports worksheet, choose **Continue predictions in the nightly exercise**. The next worksheet keeps your policy and the three guesses you made. Predict the two new operations before checking all five. From the CLI, run `python lab.py predict s3-002 --from-worksheet s3-001-worksheet.json > nightly.json` to carry a partial or completed worksheet.

In the reports editor, expand **Continue with this policy** to try your current draft in the nightly output exercise. The new tab grades the same policy against five requirements. You can also transfer a downloaded policy with `python lab.py start s3-002 --settings "s3-001-settings.json"`.

Choose **Download completed worksheet** on a prediction result to keep your policy and answers together. For example, run `python lab.py predict s3-002 --answers s3-002-worksheet.json` in another workspace to reproduce the comparison.

Choose **Check and retry without revealing answers** to revisit only the operations you missed on the same policy. **Check predictions** reveals the full evidence when you want it. In the CLI, run `python lab.py predict s3-002 --answers s3-002-worksheet.json --retry-missed > retry.json`. Fill the blank answers in the new file and compare it with `python lab.py predict s3-002 --answers retry.json`.

To take a break, choose **Download unfinished worksheet** at any point before submitting. On your next visit, select **Open a saved worksheet** in the catalog or worksheet and choose the file. The browser restores the policy, selected handover and filled answers. You can also open a CLI retry file this way. Saving the file or opening it leaves your active workspace settings intact.

In either S3 editor, expand **Inspect all folder permissions** below the results. It shows the twelve role, action and folder combinations side by side with the comparison settings. Look here when two drafts earn the same grade but grant different access elsewhere.

### Practice in a browser

Run `python lab.py web s3-001` and open the local address it prints. Expand **Exercise guide and settings**, edit the JSON, then select **Grade settings**. The page compares your draft with the starter and shows the evidence from the same Python checks used by the command line. In exercises with an **Access decisions** section, select an operation to jump to its evidence. Open **Walkthrough** below the results when you are ready to review a solution.

The editor starts from your active attempt when one exists, or from the scenario starter. Browser edits stay in the submitted page. Select **Download settings** before navigating away to keep your work. Press Ctrl+C in the terminal to stop the local server.

In either S3 exercise, select **Edit as access rules** to work with menus. In the first exercise, choose the staff rule's folder, keep the nightly batch rule and select **Apply and grade**. The resulting draft is ordinary settings JSON. You can download it or continue editing it with the menus.

In the credential rotation exercise, select **Edit the credential handover** to choose when to test, promote and retire a version. In the sign-in exercise, select **Edit sign-in requirements** to change analyst proof and the nightly import's methods. Both forms grade the same settings you can edit as JSON.

For the storefront exercise, run `python lab.py web network-001` and select **Edit inbound rules**. Change a rule's TCP port or IPv4 source, then grade the result. When you open the two-group snapshot, the editor shows each group's permissions and lets you remove a rule or add a replacement. [Storefront exercise](scenarios/easy/network-001/README.md)

Under **Practice samples**, open the storefront's two-group snapshot, the deployment role's trust policy or the storage sharing worksheet in a new tab. Grades in that tab compare your edits with the selected file. The current workspace attempt stays available in the original tab.

In the audit collection, on-call alert, credential rotation, manifest queue and release provenance exercises, select **Review event log** to inspect what the current draft recorded. Expand a row to read its fields. **Download event log** saves the same events as `preview --events`, with one JSON object per line.

Expand **Event changes from starter.json** to see which events appeared, disappeared or changed. **Compare with saved settings** can compare those events against an earlier attempt. On the command line, `python lab.py preview alerts-001 --events --compare` prints one JSON object per difference. Use `--compare-to FILE` for another baseline. Identical logs produce no output.

To save directly from the browser, start it with `python lab.py web s3-001 --edit-workspace` and select **Save to workspace**. A saved attempt appears in the catalog and in `python lab.py status --all`. Saving a changed attempt keeps its previous settings as a backup in the same folder. If a second tab or editor changed the file first, the page keeps your draft and offers a link to the current attempt.

To continue a download as a workspace attempt, run `python lab.py start s3-001 --settings "s3-001-settings.json"` with the downloaded file's path. If an attempt already exists, archive it first or choose another workspace. To just review the download, use `grade` in place of `start`. Use `python lab.py --workspace "../my practice" web s3-001` to reopen a separate workspace in the browser.

Open **All exercises** to see current workspace progress. Search the exercise briefs by keyword or filter by progress to find an unfinished, passed or archived attempt. **Clear filters** restores the full catalog.

## Easy exercises

| Easy scenario | What you practice |
|---|---|
| [s3-001 · Restrict report access](scenarios/easy/s3-001/README.md) | Block restricted reads while keeping staff notices and nightly batch output working. |
| [s3-002 · Verify nightly output](scenarios/easy/s3-002/README.md) | Have the batch read the file it just published while keeping restricted reports private. |
| [ami-001 · Verify image ownership](scenarios/easy/ami-001/README.md) | Select the latest approved image and stop when there is no eligible candidate. |
| [share-001 · Narrow a sharing link](scenarios/easy/share-001/README.md) | Share one file for one hour with just enough access to download it. |
| [oidc-001 · Restrict deployment trust](scenarios/easy/oidc-001/README.md) | Permit production deployment from the approved repository and branch. |
| [network-001 · Restrict administrative access](scenarios/easy/network-001/README.md) | Keep HTTPS public and limit SSH to the entire operations VPN across two attached groups. Render compact rules with an optional local Terraform preview. |
| [iam-001 · Separate release and access duties](scenarios/easy/iam-001/README.md) | Trace overlapping grants and reserve each write operation for its designated role. |
| [mfa-001 · Require proof at sign-in](scenarios/easy/mfa-001/README.md) | Require a completed challenge for analysts and keep the nightly import running through its workload identity. |
| [recovery-001 · Restore a catalog revision](scenarios/easy/recovery-001/README.md) | Keep publication working, protect historical versions and recover the previous bytes after a bad update. |
| [retention-001 · Keep evidence while clearing temporary exports](scenarios/easy/retention-001/README.md) | Repair overlapping expiration schedules while preserving case files, signed exports and billing review windows. |
| [alerts-001 · Route denied catalog changes](scenarios/easy/alerts-001/README.md) | Tune an on-call rule using recorded S3 events. Catch denied uploads and deletions while keeping routine work quiet. |
| [trail-001 · Capture audit evidence](scenarios/easy/trail-001/README.md) | Capture management changes and claims-file access. Check which events reach the review and which future keys the policy covers. |
| [rotation-001 · Rotate a worker credential](scenarios/easy/rotation-001/README.md) | Verify a pending version against the intended ledger, keep workers reading and retire the previous binding after a healthy handover. |
| [snapshot-001 · Protect a recovery snapshot](scenarios/easy/snapshot-001/README.md) | Remove old public and private snapshot grants in two regions while preserving a partner's restore. |
| [queue-001 · Verify manifest receipts](scenarios/easy/queue-001/README.md) | Restrict queue publishers by bucket and owner. Record new object versions and suppress late duplicate notifications. |
| [provenance-001 · Verify a release artifact](scenarios/easy/provenance-001/README.md) | Hash the submitted fare table, require a verified build record and check its source while keeping an approved rollback available. |
| [logs-001 · Keep secrets out of sign-in logs](scenarios/easy/logs-001/README.md) | Preserve request traces for support while protecting passwords, session tokens and newly added client metadata. |

Use any scenario ID from the table in place of `s3-001`.

## Review an attempt

| Command | Result |
|---|---|
| `python lab.py status --all` | See which exercises you have started and how many checks currently pass. Add `--json` to read those counts from another tool. `list --all --json` supplies the matching titles and guide paths. |
| `python lab.py status --all --html > progress.html` | Open the workspace overview in a browser. Expand an exercise to read its brief and inspect its current checks, evidence and hints. |
| `python lab.py grade s3-001 --json` | Print expected and observed results, evidence and feedback. Exit codes are 0 for a pass, 1 for unmet requirements and 2 when a check cannot run. |
| `python lab.py grade s3-001 --compare` | See each operation's outcome before and after your edit. For example, removing all staff reads fixes the report check but breaks the notice check. Add `--json` for structured output. |
| `python lab.py preview retention-001 --expiration receipts/pending/run.json 30` | Find the first eligible day for one key and see every enabled expiration schedule that matches. |
| `python lab.py preview iam-001 --access` | Inspect which roles share a policy and compare a shift's recorded requests with the permissions in your edited settings. |
| `python lab.py preview trail-001 --events` | Read the audit log produced by your collector. Each line contains one captured event with its original fields. |
| `python lab.py explain s3-001` | Read the walkthrough and compare ways to preserve the required workflow. |
| `python lab.py save s3-001` | Save a copy of your current settings and print its path. After your next edit, use that path with `--compare-to` to see what changed. |
| `python lab.py history s3-001` | List earlier settings by modification time. Add `--archives` to include archived attempts or `--json` for paths, sizes and UTC times. In the browser, **Compare with saved settings** includes both active backups and archived files. You can compare a draft with an archive while keeping the archive in place. |
| `python lab.py reset s3-001` | Back up your edited attempt in the same directory and restore the starter. |
| `python lab.py archive s3-001` | Move the entire active scenario folder, including edits, backups and notes, into `.lab/archives/`. Starting the scenario again creates a fresh attempt. |
| `python lab.py restore s3-001` | Move a previously archived folder back into the active workspace. When several archives exist, the command lists their names. Pass one as a final argument to choose it. |
| `python lab.py grade s3-001 --settings "saved attempt.json"` | Grade a separate file. Use the backup path printed by `reset` to revisit an earlier attempt. You can also add `--compare` or `--json`. |
| `python lab.py grade s3-001 --compare-to "earlier attempt.json"` | Regrade your current settings alongside an earlier file. See which operations improved or regressed, even when the total score stayed the same. |
| `python lab.py grade s3-001 --diagram --compare` | Show staff and batch access before and after an edit in a Mermaid Markdown diagram. IAM duties, OIDC deployment trust and snapshot sharing also support this view. |
| `python lab.py grade s3-001 --compare --html > grade.html` | Open `grade.html` in a browser to review the score, each decision and its evidence. Every exercise supports this offline report. Access checks with a recorded operation show its actor, action and resource. |

To keep attempts outside the repository or use separate practice sessions, put `--workspace DIR` before the command. For example, `python lab.py --workspace "../my practice" start s3-001` stores the attempt in `../my practice/.lab/s3-001/`. Pass the same option to `grade`, `status`, `save`, `reset`, `preview`, `archive` or `restore` to work with that session. If a scenario is already active, archive it before restoring an older attempt.

The full catalog and `status --all` show how many archived attempts you can resume for each exercise. In the HTML workspace report, expand the exercise to see a restore command for each archived folder. The JSON status includes those folder names under `archives` when any are available.

To save a copy of a grade or workspace report as a PDF, open the HTML file in Chrome and select Print. The print layout includes the evidence inside collapsed sections.

### Reproduce a grade

Select **Download grade record** in the browser to keep the submitted settings, observations and score in one JSON file. You can also record an active attempt from the command line and replay the file on another local checkout.

To check a downloaded file in the browser, open **All exercises → Regrade a saved record**, choose the JSON file and select **Regrade file**. The page shows the fresh score, its evidence and any differences from the recorded result. Browser submissions accept up to 4 MiB including the form. Use the command line for larger records.

```console
python lab.py record s3-001 > s3-001-grade.json
python lab.py replay s3-001-grade.json
```

Replay grades the enclosed settings with the installed exercise and its fixtures. It compares the fresh report with the recorded report and checks the settings checksum. A reproduced failing score still reads **Reproduced**. A difference names the checks whose observations or feedback changed. Add `--json` to inspect the fresh evidence. The file contains editable practice data, including any labels you entered.

`record` also accepts `--settings FILE` or the same S3 `--iam-policies FILE` and optional `--bucket-arn ARN` as `grade`. Both commands use a temporary grading directory. Replay exits with 0 for a match, 1 for a difference and 2 when it cannot read or evaluate the record.

### Grade a Terraform plan before deployment

The S3 and storefront exercises can grade a local Terraform plan saved as JSON. Start either exercise and edit its compact settings. To produce a plan for the storefront and see how its access decisions compare with the starter, run these commands from the project root.

```console
python lab.py preview network-001 --plan-json > storefront-plan.json
python lab.py grade network-001 --plan storefront-plan.json --compare
python lab.py record network-001 --plan storefront-plan.json > storefront-grade.json
```

The preview uses a provider-free Terraform module. Grading an existing JSON plan needs only Python. S3 grades the `role_policies` root output, and the storefront grades `security_groups`. The runner requires a complete plan with a fully known, non-sensitive value for that output. You can also supply JSON produced by `terraform show -json` on a saved plan. The grade covers the chosen output's access decisions. [Terraform plan JSON format](https://developer.hashicorp.com/terraform/internals/json-format)

Use `--compare-to earlier-plan.json` to compare two planned outputs with the same grader. A grade record created from a plan contains the selected output and its evidence. Other plan outputs, variables and resource changes stay in the source file.

If your source folder is read-only, run `python "/path/to/cloud-defense-lab/lab.py" --workspace . start s3-001` from a writable practice folder. Use the same runner path and workspace for later commands. The exercises, walkthroughs and reports work this way with Python alone.

## S3 policy tools

| Command | Result |
|---|---|
| `python lab.py preview s3-001` | Render the current S3 settings as IAM policy JSON using local Terraform 1.x, version 1.6 or later. |
| `python lab.py preview s3-001 --access` | See both roles' read and write permissions across all three folders. The table marks the graded operations. This view uses Python alone. |
| `python lab.py preview s3-001 --access --compare` | See each changed permission, including grants outside the three graded operations. Use `--compare-to FILE` to compare two edits that earned the same score. |
| `python lab.py grade s3-001 --iam-policies policies.json` | Grade edited IAM preview documents using the same local object checks. [Supported S3 policy syntax](scenarios/easy/s3-001/README.md) |

## Add a scenario

Run `python lab.py new billing-001` to create a working Easy example with an English brief, starter settings, a Python grader and a walkthrough. The runner discovers new scenario folders under `scenarios/<difficulty>/<id>/`. Use `python lab.py verify billing-001` to check your scenario and its examples. Run `python -m unittest discover -s tests -v` for the full test suite. [Contributor guide](CONTRIBUTING.md) · [Test workflow](.github/workflows/local-tests.yml)

## Planning and research

The [changelog](CHANGELOG.md) lists what is available locally. Read the [development plan](docs/development.md) for local acceptance checks, candidate incidents and the scope of AWS validation. The [research guide](docs/research/README.md) links the primary sources behind the exercises and the original Korean research notes.
