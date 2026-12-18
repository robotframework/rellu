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
   uv run pytest
   ```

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

Project tasks are implemented with [Invoke](https://www.pyinvoke.org) in
`tasks.py`. List them with `uv run invoke --list`.

## Releasing

To be documented as part of [Publish to PyPI when a GitHub Release is published](https://github.com/robotframework/rellu/issues/57).
