# Verify the fare table before cloud deployment

A transit release job promotes a small fare table into a cloud worker. Every candidate arrives as `fare-table.csv`. The current release and the approved rollback must remain deployable. Hold changed bytes, unverified claims and bundles from other build sources.

| Build property | Approved value |
|---|---|
| Repository | `metro-labs/farebook` |
| Workflow | `.github/workflows/publish-fares.yml` |
| Ref | `refs/heads/main` |

## Edit the release gate

- `evidence` selects the origin of the build facts. With `attached-claim`, the gate uses the claim that accompanied the file. With `verified-record`, it requires an entry in the exercise's trusted verifier index.
- `subject` selects `filename` or `sha256`. The latter hashes the submitted fare-table bytes and compares the result with the selected record.
- Each entry in `allowed_builds` lists a repository, workflow and ref. All three must match the same entry. Use a literal value or `*` for the whole field. An empty list holds all releases.

## Read the evidence

Inspect the [fare-table contents](bundle-contents.json) and [verified build index](verified-builds.json). Each string in the contents fixture is encoded as UTF-8 to recover the candidate bytes. The corrected release and rollback have different digests. A diagnostic workflow also produced the current bytes. Its source is outside the release agreement.

Select **Review event log** or run `python lab.py preview provenance-001 --events` after starting the exercise. A row identifies the receipt, the candidate and claim digests, the source, and the gate's decision. A final grading check rehearses a future verified build from any additional source permitted by your policy.

## Sources and scope

GitHub describes signed artifact attestations that associate a build with its workflow, repository and other provenance. SLSA describes verifying the subject digest and checking provenance against expectations. This exercise begins after a fictional verifier has authenticated the records in its index. The local gate hashes inert CSV data and evaluates promotion policy. Signature verification and a live deployment are outside the exercise. [GitHub artifact attestations](https://docs.github.com/en/actions/concepts/security/artifact-attestations) · [SLSA artifact verification](https://slsa.dev/spec/v1.1/verifying-artifacts)
