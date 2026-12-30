# Check both who is deploying and who the token is for

The audience identifies the service expected to receive a token. The subject identifies the deployment context, including the repository and branch used in this exercise.

Keep only the production audience and the approved main-branch subject in their respective conditions. A string and a one-element array containing that string have equivalent results. The final check also catches extra allowed values that did not occur in the sample requests.

Check the configured subject format before applying this reasoning to a real repository. This exercise uses numeric owner and repository IDs and a branch reference. Workflows tied to an environment can use a different subject format.

In the sample role trust policy, delete `review-service` from the Allow statement's audience list. Grade again and inspect both the release request and the full set of trusted claim values. A second valid configuration keeps that list and adds a Deny for the retired audience and the same subject. A Deny scoped to a different subject leaves the original access in place.

Compare the two `shipping` records. The approved repository ID is `7300`. A job from repository `8306` must be denied even though the owner name, repository name, branch and audience all look familiar. GitHub documents how immutable subject claims distinguish repositories when a namespace is reused. [GitHub OIDC reference](https://docs.github.com/en/actions/reference/security/oidc#immutable-subject-claims)
