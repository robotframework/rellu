# Contributing to rellu

## Development

Changes are made in a fork and proposed as pull requests against the `main`
branch of [robotframework/rellu](https://github.com/robotframework/rellu).

1. [Install uv](https://docs.astral.sh/uv/getting-started/installation/). It
   takes care of the virtual environment and the dependencies, and downloads
   a suitable Python if you don't have one.

2. Fork the repository on GitHub, clone your fork and create a branch:

   ```bash
   git clone https://github.com/<username>/rellu.git
   cd rellu
   git switch -c my-change
   ```

3. Install rellu and its development dependencies to `.venv`:

   ```bash
   uv sync
   ```

4. Make your changes and run the tests:

   ```bash
   uv run invoke test
   ```

   See [Tests](#tests) below for how the tests talk to GitHub.

5. Format, lint and type-check the code:

   ```bash
   uv run invoke lint
   ```

   It formats the code with [ruff](https://docs.astral.sh/ruff/), fixes the
   lint findings ruff can fix and type-checks the code with
   [mypy](https://mypy.readthedocs.io) in strict mode. Fix the remaining
   findings by hand. `uv run invoke lint --check` only checks, without
   changing files, and fails on any finding. The configuration is in
   `pyproject.toml`.

6. Commit the changes, push the branch to your fork and open a pull request.

Dependencies are declared in `pyproject.toml` and locked in `uv.lock`. If you
change them, commit also the updated `uv.lock`.

### Tests

Tests are in `utest`. `uv run invoke test` runs them and prints a coverage
summary.

Tests that use the GitHub API replay responses recorded in
`utest/cassettes/<test module>/` with
[pytest-recording](https://github.com/kiwicom/pytest-recording) and
[VCR.py](https://vcrpy.readthedocs.io). By default the tests run in strict
replay mode: they need neither network nor a token, other network access is
blocked, and a request without a recorded response fails the test. A new
test that uses the GitHub API is marked with `@pytest.mark.vcr` and needs
its responses recorded.

`uv run invoke test --live` runs the tests against the real GitHub API and
re-records the cassettes. Use it to record new tests and to detect drift
between the recordings and GitHub. It requires a GitHub token in the
`GITHUB_TOKEN` environment variable, because rellu talks to GitHub only
through the GraphQL API, which does not allow anonymous requests. A read-only
token is enough, but it must see the Priority field values of
MarketSquare/robotframework-browser. A fine-grained token with MarketSquare as
its resource owner can, and it also reads robotframework/rellu, because the
rellu issues the tests use have no field values and their public data is
enough. If those issues get field values, one fine-grained token can no
longer read both repositories, since it has only one resource owner. If you
have the [GitHub CLI](https://cli.github.com), you can use:

```bash
GITHUB_TOKEN=$(gh auth token) uv run invoke test --live
```

The `Authorization` header and noisy response headers are dropped before
recording, so the cassettes do not contain the token. Review the changed
cassettes with `git diff`, and commit them as a separate change explaining
why they were re-recorded.

Tests of whole release notes compare the rendered text with approved files
in `utest/approved_files/` using
[ApprovalTests](https://github.com/approvals/ApprovalTests.Python). When the
text differs, the test fails, writes what it got next to the approved file
as a `.received.txt` file and opens a diff tool if it finds one. If the
change is intended, approve it by copying the received file over the
approved one, or with the diff tool. Review changed approved files with
`git diff` like cassettes. ApprovalTests' pytest plugin is turned off in
`pyproject.toml` and its helper script downloads are disabled in
`utest/conftest.py`, so tests make no network requests.

Project tasks are implemented with [Invoke](https://www.pyinvoke.org) in
`tasks.py`. List them with `uv run invoke --list`.

### What CI expects

Every pull request, and every push to `main`, runs the
[CI workflow](.github/workflows/ci.yml). It needs no secrets, so pull
requests from forks run it the same way. GitHub holds the first pull request
of a first-time contributor until a maintainer approves the run. Its jobs are:

- `lint`: `uv run invoke lint --check` on Python 3.15.
- `test`: `uv run invoke test` on Python 3.11 and 3.15, the oldest and the
  newest supported versions.
- `ci-ok`: succeeds only if all the jobs above succeeded.

Each job installs the dependencies with `uv sync --locked`, so CI fails if
`uv.lock` is not in sync with `pyproject.toml`. Run `uv lock` and commit
`uv.lock` to fix it.

`ci-ok` is the only check required for merging. To pass it, run these
before pushing:

```bash
uv run invoke lint --check
uv run invoke test
```

A new push to a pull request cancels the run of the earlier push.

### Weekly checks

The [Weekly workflow](.github/workflows/weekly.yml) runs every Monday, and
can be run by hand from the *Actions* tab. On Python 3.11 and 3.15 it:

1. runs `uv run invoke test --live` with the locked dependencies, which
   fails if GitHub's API has drifted from the recorded cassettes, and
2. runs `uv sync --upgrade` and then `uv run invoke test`, which fails if a
   new release of a dependency breaks rellu. The upgraded `uv.lock` is not
   committed.

The live tests run with the `LIVE_TEST_TOKEN` repository secret: a
fine-grained personal access token with MarketSquare as its resource owner
and *Issues: read* on MarketSquare/robotframework-browser, approved by a
MarketSquare administrator if the organization requires it. Both
organizations refuse fine-grained tokens with a lifetime over 366 days, so
the token has to be replaced at least once a year. Without the secret the
workflow falls back to its own token, which cannot read MarketSquare's
issue field values.

The upgrade steps run even if the live tests failed, so the name of the
failed step tells which of the two broke. GitHub emails failures of
scheduled runs to the person who last changed the schedule in the workflow,
and failures of runs started by hand to the person who started them.
GitHub disables the schedule after 60 days without activity in the
repository; re-enable it in the *Actions* tab.

To check a fix, start a new run with *Run workflow*. *Re-run* tests the
commit of the original run against today's GitHub data, so it fails if the
tests or the live test issues have changed since.

[Dependabot](.github/dependabot.yml) opens one pull request a week for the
GitHub Actions and one for the `uv.lock` dependencies, for releases that
are at least 7 days old. Security updates get pull requests of their own.

## Releasing

### Overview

A release takes these steps:

1. A release-prep pull request sets the version and adds the release notes.
2. A maintainer tags the commit it landed as on `main` with an annotated
   tag `v$VERSION`.
3. The maintainer creates and publishes a GitHub Release for the tag.
4. Publishing the Release starts the
   [Release workflow](.github/workflows/release.yml), which builds rellu
   and publishes it to [PyPI](https://pypi.org/p/rellu) with
   [Trusted Publishing](https://docs.pypi.org/trusted-publishers/).
5. A back-to-dev pull request sets the next development version.

rellu itself has no pre-releases: every release is a final `X.Y` or `X.Y.Z`
version. Nothing is uploaded to PyPI from a laptop, and there is no PyPI
token to keep.

The examples below use the version to release in a variable. Set it first:

```bash
VERSION=2.1
```

### Preconditions

- uv, and the dependencies installed with `uv sync`.
- A GitHub token in the `GITHUB_TOKEN` environment variable for generating
  the release notes. Use a
  [fine-grained personal access token](https://github.com/settings/personal-access-tokens/new)
  with *Resource owner: robotframework*, access to robotframework/rellu
  only and the *Issues: read* permission. rellu's issues use the Priority
  field, and a token owned by your own account cannot read it. With the
  [GitHub CLI](https://cli.github.com), `GITHUB_TOKEN=$(gh auth token)` works
  too.
- Your fork as `origin` and robotframework/rellu as the `upstream` remote:

  ```bash
  git remote add upstream https://github.com/robotframework/rellu.git
  ```

- Every issue of the release is closed and in the `v$VERSION` milestone.

### Prepare the release

Create a branch from the latest `main`, set the version and generate the
release notes:

```bash
git checkout main
git fetch upstream
git rebase upstream/main
uv run invoke set-version $VERSION
git add pyproject.toml uv.lock
git commit -m "Set version to $VERSION"
GITHUB_TOKEN=$(gh auth token) uv run invoke release-notes -w
git add doc/rellu-$VERSION.md
git commit -m "Release notes for $VERSION"
```

`set-version` updates `pyproject.toml` and `uv.lock`. `release-notes -w`
writes `doc/rellu-$VERSION.md`. Edit the parts of its intro marked
**UPDATE**, **ADD** and **REMOVE**, and remove `--pre` from the `pip`
command. Commit the three files, push the branch to your fork and open a
pull request. Merge it when `ci-ok` is green.

### Tag

Tag the commit the release-prep pull request landed as on `main` with an
annotated tag and push the tag to `upstream`:

```bash
git fetch upstream
git rebase upstream/main
git log -1 upstream/main    # check that this is the release-prep commit
git tag -a v$VERSION -m "Release $VERSION"
git push upstream v$VERSION
```

Pushing the tag publishes nothing.

### Create the GitHub Release

1. Open [Releases](https://github.com/robotframework/rellu/releases) and
   click *Draft a new release*.
2. In *Choose a tag*, pick the existing tag `v$VERSION`. Never let the page
   create a new tag.
3. Set the title to `Rellu $VERSION`.
4. Paste the whole `doc/rellu-$VERSION.md` as the description and check it
   in *Preview*.
5. Leave *Set as a pre-release* unticked and keep *Set as the latest
   release* ticked.
6. Click *Publish release*. *Save draft* is fine too, because only
   publishing starts the Release workflow.

With the [GitHub CLI](https://cli.github.com), this does the same:

```bash
gh release create v$VERSION --repo robotframework/rellu --verify-tag \
    --title "Rellu $VERSION" --notes-file doc/rellu-$VERSION.md
```

### Watch the workflow and verify

Follow the run in the *Actions* tab, or with
`gh run watch --repo robotframework/rellu`. Its jobs are:

- `check`: fails if the Release is marked as a pre-release, if the tag is
  not `v` followed by the version in `pyproject.toml`, or if the version is
  a dev, alpha, beta or release candidate version.
- `ci`: the [CI workflow](.github/workflows/ci.yml), the same one that pull
  requests run.
- `build`: `uv build`, installs the wheel and checks that its
  `rellu.__version__` matches the tag.
- `publish`: uploads the built files to PyPI in the `pypi` environment.
  It runs only if all the jobs above succeeded.

When the run is green, check that the new version on
[rellu's PyPI page](https://pypi.org/p/rellu) lists the wheel and the sdist
with their attestations, and that the release installs:

```bash
uv run --isolated --no-project --refresh --with rellu==$VERSION \
    python -c "import rellu; print(rellu.__version__)"
```

### After the release

The release is not done until all of these are done:

- [ ] Open a back-to-dev pull request: on a new branch from the latest
      `upstream/main`, run `uv run invoke set-version dev`, commit
      `pyproject.toml` and `uv.lock`, and merge the pull request when
      `ci-ok` is green.
- [ ] Close the `v$VERSION`
      [milestone](https://github.com/robotframework/rellu/milestones).
- [ ] Create the milestone of the next release, such as `v2.2`, if it
      does not exist yet. `set-version dev` sets the next patch
      development version, such as `2.1.1.dev1`, whatever the next
      release will be.

### If something goes wrong

- **`check`, `ci` or `build` fails.** Nothing reached PyPI. Delete the
  Release and the tag, fix the problem with a pull request, then tag and
  create the Release again:

  ```bash
  gh release delete v$VERSION --repo robotframework/rellu --cleanup-tag --yes
  git tag -d v$VERSION
  ```

  If the failure was transient, such as a network error, *Re-run failed
  jobs* is enough.
- **`publish` fails transiently.** Use *Re-run failed jobs* on the run. It
  publishes the files that `build` already built.
- **A bad release is already on PyPI.** A version cannot be uploaded twice.
  Yank the release in PyPI's *Manage → Releases → Options → Yank*, fix the
  problem and release a new patch version.
