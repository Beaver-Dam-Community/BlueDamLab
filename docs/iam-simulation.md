# Check the IAM exercise against AWS

This opt-in integration check compares the six local `iam-001` decisions with the [AWS IAM custom policy simulator](https://docs.aws.amazon.com/IAM/latest/APIReference/API_SimulateCustomPolicy.html). Running the exercise, its local grader or the test suite does not call AWS.

For actual requests under two deployed roles, see [Live IAM verification](iam-live.md).

## Run the comparison

Use AWS CLI v2 and a named profile for a training role with `iam:SimulateCustomPolicy`. Prefer temporary credentials. Follow [AWS guidance on root user access](https://docs.aws.amazon.com/IAM/latest/UserGuide/root-user-best-practices.html). Do not commit your profile configuration or credentials.

```console
python verify_iam_aws.py --profile YOUR_TRAINING_PROFILE
python verify_iam_aws.py --profile YOUR_TRAINING_PROFILE --json
```

Each command runs the comparison. The script uses the IAM endpoint in `us-east-1`. It submits fixed, synthetic policy statements. It does not inspect deployed policies, contact S3, change permissions or create resources. The report omits the profile name, account identifiers and AWS response metadata.

## What the comparison measures

The release and access desks each get a separate set of policy documents. Every attached policy supplies its own statements. The input contains only the three possible operations below. The bucket name is illustrative.

| Local duty | API action | Object in `cdl-fictional-release-desk` |
|---|---|---|
| Read status | `s3:GetObject` | `status.json` |
| Publish a release | `s3:PutObject` | `release.json` |
| Update the register | `s3:PutObject` | `register.json` |

The simulator returns a summary per action and a separate decision per object. A desk can write a release while being denied a write to the register. The script compares each individual object decision with the local observation. It also rejects any grant on the three other action and object combinations.

Seven configurations cover the starter, two handovers, a partial repair and three valid reference examples. Identical sets of policy documents share a result within a run. A complete match means all 42 observations agreed, even for configurations that fail the business requirements.

| Exit | Meaning |
|---|---|
| 0 | All local observations match the simulator. |
| 1 | At least one decision differs. Review the role and duty in the output. |
| 2 | Verification could not finish. Check the named profile, permissions, fixture inputs or response completeness. |

This check only covers the additive identity policies in the exercise. It cannot establish the permissions of an actual principal or validate object reads, writes, version recovery or lifecycle timing in a deployed environment.
