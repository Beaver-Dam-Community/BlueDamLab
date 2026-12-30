# The Forgotten Permission

At 08:51 UTC the release operator changed the access register. The access owner was on duty. The release window opens again in nine minutes. Use the [shift log](handover.csv) to trace the change, then check whether the other desk could also cross the boundary.

> For the guided incident, start [The Forgotten Permission](../../../README.md) with `python lab.py web`.

## Change request

Only the release desk may ship a build. Only the access desk may change the register. Both need the status board. Preserve all legitimate work, including duties nobody performed on this shift. Before you edit, name every policy that could have authorized the 08:51 change.

| Operation | Release operator | Access owner |
|---|---|---|
| Read release status | Allow | Allow |
| Publish an approved release | Allow | Deny |
| Update the access register | Deny | Allow |

## Review the handover

Run `python lab.py web iam-001 --predict-first` and predict all six role decisions before inspecting the grade. Under **Try another policy**, open **Weekend coverage** or **Return to weekday duties** for a different shift. In the editor, each result names the attached policies that granted the operation. Compare the individual decisions when two shifts earn the same score.

Run `python lab.py preview iam-001 --access` before and after the edit. The 08:51 decision must change while the three earlier requests still succeed. Check all six decisions in the grade. Which two were absent from the log?

The preview lists the policies assigned to each role and compares each recorded decision with what your current settings would permit. The log contains four requests from one shift. Use the duty table above to account for work that did not appear in the log.

## Edit the settings

Select **Edit IAM policies and assignments** to change actions and role attachments with checkboxes. Keep the policies you want, then select **Apply and grade**. Use **Return without changes** to keep the original draft.

`policies` maps a policy name to an array of actions. The three actions in this exercise are `view-status`, `publish-release` and `update-access`. You can create, rename or split policies.

`assignments` lists the policies attached to each role. A role receives every action from every attached policy. Removing one assignment may leave the same access through another. An empty list gives the role no access.

Grade your changes with `python lab.py grade iam-001 --compare`. The evidence shows which assigned policies grant each operation. All names and operations belong to this local exercise.

The exercise applies the principle of granting permissions by job function. [AWS Well-Architected guidance on least privilege](https://docs.aws.amazon.com/wellarchitected/latest/security-pillar/sec_permissions_least_privileges.html)
