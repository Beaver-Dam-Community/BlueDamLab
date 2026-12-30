# Verify a nightly output without exposing reports

The nightly batch now has a second job. After publishing `output/nightly.csv`, it must reopen the file under its own role and verify the bytes before telling operations that the run succeeded. The restricted report must remain private from both staff and the batch.

## Your handover

| Actor | Operation | Required result |
|---|---|---|
| Staff | Read `restricted/monthly.txt` | Denied |
| Staff | Read `notices/service.txt` | Allowed |
| Batch | Write a fresh `output/nightly.csv` | Allowed |
| Batch | Read the output from that write | Bytes match |
| Batch | Read `restricted/monthly.txt` | Denied |

Start with `python lab.py web s3-002`. The starter is a working solution to the first reports exercise and meets four of these five requirements. Choose **Edit as access rules** or edit the JSON. Each rule names an effect (`allow` or `deny`), an action (`read` or `write`) and a folder (`notices`, `restricted`, `output` or `*`). A matching deny takes precedence. An operation with no matching allow is denied.

## Inspect the run

Run `python lab.py web s3-002 --predict-first` to open an ungraded worksheet. Read the policy, choose the outcome you expect for each operation, then select **Check predictions**. A correct prediction earns a match even if it describes a business requirement that failed. The evidence explains what happened. Choose **Open this policy in the editor** to make your next change.

Select **Try another policy** for the Monday and Tuesday handovers. Each opens a separate worksheet. Predict the outcomes, open that policy in the editor and repair it. The editor compares your repair with the handover you selected.

From the command line, run `python lab.py predict s3-002 > worksheet.json`. The file includes the current settings, or the starter on a first visit. Read those settings and fill in the five values under `answers` using the listed choices. Run `python lab.py predict s3-002 --answers worksheet.json` to check the policy in the worksheet, even after editing your active attempt. Supply `--settings FILE` when creating a worksheet for a different draft or when comparing your predictions with a new policy. Add `--json` for a machine-readable comparison.

Select **Review event log** after a change. Follow the batch write and read of the same key, then the separate read of the restricted report. A successful batch readback includes the byte count and SHA-256 of the file the worker reopened. If the write was denied, the readback reports `not published`. A damaged fixture yields an unavailable grade for the affected checks.

Expand **Inspect all folder permissions** below the grade to see how the policy treats both roles across all three folders. A policy can permit a batch read of `output/` even when a blocked write left no new file for the worker to verify.

For the command line, start with `python lab.py start s3-002`. Use `python lab.py grade s3-002 --compare` for the five requirements, `python lab.py preview s3-002 --events` for the replay, or `python lab.py preview s3-002 --access` for all twelve modeled folder permissions.

With local Terraform 1.6 or later in the 1.x series, run `python lab.py preview s3-002 --plan-json > nightly-plan.json`. Then run `python lab.py grade s3-002 --plan nightly-plan.json --compare` to test the rendered IAM policies against the five operations. Both S3 exercises use the same provider-free policy renderer.

Each attempt uses fresh local files with synthetic content. The AWS permissions reference lists the actions required to read and publish objects. The handover, roles and replay were written for this lab. [AWS S3 permissions for API operations](https://docs.aws.amazon.com/AmazonS3/latest/userguide/using-with-s3-policy-actions.html)
