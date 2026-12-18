import os
import sys
from pathlib import Path
from typing import TextIO

from invoke.context import Context
from invoke.exceptions import Exit
from invoke.tasks import task

from rellu import ReleaseNotesGenerator, Version, initialize_labels
from rellu.tasks import clean  # noqa: F401  (exposed as an Invoke task)

assert Path.cwd() == Path(__file__).parent

REPOSITORY = "robotframework/rellu"
VERSION_PATH = Path("pyproject.toml")
RELEASE_NOTES_PATH = Path("doc/rellu-{version}.md")
RELEASE_NOTES_TITLE = "Rellu {version}"
RELEASE_NOTES_INTRO = """
Rellu provides utilities to ease creating releases.
Rellu {version} is a new release with
**UPDATE** enhancements and bug fixes. **ADD more intro stuff...**

**REMOVE this section with final releases or if release notes contain
all issues otherwise.**

All issues targeted for Rellu {version.milestone} can be found from the
[issue tracker](https://github.com/robotframework/rellu/issues?q=milestone%3A{version.milestone}).

**REMOVE `--pre` from the next command with final releases.**
If you have `pip` installed, run:

```bash
pip install --pre --upgrade rellu
```

to install the latest available release or use

```bash
pip install rellu=={version}
```

to install exactly this version. Alternatively you can download the source
distribution from [PyPI](https://pypi.python.org/pypi/rellu) and install it manually.

Rellu {version} was released on {date}.
"""


@task
def set_version(ctx: Context, version: str) -> None:
    """Set project version in ``pyproject.toml`` file.

    Args:
        version: Project version to set or ``dev`` to set development version.

    Following PEP-440 compatible version numbers are supported:
    - Final version like 3.0 or 3.1.2.
    - Alpha, beta or release candidate with ``a``, ``b`` or ``rc`` postfix,
      respectively, and an incremented number like 3.0a1 or 3.0.1rc1.
    - Development version with ``.dev`` postix and an incremented number like
      3.0.dev1 or 3.1a1.dev2.

    When the given version is ``dev``, the existing version number is updated
    to the next suitable development version. For example, 3.0 -> 3.0.1.dev1,
    3.1.1 -> 3.1.2.dev1, 3.2a1 -> 3.2a2.dev1, 3.2.dev1 -> 3.2.dev2.

    The version is also updated in ``uv.lock``. Commit both files.
    """
    new_version = Version(version, VERSION_PATH)
    new_version.write()
    print(new_version)


@task
def print_version(ctx: Context) -> None:
    """Print the current project version."""
    print(Version(path=VERSION_PATH))


@task
def release_notes(
    ctx: Context,
    version: str | None = None,
    token: str | None = None,
    write: bool = False,
) -> None:
    """Generates release notes based on issues in the issue tracker.

    Args:
        version: Generate release notes for this version. If not given,
                 generated them for the current version.
        token:   GitHub token.
        write:   When set to True, write release notes to a file overwriting
                 possible existing file. Otherwise just print them to the
                 terminal.

    The token can also be specified using the ``GITHUB_TOKEN`` environment
    variable. Without a token, communication with GitHub is anonymous and
    rate limited, and issue field values such as the Priority field are not
    visible.
    """
    release_version = Version(version, VERSION_PATH)
    file: Path | TextIO = RELEASE_NOTES_PATH if write else sys.stdout
    type_order = ["bug", "enhancement", "feature", "task"]
    generator = ReleaseNotesGenerator(
        REPOSITORY,
        RELEASE_NOTES_TITLE,
        RELEASE_NOTES_INTRO,
        type_order=type_order,
    )
    generator.generate(release_version, file=file, token=token)


@task
def initialize(ctx: Context, token: str | None = None) -> None:
    """Initialize project by setting labels in the issue tracker.

    Args:
        token: GitHub token.

    The token can also be specified using the ``GITHUB_TOKEN`` environment
    variable.

    Should be executed when taking ``rellu`` tooling to use or when labels
    it uses have changed.
    """
    initialize_labels(REPOSITORY, token=token)


@task
def test(ctx: Context, live: bool = False) -> None:
    """Run the tests and print a coverage summary.

    Args:
        live: Talk to the real GitHub API and re-record the cassettes in
              ``utest/cassettes``. Requires ``GITHUB_TOKEN``.

    By default replays the recorded GitHub API responses and blocks all other
    network access, so the tests need neither network nor a token. A request
    without a recorded response fails the test.
    """
    if live:
        if not os.getenv("GITHUB_TOKEN"):
            raise Exit("Running live tests requires GITHUB_TOKEN.", code=1)
        mode = "--record-mode=rewrite"
    else:
        mode = "--record-mode=none --block-network"
    ctx.run(f"pytest {mode} --cov=rellu --cov-report=term-missing", echo=True)


@task
def lint(ctx: Context, check: bool = False) -> None:
    """Format, lint and type-check the code.

    Args:
        check: Only check, do not change files. Fails if there are files to
               format, lint findings or type errors.

    By default formats the code with ``ruff format``, fixes what
    ``ruff check --fix`` can and type-checks with ``mypy``. Fails if lint
    findings or type errors remain.
    """
    if check:
        commands = ["ruff format --check", "ruff check", "mypy"]
    else:
        commands = ["ruff format", "ruff check --fix", "mypy"]
    failed = [cmd for cmd in commands if not ctx.run(cmd, warn=True, echo=True).ok]
    if failed:
        raise Exit(f"Failed: {', '.join(failed)}", code=1)
