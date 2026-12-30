# IAM-001 in the AWS console

This version keeps one CloudFormation stack available between grading attempts. You edit the actual IAM policies. The local browser app records findings, runs the checks and shows the most recent verified snapshot. AWS charges may apply until the lab ends.

## Start a session

Use a dedicated training account, an AWS CLI v2 profile with temporary permissions and a browser signed in to the same account. Follow the [operator setup](iam-operator.md) to use the `cdl-iam001` profile. Switch to the operator role separately in the AWS console. Prefer a dedicated training role. See [AWS account guidance](https://docs.aws.amazon.com/IAM/latest/UserGuide/root-user-best-practices.html).

```console
aws sts get-caller-identity --profile TRAINING_PROFILE --region ap-northeast-2
python lab.py web --aws-console --aws-profile TRAINING_PROFILE --region ap-northeast-2
```

The CLI profile is used by the local Python server. The separate browser session lets you open IAM. Nothing is deployed when you start the server.

1. Open the local address from the terminal. Read the briefing, inspect the original log and record your findings.
2. Open **Remediation**. Select **Check CLI login** and confirm the account suffix and region. This verifies the server profile. If the lab is already active, continue with the existing stack. Resource permissions are checked during deployment. Review **Estimated AWS usage and cost**, then choose **Start console lab → Deploy lab**. Wait for **Console lab active**. Check the displayed region and last four digits of the training account.
3. Choose **Load IAM links**. The server verifies the deployed stack and reads the managed policies attached to each desk. This step leaves your score unchanged. The local page uses the training account ID in AWS links and keeps the lookup in memory. No browser credentials are collected.
4. If you already have a **CDL-IAM001-Operator** session, choose it when opening each policy. Otherwise use **Switch role**. In a session chooser, select your training IAM user as the source. The default user is **CDL-IAM001-Login**. Check the account and role in AWS, then record the manual confirmation in the lab. [AWS role switching](https://docs.aws.amazon.com/IAM/latest/UserGuide/id_roles_use_switch-role-console.html)
5. Open a policy by its short name in the lab. Match the full physical name and review its attached desks. Use **Edit permissions → JSON → Next** to [edit a policy](https://docs.aws.amazon.com/IAM/latest/UserGuide/access_policies_managed-edit.html). Check the object ARNs and save the new default version. To [change an assignment](https://docs.aws.amazon.com/IAM/latest/UserGuide/access_policies_manage-attach-detach.html), open **Entities attached → Attached as a permissions policy**. Select only the intended desk role and choose **Detach**. Use the role name copy buttons in the lab. Leave permission boundaries untouched.
6. Confirm the success message in IAM. Use **Refresh assignments** after a change to attachments. It does not test S3 writes. Choose a safeguard under **Next handover** and run **Check AWS environment**. Each grade makes six S3 requests. If IAM is still propagating changes, wait and grade again.
7. In **Overview**, choose **Inspect decision** on a failed duty to see the required result, S3 response and grants. Hard mode keeps detailed feedback hidden until resolution. **Review policy** retains the timestamps of the last server and manual checks during navigation. Check again after changing sessions. The server cannot verify the browser session. Reloading the page or replacing the stack clears these in-memory checks.
8. **Export and print → Report** downloads a JSON snapshot. After a full pass, **Incident report** prepares a Markdown handoff. The score does not stop AWS resources. Use **Manage cleanup → End lab → Delete lab resources**. Wait for **Stack deleted**. Score history remains available.

## If the role page is empty

If the role link reports `iam:GetRole` denied, check that the selected session is the operator. In the multi-session AWS console, open the dropdown beside **Add session** to find **Switch role**.

The dedicated role can read the two desk attachments without listing all account policies. If a role page shows zero policies and `iam:ListPolicies` denied, return to **Load IAM links** and open the managed policy directly. A `ListPolicyGenerations` warning concerns a separate panel. If the lab itself reports **Assignments unavailable**, check the server login and stack before editing. An unavailable lookup does not establish that the policy is detached.

## Progress and clocks

On a fresh visit you start at **Briefing**. Use **Active · Check or end lab** to go directly to an existing session. The deployment and grading indicators describe the workspace and its last check. Run **Check AWS environment** again after policy edits. The incident clock in the case header is independent of AWS runtime and the cleanup deadline.

**Closing the tab or exiting the server keeps the stack active.** Reopen the same command with the same workspace, account and region. The session is stored in `.lab/console/iam-001.incident.sqlite3`. Keep this workspace until deletion completes. The CLI option `--workspace PATH` goes before `web`.

## Scope and scoring

The stack contains a private S3 bucket, three functions, three execution roles, three editable managed policies and a shared [permissions boundary](https://docs.aws.amazon.com/IAM/latest/UserGuide/access_policies_boundaries.html) for the two desk roles. The boundary limits identity-based permissions to the three synthetic operations. The dedicated operator uses two preinstalled boundaries, one for desk roles and one for the auditor. These remain in the access stack when the exercise ends. Only edit the policies and role attachments named in the lab. Leave trust settings, the boundary, the auditor, the bucket and Lambda functions unchanged.

The grader supports JSON version 2012-10-17 and Allow statements with the exact action and object ARN pairs shown in Remediation. Statement arrays and equivalent lists are accepted. Extra policies, inline grants, wildcards, conditions, explicit denies and unrelated objects are outside this exercise. The reviewer inspects detached policies as well as attached ones.

The server reads default policy versions, role attachments, trust and boundary information. An auditor clears only recognized fixture data, seeds the three objects and checks the bytes after each desk runs. The two desk functions make six S3 requests. A denial must return AccessDenied and HTTP 403. The reviewer reads IAM again and withholds the score if permissions changed during the run or the observations disagree. The original activity log stays unchanged.

The synthetic events describe the original shift. The lab reads the deployed IAM settings and exercises the lab objects for grading. The **Checked** diagram shows the most recent graded snapshot. The diagram uses the fictional role and object labels.

The live policy snapshot accounts for 70 points across containment, continuity and hygiene. The event, grant sources, IAM change references and handover answer account for 30. The displayed result is time-stamped. Select **Check AWS environment** again to measure newer edits. The terminal command `lab.py review` only recalculates the exported snapshot locally.

## Cleanup and reset

Manual cleanup is the default. **Schedule cleanup** offers 30, 60 or 120 minutes from confirmation. **Cancel cleanup** clears a pending timer. The server stores the deadline in the workspace and checks it every five seconds. A grade in progress finishes before deletion starts. Closing the browser leaves the server running. A sleeping PC, stopped server or expired AWS session can delay or prevent deletion. If the deadline passes while offline, reopening the workspace resumes the check. Check for a deletion receipt. A failed cleanup needs attention and a manual retry.

To reset AWS permissions, choose **End lab** and verify deletion. **Restore same lab** requires another deployment confirmation and creates a new stack for the existing shift. It retains your findings and history. Load the new policy links. **Restart lab** instead starts a fresh shift with blank findings. Manual acknowledgment does not create a deletion receipt.

The cost example uses hypothetical rates and workload assumptions. Check [S3 pricing](https://aws.amazon.com/s3/pricing/) and [Lambda pricing](https://aws.amazon.com/lambda/pricing/) for your region. The estimate excludes storage, logs, taxes and any separate account services.

## Permissions and recovery

The server needs credentials for [the live runner](iam-live.md), permission to manage the stack's customer managed policies, role attachments and permissions boundary, and IAM reads for GetRole, ListRolePolicies, ListAttachedRolePolicies, GetPolicy and GetPolicyVersion. A learner using a separate console identity needs appropriate IAM read access and scoped policy version and role attachment edits for these lab resources. No learner login or access key is created.

After a failed check, authenticate the original profile if needed and try again. After an interrupted deployment or deletion, inspect the exact stack shown in Remediation and retry **End lab**. If the auditor refuses unexpected data, inspect that stack's bucket before following the [manual cleanup procedure](iam-live.md#cleanup). The server never deletes arbitrary objects by name.

If deployment never created a stack or cleanup completed outside the app, stop the server and independently confirm that the named stack and its resources are absent. For a session waiting for cleanup, release the local record with the following command.

```console
python lab.py acknowledge-cleanup EXACT_STACK_NAME --aws-console
```

This acknowledgement makes no AWS calls. It cannot delete resources or certify a grade.

## Optional faster grading

Activate a virtual environment with a supported Python version and run `python -m pip install -r requirements-aws.txt`. Launch the server from that environment. AWS CLI v2 remains necessary for the stack lifecycle. Without compatible boto3 and AWS CRT packages, grading uses the CLI. A failed SDK call stops the check.

Each grade creates a session for the selected profile and region, then reuses the clients across reads. The checker still verifies stack ownership, reads policy settings twice, checks all six decisions and reads back the objects. The debrief shows the transport and elapsed check time. IAM propagation, login refresh and network latency can affect that time.
