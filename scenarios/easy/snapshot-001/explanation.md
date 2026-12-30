# Remove the old grants and rehearse recovery

Start with the named agreement. Only the recovery account needs a grant on `catalog-west`. Remove the retired account from that snapshot. Give `catalog-east` and `ledger-east` empty permission arrays. Keep a regional mode that blocks new public grants in each region.

Grade again. The recovery partner should read `catalog-release-018` from the western copy. A denial on this check means the maintenance window would fail even if the other snapshots are private.

Try restoring the old public grant on `catalog-east` while both regions block all sharing. Current public restores are denied, but the mode-change rehearsal still finds the stored grant. Conversely, removing every public entry while leaving the west region unblocked keeps today's snapshots private while allowing a new public grant there.

The local model assumes the partner has its own permission to create volumes. The drill measures access to the source snapshot and the contents recovered through that access. [AWS snapshot sharing considerations](https://docs.aws.amazon.com/ebs/latest/userguide/block-public-access-snapshots.html)
