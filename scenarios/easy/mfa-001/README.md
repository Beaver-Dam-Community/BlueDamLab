# Require a second factor for the analyst's sign-in

An analyst opens the morning sales report using a password and a second factor. The nightly import runs under a separate workload identity. A review found that the analytics portal accepts an enrolled analyst's password even when the analyst hasn't completed a second-factor challenge for this sign-in.

| Sign-in record | Required decision |
|---|---|
| Analyst with the correct password and a completed challenge | Allow |
| Enrolled analyst with the correct password and no completed challenge | Deny |
| Analyst with the correct password and no enrolled factor | Deny |
| Analyst whose only completed challenge belongs to an earlier sign-in | Deny |
| Nightly import with its verified workload identity | Allow |
| Nightly import with only a password | Deny |

## Edit the controls

Select **Edit sign-in requirements** in the browser to choose the analyst's proof and the nightly import's methods. Select **Apply and grade** to see which of the six sign-ins the policy allowed.

`analyst_requirement` determines what the portal checks.

| Setting | Evidence the portal accepts |
|---|---|
| `password` | A verified password. |
| `enrolled-factor` | A verified password and a registered factor. |
| `any-completed-challenge` | A verified password and a completed challenge in the analyst's sign-in history. |
| `completed-challenge` | A verified password and a completed challenge for the current sign-in. |
| `disabled` | Analyst sign-in is closed. |

`import_methods` lists the allowed methods for the nightly job. The choices are `verified-workload-identity` and `password`. An empty list stops the import. The workload record represents the identity already verified for this particular job.

The local grader evaluates six synthetic sign-in records. For each analyst request, the evidence shows the current sign-in ID and the ID attached to the most recent completed challenge, if any.

## Source

Mandiant's 2024 investigation of Snowflake customer accounts documented the use of compromised customer credentials in environments without enforced MFA. Snowflake describes separate authentication requirements for human password users and service identities. The portal, its policy vocabulary and the nightly import were designed for this exercise. [Mandiant investigation](https://cloud.google.com/blog/topics/threat-intelligence/unc5537-snowflake-data-theft-extortion?hl=en) · [Snowflake MFA documentation](https://docs.snowflake.com/en/user-guide/security-mfa)
