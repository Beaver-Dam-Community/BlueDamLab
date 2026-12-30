# Trace a key to its earliest expiration rule

The seasonal rule has an empty prefix and a 14-day deadline. It reaches investigation files, signed exports and receipts. The temporary packs already have a shorter seven-day deadline, so changing their rule alone cannot recover the other three requirements.

Disable the seasonal rule and grade again. The early expiration stops, but pending receipts now have no deadline. The wider rule was hiding a gap in the remaining schedule. Change `receipts/settled/` to `receipts/` and leave the temporary schedule alone. Temporary packs first become eligible on day 7, and receipts on day 30. Evidence and signed exports then have no enabled expiration rule. Removing every rule would leave both cleanup queues empty.

## Find the exception

In **After the review-room cleanup**, most evidence stays available. A two-day rule still reaches `evidence/review/`. A check against only a typical ticket would miss it. Trace the second key in the failed check to that rule. Disable it or move it to a prefix that actually holds disposable files.

In **Unsettled month-end receipts**, the rule reaches `receipts/settled/`. The rest of the receipts have no deadline. Changing the day count on that rule cannot make a pending receipt match. Broaden its prefix to `receipts/` and check the day-29 and day-30 results together.

For a prefix-only rule, coverage works in two directions. A shorter matching prefix reaches every key in a family. A rule whose prefix begins inside that family can reach just part of it. The grader examines both directions, so adding rules for the example filenames alone cannot pass a family-wide cleanup requirement. When several rules share the earliest deadline, the evidence names the alphabetically first rule at that deadline. [AWS guidance on overlapping expiration filters](https://docs.aws.amazon.com/AmazonS3/latest/userguide/lifecycle-conflicts.html)
