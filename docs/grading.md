# How BlueDamLab grades a repair

**100 points resolves an incident.** The same Python checks score Easy, Medium and Hard IAM attempts. Hints, time and notes never affect the score. The lab uses synthetic incident records and deterministic rules. No LLM receives the evidence or decides the result.

## IAM-001

Two desks each need one read and one write. Each must also be unable to perform the other desk's write. The handover log can be silent about a duty that still needs testing.

| Category | Points | What earns credit |
| --- | ---: | --- |
| Diagnosis | 20 | Identify the unexpected request (10), trace every original grant (5) and cite the supporting IAM changes (5). Each part builds on the preceding one. |
| Containment | 35 | Block the recorded desk’s cross-desk write (20) and the other desk’s cross-desk write (15). |
| Service continuity | 25 | Preserve the two status reads (5 each), release publication (8) and register update (7). |
| Policy hygiene | 10 | Keep the two writes out of the same policy, including detached policies. |
| Prevention | 10 | Choose a handover check covering required and prohibited operations. |

### How many different permission changes work?

The first demo shift has nine policy action checkboxes and six assignment checkboxes. Hold the diagnosis, citations and prevention choice at full credit. Of the 32,768 possible checkbox combinations, **120** earn 100 points. These are different configurations of three named policies. Multiple configurations can give the two desks exactly the same effective permissions.

The [matrix test](../tests/test_iam_matrix.py) computes each desk's permissions independently, compares all six decisions and checks the five category scores. Run it from the project root with `python -m unittest discover -s tests -p test_iam_matrix.py -v`. This count applies to the fixed local exercise. It excludes arbitrary IAM documents and live AWS behavior.

**Why a restrictive fix can score 75.** In the [reference test](../tests/test_incident.py), the learner correctly identifies the incident, separates the policies and chooses a complete handover check. Removing every assignment now prevents both unwanted writes but also breaks all four required operations. The learner loses all 25 service points. In another attempt a second policy still grants one unintended write, costing 20 points. Open **Access checks** to find which assignment survived.

![IAM change view showing removed grants and before and after decisions for six duties](screenshots/iam-changes.png)

[The IAM grader](../incident/iam.py) evaluates the original evidence independently of the repair. Local practice models additive permissions for these training objects. It does not model arbitrary IAM conditions, resource policies or organization controls. [Console practice](iam-console.md) checks the deployed grants and runs six S3 operations. [Temporary verification](iam-live.md) compares original and saved policies in a separate stack.

## S3-003

Each check earns its full value or zero. The example assumes correct findings, intact evidence and an unchanged status file throughout. The middle column shows a learner making a new version from the wrong source. The learner then copies the approved version.

| Check | Before repair | Wrong copy | Approved copy |
| --- | ---: | ---: | ---: |
| First incorrect save after approval | 10 | 10 | 10 |
| Approved recovery source selected | 10 | 10 | 10 |
| Current bytes exactly match the receipt | 0 | 0 | 30 |
| Current version has a new ID | 0 | 10 | 10 |
| Original IDs and bytes intact, versioning enabled, no delete markers | 20 | 20 | 20 |
| Status file unchanged with one version | 10 | 10 | 10 |
| Ordinary dispatch read returns approved bytes | 0 | 0 | 10 |
| **Total** | **50** | **60** | **100** |

**Why a new version earns only 10 points.** The version ID proves a new copy exists. Its contents and the response to a reader are separate checks. Selecting the right source in Evidence cannot change the file in Recovery. Losing an original later costs 20 points even if dispatch still gets the right file.

