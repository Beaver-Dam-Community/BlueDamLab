# Keep evidence while clearing temporary exports

Billing says pending receipts disappear before reconciliation. Dispatch sees temporary packs clearing on time. An investigator has also found a case file in the cleanup queue. Can you correct the schedule without letting unpaid receipts accumulate forever?

## Dispatch agreement

Compare the two receipts in the [dispatch journal inputs](sweeps.json). They arrived at the same time. Check what happens to each on days 29 and 30 after your first edit. Apply the agreement to future keys as well.

| Key prefix | Dispatch requirement |
|---|---|
| `evidence/` | Keep every investigation file indefinitely. |
| `exports/tmp/` | Keep every temporary pack through day 6. All become eligible for cleanup on day 7. |
| `receipts/` | Keep every receipt through day 29. All become eligible on day 30. |
| `exports/final/` | Keep every signed export indefinitely. |

## Review a schedule

Run `python lab.py web retention-001 --predict-first`. Predict the results for all six requirements. **Some eligible** means a family contains both eligible and retained keys at that checkpoint. The grader checks the entire prefix, including names you have never seen. Inspect the evidence for a key and the rule that first scheduled it.

Open **After the review-room cleanup** to investigate a narrow exception. **Unsettled month-end receipts** starts at the same score and leaves a different job unfinished. If you want to return later, download your unfinished worksheet.

## Edit the rules

Each entry in `rules` has a name, an `enabled` flag, a case-sensitive text `prefix` and a positive integer `days`. The empty prefix matches every key. A trailing slash is an ordinary character in the prefix. When schedules overlap, the shortest enabled deadline determines eligibility. Disabling a rule removes its contribution to every matching key.

Select **Open this policy in the editor**, then **Edit expiration schedules**. Change a prefix, adjust its day count or disable a schedule. **Apply and grade** shows the effect of the edit. To create a rule, fill the **Add a schedule** row. Check both the last day a family must be retained and the first day all its objects should be eligible. Review the signed exports as well as the temporary packs after changing an export filter.

## Trace one object

Expand **Trace an object** underneath the settings. In **After the review-room cleanup**, check `evidence/review/ticket-17.json` on day 2. Then remove `review/` from its key and check again. Each trace lists the enabled rules that reach that exact key, their prefixes and the earliest eligible day.

```console
python lab.py preview retention-001 --settings scenarios/easy/retention-001/review-cleanup.json --expiration evidence/review/ticket-17.json 2
```

## Replay the dispatch queue

Select **Review event log** in the editor. Compare `temporary-before` with `temporary-at-boundary`. They inspect the same key one second apart. Then compare `receipt-settled` and `receipt-pending` in the month-end handover. Each event shows the UTC timestamps, policy day, decision and matching schedules in earliest-deadline order. The events are observations from the fictional dispatch desk. [Dispatch sweep inputs](sweeps.json)

To compare the journal for your saved settings with the starter, run `python lab.py preview retention-001 --events --compare`. The six family-wide grade checks also cover keys outside this journal.

The local exercise models expiration eligibility for current, unversioned objects at policy-day checkpoints. S3 computes date boundaries in UTC and performs expiration asynchronously. A queued object may still be visible. The exercise uses synthetic keys and does not delete files. [S3 lifecycle timing](https://docs.aws.amazon.com/AmazonS3/latest/userguide/intro-lifecycle-rules.html) · [Expiration behavior](https://docs.aws.amazon.com/AmazonS3/latest/userguide/lifecycle-expire-general-considerations.html)
