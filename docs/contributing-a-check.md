# Contribute a check in three minutes

A team asks to keep its staging folder out of the production audit log. An intake worker still needs a receipt for every production write. Can one selector satisfy both?

Use the [runnable example](../tests/test_trail_contribution.py) to try a new case against the TRAIL-001 replay engine. It runs offline with standard Python, in memory. It leaves the learner's six receipts, saved grades and scoring rules unchanged.

## Predict the result

All four records refer to the fictional `bdl-claims` bucket. The approved prefix ends in `claims/`. Decide what belongs in the log before running the tests.

| Receipt | Operation | Key | Expected |
| --- | --- | --- | --- |
| EV-901 | Read | `claims/staging/manifest.json` | Record |
| EV-902 | Read | `claims-staging/manifest.json` | Skip |
| EV-903 | Write | `claims/intake/new.json` | Record |
| EV-904 | Write | `claims-staging/new.json` | Skip |

The word “staging” appears on both sides of the boundary. The first slash decides which folder owns the file.

## Run the example

From the extracted project folder, run

```console
python -m unittest discover -s tests -p test_trail_contribution.py -v
```

All three tests should pass. Two deliberately use incomplete repairs. A passing test means the check caught exactly the expected mistake.

| Prefix ending | Missing receipts | Extra receipts |
| --- | --- | --- |
| `claims/` | None | None |
| `claims` | None | EV-902, EV-904 |
| `claims/staging/` | EV-903 | None |

## Try a change

1. Add a read of `claims/returns/review.json` as EV-905 using the existing `event` helper. Run the tests. Two tests should fail. The broad and correct selectors now return a receipt the expected set does not mention.
2. Decide whether that read belongs in the approved folder. Add EV-905 to `self.expected`. One test still fails because the narrow selector misses it. Update the expected missing set in that test and rerun.
3. Explain the business consequence in the pull request. An auditor looking only at the staging subfolder could miss both intake writes and reviews of returns.

Keep the expected IDs independent of the code that selects records. Calling the same prefix test to calculate both sides could hide the very mistake you want to catch. Use synthetic data and include one valid repair, one overbroad repair and one repair that breaks required activity.

## Try a different incident

The other two exercises use the same pattern. State the business requirement first, then change one condition in memory and compare the actual outcome with your prediction.

### IAM-001 · Preserve a quiet duty

In [the IAM example](../tests/test_iam_contribution.py), both desks need status reads, and each has one write of its own. The first solution shares a read policy. The second moves that read into each desk's policy. Both score 100. Removing the owner's read still stops both unwanted writes, yet the score falls to 95 because the owner can no longer check status.

Try moving the missing read to the other desk. Before running the test, change the expected missing pair to `("release-operator", "view-status")`. The score is still 95. Checking the exact set of allowed duties catches mistakes that a total alone would miss.

### S3-003 · Separate the reader from the file

In [the S3 example](../tests/test_s3_contribution.py), the approved copy and original have the same bytes and different version IDs. Simulating an unavailable dispatch reader costs 10 points. Keeping the reader healthy while dropping the original from the in-memory inventory costs 20.

Try both changes in the same test. Expect `{"Dispatch reader", "Evidence intact"}` and 70 points. The approved copy remains current, so the contents check should still pass. Keep these experiments in the in-memory fixture.

### KMS-001 · A future backup gains a label

The recovery lead wants a restore to keep working when the next part also carries `Volume=blue`. Open [the example](../tests/test_kms_contribution.py). The grant requires `Desk=Dispatch` and `Kind=backup`. Predict two things for each row. Does the grant match? Can the job open the stored copy?

| Proposed rule | Request labels | Matching grants | Result |
| --- | --- | --- | --- |
| Subset | All four original pairs | Recovery | Opened |
| Equals | All four original pairs | None | Denied |
| Subset | All except Volume | Recovery | Context mismatch |
| Subset plus Continuity | All four with a different Volume | Recovery and Continuity | Context mismatch |

Try changing the last request to `Volume=blue`. Predict which column changes. The exercise adds a pair only to its test receipt, leaving published shifts and downloaded reports reproducible.

## Compare two equal totals

A total can stay the same when a repair moves the problem. Use [the equal-score examples](../tests/test_equal_scores_contribution.py) to practice testing the explanation. Each example creates two fictional local reports in memory and replays both with `pair_review`.

| Pair | What stays the same | What the comparison must explain |
| --- | --- | --- |
| IAM-001 · 95 → 95 | Each category earns the same points. | The owner gets the required status read back. The release operator loses it. Check `access` even when `changes` is empty. |
| S3-003 · 90 → 90 | Dispatch reads the same approved copy with all originals present. | The incident event gets corrected but the selected recovery source becomes wrong. Check the two opposite point changes. |
| TRAIL-001 · 90 → 90 | Both batches contain the required object operations. | The diagnosis improves but the management change goes missing. Check `coverage` for the audit lead's `UpdateTrail`. |
| KMS-001 · 85 → 85 | Both changes turn an open read into a denial. | One closes the manifest and one prevents an incremental restore. Compare the expected result in `keyUsage` before calling either change an improvement. |

Try reversing the two IAM arguments to `compare`. Predict which desk loses the read. The total and categories still match, so a test that checks only points will miss the reversal. Swap the expected before and after decisions for both desks and rerun.

Run all sixteen examples from the project root with standard Python.

```console
python -m unittest discover -s tests -p "test_*_contribution.py" -v
```

## Before changing the grader

These examples leave the learner incidents unchanged. A change to production fixtures or scoring needs a separate review of [older report compatibility](grading.md#compare-a-downloaded-grade) and the [demo walkthrough](demo.md).
