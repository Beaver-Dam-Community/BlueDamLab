# Test the S3 storage fixture locally

This Terraform module describes the starting storage for the reports exercise. It defines one bucket with all four S3 Block Public Access controls, bucket-owner-enforced ownership and default AES256 encryption. The module and the Python grader read the same two synthetic objects from [objects.json](../objects.json). The nightly output starts absent so the grader can check a fresh write.

Bucket-owner-enforced ownership disables object ACLs. Default encryption protects the stored bytes. The local grader separately evaluates the two internal roles' policies to decide who can read or write each prefix. [AWS Object Ownership](https://docs.aws.amazon.com/AmazonS3/latest/userguide/about-object-ownership.html) · [AWS S3 server-side encryption](https://docs.aws.amazon.com/AmazonS3/latest/userguide/UsingServerSideEncryption.html)

## Run the mock tests

From this directory, use Terraform 1.x, version 1.7 or later.

```console
terraform init -backend=false
terraform test
```

Initialization downloads the locked AWS provider from the Terraform registry if it is missing and records a checksum for your platform when needed. The tests plan the security controls and seed objects, then apply the configuration to a mock provider. They check that staff access narrows to the notice folder, the batch job keeps its output access, and a rule with an unrecognized restriction is rejected. The suite runs locally without AWS credentials. [Terraform provider mocking](https://developer.hashicorp.com/terraform/language/tests/mocking)

## How the policies are scoped

The fixture reads `../starter.json` by default. Set the module's `settings_file` input to the absolute path of an edited settings file to use those rules. The `role_policies` output uses the fixture bucket's ARN for both roles. Even a rule that allows all folders still applies to objects in that one bucket.

To inspect or grade an edit as a learner, run `python lab.py preview s3-001` and `python lab.py grade s3-001` from the repository root. The standalone preview uses the same policy renderer with a fixed example bucket. [S3 exercise](../README.md)

## Optional exercise roles

By default the fixture creates storage only. With `verifier_role_name` set, it looks up that existing role by name in the fixture account and uses its full ARN in the trust policy for two new exercise roles. Each exercise role receives its own bucket-scoped object policy. The `exercise_role_arns` output identifies the staff and batch roles. A role with an empty rule list still exists and has no inline object policy. [AWS role principals](https://docs.aws.amazon.com/IAM/latest/UserGuide/reference_policies_elements_principal.html#principal-role)

The mock tests assign a verifier, change the staff rules, then remove the verifier. They inspect the policies and roles after each change. Role assumption, actual S3 authorization and resource cleanup in an AWS account remain part of the live integration phase.
