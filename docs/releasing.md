# Preparing a BlueDamLab pre-release

The main branch source ZIP includes the offline app, all three incident workspaces, classic exercises, English guides, tests, third-party notices and license. It excludes learner progress. Publishing a repository and creating a GitHub release are separate maintainer actions.

## Review the candidate

1. Use a clean checkout of the intended revision. Confirm the branch, remote and history before making any repository public. Review contributor metadata and prior revisions separately from the ZIP.
2. Check `VERSION` in `lab.py`, the web package and lockfile, [changelog](../CHANGELOG.md) and [release notes](releases/v0.1.0-alpha.md). Confirm the original work's [license](../LICENSE) and [dependency notices](../web/THIRD_PARTY_NOTICES.txt).
3. Follow [the test and rebuild instructions](../CONTRIBUTING.md#run-the-checks). Run `npm run check:bundle` from `web/` to check the entire shipped UI against a fresh build before packaging. Inspect screenshots at full size. Publish only simulated evidence or reviewed, redacted examples.
4. Inspect `git status --short`, `git diff --cached` and the tracked paths. Exclude workspace data, live reports, account identifiers, generated access templates and private configuration. Automated file checks cover only common filenames.
5. Review the exact target of any existing release tag. Never move an existing public tag to a different revision.

## Build and test the archive

From the project root with Git and Python installed, run the commands below. The packaging script reads the Git index, including **staged** changes. It rejects unstaged changes and omits untracked files. For a public release, use a clean checkout so the index matches the release commit.

```console
python lab.py --version
python tools/package_release.py
```

The script creates a source ZIP and a matching SHA-256 file in `dist/`. It replaces earlier files of the same name after testing the extracted copy without site packages. It starts the real `web` and `demo` commands on loopback, checks the bundled files and all three incidents, and confirms that a saved TRAIL grade survives a restart and stays out of the demo. It also checks score progression and the catalog. No commit, tag, network upload or AWS deployment is performed.

Verify the digest before unpacking. From `dist/`, use `sha256sum -c BlueDamLab-0.1.0-alpha.zip.sha256` on Linux. In PowerShell compare the output of `Get-FileHash .\BlueDamLab-0.1.0-alpha.zip -Algorithm SHA256` with the digest in the adjacent file.

Extract into an empty folder. Run `python lab.py web` from the folder containing `lab.py`. Confirm **Local practice**, all three incidents at **Not started** and a working **How it works** dialog. Open each briefing. Check the [audit walkthrough](trail-001.md) in a separate demo workspace and regrade the JSON export. Complete the [S3 quick start](../README.md#try-the-first-check), download the report and confirm the dashboard reflects the grade. Stop with Ctrl+C.

## GitHub handoff

- Suggested repository name is `BlueDamLab`. Use the description “Practice AWS defense by repairing IAM permissions and recovering S3 versions, then verify that legitimate work still succeeds.”
- Suggested topics are `aws`, `cloud-security`, `blue-team`, `incident-response`, `iam`, `s3` and `security-training`.
- Target tag is `v0.1.0-alpha`. Use **BlueDamLab v0.1.0-alpha** as the release title and mark it as a pre-release. Draft the body from [the release notes](releases/v0.1.0-alpha.md). Use links to the tagged files when copying Markdown outside the repository.
- Attach the reviewed ZIP and its checksum together. Verify both from a fresh download after publication. The GitHub-generated source archive is packaged separately and may have a different digest.
