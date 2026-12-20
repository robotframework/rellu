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
import sys
import time
from collections.abc import Callable, Iterable, Iterator, Sequence
from contextlib import ExitStack, contextmanager
from pathlib import Path
from typing import TextIO

from invoke.exceptions import Exit

from . import milestone
from .issue import (
    RELEASE_NOTES_AUTHORS,
    DisplayNames,
    Issue,
    remove_release_notes_marker,
)
from .milestone import IssueData
from .repo import require_token
from .version import Version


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
        *,
        file: str | Path | TextIO = sys.stdout,
        token: str | None = None,
    ) -> None:
        if version.dev:
            raise Exit(
                f"Cannot create release notes for development version '{version}'."
            )
        token = require_token(token)
        issues = self._get_issues(version, token)
        with self._output_enabled(file, version):
            self._write_intro(version)
            self._write_explained_sections(issues, version)
            self._write_issue_table(issues, version)
            self._write_targets(issues)

    def _get_issues(self, version: Version, token: str) -> list["Issue"]:
        issue_data = milestone.read_milestone(self.repository, version.milestone, token)
        issues = list(self._get_issues_in_milestone(issue_data, version))
        names = DisplayNames.fetch(
            [text for issue in issues for text in issue.release_notes_comments], token
        )
        for issue in issues:
            issue.release_notes_comments = [
                names.resolve_mentions(text) for text in issue.release_notes_comments
            ]
        return sorted(issues)

    def _get_issues_in_milestone(
        self, issues: Iterable[IssueData], version: Version
    ) -> Iterator["Issue"]:
        for data in issues:
            issue = Issue(
                data, self.repository, self._type_order, self._priority_mapping
            )
            if issue.included_in_release_notes(version):
                issue.release_notes_comments = self._get_release_notes_comments(data)
                yield issue
            elif version.is_included(issue) and self._get_release_notes_comments(data):
                print(
                    f"Warning: Issue {issue.id} has a release notes comment, but "
                    f"the issue is excluded from the release notes because it "
                    f"is a task or has the 'no notes' label.",
                    file=sys.stderr,
                )

    def _get_release_notes_comments(self, issue: IssueData) -> list[str]:
        texts = []
        for comment in issue.comments:
            text = remove_release_notes_marker(comment.body)
            if not text:
                continue
            if comment.author_association not in RELEASE_NOTES_AUTHORS:
                print(
                    f"Warning: Issue #{issue.number} has a release notes comment "
                    f"by '{comment.author}', who is not an owner, member or "
                    f"collaborator of the repository. It is ignored.",
                    file=sys.stderr,
                )
                continue
            texts.append(text)
        return texts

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

    def _write_explained_sections(
        self, issues: list["Issue"], version: Version
    ) -> None:
        sections: list[tuple[str, Callable[[Issue], bool]]] = [
            (
                "Most important enhancements",
                lambda issue: issue.priority in ("critical", "high"),
            ),
            (
                "Backwards incompatible changes",
                lambda issue: "backwards incompatible" in issue.labels,
            ),
            ("Deprecated features", lambda issue: "deprecation" in issue.labels),
            ("Acknowledgements", lambda issue: "acknowledge" in issue.labels),
        ]

        def other_notable(issue: Issue) -> bool:
            return bool(issue.release_notes_comments) and not any(
                belongs(issue) for _, belongs in sections
            )

        for header, belongs in [*sections, ("Other notable changes", other_notable)]:
            self._write_issues(header, [i for i in issues if belongs(i)], version)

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

    def _write_issues(
        self, header: str, issues: Iterable["Issue"], version: Version
    ) -> None:
        if not issues:
            return
        self._write_header(header)
        self._write("**EXPLAIN** or remove these.", newlines=2)
        for issue in issues:
            preview = f", {issue.preview}" if version.preview and issue.preview else ""
            self._write_header(f"{issue.summary} ({issue.id}{preview})", level=3)
            if issue.release_notes_comments:
                self._write("\n\n".join(issue.release_notes_comments), newlines=2)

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
