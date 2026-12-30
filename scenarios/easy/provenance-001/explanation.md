# Check the evidence, the bytes and the build source

Require a verified record, compare the candidate's SHA-256 with its subject, and allow the publishing workflow on the main branch of `metro-labs/farebook`. With these settings the gate admits the current release and the older rollback. Each version has its own matching digest in the verifier index.

Compare the current release with **Changed bytes under the published filename**. The receipt identifier and filename agree, but the candidate digest differs from the receipt's subject. A filename check misses the change.

For **Claim without a verifier record**, the attachment describes matching bytes and the approved source. The verifier index has no corresponding record. Trusting the attachment would let its author supply the facts used to approve it.

Finally, compare the publishing and diagnostic workflows. Identical bytes can have different build histories. The release agreement names the approved workflow, repository and ref together. An extra wildcard entry can admit future builds even if all recorded candidates receive the desired decisions.
