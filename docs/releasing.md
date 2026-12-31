# Preparing a BlueDamLab pre-release

A source ZIP built from this checkout includes the offline app, all four incident workspaces, classic exercises, English guides, tests, third-party notices and license. It excludes learner progress. Publishing a repository and creating a GitHub release are separate maintainer actions.

## Review the candidate

1. Use a clean checkout of the intended revision. Confirm the branch, remote and history before making any repository public. Review contributor metadata and prior revisions separately from the ZIP.
2. Check `VERSION` in `lab.py`, the web package and lockfile, [changelog](../CHANGELOG.md) and [release notes](releases/v0.1.0-alpha.md). Confirm the original work's [license](../LICENSE) and [dependency notices](../web/THIRD_PARTY_NOTICES.txt).
3. Follow [the test and rebuild instructions](../CONTRIBUTING.md#run-the-checks). Run `npm run check:bundle` from `web/` to check the entire shipped UI against a fresh build before packaging. Inspect screenshots at full size. Publish only simulated evidence or reviewed, redacted examples.
4. Inspect `git status --short`, `git diff --cached` and the tracked paths. Exclude workspace data, live reports, account identifiers, generated access templates and private configuration. The packager checks common filenames and rejects recognized incident reports, drafts and interrupted-work backups even in renamed JSON files. Review the changes yourself for other private files or text. The checks cannot identify every format or fragment.
5. Review the exact target of any existing release tag. Never move an existing public tag to a different revision.

## Rehearse locally

From the project root with Git and Python installed, run the commands below. The packaging script reads the Git index, including **staged** changes. It rejects unstaged changes and omits untracked files. For a public release, use a clean checkout so the index matches the release commit.

```console
python lab.py --version
python tools/package_release.py --snapshot
```

After extraction, run [the presenter check](demo.md#before-a-presentation) with `python lab.py demo --check` from the extracted folder. This checks the four incident walkthroughs. The separate `python lab.py verify` command checks the classic catalog.

The script creates a source ZIP and matching SHA-256 file in `dist/`. A clean checkout produces `BlueDamLab-local-<commit>.zip`. If the index contains staged changes, the name is `BlueDamLab-local-tree-<tree>.zip`. Both names use the first 12 characters of the relevant Git identifier. Keep that name when sharing a test result. The CLI version can be identical across different development builds.

The packaging check also examines staged paths that Git would normally ignore. It rejects browser downloads, SQLite sidecars and backups, local test traces and infrastructure state. If it names a file you staged by accident, unstage that path and review the remaining changes. The check leaves local files intact. It can recognize supported JSON exports under other names. Review any other formats manually.

The script replaces earlier files of the same name only after testing the extracted copy without site packages. It starts the real `web` and `demo` commands on loopback, checks the bundled files and all four incidents, and confirms that saved TRAIL and KMS grades survive a restart and stay out of the demo. It also saves two local S3 reports and stops the demo. The command line and a new practice server must agree on the 100-to-80 score change and the missing original, without importing the demo attempt. The rehearsal also checks the catalog. No commit, tag, network upload or AWS deployment is performed.

Verify the digest before unpacking. From `dist/`, replace `FILE.zip` with the printed name. On Linux, run `sha256sum -c FILE.zip.sha256`. In PowerShell compare the output of `Get-FileHash .\FILE.zip -Algorithm SHA256` with the digest in the adjacent file.

Extract into an empty folder. Run `python lab.py web` from the folder containing `lab.py`. Confirm **Local practice**, all four incidents at **Not started** and a working **How it works** dialog. Open each briefing. Check the [audit](trail-001.md) and [backup key](kms-001.md) walkthroughs in a separate demo workspace and regrade their JSON exports. Complete the [S3 quick start](../README.md#try-the-first-check), download the report and confirm the dashboard reflects the grade. Stop with Ctrl+C.

## Build an offline presenter kit

Once per development machine, install [the frontend dependencies and Chromium](architecture.md#rebuild-and-test). This populates the npm cache for the platform. From the project root, use the same reviewed Git index as the local snapshot.

```console
python tools/package_release.py --presenter
```

This option creates a local source ZIP, `BlueDamLab-presenter-<id>.zip` and a one-page `BlueDamLab-presenter-<id>.pdf` for the facilitator. Each file has a separate SHA-256 file in `dist/`. The presenter PDF contains answers. Keep it off the audience screen. It uses the extracted snapshot to install the locked dependencies from the offline cache, check the browser bundle and run the [guide journeys](architecture.md#regenerate-documentation-and-handouts). A cache miss requires repeating the frontend setup while connected. Capture times can vary between kits built from the same source.

Before saving any of these files, the packager extracts the finished kit. Chromium opens **Start here.html** with scripts disabled, follows all four case links, checks the KMS practice links and commands, and checks narrow and wide layouts. It prints the page with notes closed and open. Each version must fit one page on A4 and Letter without local file links. The separate presenter PDF is the A4 version with the notes open.

Extract the entire presenter ZIP into an empty folder. Open **Start here.html** in a browser. The worksheet and all PDF handouts work without Python. For grading, open the included `BlueDamLab` folder in a terminal and run `python lab.py demo --check` before the session. The audience machine needs Python 3.9+ with SQLite for the interactive lab. It does not need Node.js or a network connection.

To recheck the files after copying the kit to another computer, run this from the included `BlueDamLab` folder.

```console
python -m tools.check_materials ../materials
```

Packaging runs the same check on the captured materials. It checks each Chromium PDF for the expected title, a complete file ending and page count. Each worksheet has four pages. Each KMS investigation sheet has one page and a matching original case in JSON. It replays every local grade and compares the guide and all eight submissions with a fresh worksheet, allowing for different check times. Still inspect the printed pages for clipping and confirm that the question sheets omit the explanations.

The kit combines the source ZIP entries with a start page and nine teaching files under `materials/`.

- Share `BlueDamLab-questions.pdf` for predictions across four incidents.
- For an individual KMS investigation, share one desk's `KMS-001-<desk>.pdf` and matching JSON. Dispatch, Claims and Returns have different starting grants. Each pair contains the original evidence without a learner's selections.
- Keep `BlueDamLab-answers.pdf` and `BlueDamLab-demo-reports.zip` with the facilitator until the discussion. Reviewing this ZIP in the local dashboard should show eight matching grades and four unfinished incidents.

## Prepare a versioned release

- The [original v0.1.0-alpha](releases/v0.1.0-alpha.md) is already published. Preserve its tag and assets. Select a new version for a future release, align the version files and write release notes for that revision.
- Run `python tools/package_release.py` without `--snapshot` from the clean release checkout to create `BlueDamLab-<version>.zip`. This command replaces the corresponding local versioned ZIP and checksum after successful checks. Inspect the extracted copy before publication.
- Attach the reviewed ZIP and its checksum together. Verify both from a fresh download after publication. The GitHub-generated source archive is packaged separately and may have a different digest.
