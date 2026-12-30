# Narrow a file-sharing link

A partner needs one hour to download `release/catalog.csv`. The same store holds the internal file `internal/prices.csv`. Review the link's scope, permitted operations and lifetime.

## Requirements

- Allow catalog reads from 09:00 UTC on 15 September 2026 until the end of the agreed hour. Deny reads before the handover.
- Deny reads of internal prices and writes to the catalog.
- Expire the link exactly 60 minutes after issuance.

| Field | Meaning |
|---|---|
| `target` | One exact file path, or `*` for the entire store. |
| `permissions` | An array of allowed operations, `read` and/or `write`. An empty array denies all operations. |
| `valid_minutes` | Nonnegative integer lifetime in minutes. Zero expires the link immediately. |

The grader evaluates six synthetic requests against a fixed clock. The simple settings above use 09:00 UTC as their start time.

## Practice with storage sharing fields

For a second way to solve the same exercise, make a copy of [worksheet.json](worksheet.json). It describes the initial sharing agreement using selected Azure Blob Storage service SAS fields. Grade the shipped worksheet from the repository root, then replace the path with the one to your edited copy.

```console
python lab.py grade share-001 --settings scenarios/easy/share-001/worksheet.json --compare
```

| Worksheet field | Meaning in this exercise |
|---|---|
| `resource_path` | Container name or full blob path within `partner-delivery`, such as `partner-delivery/release/catalog.csv`. |
| `sr` | `b` selects one blob. `c` selects the entire container. |
| `sp` | `r` grants read, `w` grants write and `rw` grants both. |
| `st`, `se` | Start and expiry as whole-second timestamps with `Z` or a numeric UTC offset. The grader includes the start and excludes the expiry. |

Use these five fields for the unsigned, local worksheet. Both input formats produce the same checks. [Azure service SAS fields](https://learn.microsoft.com/en-us/rest/api/storageservices/create-service-sas) · [Azure timestamp formats](https://learn.microsoft.com/en-us/rest/api/storageservices/formatting-datetime-values)

The source incident involved an overly broad Azure Storage sharing link. The files, partner agreement and checks are original to this exercise. [Microsoft incident report](https://www.microsoft.com/en-us/msrc/blog/2023/09/microsoft-mitigated-exposure-of-internal-information-in-a-storage-account-due-to-overly-permissive-sas-token/) · [Azure Storage sharing documentation](https://learn.microsoft.com/en-us/azure/storage/common/storage-sas-overview)
