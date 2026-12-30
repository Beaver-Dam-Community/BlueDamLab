# Grant the access each job needs

The initial staff rule allows reads from every folder. Removing all staff reads protects the report but also prevents staff from reading notices.

One solution allows reads only in the notices folder. Another uses a broad read allowance and an explicit deny for restricted reports. Both satisfy the three checks. They behave differently when someone creates a new folder. The narrowly scoped allowance keeps a new folder closed by default, while the broader allowance includes it.

The batch job has its own role. Removing its output permission breaks the nightly job even if both staff checks pass. The exercise verifies these three operations in the local model.

Run `python lab.py preview s3-001 --access` and look at the staff read row under `output`. Allowing only notices keeps batch results private from staff. Allowing all reads with a restricted-folder deny still lets staff read those results. Both earn the same grade for the three stated requirements. Use `--settings "saved attempt.json"` to inspect an earlier solution.

The diagram below shows the three measured operations after narrowing staff access to notices. Each arrow runs from the acting role to the file it tried to read or write.

```mermaid
flowchart LR
    accTitle: Report access after narrowing the staff policy
    accDescr: Staff can read notices, their restricted report read is denied, and the batch job can write its output.
    staff["Staff"] -->|"Read / deny / expected deny"| report["restricted/monthly.txt"]
    staff -->|"Read / allow / expected allow"| notice["notices/service.txt"]
    batch["Batch"] -->|"Write / allow / expected allow"| output["output/nightly.csv"]
```

Generate the diagram for your own attempt with `python lab.py grade s3-001 --diagram --compare`. To view it in a Mermaid-capable Markdown preview, redirect the output to `.lab/s3-001/access.md`. The diagram preserves an unavailable observation when a file cannot be verified.
