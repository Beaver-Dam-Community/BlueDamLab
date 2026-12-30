# Check proof for the current sign-in

Compare the first two analyst records. Both have a valid password and a registered factor. Only the first record contains evidence that the analyst completed the challenge for this sign-in. A policy that checks enrollment admits both records. Requiring a completed challenge lets the analyst read the report after proving possession of the second factor.

The import has its own verified workload identity. Keep that method enabled and remove the password fallback. Disabling both methods blocks password access but also stops the scheduled job.

Inspect the record for `morning-04`. The analyst completed a challenge for `morning-01`. A policy accepting any historical completion lets this request through. Checking the sign-in ID on the proof keeps the report available for the first request and denies the later one. The exercise uses short labels to illustrate the requirement for fresh authentication evidence. [NIST digital identity guidelines, section 3.2.7](https://pages.nist.gov/800-63-4/sp800-63b/authenticators/)

Read the before-and-after evidence with `python lab.py grade mfa-001 --compare`. The grader decides whether each synthetic authentication record meets your policy. Device registration, cryptographic verification and database privileges are outside the local model.
