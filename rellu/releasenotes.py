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

import re
import string
import sys
import time
from collections.abc import Iterable, Iterator, Sequence
from contextlib import ExitStack, contextmanager
from functools import total_ordering
from pathlib import Path
from typing import Any, ClassVar, TextIO

from github.Issue import Issue as GitHubIssue
from github.Milestone import Milestone
from github.Repository import Repository
from invoke.exceptions import Exit

from .repo import get_repository, resolve_token
from .version import Version

TYPE_ORDER_LIST = list(string.ascii_lowercase)
PRIORITY_FIELD_MAPPING = {
    "urgent": "critical",
    "high": "high",
    "medium": "medium",
    "low": "low",
}


class ReleaseNotesGenerator:
    def __init__(
        self,
        repository: str,
        title: str,
        intro: str,
        default_targets: Sequence[str] = (),
        type_order: list[str] | None = None,
        priority_mapping: dict[str, str] | None = None,
    ) -> None:
        self.repository = repository
        self.title = title
        self.intro = intro
        self.default_targets = default_targets
        self._output: TextIO | None = None
        self._type_order = type_order
        self._priority_mapping = self._validate_priority_mapping(priority_mapping)

    def _validate_priority_mapping(
        self, mapping: dict[str, str] | None
    ) -> dict[str, str] | None:
        if mapping is None:
            return None
        for option, priority in mapping.items():
            if priority not in Issue.PRIORITIES[:-1]:
                raise Exit(
                    f"Priority field option '{option}' mapped to unknown "
                    f"priority '{priority}'. Valid priorities are: "
                    f"{', '.join(Issue.PRIORITIES[:-1])}."
                )
        return {option.lower(): priority for option, priority in mapping.items()}

    def generate(
        self,
        version: Version,
        username: str | None = None,
        password: str | None = None,
        file: str | Path | TextIO = sys.stdout,
        *,
        token: str | None = None,
    ) -> None:
        if version.dev:
            raise Exit(
                f"Cannot create release notes for development version '{version}'."
            )
        token = resolve_token(token, password)
        if not token:
            print(
                "Warning: No GitHub token given. Issue field values, such as "
                "the Priority field, are not visible without a token, so "
                "priority labels are used instead. Give a token or set "
                "GITHUB_TOKEN.",
                file=sys.stderr,
            )
        issues = self._get_issues(version, token)
        with self._output_enabled(file, version):
            self._write_intro(version)
            self._write_most_important_enhancements(issues, version)
            self._write_backwards_incompatible_changes(issues, version)
            self._write_deprecated_features(issues, version)
            self._write_acknowledgements(issues, version)
            self._write_issue_table(issues, version)
            self._write_targets(issues)

    def _get_issues(self, version: Version, token: str | None) -> list["Issue"]:
        repository = get_repository(self.repository, token)
        issues = self._get_issues_in_milestone(repository, version)
        return sorted(issues)

    def _get_issues_in_milestone(
        self, repository: Repository, version: Version
    ) -> Iterator["Issue"]:
        milestone = self._get_milestone(repository, version)
        for data in repository.get_issues(milestone=milestone, state="all"):
            issue = Issue(
                data, repository.full_name, self._type_order, self._priority_mapping
            )
            if issue.included_in_release_notes(version):
                yield issue

    def _get_milestone(self, repository: Repository, version: Version) -> Milestone:
        for milestone in repository.get_milestones(state="all"):
            if milestone.title == version.milestone:
                return milestone
        raise Exit(
            f"Milestone '{version.milestone}' not found from "
            f"repository '{repository.full_name}'."
        )

    @contextmanager
    def _output_enabled(
        self, file: str | Path | TextIO, version: Version
    ) -> Iterator[None]:
        with ExitStack() as stack:
            if isinstance(file, (str, Path)):
                path = str(file).format(version=version)
                self._output = stack.enter_context(open(path, "w"))
                stack.callback(print, path)
            else:
                self._output = file
            try:
                yield
            finally:
                self._output = None

    def _write_intro(self, version: Version) -> None:
        self._write_header(self.title.format(version=version), level=1)
        intro = self.intro.format(version=version, date=time.strftime("%A %B %-d, %Y"))
        self._write(intro, newlines=2)

    def _write_most_important_enhancements(
        self, issues: list["Issue"], version: Version
    ) -> None:
        issues = [issue for issue in issues if issue.priority in ("critical", "high")]
        self._write_issues("Most important enhancements", issues, version)

    def _write_backwards_incompatible_changes(
        self, issues: list["Issue"], version: Version
    ) -> None:
        self._write_issues_with_label(
            "Backwards incompatible changes", issues, version, "backwards incompatible"
        )

    def _write_deprecated_features(
        self, issues: list["Issue"], version: Version
    ) -> None:
        self._write_issues_with_label(
            "Deprecated features", issues, version, "deprecation"
        )

    def _write_acknowledgements(self, issues: list["Issue"], version: Version) -> None:
        self._write_issues_with_label(
            "Acknowledgements", issues, version, "acknowledge"
        )

    def _write_issue_table(self, issues: list["Issue"], version: Version) -> None:
        self._write_header("Full list of fixes and enhancements")
        headers = ["ID", "Type", "Priority", "Summary"]
        if version.preview:
            headers.append("Added")

        self._write("| " + " | ".join(headers) + " |")
        self._write("|" + "|".join(["---"] * len(headers)) + "|")

        for issue in issues:
            row = [issue.id, issue.type, issue.priority, issue.summary]
            if version.preview:
                row.append(issue.preview or "")
            self._write("| " + " | ".join(row) + " |")

        self._write()
        self._write(
            "Altogether {} issue{}. View on the [issue tracker]"
            "(https://github.com/{}/issues?q=milestone%3A{}).".format(
                len(issues),
                "s" if len(issues) != 1 else "",
                self.repository,
                version.milestone,
            )
        )

    def _write_targets(self, issues: list["Issue"]) -> None:
        self._write()
        for target in self.default_targets:
            self._write(target)

    def _write_header(self, header: str, level: int = 2) -> None:
        hashes = "#" * level
        self._write(f"{hashes} {header}", newlines=2)

    def _write_issues_with_label(
        self, header: str, issues: list["Issue"], version: Version, *labels: str
    ) -> None:
        issues = [
            issue for issue in issues if any(label in issue.labels for label in labels)
        ]
        self._write_issues(header, issues, version)

    def _write_issues(
        self, header: str, issues: Iterable["Issue"], version: Version
    ) -> None:
        if not issues:
            return
        self._write_header(header)
        self._write("**EXPLAIN** or remove these.", newlines=2)
        for issue in issues:
            self._write(f"- {issue.summary} ({issue.id}", newlines=0)
            if version.preview and issue.preview:
                self._write(f", {issue.preview})")
            else:
                self._write(")")

    def _write(
        self, message: str = "", newlines: int = 1, link_issues: bool = True
    ) -> None:
        message += "\n" * newlines
        if link_issues:
            # Replace issue references like #123 with markdown links.
            message = re.sub(
                r"(#\d+)",
                lambda m: (
                    f"[{m.group(1)}](https://github.com/{self.repository}/issues/{m.group(1).lstrip('#')})"
                ),
                message,
            )
        if self._output is None:
            raise RuntimeError("Output is written only inside '_output_enabled'.")
        self._output.write(message)


