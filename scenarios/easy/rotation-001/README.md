# Rotate a worker credential without interrupting orders

Two workers read an orders ledger. A new worker loads the current credential version. A running worker has cached the previous version. Decide when to promote the pending version, retire the old service binding and refresh the worker. The target is a successful read of the orders record `orders-verified-17`.

## Handover rehearsals

| Pending version | What the local service can return | Required outcome |
|---|---|---|
| Ready for orders | The orders record | Test and promote v2. Both workers must read through v2 and a direct read with v1 must fail. |
| Unregistered | No record | Keep v1 current and serving the orders record. |
| Bound to the training ledger | A valid training record | Keep v1 current and serving the orders record. |

## Edit the handover

In the browser, select **Edit the credential handover**, choose one option for each decision and select **Apply and grade**. The same values are available in the JSON editor.

- `promote_when` accepts `created`, `any-read` or `expected-read`. The last choice compares the candidate's read with the orders record.
- `retire_previous` accepts `before-check`, `after-promotion` or `keep`. Retiring a version removes that version's binding in the local service.
- `worker_refresh` accepts `never` or `on-denial`. A refreshing worker reloads the current version and retries the denied read once.

The strings v1 and v2 identify versions. The exercise uses synthetic records and needs no credential values.

Select **Review event log** in the browser or run `python lab.py preview rotation-001 --events` for one record per rehearsal. Compare the candidate probe, current version and both workers' reads. The cached worker's entry shows its first read, whether it refreshed, and its final read.

## Source

AWS documents testing a pending secret before moving the current label. The two workers, ledgers, cache policy and service-side retirement rule are specific to this exercise. [AWS Secrets Manager rotation steps](https://docs.aws.amazon.com/secretsmanager/latest/userguide/rotate-secrets_lambda-functions.html)
