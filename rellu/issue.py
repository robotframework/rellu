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

Covers an issue's type and Priority, its release notes comments and the
display names of the people they mention.
"""

import re
import string
import sys
from collections.abc import Iterable
from functools import total_ordering
from typing import ClassVar

from . import milestone
from .milestone import IssueData
from .version import Version

TYPE_ORDER_LIST = list(string.ascii_lowercase)
PRIORITY_FIELD_MAPPING = {
    "urgent": "critical",
    "high": "high",
    "medium": "medium",
    "low": "low",
}


RELEASE_NOTES_AUTHORS = {"OWNER", "MEMBER", "COLLABORATOR"}
# The marker can be singular and have `-` or `_` between the words. A letter,
# digit, `_`, `-` or `:` cannot follow it directly, so `#releasenotes-foo` and
# `#releasenotes:` are not markers, but other punctuation can, as in
# `#releasenotes.`. It can be in backticks, which are removed with it.
RELEASE_NOTES_MARKER = re.compile(
    r"[ \t]*(`?)(?<![\w#-])#release[-_]?notes?(?![\w:-])\1[ \t]*", re.IGNORECASE
)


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


@total_ordering
class Issue:
    NOT_SET = "---"
    PRIORITIES: ClassVar[list[str]] = ["critical", "high", "medium", "low", NOT_SET]

    def __init__(
        self,
        issue: IssueData,
        repository: str,
        type_order: list[str] | None = None,
        priority_mapping: dict[str, str] | None = None,
    ) -> None:
        self.id = f"#{issue.number}"
        self.milestone = issue.milestone
        # Avoid escaping problems with zero-width space in cases like `\`.
        self.summary = issue.title.replace("\\`", "\\\N{ZERO WIDTH SPACE}`")
        self.labels = list(issue.labels)
        self.url = f"https://github.com/{repository}/issues/{issue.number}"
        self.type = self._get_type(issue)
        self.priority = self._get_priority(
            issue, {**PRIORITY_FIELD_MAPPING, **(priority_mapping or {})}
        )
        self._custom_type_order = type_order
        self.release_notes_comments: list[str] = []

    def _get_type(self, issue: IssueData) -> str:
        if issue.type is not None:
            return issue.type.lower()
        label_types = ["bug", "enhancement", "task"]
        for label in self.labels:
            if label in label_types:
                return label
        return self.NOT_SET

    @property
    def preview(self) -> str | None:
        for label in self.labels:
            if label.startswith(("alpha ", "beta ", "rc ")):
                return label
        return None

    def _get_priority(self, issue: IssueData, priority_mapping: dict[str, str]) -> str:
        value = issue.priority_field
        if value:
            try:
                return priority_mapping[value.lower()]
            except KeyError:
                print(
                    f"Warning: Issue {self.id} has unknown Priority field "
                    f"value '{value}'.",
                    file=sys.stderr,
                )
        priorities = ["priority: " + prio for prio in self.PRIORITIES]
        for label in self.labels:
            if label in priorities:
                return label.split(": ")[1]
        return self.NOT_SET

    def included_in_release_notes(self, version: Version) -> bool:
        if self.type == "task":
            return False
        if "no notes" in self.labels:
            return False
        return version.is_included(self)

    @property
    def _type_order(self) -> int:
        if self._custom_type_order:
            try:
                return self._custom_type_order.index(self.type)
            except ValueError:
                message = (
                    f"Issue type '{self.type}' not found in custom "
                    f"order: {self._custom_type_order}."
                )
                raise ValueError(message)
        firsts_letter = self.type[0] if self.type != self.NOT_SET else "z"
        return TYPE_ORDER_LIST.index(firsts_letter)

    @property
    def sort_key(self) -> tuple[int, int, str]:
        return (
            self.PRIORITIES.index(self.priority),
            self._type_order,
            self.id,
        )

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Issue) and self.id == other.id

    def __lt__(self, other: "Issue") -> bool:
        return self.sort_key < other.sort_key

    def __str__(self) -> str:
        return f"{self.id} {self.summary}"