@total_ordering
class Issue:
    NOT_SET = "---"
    PRIORITIES: ClassVar[list[str]] = ["critical", "high", "medium", "low", NOT_SET]

    def __init__(
        self,
        issue: GitHubIssue,
        repository: str,
        type_order: list[str] | None = None,
        priority_mapping: dict[str, str] | None = None,
    ) -> None:
        self.id = f"#{issue.number}"
        self.milestone = issue.milestone.title
        # Avoid escaping problems with zero-width space in cases like `\`.
        self.summary = issue.title.replace("\\`", "\\\N{ZERO WIDTH SPACE}`")
        self.labels = [label.name for label in issue.get_labels()]
        self.url = f"https://github.com/{repository}/issues/{issue.number}"
        self.type = self._get_type(issue)
        self.priority = self._get_priority(
            issue, {**PRIORITY_FIELD_MAPPING, **(priority_mapping or {})}
        )
        self._custom_type_order = type_order

    def _get_type(self, issue: GitHubIssue) -> str:
        if issue.type is not None:
            return issue.type.name.lower()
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

    def _get_priority(
        self, issue: GitHubIssue, priority_mapping: dict[str, str]
    ) -> str:
        # Read from the already fetched data. `raw_data` would refetch the issue.
        field_values = {
            field.get("issue_field_name", "").lower(): self._field_value(field)
            for field in issue._rawData.get("issue_field_values") or []
        }
        value = field_values.get("priority")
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

    @staticmethod
    def _field_value(field: dict[str, Any]) -> Any:
        # With single select fields, `value` is the option id, not its name.
        option = field.get("single_select_option")
        return option.get("name") if option else field.get("value")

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
