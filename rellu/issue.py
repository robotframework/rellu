# Copyright 2017- Robot Framework Foundation
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""What an issue in a milestone contributes to the release notes.

:func:`release_notes_issues` turns the issues of a milestone into finished
:class:`Issue` objects: their type and Priority, their release notes comments
and the display names of the people those mention.
"""

import re
import sys
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from types import MappingProxyType

from invoke.exceptions import Exit

from . import milestone
from .milestone import IssueData
from .version import Version

PRIORITY_FIELD_MAPPING = {
    "urgent": "critical",
    "high": "high",
    "medium": "medium",
    "low": "low",
}
NOT_SET = "---"
PRIORITIES = ["critical", "high", "medium", "low", NOT_SET]
RELEASE_NOTES_AUTHORS = {"OWNER", "MEMBER", "COLLABORATOR"}
# The marker can be singular and have `-` or `_` between the words. A letter,
# digit, `_`, `-` or `:` cannot follow it directly, so `#releasenotes-foo` and
# `#releasenotes:` are not markers, but other punctuation can, as in
# `#releasenotes.`. It can be in backticks, which are removed with it.
RELEASE_NOTES_MARKER = re.compile(
    r"[ \t]*(`?)(?<![\w#-])#release[-_]?notes?(?![\w:-])\1[ \t]*", re.IGNORECASE
)


@dataclass(frozen=True)
class IssueSettings:
    """How a project's issues are read for its release notes.

    ``type_order`` replaces the default order of types, which is alphabetical.
    ``priority_mapping`` maps Priority field options to priorities, on top of
    the default mapping. Ends the run if it maps to an unknown priority.
    """

    repository: str
    type_order: tuple[str, ...] | None = None
    priority_mapping: Mapping[str, str] = field(default_factory=dict)
    priorities: Mapping[str, str] = field(init=False, repr=False, compare=False)
    """Priority field options, in lower case, mapped to priorities."""

    def __post_init__(self) -> None:
        for option, priority in self.priority_mapping.items():
            if priority not in PRIORITIES[:-1]:
                raise Exit(
                    f"Priority field option '{option}' mapped to unknown "
                    f"priority '{priority}'. Valid priorities are: "
                    f"{', '.join(PRIORITIES[:-1])}."
                )
        # Frozen: keep copies, so later changes to the caller's dict do not leak.
        custom = {option.lower(): p for option, p in self.priority_mapping.items()}
        merged = {**PRIORITY_FIELD_MAPPING, **custom}
        object.__setattr__(
            self, "priority_mapping", MappingProxyType(dict(self.priority_mapping))
        )
        object.__setattr__(self, "priorities", MappingProxyType(merged))


@dataclass(frozen=True)
class Issue:
    """An issue or a pull request as the release notes list it."""

    number: int
    summary: str
    milestone: str
    labels: tuple[str, ...]
    type: str
    priority: str
    url: str
    release_notes_comments: tuple[str, ...] = ()

    @property
    def id(self) -> str:
        return f"#{self.number}"

    @property
    def preview(self) -> str | None:
        for label in self.labels:
            if label.startswith(("alpha ", "beta ", "rc ")):
                return label
        return None


def release_notes_issues(
    issue_data: Iterable[IssueData],
    version: Version,
    settings: IssueSettings,
    token: str,
) -> list[Issue]:
    """Return the issues of ``version`` that go into its release notes.

    Tasks and issues with the no notes label are left out. Release notes
    comments get the display names of the people they mention, looked up in
    one request. The issues are sorted by Priority, type and ID. Warnings about
    unknown Priority field values, release notes comments by outsiders and
    excluded issues with release notes comments go to standard error.
    """
    selected = []
    for data in issue_data:
        issue = _issue_without_comments(data, settings)
        if not version.is_included(issue):
            continue
        comments = _release_notes_comments(data)
        if issue.type == "task" or "no notes" in issue.labels:
            if comments:
                print(
                    f"Warning: Issue {issue.id} has a release notes comment, but "
                    f"the issue is excluded from the release notes because it "
                    f"is a task or has the 'no notes' label.",
                    file=sys.stderr,
                )
            continue
        selected.append((issue, comments))
    names = DisplayNames.fetch(
        [text for _, comments in selected for text in comments], token
    )
    resolved = [
        replace(
            issue,
            release_notes_comments=tuple(
                names.resolve_mentions(text) for text in comments
            ),
        )
        for issue, comments in selected
    ]
    return sorted(resolved, key=lambda issue: _sort_key(issue, settings))


def _issue_without_comments(data: IssueData, settings: IssueSettings) -> Issue:
    return Issue(
        number=data.number,
        # Avoid escaping problems with zero-width space in cases like `\`.
        summary=data.title.replace("\\`", "\\\N{ZERO WIDTH SPACE}`"),
        milestone=data.milestone,
        labels=tuple(data.labels),
        type=_type(data),
        priority=_priority(data, settings.priorities),
        url=f"https://github.com/{settings.repository}/issues/{data.number}",
    )


def _type(data: IssueData) -> str:
    if data.type is not None:
        return data.type.lower()
    for label in data.labels:
        if label in ("bug", "enhancement", "task"):
            return label
    return NOT_SET


def _priority(data: IssueData, priorities: Mapping[str, str]) -> str:
    value = data.priority_field
    if value:
        try:
            return priorities[value.lower()]
        except KeyError:
            print(
                f"Warning: Issue #{data.number} has unknown Priority field "
                f"value '{value}'.",
                file=sys.stderr,
            )
    for label in data.labels:
        if label in ["priority: " + priority for priority in PRIORITIES]:
            return label.split(": ")[1]
    return NOT_SET


def _release_notes_comments(data: IssueData) -> tuple[str, ...]:
    texts = []
    for comment in data.comments:
        text = remove_release_notes_marker(comment.body)
        if not text:
            continue
        if comment.author_association not in RELEASE_NOTES_AUTHORS:
            print(
                f"Warning: Issue #{data.number} has a release notes comment "
                f"by '{comment.author}', who is not an owner, member or "
                f"collaborator of the repository. It is ignored.",
                file=sys.stderr,
            )
            continue
        texts.append(text)
    return tuple(texts)


def _sort_key(issue: Issue, settings: IssueSettings) -> tuple[int, int, str, int]:
    if settings.type_order:
        try:
            type_order = settings.type_order.index(issue.type)
        except ValueError:
            message = (
                f"Issue type '{issue.type}' not found in custom "
                f"order: {list(settings.type_order)}."
            )
            raise ValueError(message)
    else:
        # Only puts issues that have no type last. The type itself is next in
        # the key and makes the order alphabetical.
        type_order = 1 if issue.type == NOT_SET else 0
    return (PRIORITIES.index(issue.priority), type_order, issue.type, issue.number)


def remove_release_notes_marker(text: str) -> str | None:
    """Return ``text`` without the release notes marker.

    Returns ``None`` if ``text`` does not contain the marker. A line that only
    the marker made non-empty is removed, as are leading and trailing empty
    lines.
    """
    lines = text.replace("\r\n", "\n").split("\n")
    if not any(RELEASE_NOTES_MARKER.search(line) for line in lines):
        return None
    result = []
    for line in lines:
        if not RELEASE_NOTES_MARKER.search(line):
            result.append(line)
            continue
        line = RELEASE_NOTES_MARKER.sub(
            lambda m: "" if m.start() == 0 or m.end() == len(m.string) else " ",
            line,
        )
        if line.strip():
            result.append(line)
    return "\n".join(result).strip("\n")


class DisplayNames:
    """Resolves ``@login`` mentions to ``First Last (@login)``.

    Each login is looked up from GitHub only once.
    """

    # A login is alphanumerics and single hyphens. Not part of an email
    # address (``foo@example.com``) or a team mention (``@org/team``).
    MENTION = re.compile(
        r"(?<![\w@/.-])@([a-z\d](?:[a-z\d]|-(?=[a-z\d]))*)(?![\w/@-])", re.IGNORECASE
    )

    def __init__(self, names: dict[str, str | None]) -> None:
        self._names = {login.lower(): name for login, name in names.items()}

    @classmethod
    def fetch(cls, texts: Iterable[str], token: str) -> "DisplayNames":
        """Look up the names of the users mentioned in ``texts`` in one request."""
        logins = [
            match.group(1) for text in texts for match in cls.MENTION.finditer(text)
        ]
        return cls(milestone.display_names(logins, token))

    def resolve_mentions(self, text: str) -> str:
        def resolve(match: re.Match[str]) -> str:
            name = self._names.get(match.group(1).lower())
            return f"{name} ({match.group()})" if name else match.group()

        return self.MENTION.sub(resolve, text)
