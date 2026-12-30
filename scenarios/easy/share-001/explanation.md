# Limit the resource, operation and lifetime

The partner's task requires read access to one catalog for one hour. Sharing the entire store also exposes the internal price list. Even with the right file selected, write permission lets the partner overwrite the catalog. Shortening the lifetime still leaves those permissions active until expiry.

Set the target to the catalog, allow only reads and give the link a 60-minute lifetime. Downloads should work at 59 minutes and 59 seconds and stop at 60 minutes. Immediate expiry blocks the legitimate download too.

In the unsigned worksheet, set `sr` to `b`, select the full catalog path and set `sp` to `r`. On 15 September 2026, the partner's access window opens at 09:00 UTC and closes at 10:00 UTC. A start one second early grants access before handover. An expiry one second late still allows a download at the cutoff. Writing the same instants as 18:00 and 19:00 with a `+09:00` offset produces the same results.
