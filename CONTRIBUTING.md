# Contributing to rellu

## Development

Changes are made in a fork and proposed as pull requests against the `master`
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
`GITHUB_TOKEN` environment variable, because issue field values such as the
Priority field are not visible to anonymous requests. A read-only token is
enough. If you have the [GitHub CLI](https://cli.github.com), you can use:

```bash
GITHUB_TOKEN=$(gh auth token) uv run invoke test --live
```

The `Authorization` header and noisy response headers are dropped before
recording, so the cassettes do not contain the token. Review the changed
cassettes with `git diff`, and commit them as a separate change explaining
why they were re-recorded.

Project tasks are implemented with [Invoke](https://www.pyinvoke.org) in
`tasks.py`. List them with `uv run invoke --list`.

### What CI expects

Every pull request, and every push to `master`, runs the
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

The upgrade steps run even if the live tests failed, so the name of the
failed step tells which of the two broke. GitHub emails failures of
scheduled runs to the person who last changed the schedule in the workflow,
and failures of runs started by hand to the person who started them.
GitHub disables the schedule after 60 days without activity in the
repository; re-enable it in the *Actions* tab.

[Dependabot](.github/dependabot.yml) opens one pull request a week for the
GitHub Actions and one for the `uv.lock` dependencies, for releases that
are at least 7 days old. Security updates get pull requests of their own.

## One-time setup

These are done once by a maintainer, in the repository settings on GitHub.

### Require CI to pass before merging

After the CI workflow has run at least once, create a repository ruleset in
*Settings → Rules → Rulesets → New ruleset → New branch ruleset*:

- *Ruleset name*: `master`.
- *Enforcement status*: Active.
- *Bypass list*: empty.
- *Target branches*: *Add target → Include default branch*.
- *Require status checks to pass*: enable it and add the `ci-ok` check.
- Leave *Require a pull request before merging* off. Reviews are not
  required.

Only `ci-ok` is required, so the ruleset doesn't change when the jobs or the
Python versions change. When you add a job to the workflow, add it to the
`needs` of `ci-ok`.

### Token for the live tests

The weekly live tests use the `LIVE_TEST_TOKEN` repository secret, or the
workflow's default token if the secret is not set. Run the Weekly workflow
once by hand. If `test_browser_priority_field` fails because the release
notes of the Browser milestone lack Priority field values, the default token
does not see issue field values. Then create a
[fine-grained personal access token](https://github.com/settings/personal-access-tokens/new)
with *Repository access: Public repositories* and no other permissions, add
it in *Settings → Secrets and variables → Actions* as `LIVE_TEST_TOKEN`, and
run the workflow again. The token expires, so renew it before it does.

### Dependabot security updates

Enable *Settings → Code security → Dependabot security updates*. Without it
Dependabot opens only the weekly version updates.

## Releasing

To be documented as part of [Publish to PyPI when a GitHub Release is published](https://github.com/robotframework/rellu/issues/57).
