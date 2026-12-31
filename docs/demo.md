# Can dispatch still read the right file?

**Five minutes · One browser · No cloud account**

The shipping team needs the approved register. The incident lead also needs the complete history. Can one repair satisfy both?

[Watch the silent demo (2:26)](https://github.com/Beaver-Dam-Community/BlueDamLab/releases/download/v0.1.0-alpha/BlueDamLab-S3-003.mp4) · [One-page brief](https://github.com/Beaver-Dam-Community/BlueDamLab/releases/download/v0.1.0-alpha/BlueDamLab-Brief.pdf) · [Grading rules](grading.md#s3-003)

## Start the demo

Use Python 3.9+ with SQLite and a browser. From your checkout or extracted source ZIP, open a terminal in the folder containing `lab.py`. If you need a copy, [download the main branch ZIP](https://github.com/Beaver-Dam-Community/BlueDamLab/archive/refs/heads/main.zip). Development snapshots can differ from main. Follow the walkthrough in the same folder as your copy of the lab.

```console
python lab.py demo
```

Use `py -3` on Windows or `python3` on macOS and Linux if needed. Open the printed loopback URL. Check for **Offline demo · Temporary workspace**. Choose **S3-003**, the first incident in demo mode. **Compare saved reports** sits above the incident list. The first S3 shift has two saves after approval. The event IDs and version labels may differ from the video.

To skip the dashboard, use `python lab.py demo kms-001` for [The Backup Key](kms-001.md) or replace `kms-001` with `s3-003`, `iam-001` or `trail-001`. Each command opens the same initial briefing on every launch. Choose **All incidents** to reach the rest of that temporary demo. On a narrow screen, use **Open menu** first. For a worksheet or a saved file, omit the incident ID and use the matching option below.

**Using the v0.1.0-alpha release?** Run `python lab.py --workspace ../first-visit web` with an unused folder. This older build saves progress and draws a random case. Follow the receipt in your own case. There may be only one save after approval. Use a fresh copy of the main branch for the exact walkthrough below.

Have a [presenter kit](releasing.md#build-an-offline-presenter-kit)? Extract it fully and open **Start here.html** for the worksheet and question sheets. For the commands in this guide, use the included `BlueDamLab` folder.

**Want to start with a blank KMS investigation?** On **Start here.html**, expand **Practice KMS-001 from the beginning**. Hand out one desk's PDF per visitor. Ask which receipt and grant deserve attention. Run the command alongside that sheet from the extracted `BlueDamLab` folder. The browser opens the same case with no answers filled in. Each visitor can try another desk in a fresh demo. Download a report before closing each demo.

**Three minutes with one visitor?** Before sharing your screen, open **Presenter notes and answers** on **Start here.html**. Print with the notes open for a one-page guide. Disable browser headers and footers to omit the local address. Close the notes before projecting. Pick a single worksheet pair, ask what changed, and let the visitor improve B. The [longer walkthrough below](#ask-before-revealing) starts from a blank S3 attempt.

## Before a presentation

Run this optional check in the copy you plan to present. The output includes the expected scores. Keep the terminal off the projector if visitors want to predict them.

```console
python lab.py demo --check
```

The check runs three temporary servers in sequence. It closes each one before starting the next.

1. **Fresh demo.** Load the pages and bundled assets, grade all four walkthroughs and compare the final dashboard to the expected scores. Compare each pair of reports with the saved revisions and repeat each shift with blank answers. The S3 ZIP must show both the 30-point gain overall and the 20-point loss at the last check.
2. **Worksheet.** Reproduce all eight checks and compare the handout to the evidence in workspace history. Download the ZIP, replay each pair and verify that the collection still needs work.
3. **Reopened ZIP.** Rebuild the latest answers, verify that each is repair B, complete all four incidents and replay a new ZIP. Each incident must now have its starting grade and a 100-point grade. The original ZIP must remain unchanged.

A successful run removes the temporary folders and returns exit code 0. It leaves regular practice and browser storage alone. No browser opens and no AWS access is needed.

| Walkthrough | Expected scores | Observation |
| --- | --- | --- |
| S3-003 | 50 → 60 → 100 → 80 | The last ordinary read succeeds even after an original disappears. |
| IAM-001 | 80 → 100 | One assignment still grants a forbidden write after the shared policy edit. |
| TRAIL-001 | 70 → 100 | The archive read drops out in the second verification batch. |
| KMS-001 | 85 → 100 | A new incremental backup opens while the manifest stays closed. |

If a file is missing, extract a complete copy into a new folder. If a specific port matters, add `--port 8765` to both commands. The check releases the port when it exits. If another process holds it, omit the option to use an available port.

After the check, run `python lab.py demo`. Open the printed URL on the presentation screen and make sure all four cards and the first evidence view are readable. The command checks the local service without rendering the browser interface.

## Ask before revealing

| Time | Visitor decision |
| --- | --- |
| 0–1 min | Open **Review evidence**. Which file does dispatch need? Read the key and signed receipt. |
| 1–2 min | Find the first change that conflicts with approval. Is the last writer responsible for the first error? Select an event and a source version. |
| 2–3 min | Choose **Open recovery**, then **Check recovery**. Predict which checks a copy of the wrong file would satisfy. |
| 3–4 min | Choose **Review recovery**, copy the approved file as current and check again. What would a reader see without a version ID? |
| 4–5 min | Download the report. In this disposable simulation only, remove one original after recovery. Predict the score before checking again. |

<details>
<summary>Facilitator walkthrough and expected scores</summary>

1. The 08:45 receipt specifies East dock, 19 crates and seal NL-3017. The 08:46 save switches to West. The 08:52 save changes the seal again. The 08:51 event affects a different key. Choose **EV-004** and **r01**, then check. **50/100** rewards diagnosis and preservation. Dispatch still reads the wrong file.
2. Copy **local-r03** as current. Check again. **60/100** rewards a new version. The destination remains wrong.
3. Copy **local-r01** as current. Check again. **100/100** means all seven checks passed, including the ordinary dispatch read. Download the JSON and use **Verify saved report** before changing anything else.
4. Choose **Review recovery** and remove **local-r03**. Confirm **Remove version** and check again. **80/100** means dispatch still reads the approved bytes, but one original version ID is gone. The earlier report describes the earlier state. Download a second report to compare.

The real AWS walkthrough is separate. Never repeat the removal step against a live bucket.

</details>

<a id="two-more-questions-for-visitors"></a>

## Three more questions for visitors

Use **All incidents** to switch cases. Each case keeps its own grade. These optional paths use the first shift in the current source build. If the evidence differs, follow the records in your own case. Regular practice and in-app restarts can draw different shifts.

<details>
<summary>IAM-001 · Can removing one permission leave the same access in place?</summary>

1. In **Evidence**, compare the post-handover requests with the duty roster. In **Findings**, select **EV-004**, identify both **shift-handover** and **access-desk**, and cite **CM-02** and **CM-03**.
2. Choose **Edit permissions**. Clear **Publish release** and **Update register** from **shift-handover**. Keep the status read. Choose the handover check that rechecks every permitted and forbidden duty. **Validate changes** should give **80/100**. Which assignment still lets the release operator change the register?
3. Choose **Review policy**. Remove **access-desk** from the release operator and validate again. At **100/100**, all six decisions match the roster. Open **Export and print** and choose **Report**.

**Optional same-score comparison.** In step 2, clear only **Publish release** first. Select the handover check and validate. Download this 80-point report. Then clear **Update register** from the shared policy and save the next 80-point report. Compare them on the dashboard. Both people still have the register write through **access-desk**. The access owner needs it. The release operator does not. Return to the case and complete step 3.

</details>

<details>
<summary>TRAIL-001 · Can the log contain every required event and still collect too much?</summary>

1. In **Review evidence**, identify **EV-103**, the first missing required read. Select the cause that describes missing object reads.
2. Choose **Edit selectors** and enable **Object reads**. Leave management events and writes on. Remove only the final slash from the approved prefix and choose **Check coverage**. At **70/100**, the archive and future-key checks explain why a broader match costs points.
3. Choose **Review selectors**, restore the slash and check again. Expect **100/100** across eight checks. Choose **Download report** for the grade or **Export log** to inspect the delivered events.

</details>

<details>
<summary>KMS-001 · Can a narrower grant break tomorrow's restore?</summary>

1. Open **The Backup Key**. Ask which job needs to open a backup and which only needs to seal one. In **Review evidence**, compare **KR-102** with **KR-103**. Only the latter opened data. Choose **KR-103** and **Export**.
2. Choose **Edit grants**, uncheck **Export grant** and require both **Desk=Dispatch** and **Kind=backup**. Select **Equals** and **Changes only**. Ask which of the three newly denied reads should still work.
3. Choose **Check grants**. At **85/100**, show **Missed outcomes only**. The failed incremental restore includes a new Part label. Its grant requires exactly two pairs. A failed retry with a missing label is a separate, unscored example.
4. Choose **Review grants**, select **Subset** and check again. At **100/100**, both restores and the next write work. Use **Compare with previous check** to see which outcome changed. The new grant still requires both stable pairs.

For a solo retry or a second audience, use **Download evidence** under Evidence, then [start a fresh copy](kms-001.md#start-the-same-shift-without-answers). Everyone gets the same records with no submissions or grades.

![The grant editor shows three changed receipts, including a denied incremental restore](screenshots/kms-grants.png)

</details>

For a paper handout, choose **Print report** in S3, TRAIL or KMS. In IAM, open **Export and print → Print**. Review any personal handoff or reflection text before sharing the IAM printout. Printouts summarize the checks. Keep the JSON files for replay.

After any case, try `python lab.py review "report.json" --compare` with the downloaded file path. The first S3 report still replays at 100 after the later 80-point check. Each download describes the attempt at the time it was graded. See [how to interpret a comparison](grading.md#compare-a-downloaded-grade).

### Continue from a saved report

Run this in the folder containing `lab.py`. Replace the example path with a local JSON grade or a [replay copy](grading.md#recover-a-missed-download).

```console
python lab.py demo --from-report "recovery-60.json"
```

Open the printed address. The selected incident opens at its debrief. The lab confirms the score and individual checks, then grades the submitted answers in a fresh temporary attempt. It imports one check. The original file, usual practice workspace, other grades and notebook stay separate.

For example, reopen the 60-point S3 check from the first walkthrough. Select **Review recovery**, copy the approved version as current and choose **Check recovery**. If every original remains intact, the score rises to 100. Choose **All incidents → Compare saved reports → Workspace history** to compare both checks. A missing original remains missing when you reopen that grade. To repeat the decision, use a report saved before the removal.

An IAM report needs its shift seed. TRAIL and KMS need a numbered verification batch and continue with the next batch after you edit. An interrupted save, a policy export, a journal or an AWS result cannot replace a local grade. If the saved result differs from replay, use `python lab.py review FILE --compare` to inspect it.

Download your new grade before pressing Ctrl+C. To reopen the same starting point again, run the command with the original report.

### Continue from a demo ZIP

To continue several incidents together, keep the original **Download demo reports** ZIP. Use its full path, including quotes if the path contains spaces.

```console
python lab.py demo --from-report "demo-reports.zip"
```

The lab verifies every saved check in memory before opening **Continue your demo**. Each included incident starts with the latest graded answers and one entry in a fresh history. Select its card to open the debrief. Other incidents start with blank answers. The original ZIP keeps the older grades. To try an earlier repair, extract its JSON file and open that file instead.

For example, save a fresh worksheet and close the server. Reopen the ZIP. S3 starts at 60, IAM at 80, TRAIL at 50 and KMS at 85. Each debrief shows repair B. Make a correction and run the check again. **Compare with previous check** now compares B to your change. Download the new ZIP before exiting. To see the original worksheet questions again, run `python lab.py demo --worksheet`.

If any grade differs from replay, the whole import stops. Inspect the original with `python lab.py review "demo-reports.zip" --compare`. The tool accepts an original demo ZIP up to 8 MiB. The larger presenter and source archives are distributions and cannot be reopened as reports.

### Why did the score fall?

If you missed a download during the demo, open **All incidents → Compare saved reports → Workspace history**. Select **S3-003** and compare the last two checks. The approved read still succeeds at 80 points. The missing original version explains the loss. Choose **Download replay copy** for each check you want to keep before restarting the lab or stopping the demo. You can also [save a single check](grading.md#recover-a-missed-download).

To repeat the comparison from both S3 exports, open **Compare saved reports → Downloaded files** on the dashboard. Use the 100-point report as the baseline and the 80-point report as the current result. Select **Compare grades**.

You can also compare them after stopping the demo. Use their actual paths in place of the examples below. The 80-point file comes first.

```console
python lab.py review "recovery-80.json" --against "recovery-100.json"
```

Ask which original is missing. Both reads still return approved contents, but only the baseline contains `local-r03`. Exit code 1 is expected for the incomplete repair. See [comparing two repairs](grading.md#compare-two-repairs).

### Compare two repairs with the same score

For an interactive visit, start a fresh worksheet from the folder containing `lab.py`.

```console
python lab.py demo --worksheet
```

1. Open the printed address. The dashboard starts in **Workspace history**. Select an incident to see two fictional repairs, A and B, graded by the regular local checks.
2. Read the table and optionally predict the result. Choose **Compare grades**. Predictions stay in the tab and have no effect on points.
3. Follow **Open current … attempt** to inspect repair B. Use **Review recovery**, **Review policy**, **Review selectors** or **Review grants** to make your own repair. Check it and return to **All incidents**.
4. Choose **Compare grades** to see how your first repair differs from B. With browser storage disabled, select the same incident again.
5. After two or more repairs of your own, choose **Repair B to latest** to measure your total progress since B. **Latest two checks** isolates your last change. **Original A and B** brings back the prediction question. Choose **Compare grades** after selecting a pair.

After a pass, **All incidents** keeps the comparison on that incident. Use **Next** to select the first unfinished repair in worksheet order. After four passes, **Go to demo reports** moves to the download button. Choose **Download demo reports** to save your ZIP. Restarting any incident ends this guided sequence.

Choose **Print comparison** on **Original A and B** to keep the evidence table, question and explanation together. The printout omits your prediction and whether it was correct.

![S3 worksheet comparing the signed receipt with two 60-point copies before the visitor makes a prediction](screenshots/worksheet.png)

For the first two JSON files, expand **Check details and downloads** before making an edit. After another grade, both downloads appear beside the revision selectors. Save what you need before stopping the demo. **Repeat this shift** starts with blank answers. Run `python lab.py demo --worksheet` again for a fresh set of graded examples.

<a id="print-the-three-incidents"></a>

### Print the four incidents

In `demo --worksheet`, choose **Print handout**. A new tab shows the four original examples, one per page. Leave **Include explanations** unchecked for visitors. Choose **Print all four** and use the browser's PDF option or a printer. For a presenter copy, turn on **Include explanations** and print again. A4 and Letter work at the default scale with browser headers and footers off.

Each practice page asks the visitor to choose an observation, support it with evidence and explain how to verify service continuity. The answer pages include the actual graded differences. They use the examples from launch. Later repairs, predictions and downloaded files stay out of both versions.

**Without a running server**, open [the comparison worksheet](demo-comparisons.html) from the extracted folder in your browser. If you are reading this guide on GitHub, open the file locally to see the formatted tables. The page uses fictional records. Select a prediction, then expand the explanation. You can use the arrow keys to change your answer and **Clear choice** to reset one incident. The page needs no JavaScript. It sends no answers and prints no selections.

Use one case for a short discussion or allow about 20 minutes for all four. Ask the visitor to identify the remaining problem from the table before opening the explanation. The instructions under each answer reproduce both grades in a fresh `python lab.py demo`. If you already ran the first shift, choose **Restart lab → Repeat this shift → Start new attempt**. The audit example depends on the first two checks. If you changed shifts, start a fresh demo to recover the original cases.

- **S3-003** compares two 60-point copies. Which field besides the dock changed?
- **IAM-001** compares two 80-point policy edits. Who still holds the unwanted permission?
- **TRAIL-001** compares two 50-point selectors. Whose write disappeared?
- **KMS-001** compares two 85-point grant plans. Which necessary restore did B lose when it protected the manifest?

Print the page with explanations closed for a worksheet with writing space. Open all four before printing for presenter notes. Each incident starts on a separate printed page.

### Invite a contribution

Ask whether `claims/staging/` and `claims-staging/` should follow the same audit rule. The [three-minute contributor exercise](contributing-a-check.md) checks the answers against the real offline selector without changing the recorded demo.

## After a passing repair

Open **Practice a handoff** in the local debrief. Ask a visitor to pick one statement and name the evidence that would settle it. After they choose **Supported**, **Contradicted** or **Unknown**, compare their reasoning with the explanation. This optional discussion leaves the score and report untouched.

## Between visitors

Before restarting an incident or stopping the server, choose **All incidents → Download demo reports** below the cards. This saves one ZIP with a guide and a JSON replay copy for each graded check in the current attempts. A fresh worksheet includes all eight example reports. After your repairs, it also includes each new grade.

- The ZIP includes submitted answers. Ungraded edits, notes and earlier attempts stay out. For unfinished edits, keep a draft separately. In KMS-001, choose **Download draft** on Grants to [continue in a separate demo](kms-001.md#pause-before-grading).
- To check the ZIP in the browser, start any offline lab and open **Compare saved reports → Downloaded files**. Choose the original ZIP in either field, leave the other field empty and select **Review ZIP**. Expand **Explain** for the last graded revision to see observations, points and the first incomplete check. This works even with a single grade. With two or more grades, you can also compare the first and latest repairs. With at least three, choose **Compare last two S3-003 repairs** or the equivalent for IAM, TRAIL or KMS. In the S3 walkthrough, the first and latest checks show a gain from 50 to 80. The last two show why 100 fell to 80. Dispatch still reads the right file, but an original version is missing. **Print score summary** lists scores and verdicts without the detailed answers. This also works after the original demo has stopped.
- To [continue the latest repairs in a temporary demo](#continue-from-a-demo-zip), run `python lab.py demo --from-report "demo-reports.zip"` with your actual filename. Earlier checks stay in the original download.
- To check everything from a terminal without extracting files, run `python lab.py review "demo-reports.zip" --compare` with your actual filename. Use the original download, up to 8 MiB. The command checks every saved grade and lists each incident from earliest to latest. It cannot establish authorship or confirm a live AWS result.
- A fresh worksheet should say **8 saved grades match local replay** and **Needs work** (exit 1). After you finish all four repairs, expect **Passed** (exit 0), even with earlier low scores. A changed grade suppresses the verdict (exit 3). A missing file or unreadable ZIP produces an input error (exit 2).
- Extract the ZIP and read `BlueDamLab-demo-guide.txt`. The guide lists files by incident, newest first. In `s3-003-local-replay-a1-r6-score60.json`, `a1` identifies the attempt and `r6` the revision. Use the lower revision as the baseline for **Compare saved reports**.
- If another tab saved a change, review the refreshed cards and download again. If a grade cannot be replayed or the ZIP would exceed 8 MiB, use **Workspace history** to download individual checks. Confirm that you can open your files before stopping the demo.

To repeat one incident, save the current report and select **Restart lab → Repeat this shift → Start new attempt**. The lab restores the same starting evidence with blank answers. The other three incidents keep their progress. Select **New shift** for a different case.

For a new visitor who should start all four cases from scratch, press Ctrl+C in the terminal and run `python lab.py demo` again. Open the newly printed address. Closing the browser tab alone leaves the server running.

A normal stop removes the temporary database. Browser notes stay in that tab's session storage until the tab is closed. Downloaded files remain on the device. Remove any copies you no longer need. For persistent practice, switch to [the regular dashboard](../README.md#quick-start).
