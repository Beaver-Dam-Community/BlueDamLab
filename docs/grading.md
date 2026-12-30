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

## Reading a result

When a grade is below 100, the **Review** button in the score panel jumps to the first item that lost points. Use Tab or Shift+Tab to move between these items and any controls within them. IAM groups points by category, so a partial category is included even if some of its decisions passed. S3 and TRAIL list individual checks. If a refreshed S3 inventory differs from the last grade, check recovery again before reviewing the new state.

- **Local** means simulated outcomes. **AWS** means a check of the selected training environment. The [recorded AWS walkthrough](overview.md) and the local screenshots describe separate attempts.
- To check a download, open **Verify a downloaded report** in IAM or TRAIL. For S3, choose **Verify saved report** after requesting the download. The browser compares the selected file with the current export byte for byte. This checks that your copy matches, including formatting. It does not rerun the grader.
- A score describes one snapshot. Run the checks again after editing in the console. If the server cannot complete an inspection, resolve the reported issue before relying on a saved result.
- Reopening local practice recalculates the current result without adding a history entry. If it differs from the saved grade, the dashboard shows **Recheck needed**. Open the incident and run the check again. Earlier entries remain historical snapshots.
- When a local debrief regains focus, the browser checks the saved attempt and revision. If another tab saved a change, choose **Reload saved attempt** to view the latest work. The previous score and download controls disappear even if the new score is identical. If the server is unavailable, the warning identifies the last snapshot. Choose **Retry connection** to check again without submitting a grade.
- Recalculate a local IAM, S3 or TRAIL JSON report with `python lab.py review report.json --json`. The command ignores the exported score and checks the supplied exercise inputs. A passing recalculation does not authenticate the author, prove the inputs were unchanged or attest to an AWS state.
- S3 exports include a grade snapshot. A combined report can also include confirmed cleanup. Keep exports private because they can identify training resources. A passing grade alone never confirms cleanup.

## Compare a downloaded grade

Save the JSON report from a local debrief. In the project folder, replace `report.json` with its path. The original file stays unchanged.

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

[Home](../README.md) · [IAM practice](iam-001.md) · [S3 practice](s3-003.md) · [Audit practice](trail-001.md)
