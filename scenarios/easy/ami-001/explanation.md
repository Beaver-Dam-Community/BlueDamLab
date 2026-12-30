# Choose the latest image among trusted candidates

An external publisher can offer a newer image under the same product name. Filter by product and approved owner before comparing release numbers. This keeps both the main publisher and the recovery team eligible. If no candidate survives the filter, stop deployment.

The last check examines the allowlist itself. A publisher that has no image in today's catalog could publish one tomorrow. An extra entry can therefore change the outcome even when the sample catalog selects the expected image.

In the tied-release snapshot, the platform and recovery teams both have an eligible release 7. The local release desk requires a person to choose between them. Holding the deployment gives the same decision in either catalog order. EC2 documents that response ordering can vary. The release numbers and the manual-review rule belong to this exercise. [EC2 DescribeImages reference](https://docs.aws.amazon.com/AWSEC2/latest/APIReference/API_DescribeImages.html)
