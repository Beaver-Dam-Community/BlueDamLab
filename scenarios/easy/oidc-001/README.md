# Restrict deployment trust to the approved branch

Only the `main` branch of the `orchard/shipping` repository should be able to use the production deployment role. A review found that test deployments also receive access. Narrow the trusted claims while keeping production releases working.

| Claim | Approved value |
|---|---|
| Intended audience (`aud`) | `sts.amazonaws.com` |
| Repository and branch subject (`sub`) | `repo:orchard@4100/shipping@7300:ref:refs/heads/main` |

The numeric owner and repository IDs are synthetic. Inspect the five records in `scenarios/easy/oidc-001/requests.json` before editing. Compare `approved-main` with `reused-name`. Both have the same readable repository name and branch. Find the number that identifies which repository produced each job. [Request records](requests.json)

## Edit the trust conditions

The starter contains the `StringEquals` portion of a trust policy. Both conditions must match. Each value may be a string or an array of exact strings. Any one value in an array satisfies that particular condition. An asterisk is literal under exact matching.

The local grader uses synthetic requests from an assumed verified issuer. Its scope is limited to the audience and subject checks. Token signatures, live AWS role assumption and branch protection are outside the exercise.

Run `python lab.py grade oidc-001 --diagram --compare` to map all five requests to the production role. The separate claim-set check covers values beyond the sampled requests. If every request has the right decision but this check fails, inspect the extra trusted values in the text or HTML grade.

## Try the role trust policy

The release team has retired a second audience named `review-service`. Grade the sample below. All five recorded requests get the intended result. The last check identifies a pair of claims that the role still accepts. Copy the policy into your draft, remove that access and confirm that the approved release still works. [Sample role trust policy](trust-policy.json)

```sh
python lab.py grade oidc-001 --settings scenarios/easy/oidc-001/trust-policy.json
```

The grader accepts a `2012-10-17` document with one statement or a list of statements. Each statement names the fixture's federated provider, the single action `sts:AssumeRoleWithWebIdentity` and exact audience and subject conditions. An optional `Sid` is a unique alphanumeric identifier. Unsupported fields and operators produce an input error. An Allow must match both claims in the same statement. A matching Deny takes precedence regardless of its position. [AWS condition matching](https://docs.aws.amazon.com/IAM/latest/UserGuide/reference_policies_condition-logic-multiple-context-keys-or-values.html) · [AWS policy evaluation](https://docs.aws.amazon.com/IAM/latest/UserGuide/reference_policies_evaluation-logic.html)

The exercise uses the branch subject format with immutable IDs. [GitHub's AWS OIDC guide](https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws) · [AWS IAM trust policy guidance](https://docs.aws.amazon.com/IAM/latest/UserGuide/id_roles_create_for-idp_oidc.html)
