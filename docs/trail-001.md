# TRAIL-001 · The Missing Audit Trail

**Easy · Offline · About 5–10 minutes**

Six successful operations appear on the desk's receipts. Only some reached the audit log. A missing record can be a collection gap or a deliberate exclusion. Determine which is which before changing the selector.

## Start a shift

Use the current main branch. In the folder containing `lab.py`, run `python lab.py web trail-001`. Open the printed address. Python 3.9+ with SQLite and a browser are enough. This case never connects to AWS. The original v0.1.0-alpha archive predates the web incident.

The dashboard also links to **TRAIL-001**. Use `python lab.py demo` to rehearse a repeatable first shift in a temporary workspace. Ctrl+C in demo mode discards the database. Regular practice stores attempts in `.lab/trail-001.local.sqlite3`.

## Work the case

1. **Briefing.** Read the audit lead's scope. The trail must capture configuration changes. For S3, only the approved production folder belongs in this review.
2. **Evidence.** Inspect the delivered events, then filter the receipts by **Skipped**. Read the object path and time before selecting the first missing required record. Pick the cause that explains every gap. Original evidence stays fixed while you edit.
3. **Selectors.** Review the management and object switches. Compare the literal ARN prefix with the approved folder. Replay updates automatically. The left side of each arrow shows original delivery. The right side shows what your draft would record. **Restore settings** restores the original selector and preserves your diagnosis.
4. **Debrief.** Choose **Check coverage**. Python generates a separate verification batch with a different file and a new subfolder. Compare expected and observed delivery for each operation. Use **Review evidence** or **Review selectors** and repeat. The [eight checks](grading.md#trail-001) explain points gained or lost.

![Local selector editor showing the effect of a draft on the original receipts](screenshots/trail-replay.png)

## Review the handoff

**Download report** saves your findings, selector, original receipts, preview, verification results and score history as JSON. **Verify a downloaded report** compares the exact download with the current grade in your browser. **Export log** saves only delivered verification events as JSON Lines. An empty log is possible. **Print report** opens the browser print dialog.

To recalculate a JSON report, replace the example path with your filename.

```console
python lab.py review trail-001-local-report-a1-g1.json
python lab.py review trail-001-local-report-a1-g1.json --json
```

The CLI reconstructs the shift from its seed and grades the draft again. It ignores stored points. Exit codes are 0 for a pass, 1 for a partial repair and 2 for invalid input. This is a reproducibility check. It cannot authenticate the file's origin or establish what happened in a real account.

**Restart lab** opens a new attempt with a different fault. Export first. Earlier attempts stay in the regular database. If another tab saves first, download the unsaved draft before reloading the current one. Returning to the same browser address restores the last step when storage is available.

<details>
<summary>Facilitator walkthrough · repeatable demo shift</summary>

In the first demo shift, the archive read is intentionally absent. The required production read at 09:10 UTC is missing. Select EV-103 and the diagnosis about object reads. Leave management and write capture enabled. Turn on reads and try the approved path without its final slash. The archive now enters the log. This earns **70/100** despite capturing every required event.

Restore the final slash, then check again. The four required records arrive and the two unrelated records stay out. **100/100** means future coverage was restored in this exercise. The original missing record stays missing. Keep the receipts for the handoff.

</details>

## Model boundaries

The model uses one simulated management write and two S3 data operations. A switch selects reads or writes, then a case-sensitive literal prefix matches the object ARN. It represents one collection rule. Wildcards have no special meaning. An empty prefix selects no objects. The exercise does not model delivery latency, multiple trails, pricing, IAM evaluation or recovery of historical events.

AWS describes [management events](https://docs.aws.amazon.com/awscloudtrail/latest/userguide/logging-management-events-with-cloudtrail.html), [S3 data events](https://docs.aws.amazon.com/awscloudtrail/latest/userguide/logging-data-events-with-cloudtrail.html) and [advanced field selectors](https://docs.aws.amazon.com/awscloudtrail/latest/APIReference/API_AdvancedFieldSelector.html). The desks, receipts, selector model and grader are original training material.

The [classic worksheet](../scenarios/easy/trail-001/README.md) remains available via `python lab.py web --classic trail-001`. Its files, settings and grade history are separate from this investigation.

[Dashboard](../README.md) · [Grading](grading.md#trail-001) · [Implementation](../incident/trail.py)
