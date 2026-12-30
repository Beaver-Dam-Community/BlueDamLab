# BlueDamLab

![BlueDamLab · Cloud Defense Lab — Practice the fix. Prove the service still works.](docs/brand/bluedamlab.svg)

**Can dispatch still read the right file after your repair?** BlueDamLab is a solo AWS defense lab. Investigate a fictional handover, repair permissions, restore a file or close a gap in audit coverage, then check the result from the service user's perspective. Python grades each decision and explains where you lost points.

[Quick start](#quick-start) · [Five-minute demo](docs/demo.md) · [Watch the demo (2:26)](https://github.com/Beaver-Dam-Community/BlueDamLab/releases/download/v0.1.0-alpha/BlueDamLab-S3-003.mp4) · [Scoring](docs/grading.md) · [AWS practice](docs/aws-practice.md) · [Architecture](docs/architecture.md) · [v0.1.0-alpha](docs/releases/v0.1.0-alpha.md)

## Quick start

[Download the main branch ZIP](https://github.com/Beaver-Dam-Community/BlueDamLab/archive/refs/heads/main.zip) for **IAM-001, S3-003 and TRAIL-001**. Extract it into a writable folder and open a terminal in the directory containing `lab.py`. If you already have a checkout of main, start there.

Use **Python 3.9+ with SQLite**. The browser app is bundled. Local practice needs no cloud credentials, package installation, build step or LLM.

```console
python lab.py web
```

On Windows you can use `py -3 lab.py web`. On macOS or Linux, use `python3 lab.py web` if needed. Leave the terminal running and open the full `http://127.0.0.1:…/` address it prints. Look for **Local practice** and three incident cards. Start with [S3-003](#try-the-first-check). Press Ctrl+C in the terminal to stop. Your work stays in `.lab/`.

**Only two incident cards?** The [original v0.1.0-alpha ZIP](https://github.com/Beaver-Dam-Community/BlueDamLab/releases/download/v0.1.0-alpha/BlueDamLab-0.1.0-alpha.zip) predates the new audit investigation and the repeatable demo. Extract main into a separate folder to keep your existing practice intact.

![Main branch dashboard showing IAM-001, S3-003 and TRAIL-001](docs/screenshots/dashboard.png)

### Keyboard and mobile navigation

On narrow screens choose **Open menu** to switch steps. Use Tab or Shift+Tab to move within the menu. Escape returns to the menu button. Choosing a step moves focus to the case. On a wider screen the sidebar stays visible. Use **Skip to case** to move past it.

After grading, focus moves to the debrief. The main landmark includes the score and the number of checks or categories that lost points. Use the **Review** button beside the score to jump to the first one. Tab moves through the remaining items and any available hints.

### Try the recorded case on main

Run `python lab.py demo` from the **main branch** to start the same East-to-West investigation every time. Open the printed address and choose **S3-003**. Download your report before pressing Ctrl+C. The demo uses a temporary folder and leaves your regular attempts alone.

TRAIL-001 runs locally. See the [five-minute guide](docs/demo.md) for the demo walkthrough and instructions for the original release.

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

All three incidents use synthetic evidence. The dashboard at `/` links to `/iam-001`, `/s3-003` and `/trail-001`. Each saves its own attempts under `.lab/`. For a repeatable browser address, use `python lab.py web --port 8787`. The browser remembers your step at that address if storage is enabled. Use `python lab.py --workspace ../practice-two web` for a separate set of attempts.

### Resume interrupted local practice

Open the same workspace to continue from the last server save. If the connection dropped while saving, use the same browser profile and port. A recovery dialog can offer these choices when browser storage is available.

- **Restore draft** saves the pending IAM or TRAIL answers. Preview them first. If another tab already changed the attempt, download the backup for reference and keep the newer version.
- **Retry copy** or **Retry selection** repeats an unconfirmed S3 action only on the unchanged revision. Check for a new version before copying again. Deletions and restarts are never replayed.
- **View saved grade** opens a completed check after a lost response. If no grade was recorded, review the answers and check again.

The browser removes acknowledged backups and ignores pending backups older than seven days. Normal saves still work with browser storage disabled. A temporary demo keeps recovery data in its tab and discards the workspace when the server stops. AWS sessions do not use this retry flow.

### If the dashboard does not open

| What you see | What to do |
| --- | --- |
| Python cannot find `lab.py` | Extract the ZIP and open the terminal inside the folder that contains `lab.py`. |
| A port is busy or unavailable | Try `python lab.py web` without a fixed port. Open the new address printed in the terminal. Pending browser backups remain tied to the old address. |
| The practice workspace cannot open | Preserve the original `.lab/` folder. Check write access and close other copies using it. To start separate local practice, choose a new folder with `python lab.py --workspace ../practice-two web`. |
| The browser cannot connect | Keep the terminal open. Copy the full printed address, including the port, into a browser on the same computer. |

## What a grade tells you

Removing a shared policy can leave a second grant in place. Restoring the correct file can still destroy the audit trail. The [grader](docs/grading.md) checks those outcomes separately. Multiple repairs can earn 100 points. A score describes the state at the time of the check.

When you reopen a local incident, the server checks the saved result against the current grader. If they disagree, the dashboard asks for a recheck. To [compare a downloaded grade](docs/grading.md#compare-a-downloaded-grade) with an independent replay, run `python lab.py review report.json --compare`. Replace `report.json` with the downloaded file name. All three local incidents support this check.

![Local S3 debrief showing the change from 60 to 100 and all seven checks](docs/screenshots/s3-debrief.png)

This local example includes a wrong copy before the successful repair. A [recorded AWS walkthrough](docs/overview.md) went directly from 50 to 100.

## Optional AWS practice

Use a dedicated training account and the [AWS setup and cleanup guide](docs/aws-practice.md). The console labs create real resources and may incur charges. The browser and server sign in separately. End the lab and verify cleanup before stopping the server. Closing a tab leaves resources running.

## How it works

![BlueDamLab browser, Python grader, SQLite, local fixtures and optional AWS roles](docs/architecture.svg)

The server listens on loopback. Keep it on the learner's device. See [architecture and verification](docs/architecture.md) for the request flow, grading model and test commands.

## Contribute

- [Contribution guide](CONTRIBUTING.md) · [Development plan](docs/development.md) · [Changelog](CHANGELOG.md)
- [Research and sources](docs/research/README.md) · [Classic editor and CLI](REFERENCE.md) · [Classic exercise authoring](docs/classic-authoring.md)

BlueDamLab is an independent personal project. Original code, training material and artwork are available under the [Apache License 2.0](LICENSE). Bundled dependencies retain their [third-party notices](web/THIRD_PARTY_NOTICES.txt).