[The S3 grader](../incident/recovery.py) compares exact bytes, including formatting. It cannot distinguish a copy from an identical re-upload. Local practice simulates a normal read. In AWS the [reader role](s3-003.md#optional-live-setup) fetches the current object without a version ID. A refresh previews the inventory without a reader test or a new grade.

## TRAIL-001

The [local audit grader](../incident/trail.py) scores the diagnosis against the original shift. It checks collection against six different operations. A replay can never fill a hole in the earlier log.

| Check | Points | Evidence |
| --- | ---: | --- |
| First missing record | 10 | Earliest absent event that the desk actually requires |
| Root cause | 10 | Diagnosis explains the original read, write or folder gap |
| Management continuity | 10 | Trail change present in the verification log |
| Production reads | 15 | New review read present |
| Production writes | 15 | Both intake and signed writes present |
| Archive boundary | 10 | Neighboring archive read absent |
| Sandbox boundary | 10 | Other bucket's write absent |
| Future keys | 20 | The single literal prefix covers exactly the approved folder |

A missing trailing slash can capture every required operation and still lose 30 points. The archive check detects a specific extra record. The prefix check measures the scope of future collection independently. Review the [audit exercise and JSON replay](trail-001.md).

## KMS-001

[The backup key grader](../incident/kms.py) uses the starting permissions to evaluate the finding. It uses the proposed permissions for a new batch. Every row awards either all its points or zero.

| Check | Points | Required evidence or behavior |
| --- | ---: | --- |
| First unexpected read | 10 | Select the earliest successful Decrypt outside the request. |
| Grant behind the read | 10 | Identify the original grant responsible for that first read. |
| Full restore | 15 | Restore opens a full backup for its own desk. |
| Incremental restore | 15 | Restore opens a different part with a new `Part` label. |
| Other desk | 15 | Restore cannot open a backup for a different desk. |
| Other record type | 15 | Restore cannot open a manifest for its own desk. |
| Retired exporter | 10 | Exporter cannot open the desk's backup. |
| Backup writer | 10 | Writer can still seal a new backup. |

**Two independent evidence checks.** The receipt and grant are each worth 10 points against the first unexpected read. You can name the right grant while citing a different request. When a submitted pair misses either check, the debrief and single-report review explain whether that grant matched that receipt under the original permissions. This comparison carries no extra points.

**Seven receipts, six operational checks.** One retry omits a stored pair. It cannot open the backup even if a grant matches. It is a teaching example and carries no points. The two finding checks refer to the original evidence. An otherwise correct plan with both answers blank earns 80.

A single matching grant can authorize a request in this model. A broad second grant can keep allowing the read after a change to Recovery. **Changes only** includes changes in matching grants, even when the outcome stays the same. The preview reuses the original receipts. **Check grants** rotates the other desk and part number. See [The Backup Key](kms-001.md#model-boundaries) for the limits of the simulation.

**After a pass**, expand **What did each change protect?** Each option restores one starting value and replays the completed batch with all other inputs fixed. The alternative uses the same eight checks. Only jobs that would miss a requirement appear in the explanation. The exercise leaves your score and history intact.

## Check the scoring rules offline

Run all four sets of cases from the project root. They use only Python's standard library and synthetic data. They do not open a browser or write to a practice workspace.

```console
python -m unittest discover -s tests -p "test_*_matrix.py" -v
```

| Exercise | Inputs covered | Combinations | Passing combinations |
| --- | --- | ---: | ---: |
| [IAM-001](../tests/test_iam_matrix.py) | First demo shift, correct findings and prevention, all 15 permission checkboxes | 32,768 | 120 |
| [S3-003](../tests/test_s3_matrix.py) | First demo shift, zero to two copies, all remaining version sets, all event and source choices including blanks | 6,880 | 10 |
| [TRAIL-001](../tests/test_trail_matrix.py) | Nine desk and fault combinations, 12 batches, all eight switch settings, 12 sample prefixes, correct diagnosis | 10,368 | 108 |
| [KMS-001](../tests/test_kms_matrix.py) | Nine desk and fault combinations, six batches, 128 grant plans, correct finding | 6,912 | 54 |

These counts describe the listed inputs. They do not estimate a learner's likelihood of passing. The S3 test allows removal of a practice copy but requires every original. The audit test labels expected activity by actor and operation independently of the selector's path comparison. The KMS test uses an independent table of allowed reads for each combination of labels and matching rule. The matrices do not cover every action sequence, object name or possible AWS authorization path.

For a deeper [KMS citation check](../tests/extended_kms.py), use the optional command below. It tries eight receipt choices and five grant choices, including blank selections, on each of the 6,912 plans and batches above. Expect 276,480 combinations and exactly one passing submission per desk, fault and batch (54 total). It also verifies that changing a citation leaves all seven simulated operations unchanged. This longer test runs separately from the default suite.

```console
python -m unittest discover -s tests -p "extended_kms.py" -v
```

For small examples of differences that a score alone cannot show, try the [equal-score contributor checks](contributing-a-check.md#compare-two-equal-totals).

## Reading a result

**Download progress** on the saved local dashboard captures the current attempt for each incident at the time shown in UTC. An edit makes the previous score historical until your next check. If another tab saves a change during the download, check the refreshed cards before trying again. The summary omits answers and cannot be used to replay a check. For that, keep the individual JSON reports. Disposable demos and AWS sessions do not offer this summary.

When a grade is below 100, the **Review** button in the score panel jumps to the first item that lost points. Use Tab or Shift+Tab to move between these items and any controls within them. IAM groups points by category, so a partial category is included even if some of its decisions passed. S3, TRAIL and KMS list individual checks. If a refreshed S3 inventory differs from the last grade, check recovery again before reviewing the new state.

- **Local** means simulated outcomes. **AWS** means a check of the selected training environment. The [recorded AWS walkthrough](overview.md) and the local screenshots describe separate attempts.
- To check a download, open **Verify a downloaded report** in IAM, TRAIL or KMS. For S3, choose **Verify saved report** after requesting the download. The browser compares the selected file with the current export byte for byte. This checks that your copy matches, including formatting. It does not rerun the grader.
- A score describes one snapshot. Run the checks again after editing in the console. If the server cannot complete an inspection, resolve the reported issue before relying on a saved result.
- Reopening local practice recalculates the current result without adding a history entry. If it differs from the saved grade, the dashboard shows **Recheck needed**. Open the incident and follow **Review saved policy**, **Review saved register** or **Review saved selector**. This opens the saved answers without submitting them. If you are already on that step, inspect your work there. Choose **Validate changes**, **Check recovery** or **Check coverage** to record a fresh grade. Earlier entries remain historical snapshots.
- When the current revision also has an archived submission, the lab checks that the answers agree before showing the grade or offering a replay copy. Different answers can earn the same points and feedback. If the answers disagree, review the retained draft and check again. Older S3 and TRAIL grades without archived inputs still use the ordinary replay. After a later edit, the lab can only verify older submissions against their own saved inputs.
- S3, TRAIL and KMS also check earlier debrief entries against archived submissions when a match is available. The check covers the time, total and individual points. If an entry disagrees, the debrief skips it and keeps the original check numbers. Older workspaces can have a score without a replayable submission. A historical total alone cannot establish which answers earned it.
- Workspace history displays check times in UTC. It skips unreadable dates and S3 replay copies whose inventory and grade times disagree. The original records stay on disk. Downloaded reports are graded on the exercise inputs, independently of the time on the file.
- If a saved grade or its history entry is incomplete, keep the same workspace and check again. When the answers are intact, the grader can reuse them. Incomplete history entries stay on disk and are skipped in the displayed comparisons. If the second check is incomplete, S3, TRAIL and KMS can compare checks 1 and 3 and mark the gap. If the entire earlier S3 history is unreadable, the next local download uses its saved revision (such as `r7`) because the original count is unknown. This does not repair a damaged database or recover a missing draft.
- When a local debrief regains focus, the browser checks the saved attempt and revision. If another tab saved a change, choose **Reload saved attempt** to view the latest work. The previous score and download controls disappear even if the new score is identical. If the server is unavailable, the warning identifies the last snapshot. Choose **Retry connection** to check again without submitting a grade.
- Recalculate a local IAM, S3, TRAIL or KMS JSON report with `python lab.py review report.json --json`. The command ignores the exported score and checks the supplied exercise inputs. A passing recalculation does not authenticate the author, prove the inputs were unchanged or attest to an AWS state.
- S3 exports include a grade snapshot. A combined report can also include confirmed cleanup. Keep exports private because they can identify training resources. A passing grade alone never confirms cleanup.

## Practice a handoff

After a passing local check, expand **Practice a handoff** in the debrief. For IAM-001, stay on **Overview**. Use the latest evidence to judge three statements before reporting to the next shift.

| Choice | When to use it |
| --- | --- |
| Supported | A recorded observation or check establishes the statement. |
| Contradicted | A check or observation establishes the opposite. |
| Unknown | The available evidence cannot settle the question. |

Each choice reveals a reason tied to your case. In IAM, check which roles and actions were actually tested. In S3, separate what dispatch reads from why someone saved a file. In TRAIL, distinguish the test request list from the events delivered to the log. In KMS, explain which copy opened and whether the receipts establish why a request omitted a label.

This optional review resets when you leave the debrief or reload. Choices stay out of scores, downloads and printouts. The written IAM handoff remains a separate field in the incident report.

## Compare two repairs

After a second local grade, open **Compare with previous check** below the score. The debrief replays both checks in place. Read **Submitted changes** alongside the service outcomes, especially if the total did not move. When a history entry is missing, **Compare with last available check** uses the preceding visible grade. For example, a 60/100 S3 repair can change what dispatch reads without restoring the approved file.

This shortcut uses saved revisions from the same attempt. It stays hidden for older records without revision links, the initial worksheet prediction, AWS sessions and unfinished IAM Hard attempts. For a printable comparison or a different pair, use the dashboard.

On the local dashboard, expand **Compare saved reports** and choose **Workspace history**. Pick an incident. The list starts with the two most recent reproducible grades in the active attempt. When at least three checks are available, **Oldest to latest** compares your earliest replayable check with the newest. Choose **Latest two checks** to return to the last pair. For a custom comparison, choose **Earlier check** and **Later check**. The revision advances with edits as well as grades. It distinguishes checks made in the same second. **Refresh list** picks up a new grade from another tab.

Choose **Explain grade** under one check to see its observation, point breakdown and first item to revisit. This works even when only one check can be replayed. In a worksheet, open **Check details and downloads** to see the controls. Use **Print review** to save just that explanation, including its incident, attempt, revision and original UTC check time. If a saved check changed since the list opened, refresh the list before trying again.

The server replays each grade before listing it. It checks both grades again before comparing and asks for a refresh if a selected score or check time has changed. You can compare a previous success with a later regression even if your current edits have no grade. IAM uses saved validations. S3, TRAIL and KMS can replay checks recorded in builds that saved the supporting answers. A score alone cannot reconstruct an older check. Temporary demos show only the current attempt. Download the checks you need before restarting or stopping a demo.

### Recover a missed download

1. Open **All incidents → Compare saved reports → Workspace history** and choose the incident.
2. If you restarted in saved local practice, use **Saved attempt** to select an earlier attempt. This menu appears when an older attempt has a local check record. An ungraded attempt or a legacy total alone does not add an entry.
3. Select **Download replay copy** below the check you want. This also works with just one grade. The server rechecks the saved answers and score for that revision. It leaves your current draft untouched.
4. To work on that repair again, [open the downloaded grade in a temporary demo](demo.md#continue-from-a-saved-report). To go back to the current list, select the attempt marked **Current**.

Each comparison stays inside one attempt. For two attempts with the same evidence, download a check from each and use **Downloaded files**. If another tab restarts the incident, reload the dashboard and choose the attempt again.

A file such as `s3-003-local-replay-a1-r4-score100.json` contains the answers, the grade and the check time for one revision. Keep it private. It omits the rest of the attempt history. The `replayCopy` field identifies this export. Use it with **Downloaded files** or `python lab.py review FILE --compare`. The debrief's byte comparison expects the original download and will report that a replay copy differs.

### Recover without opening the lab

If a saved draft will not open, keep the original workspace. List the local grades that still replay. Replace `s3-003` with `iam-001`, `trail-001` or `kms-001` as needed.

```sh
python lab.py reports s3-003
```

Find the attempt and revision on the **same line** as the check you want. For example, if the list includes attempt 1, revision 4 at 60 points, use those numbers to save a new file and check it.

```sh
python lab.py reports s3-003 --attempt 1 --revision 4 --output s3-003-local-replay-a1-r4-score60.json
python lab.py review s3-003-local-replay-a1-r4-score60.json --compare
python lab.py demo --from-report s3-003-local-replay-a1-r4-score60.json
```

If you started practice with `--workspace DIR`, put the same option before `reports`. Choose an existing destination folder and an unused JSON filename. This exports the submitted answers. You can work on a temporary copy while keeping the original practice folder intact.

The list checks each attempt separately, newest first. Use `--attempt N` to narrow it and `--json` for metadata without answers. A partial attempt may have verified earlier submissions even if its latest draft cannot be read. A missing archive, unreadable attempt, legacy total or grade that differs on replay cannot supply a verified copy. This command cannot recover unsaved edits, live AWS checks or a demo that has already closed.

### Compare downloaded files

Save a local JSON report before and after a change in the same shift. New local report names include the attempt (`a1`), the IAM revision (`r8`) or check number (`g2`), and the score (`score80`). Renaming the files does not change the replay. On the offline dashboard, open **Compare saved reports**. Select the earlier download as **Baseline report** and the later one as **Current report**, then choose **Compare grades**. Use **Clear files** to forget both selections. Your downloads and saved progress stay intact.

The local server replays the reports in memory. Use the CLI for files over 256 KiB. Put the report you want to evaluate first and the baseline after `--against`. Substitute the actual filenames.

```console
python lab.py review "after.json" --against "before.json"
```

For example, save the 100-point S3 repair in the [five-minute demo](demo.md), then save the 80-point result after removing one original in the simulator. In the full walkthrough, the second copy is the approved register. The two ordinary reads agree. The version inventory explains the loss. If you skipped the first copy, your version ID will differ. For a wrong copy, look for the fields that differ from the receipt. If there is no current register, the comparison reports that separately.

```text
S3-003 | Both saved grades match local replay.
Baseline -> current | 100/100 -> 80/100 (-20)
Current repair | Needs work
Evidence intact | 20 -> 0 points
Submitted changes | Baseline -> current
Removed versions | None -> local-r03
Dispatch reader | approved -> approved
Baseline read | local-copy-2 (r01) | Matches receipt
Current read | local-copy-2 (r01) | Matches receipt
Original version IDs only in baseline | local-r03
```

**Submitted changes** separates your edits from the effects of those edits. In the CLI JSON, `edits` lists changed answers and `changes` lists point differences. A change can appear in one list without appearing in the other.

- In S3, selecting a recovery source does not copy the register. Check the copy contents in order and the version that dispatch actually read. Copying a copy records the matching original content. The comparison cannot tell which button made that copy.
- In IAM, the order in which you select policies, duties and citations does not affect the answer. The comparison uses the role and policy names from the shift.
- In TRAIL, quotation marks show the exact start and end of an object prefix. A trailing space matters. A new verification batch alone does not change an answer.
- In KMS, compare the same job across batches. Look for changes in matching grants as well as changes to who could open each copy.

IAM comparisons include changed access decisions. When the grants change but the same duty remains allowed, the comparison lists the policies before and after the edit. **Must be denied** marks a remaining violation. **Required for service** confirms that legitimate work can continue.

TRAIL comparisons show each batch number and match the six activities by actor and operation. Event IDs, order and object names can change between batches. For example, two selectors can each record just one of the two required writes. Both earn zero for **Production writes**. If the second selector loses the Intake write and captures the Reviewer write, the comparison shows both changes. For out-of-scope activity, **overcollected → excluded** is an improvement.

**Print comparison** opens the browser print dialog after both grades match. The printout keeps the two scores, the current repair verdict and the differences. It leaves out local filenames, other incident cards and file controls. A matching replay can still show **Needs work** when the supplied repair falls short.

Both grades must match a fresh replay before the tool shows differences. Exit codes 0 and 1 describe the current repair (passed or incomplete). Code 2 means the files cannot be compared, including a different shift or missing seed. Code 3 identifies inconsistent saved grades. Add `--json` for structured output. The order comes from your command. Matching shifts do not establish a common author, workspace or sequence of events.

In the KMS worksheet both repairs earn 85. Plan B blocks the manifest and loses the next part. The comparison shows 15 points gained for **Other record type** and 15 lost for **Incremental restore**. A changed part number alone does not count as a changed decision.

## Compare a downloaded grade

In **Compare saved reports → Downloaded files**, select one completed JSON report in either field. Choose **Review report**. The local grader recalculates each check. The report review lists the evidence behind the score and the first check that lost points. **Print review** includes the result and any disagreement with the saved grade.

- **Saved grade matches replay** means the recorded checks agree with the supplied answers. A partial repair can match perfectly and still need work.
- **Saved grade differs from replay** identifies fields that disagree. Only recalculated points appear. Check the original download and grader version. A difference alone cannot explain why the two results disagree.
- To check that your file is byte-for-byte identical to the export still open in the debrief, use [the download check](#reading-a-result) instead. It runs entirely in the browser.

Select a second file to switch to **Compare grades** or choose **Clear files** to remove the selection. Neither action changes the original files or practice progress. For a report larger than 256 KiB, run the CLI below from the project folder. Replace `report.json` with the actual path.

| If you have this file | How to get a grade |
| --- | --- |
| A temporary download such as `report.json.crdownload` | Wait for the browser to finish and choose the completed file. |
| An interrupted-work backup | Reopen the same attempt, review the pending answers and run the check. A backup can lack the information that identifies the shift. |
| An IAM policy | Open **Export and print** in the IAM-001 debrief and choose **Report**. |
| A TRAIL selector draft or JSON Lines log | Run **Check coverage** and choose **Download report**. An exported log contains only delivered events. |
| A KMS original evidence file | Use [`demo --from-evidence`](kms-001.md#start-the-same-shift-without-answers) to start the same case without answers. |
| A KMS draft or backup with a shift number | Use [`demo --from-draft`](kms-001.md#pause-before-grading), then choose **Check grants** and download the graded report. |
| An AWS result | Review the original snapshot. Only a fresh check in the training environment can confirm the current state. |

Both commands below require a completed local report for grade comparison. If the input cannot be reviewed, the CLI returns code 2 and no score.

```console
python lab.py review report.json --compare
python lab.py review report.json --compare --json
```

The grader first calculates a new result from the exercise inputs. It then compares the saved `report` with the new grade. A match can describe a partial repair. A mismatch can occur even with the same score, for example when the audit log contains different events. The JSON response includes `comparison.matches` and the affected sections in `comparison.differences`.

| Exit code | Meaning with `--compare` |
| --- | --- |
| 0 | The saved and recalculated grades match and the repair passed. |
| 1 | The grades match and the repair still needs work. |
| 2 | The input could not be reviewed. Choose a complete local JSON report. |
| 3 | The saved grade differs from the new result. Check the listed sections and the grader version. |

The comparison ignores the time the grader ran and the S3 inventory observation time. It retains event times and checks individual decisions and explanations. It does not compare the whole file, authenticate its origin, or verify AWS activity. To see the new score alone, omit `--compare`. For an exact file comparison, use the verification control in the browser.

[Home](../README.md) · [IAM practice](iam-001.md) · [S3 practice](s3-003.md) · [Audit practice](trail-001.md) · [Backup key practice](kms-001.md)
