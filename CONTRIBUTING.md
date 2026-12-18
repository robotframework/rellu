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

## Releasing

To be documented as part of [Publish to PyPI when a GitHub Release is published](https://github.com/robotframework/rellu/issues/57).
