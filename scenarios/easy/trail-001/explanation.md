# Check what reaches the audit trail

The starter captures creation of the review trail. A request to read or update a claims file belongs to the data category, so a working management record provides no evidence that either object operation was collected.

Keep management writes enabled, select both object activities and use the prefix `arn:aws:s3:::cdl-claims-desk/claims/`. The bucket name separates production from the sandbox. The final slash separates `claims/` from `claims-archive/`.

Two narrowly named object prefixes can cover both positive examples and still omit tomorrow's file. The sixth check looks at the configured coverage of future names. An additional prefix already inside the intended folder is redundant and still earns full credit. An extra prefix in another bucket expands collection beyond the review.

The records are synthetic inputs to a local selector. The grader reports its decisions for those inputs. Delivery latency, provider billing and trail delivery to cloud storage require a real integration test. The separate `alerts-001` exercise starts with collected events and decides which ones should notify an on-call responder.
