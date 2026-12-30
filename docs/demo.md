# Can dispatch still read the right file?

**Five minutes · One browser · No cloud account**

The shipping team needs the approved register. The incident lead also needs the complete history. Can one repair satisfy both?

[Watch the silent demo (2:26)](https://github.com/Beaver-Dam-Community/BlueDamLab/releases/download/v0.1.0-alpha/BlueDamLab-S3-003.mp4) · [One-page brief](https://github.com/Beaver-Dam-Community/BlueDamLab/releases/download/v0.1.0-alpha/BlueDamLab-Brief.pdf) · [Grading rules](grading.md#s3-003)

## Start the demo

Use Python 3.9+ with SQLite and a browser. From a [main branch checkout](https://github.com/Beaver-Dam-Community/BlueDamLab/tree/main) or an [extracted main ZIP](https://github.com/Beaver-Dam-Community/BlueDamLab/archive/refs/heads/main.zip), open a terminal in the folder containing `lab.py`.

```console
python lab.py demo
```

Use `py -3` on Windows or `python3` on macOS and Linux if needed. Open the printed loopback URL. Check for **Offline demo · Temporary workspace** and choose **S3-003**. The first S3 shift has two saves after approval. The event IDs and version labels may differ from the video.

**Using the v0.1.0-alpha release?** Run `python lab.py --workspace ../first-visit web` with an unused folder. This older build saves progress and draws a random case. Follow the receipt in your own case. There may be only one save after approval. Use a fresh copy of the main branch for the exact walkthrough below.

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

## Between visitors

Press Ctrl+C in the terminal and run `python lab.py demo` again. Open the newly printed address. All three incidents start blank. **Restart lab** within the app draws a new case instead. Closing the browser tab alone leaves the server running.

A normal stop removes the temporary database. Browser notes stay in that tab's session storage until the tab is closed. Downloaded files remain on the device. Remove any copies you no longer need. For persistent practice, switch to [the regular dashboard](../README.md#quick-start).
