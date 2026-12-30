# Trace a permission to its assigned policies

The operator's 08:51 change has two independent grants. Both `shift-handover` and `access-desk` include `update-access`. The access owner can also publish through `shift-handover`, although there is no release event under that role.

In the shift log, only the release operator used the other desk's write permission. The access owner's ability to publish was still present. A policy built only from that shift's records would also miss the access owner's legitimate status reads. AWS recommends using activity information to refine grants and checking CloudTrail to determine the outcome of an actual request. The local shift records include their own recorded decisions. [AWS guidance on last accessed information](https://docs.aws.amazon.com/IAM/latest/UserGuide/access_policies_last-accessed.html)

Keep only `view-status` in `shift-handover` and grade again. Five checks pass. The operator still holds `access-desk`. Detach that policy from the operator and leave it attached to the access owner. Both roles can still read the current release. The narrower desk policies already give each role its own write action.

Another correction is to assign each role just its own desk policy and add `view-status` to each desk policy. Removing just the shared assignment would close the cross-role writes but also remove both status reads. Use the before-and-after report to spot this regression.

## Compare the two handovers

**Weekend coverage** passes five checks. Both `coverage` and `handover-notes` let the release operator update the register. Detach just `coverage` from that operator and grade again. The remaining grant appears by name in the evidence. Removing the other attachment from the same operator closes the gap, while the access owner keeps its own `coverage` assignment.

**Return to weekday duties** also passes five checks. Here the release operator cannot publish. The `release-desk` policy already grants the action, but nobody holds it. Attaching it to the release operator restores publication. In both handovers, predicting all six outcomes correctly leaves the policy grade at five until you change the assignments.

The six checks cover every role and action in the exercise. Each decision lists all assigned policies that supply the grant, so you can trace overlapping permissions. This local model covers additive role policies. Actual AWS authorization can also depend on explicit denies, resource policies, permissions boundaries and organization policies. [AWS policy evaluation logic](https://docs.aws.amazon.com/IAM/latest/UserGuide/reference_policies_evaluation-logic.html)
