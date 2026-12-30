# Rehearse success and failure before retiring the previous version

Select `expected-read` to compare the pending version's read with the orders record. A successful connection to the training ledger is insufficient. If the comparison fails, the current label stays on v1.

Select `after-promotion` for retirement. Removing the old service binding ahead of the test can interrupt a working deployment when v2 is unavailable. Keeping both bindings forever lets the old version continue reading after a successful change.

Select `on-denial` for the running worker. On a healthy rollout, its first read with cached v1 fails. It reloads v2 and verifies the same orders record as a new worker. In the failed rehearsals v1 remains usable.

Changing a version label and disabling a credential at the service are separate decisions in this model. The grade exercises local reads and compares the returned records.
