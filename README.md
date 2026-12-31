# BlueDamLab

![BlueDamLab · Cloud Defense Lab — Practice the fix. Prove the service still works.](docs/brand/bluedamlab.svg)

**Can dispatch still read the right file after your repair?** BlueDamLab is a solo AWS defense lab. Investigate a fictional handover, repair permissions, restore a file, close an audit gap or limit access to a backup key. Test the result from the service user's perspective. Python grades each decision and explains where you lost points.

[Quick start](#quick-start) · [Five-minute demo](docs/demo.md) · [Watch the demo (2:26)](https://github.com/Beaver-Dam-Community/BlueDamLab/releases/download/v0.1.0-alpha/BlueDamLab-S3-003.mp4) · [Scoring](docs/grading.md) · [AWS practice](docs/aws-practice.md) · [Architecture](docs/architecture.md) · [v0.1.0-alpha](docs/releases/v0.1.0-alpha.md)

## Quick start

Already have a source ZIP? Extract it into a writable folder and open a terminal in the directory containing `lab.py`. If you need a copy, [download the main branch ZIP](https://github.com/Beaver-Dam-Community/BlueDamLab/archive/refs/heads/main.zip). Follow the guide included with your build. This checkout includes four incidents. Older builds may offer fewer.

**Only have a browser?** Open [the offline worksheet](docs/demo-comparisons.html) from the extracted folder. Compare four pairs of repairs, choose an answer and reveal the explanation. It works without a server and keeps selections off the printed page.

For graded practice, use **Python 3.9+ with SQLite**. The browser app is bundled. Local practice needs no cloud credentials, package installation, build step or LLM.

```console
python lab.py web
```

On Windows you can use `py -3 lab.py web`. On macOS or Linux, use `python3 lab.py web` if needed. Leave the terminal running and open the full `http://127.0.0.1:…/` address it prints. Look for **Local practice** and four incident cards. Start with [S3-003](#try-the-first-check). Press Ctrl+C in the terminal to stop. Your work stays in `.lab/`.

![Local dashboard with four incident choices and Compare saved reports](docs/screenshots/dashboard.png)

### Try the first check

1. Choose **S3-003** and open **Review evidence**. Find the first save after approval that disagrees with the signed receipt. Select the version that matches every field.
2. Choose **Open recovery** and run **Check recovery** before changing the file. With both findings correct and the originals intact, you should see **50/100**.
3. Choose **Review recovery**. Copy the approved version as current. Check again and look for the three checks that earned the remaining 50 points. [See the score breakdown](docs/grading.md#s3-003).
4. Download your report or choose **All incidents** to try IAM-001. Press Ctrl+C in the terminal to stop local practice.

### Choose a case

| Incident | Decision | Direct command |
| --- | --- | --- |
| [IAM-001 · The Forgotten Permission](docs/iam-001.md) | Remove both unexpected writes. Keep four legitimate operations working across two desks. | `python lab.py web iam-001` |
| [S3-003 · The Last Approved Register](docs/s3-003.md) | Restore the approved bytes, preserve every original and verify the ordinary dispatch read. | `python lab.py web s3-003` |
| [TRAIL-001 · The Missing Audit Trail](docs/trail-001.md) | Find an audit gap, repair collection and verify a new batch while excluding unrelated events. | `python lab.py web trail-001` |
| [KMS-001 · The Backup Key](docs/kms-001.md) | Restrict a fictional key to the right workloads. Keep full and incremental restores working as part numbers change. | `python lab.py web kms-001` |

All four incidents use synthetic evidence. The dashboard at `/` links to `/iam-001`, `/s3-003`, `/trail-001` and `/kms-001`. TRAIL and KMS are local only. Each saves its own attempts under `.lab/`. For a repeatable browser address, use `python lab.py web --port 8787`. The browser remembers your step at that address if storage is enabled. Use `python lab.py --workspace ../practice-two web` for a separate set of attempts.

### Try the recorded case

Use `web` for practice you want to keep. For a short demonstration, pick a command below. Run `python lab.py demo --help` to see which options your copy supports.

| Goal | Command |
| --- | --- |
| Repeat the [five-minute S3 investigation](docs/demo.md) with the same evidence | `python lab.py demo` |
| Open [The Backup Key](docs/kms-001.md) directly with the same blank Dispatch case each time | `python lab.py demo kms-001` |
| [Compare two repairs with the same score](docs/demo.md#compare-two-repairs-with-the-same-score) and improve the second | `python lab.py demo --worksheet` |
| [Continue from a saved local grade](docs/demo.md#continue-from-a-saved-report) | `python lab.py demo --from-report "report.json"` |
| [Resume the last check of each incident in a demo ZIP](docs/demo.md#continue-from-a-demo-zip) | `python lab.py demo --from-report "demo-reports.zip"` |
| [Check the bundled interface and rehearse all four graders](docs/demo.md#before-a-presentation), then exit | `python lab.py demo --check` |

In a demo, open the printed address. Choose **S3-003** for the East-to-West handover or try the [IAM, audit and backup walkthroughs](docs/demo.md#three-more-questions-for-visitors). In the worksheet, predict what still fails and choose **Compare grades** before making your own repair. **Restart lab** lets you choose a new case or **Repeat this shift** with the same evidence and fresh answers.

For a paper session, choose [**Print handout**](docs/demo.md#print-the-four-incidents) in the worksheet. Print four practice pages, then turn on **Include explanations** for the presenter copy.

**Download reports before pressing Ctrl+C.** On **All incidents**, choose **Download demo reports** below the cards to keep every graded answer from the current attempts in a ZIP. Use **Compare saved reports → Downloaded files → Review ZIP** to check the download. To pick up where you left off, use the actual ZIP path with `demo --from-report`. Keep the original ZIP for older checks. The demo uses a temporary folder and leaves your regular attempts alone.

### Check saved progress

After your first saved edit, check or restart in **local practice**, choose **Download progress** under the dashboard cards. Open the dated HTML file offline or print it. It lists all four incidents, the latest saved scores and what to review. It excludes answers and unsaved browser backups. Keep your original workspace to resume practice. If the score or status changed during the download, review the refreshed cards and try again. A previous IAM check in AWS is labeled separately and has no local grade.

Run `python lab.py` for a short menu, `python lab.py list` for launch commands or `python lab.py status` for your current local scores and the first check to revisit. These commands work without a running server. A changed draft needs a fresh check before its score appears again.

```console
python lab.py status --incidents --html > progress.html
```

Open `progress.html` offline or print it. The summary omits your folder path and answers. For another workspace, put `--workspace DIR` before `status`. Use `--incidents --json` for scripts. The [classic worksheet formats](REFERENCE.md#browser-incident-commands) remain available.

### Keyboard and mobile navigation

On narrow screens choose **Open menu** to switch steps. Use Tab or Shift+Tab to move within the menu. Escape returns to the menu button. Choosing a step moves focus to the case. On a wider screen the sidebar stays visible. Use **Skip to case** to move past it.

In IAM-001, Tab enters the CloudTrail list once. Use Up, Down, Home or End to preview matching events. Tab moves to the record details. Choose **Use as evidence** or **Cite IAM record** to change your findings. After the raw record, **Skip to Record findings** moves focus past the permission diagram. In Findings use **Skip to Edit permissions** after the citations. Both shortcuts move focus without changing answers or leaving the step.

In KMS-001, select a receipt with the arrow keys. If the outcome filter hides the selection, choose **Show selected receipt** to find it again. In **Grants** on a narrow screen, use **Jump to preview** and **Back to grants** to compare the consequences of a change. **Check grants** runs a new batch. To [repeat the same case without answers](docs/kms-001.md#start-the-same-shift-without-answers), choose **Download evidence** and use `python lab.py demo --from-evidence "case.json"` with the downloaded path.

After grading, focus moves to the debrief. The main landmark includes the score and the number of checks or categories that lost points. Use the **Review** button beside the score to jump to the first one. Tab moves through the remaining items and any available hints.

### Resume interrupted local practice

Open the same workspace to continue from the last server save. If the connection dropped while saving, use the same browser profile and port to find a browser backup. For example, if the original address was `http://127.0.0.1:8787/`, restart with `python lab.py web --port 8787` from the same project folder. Keep any original `--workspace` option. **How it works** shows the current port. A temporary demo can only recover work in its original tab while the server is running.

Use the **Reload** button beside a save error to check the connection. If the server is still down or a different workspace is using the address, the tab stays open. Keep that tab and use **Download draft** for IAM, TRAIL or KMS before closing it, especially if browser storage is blocked. A successful reconnect reads the saved version and lets you review any available backup. It does not retry a write.

Choose **Review interrupted work** on a card marked **Browser backup**. A grade on that card belongs to the last server check. The dashboard does not display unsent answers. The recovery dialog offers the actions available for your attempt.

- **Review later** or Escape closes the dialog and keeps the backup. Choose **Review interrupted work** above the current step to reopen it. Wait for any pending save to finish. A new save can make the backup available for download only.
- **Preview unsaved answers** compares changed IAM, TRAIL or KMS fields. **Saved** shows the version loaded from the local server. **Backup** shows the browser copy. Expand **Backup JSON** for the original draft.
- **Restore draft** saves the pending IAM, TRAIL or KMS answers. If another tab already changed the attempt, download the backup for reference and keep the newer version.
- **Retry copy** or **Retry selection** repeats an unconfirmed S3 action only on the unchanged revision. If the selection already matches, no retry is needed. If a new version appeared, compare its contents with the requested source before acting. A different copy may have come from another tab. Deletions and restarts are never replayed.
- **View saved grade** opens a completed check after a lost response. If IAM, TRAIL or KMS shows **Different answers graded**, compare the saved answers with the browser backup. Choose **Download backup** before keeping the saved version if you want to retain both. If no grade was recorded, review the answers and check again.

To keep an unfinished KMS-001 plan, use **Download draft** on Grants or **Download backup** in the recovery dialog. Run [`python lab.py demo --from-draft "plan.json"`](docs/kms-001.md#pause-before-grading) with its path. This opens your answers in a separate demo with no score.

If you see **This grade is out of date**, choose **Reload saved attempt** to review the server copy. A restored workspace can have different answers even when the score and revision match. If the connection is down, the page labels the last snapshot and offers **Retry connection**.

The browser removes acknowledged backups and ignores pending backups older than seven days. Normal saves still work with browser storage disabled. If you see **No browser backup**, keep the original tab open. After reconnecting, choose **Reload** in the alert, then **Retry saving draft** for IAM, TRAIL or KMS. This option appears only while the original saved version is unchanged. **Reload without saving** leaves the unsent answers behind. A temporary demo keeps recovery data in its tab and discards the workspace when the server stops. AWS sessions do not use this retry flow.

### If the dashboard does not open

| What you see | What to do |
| --- | --- |
| Missing or empty interface file | Extract the complete source ZIP into a new folder. Run `python lab.py demo --check` there to check the pages, scripts, styles, icon and fonts. Keep the original folder with your practice data. |
| Three incident cards | This build may predate KMS-001. Check `python lab.py list` in the folder you started. Look for **The Backup Key** in a checkout that includes the lab. |
| Only two incident cards | The [original v0.1.0-alpha ZIP](https://github.com/Beaver-Dam-Community/BlueDamLab/releases/download/v0.1.0-alpha/BlueDamLab-0.1.0-alpha.zip) predates the audit investigation and repeatable demo. Extract the newer build into a separate folder. |
| Python cannot find `lab.py` | Extract the ZIP and open the terminal inside the folder that contains `lab.py`. |
| **Workspace changed** | The same address now serves another lab. Choose **Open new lab** to switch. For saved practice, restart the original workspace on the same port and choose **Check original**. |
| A port is busy or unavailable | Try `python lab.py web` without a fixed port. Open the new address printed in the terminal. Pending browser backups remain tied to the old address. |
| One incident says **Progress unavailable** | Choose **Retry**. The dashboard reads each local attempt again without saving or restarting it. If the problem persists, keep your original workspace and any open tabs. For saved local practice, [recover a verified check](docs/grading.md#recover-without-opening-the-lab) with `python lab.py reports s3-003` or the affected incident ID. A demo needs its server to stay open. |
| The practice workspace cannot open | Preserve the original `.lab/` folder. Check write access and close other copies using it. To start separate local practice, choose a new folder with `python lab.py --workspace ../practice-two web`. |
| The browser cannot connect | Keep the terminal open. Copy the full printed address, including the port, into a browser on the same computer. |

## What a grade tells you

Removing a shared policy can leave a second grant in place. Restoring the correct file can still destroy the audit trail. The [grader](docs/grading.md) checks those outcomes separately. A score describes the state at the time of the check. In [The Backup Key](docs/kms-001.md), two plans earn 85. One allows an extra read. The other breaks a required restore. Compare the individual outcomes to see what changed.

To see how two repairs differ, open **Compare saved reports → Workspace history** on the dashboard. Choose **Explain grade** to review one check directly, or select two checks in the same attempt and choose **Compare grades**. **Submitted changes** shows which answers changed, even when both repairs earned the same score. After a restart in saved local practice, choose **Saved attempt** to [recover an earlier check](docs/grading.md#recover-a-missed-download). In a temporary demo, download the reports before restarting or stopping. You can [compare downloaded JSON reports](docs/grading.md#compare-downloaded-files) later.

**Only have one file?** Choose **Compare saved reports → Downloaded files**. Select a JSON report in either field, then choose **Review report**. Check the replayed score, the evidence behind it and the first item to revisit. The [command-line equivalent](docs/grading.md#compare-a-downloaded-grade) is `python lab.py review report.json --compare`.

When you reopen a local incident, the server checks the saved result against the current grader. If they disagree, the dashboard asks for a recheck.

![Local S3 debrief showing the change from 60 to 100 and all seven checks](docs/screenshots/s3-debrief.png)

This local example includes a wrong copy before the successful repair. A [recorded AWS walkthrough](docs/overview.md) went directly from 50 to 100.

## Optional AWS practice

Use a dedicated training account and the [AWS setup and cleanup guide](docs/aws-practice.md). The console labs create real resources and may incur charges. The browser and server sign in separately. End the lab and verify cleanup before stopping the server. Closing a tab leaves resources running.

## How it works

![BlueDamLab browser, Python grader, SQLite, local fixtures and optional AWS roles](docs/architecture.svg)

The server listens on loopback. Keep it on the learner's device. See [architecture and verification](docs/architecture.md) for the request flow, grading model and test commands.

## Contribute

- [Contribution guide](CONTRIBUTING.md) · [Roadmap](ROADMAP.md) · [Development plan](docs/development.md) · [Changelog](CHANGELOG.md)
- [Research and sources](docs/research/README.md) · [Classic editor and CLI](REFERENCE.md) · [Classic exercise authoring](docs/classic-authoring.md)

BlueDamLab is an independent personal project. Original code, training material and artwork are available under the [Apache License 2.0](LICENSE). Bundled dependencies retain their [third-party notices](web/THIRD_PARTY_NOTICES.txt).
