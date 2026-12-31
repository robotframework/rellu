"""Release notes generated from recorded GitHub API responses.

Cassettes are in ``cassettes/test_releasenotes_recorded/``. See the
Tests section in CONTRIBUTING.md for how to re-record them.
"""

import io

import pytest
from approvaltests import verify

from rellu import ReleaseNotesGenerator, Version


def generate(repository, version, **config):
    output = io.StringIO()
    generator = ReleaseNotesGenerator(repository, "Notes {version}", "Intro", **config)
    generator.generate(Version(version), file=output)
    return output.getvalue()


@pytest.mark.vcr
def test_rellu_priority_labels():
    notes = generate("robotframework/rellu", "0.7")
    assert (
        notes
        == """\
# Notes 0.7

Intro

## Most important enhancements

**EXPLAIN** or remove these.

### Use `priority: high` instead of `prio-high` ([#12](https://github.com/robotframework/rellu/issues/12))

### Add GitHub recommended labels "good first issue" and "help wanted" ([#13](https://github.com/robotframework/rellu/issues/13))

## Backwards incompatible changes

**EXPLAIN** or remove these.

### Use `priority: high` instead of `prio-high` ([#12](https://github.com/robotframework/rellu/issues/12))

### Rename `depr` label to `deprecated` and `bwic` to `backwards incompatible` ([#15](https://github.com/robotframework/rellu/issues/15))

## Deprecated features

**EXPLAIN** or remove these.

### Rename `depr` label to `deprecated` and `bwic` to `backwards incompatible` ([#15](https://github.com/robotframework/rellu/issues/15))

## Acknowledgements

**EXPLAIN** or remove these.

### New "acknowledge" label to remind about contributions to be acknowledged ([#14](https://github.com/robotframework/rellu/issues/14))

## Full list of fixes and enhancements

| ID | Type | Priority | Summary |
|---|---|---|---|
| [#12](https://github.com/robotframework/rellu/issues/12) | enhancement | high | Use `priority: high` instead of `prio-high` (Backwards incompatible) |
| [#13](https://github.com/robotframework/rellu/issues/13) | enhancement | high | Add GitHub recommended labels "good first issue" and "help wanted" |
| [#14](https://github.com/robotframework/rellu/issues/14) | enhancement | medium | New "acknowledge" label to remind about contributions to be acknowledged (Acknowledge) |
| [#15](https://github.com/robotframework/rellu/issues/15) | enhancement | low | Rename `depr` label to `deprecated` and `bwic` to `backwards incompatible` (Backwards incompatible, Deprecation) |

Altogether 4 issues. View on the [issue tracker](https://github.com/robotframework/rellu/issues?q=milestone%3Av0.7).

"""
    )


@pytest.mark.vcr
def test_browser_priority_field():
    verify(generate("MarketSquare/robotframework-browser", "21.0.0"))


def link(number):
    return f"[#{number}](https://github.com/robotframework/rellu/issues/{number})"


@pytest.mark.vcr
def test_release_notes_comments(capsys):
    notes = generate("robotframework/rellu", "0.0.1")
    assert (
        notes
        == f"""\
# Notes 0.0.1

Intro

## Most important enhancements

**EXPLAIN** or remove these.

### Test: high priority enhancement with a release notes comment ({link(70)})

Thanks for Tatu Aalto (@aaltat) for implementing this.

Add this to the release notes:

- `rellu` now reads issue comments, see {link(60)}.
- A comment without the marker stays out.

### Test: backwards incompatible change with two release notes comments ({link(71)})

First release notes comment: this marker sits in the middle of a sentence.

Second release notes comment, with the marker in a different case.

### Test: preview issue with a release notes comment ({link(78)})

Added in beta 1.

### Test: bug in no explained section with a release notes comment ({link(73)})

# A heading inside the comment

This bug is in no explained section, so it goes under Most important enhancements.

## Backwards incompatible changes

**EXPLAIN** or remove these.

### Test: backwards incompatible change with two release notes comments ({link(71)})

First release notes comment: this marker sits in the middle of a sentence.

Second release notes comment, with the marker in a different case.

## Deprecated features

**EXPLAIN** or remove these.

### Test: deprecation without comments ({link(74)})

## Acknowledgements

**EXPLAIN** or remove these.

### Test: acknowledged contribution with mentions ({link(72)})

Many thanks for The Octocat (@octocat) for reporting the issue and @rellu-no-such-user-0001 for fixing it.
The @robotframework/no-such-team team and foo@example.com are not users.

## Full list of fixes and enhancements

| ID | Type | Priority | Summary |
|---|---|---|---|
| {link(70)} | enhancement | high | Test: high priority enhancement with a release notes comment |
| {link(71)} | enhancement | high | Test: backwards incompatible change with two release notes comments (Backwards incompatible) |
| {link(78)} | enhancement | high | Test: preview issue with a release notes comment |
| {link(73)} | bug | medium | Test: bug in no explained section with a release notes comment |
| {link(72)} | enhancement | medium | Test: acknowledged contribution with mentions (Acknowledge) |
| {link(74)} | enhancement | low | Test: deprecation without comments (Deprecation) |
| {link(77)} | enhancement | low | Test: marker that is not a whole word |

Altogether 7 issues. View on the [issue tracker](https://github.com/robotframework/rellu/issues?q=milestone%3Av0.0.1).

"""
    )
    warnings = capsys.readouterr().err
    assert "Issue #75 has a release notes comment" in warnings
    assert "Issue #76 has a release notes comment" in warnings
    assert "Issue #73 has a release notes comment, but its priority" in warnings


@pytest.mark.vcr
def test_release_notes_comments_in_preview():
    notes = generate("robotframework/rellu", "0.0.1b1")
    assert (
        notes
        == f"""\
# Notes 0.0.1b1

Intro

## Most important enhancements

**EXPLAIN** or remove these.

### Test: preview issue with a release notes comment ({link(78)}, beta 1)

Added in beta 1.

## Full list of fixes and enhancements

| ID | Type | Priority | Summary | Added |
|---|---|---|---|---|
| {link(78)} | enhancement | high | Test: preview issue with a release notes comment | beta 1 |

Altogether 1 issue. View on the [issue tracker](https://github.com/robotframework/rellu/issues?q=milestone%3Av0.0.1).

"""
    )
