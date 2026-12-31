# TRAIL-001 · The Missing Audit Trail

**Easy · Offline · About 5–10 minutes**

Six successful operations appear on the desk's receipts. Only some reached the audit log. A missing record can be a collection gap or a deliberate exclusion. Determine which is which before changing the selector.

## Start a shift

Use the current main branch. In the folder containing `lab.py`, run `python lab.py web trail-001`. Open the printed address. Python 3.9+ with SQLite and a browser are enough. This case never connects to AWS. The original v0.1.0-alpha archive predates the web incident.

The dashboard also links to **TRAIL-001**. Use `python lab.py demo` to rehearse a repeatable first shift in a temporary workspace. Ctrl+C in demo mode discards the database. Regular practice stores attempts in `.lab/trail-001.local.sqlite3`.

## Work the case

Open **Practice guide** for a hint about the current step and a breakdown of the 100 points. In **Selectors**, expand **Try a sample prefix**. Predict how many files match `ready`, `ready/` and `ready/east/`, then compare the highlighted characters. These fictional files stay separate from your answers and score.

1. **Briefing.** Read the audit lead's scope. In this exercise, a management event records a trail configuration change. A data event records an object read or write. Only the approved production folder belongs in the S3 review.
2. **Evidence.** Inspect the delivered events, then filter by **Skipped**. Highlighted text marks the matching folder or the part of the name that differs. Read the path and time before selecting the first missing required record. If a filter hides your choice, **Show selected record** restores the full list and focuses that receipt. Pick the cause that explains every gap.
3. **Selectors.** Predict which receipts will change before editing. Each arrow compares the original delivery with the draft. Choose **Changes only** to inspect newly included and newly excluded events. An extra record can belong to another team. **Restore settings** preserves your diagnosis. If pasted text contains hidden formatting such as a zero-width space, the editor removes it and shows a notice. Check the visible prefix. Ordinary spaces, letter case, asterisks and slashes still count literally.
4. **Debrief.** Choose **Check coverage**. Every check uses six operations with fresh IDs and filenames. The review subfolder and operation order rotate while the original receipts stay fixed. Compare **Required activity** with **Outside scope**. A complete set of required events can still include an unrelated record. Choose **Mismatches only** to isolate missed or extra events. Printing includes all six records. Use **Review evidence** or **Review selectors** to retry. The [eight checks](grading.md#trail-001) explain points gained or lost.

![Selector replay showing the archivist’s read recorded because the draft prefix lacks a trailing slash](screenshots/trail-replay.png)

## Review the handoff

Choose **Download report** next to the score to save your findings, selector, original receipts, preview, verification results and score history as JSON. **Verify a downloaded report** compares the exact download with the current grade in your browser. **Export log** saves only delivered verification events as JSON Lines. An empty log is possible. **Print report** includes all six verification requests, even with **Mismatches only** selected. The lab knows which requests it generated. In an investigation, a log alone cannot establish which requests were never recorded.

To compare two checks, match each actor and operation across the two batches. For example, the Archivist and Reviewer both use `GetObject`. One reads an excluded archive and the other reads a required production key. Their order, event IDs and object names can change.

To recalculate a JSON report, replace the example path with your filename.

```console
python lab.py review trail-001-local-report-a1-g1-score70.json
python lab.py review trail-001-local-report-a1-g1-score70.json --compare
```

The CLI reconstructs the shift from its seed and the verification batch number. It calculates the grade independently of the saved points. Earlier reports without a batch number use the original records and explanations. With `--compare`, exit codes are 0 for a matching pass, 1 for a matching partial repair, 2 for invalid input and 3 for a mismatch. This check cannot authenticate the file's origin or establish what happened in a real account.

**Restart lab** opens a new attempt. Choose **New shift** for a different fault or **Repeat this shift** to practice with the same receipts, initial selectors and first verification batch. Export first. Earlier attempts stay in the regular database. If another tab saves first, download the unsaved draft before reloading the current one. Returning to the same browser address restores the last step when storage is available.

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
