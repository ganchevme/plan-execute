# Contributing

This skill is maintained primarily for my own use. Keeping it lean, understandable and dependable is a priority.

Forks, copies and adaptations are welcome under the project's license.

Contributions are considered selectively. Small bug fixes and precise clarifications are the most likely to be accepted. Explain the concrete problem, provide a reproducible example where applicable, and justify why the proposed change is necessary and narrowly scoped.

For a correction beyond a small fix, open an issue to discuss it before preparing a pull request.

Feature requests, broad refactoring and additional dependencies are generally outside the project's scope.

Contributors must understand, review and verify everything they submit, including AI-generated material. Unexplained or unverified changes are unlikely to be reviewed.

There is no commitment to review or merge submissions.

## Verification

Use a suitable Python 3.9+ interpreter in this repository's permitted development environment; these checks require no third-party Python packages. This example creates a local environment named `.venv` from the checkout root; use equivalent commands for an existing environment or another interpreter name/location:

```sh
python3 -m venv .venv
.venv/bin/python -m unittest discover -s scripts -p 'test_*.py'
.venv/bin/python scripts/check_package.py
```

On Windows, use `.venv\Scripts\python.exe` in place of `.venv/bin/python`. Include the relevant command results with your proposal. For instruction changes, explain the realistic scenario you checked and the observed behavior.

## Build installer ZIPs

From the source checkout, use the same local Python environment to build and verify the installers in `dist/`:

```sh
.venv/bin/python scripts/package_installers.py
.venv/bin/python scripts/package_installers.py --verify
```

Use `--output-dir` with both commands to build and check another directory. Verification compares the ZIP contents and checksums with the current source.

For a release, update the version in `SKILL.md` and the matching [changelog](CHANGELOG.md) entry, then push a new tag named `v` followed by that version. GitHub Actions runs the checks and attaches the five installers and `SHA256SUMS` to a draft release. Review its assets and publish it when ready.

If the run failed before creating a draft, start a new run under **Actions → Validate → Run workflow**, select `main`, and enter the existing version tag. This uses the workflow on `main` and builds from the tag's source. If a failed upload left a partial draft, review the run and complete the asset upload for that draft before publishing. The workflow preserves existing releases and drafts.
