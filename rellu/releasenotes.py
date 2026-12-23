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

import datetime
import re
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import TextIO

from invoke.exceptions import Exit

from . import milestone
from .issue import Issue, IssueSettings, release_notes_issues
from .repo import require_token
from .version import Version

# Section labels and their explained sections, in the order they appear on
# the page. The label suffix in the issue table uses the same order.
_SECTION_LABELS = [
    ("backwards incompatible", "Backwards incompatible changes"),
    ("deprecation", "Deprecated features"),
    ("acknowledge", "Acknowledgements"),
]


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
        self._settings = IssueSettings(
            repository,
            tuple(type_order) if type_order else None,
            priority_mapping or {},
        )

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
        # Rendered in full before the file is opened, so that an error while
        # rendering leaves an existing file as it was.
        text = self._render(issues, version, datetime.date.today())
        if isinstance(file, (str, Path)):
            path = str(file).format(version=version)
            with open(path, "w", encoding="UTF-8") as output:
                output.write(text)
            print(path)
        else:
            file.write(text)

    def _get_issues(self, version: Version, token: str) -> list[Issue]:
        issue_data = milestone.read_milestone(self.repository, version.milestone, token)
        return release_notes_issues(issue_data, version, self._settings, token)

    def _render(
        self, issues: list[Issue], version: Version, date: datetime.date
    ) -> str:
        """Return the release notes of ``version`` as Markdown."""
        text = "".join(
            [
                self._intro(version, date),
                self._explained_sections(issues, version),
                self._issue_table(issues, version),
                self._targets(),
            ]
        )
        return self._link_issues(text)

    def _intro(self, version: Version, date: datetime.date) -> str:
        # Not `%-d`, which is not portable.
        formatted_date = f"{date:%A %B} {date.day}, {date.year}"
        intro = self.intro.format(version=version, date=formatted_date)
        return _header(self.title.format(version=version), level=1) + intro + "\n\n"

    def _explained_sections(self, issues: list[Issue], version: Version) -> str:
        label_sections: list[tuple[str, Callable[[Issue], bool]]] = [
            (header, _has_label(label)) for label, header in _SECTION_LABELS
        ]

        def most_important(issue: Issue) -> bool:
            return issue.priority in ("critical", "high") or (
                # An issue with a release notes comment but no other section.
                bool(issue.release_notes_comments)
                and not any(belongs(issue) for _, belongs in label_sections)
            )

        return "".join(
            self._explained_section(header, [i for i in issues if belongs(i)], version)
            for header, belongs in [
                ("Most important enhancements", most_important),
                *label_sections,
            ]
        )

    def _explained_section(
        self, header: str, issues: list[Issue], version: Version
    ) -> str:
        if not issues:
            return ""
        parts = [_header(header), "**EXPLAIN** or remove these.\n\n"]
        for issue in issues:
            preview = f", {issue.preview}" if version.preview and issue.preview else ""
            parts.append(_header(f"{issue.summary} ({issue.id}{preview})", level=3))
            if issue.release_notes_comments:
                parts.append("\n\n".join(issue.release_notes_comments) + "\n\n")
        return "".join(parts)

    def _issue_table(self, issues: list[Issue], version: Version) -> str:
        headers = ["ID", "Type", "Priority", "Summary"]
        if version.preview:
            headers.append("Added")
        lines = [_row(headers), "|" + "|".join(["---"] * len(headers)) + "|"]
        for issue in issues:
            row = [
                issue.id,
                issue.type,
                issue.priority,
                issue.summary + _label_suffix(issue),
            ]
            if version.preview:
                row.append(issue.preview or "")
            lines.append(_row(row))
        lines.append("")
        lines.append(
            "Altogether {} issue{}. View on the [issue tracker]"
            "(https://github.com/{}/issues?q=milestone%3A{}).".format(
                len(issues),
                "s" if len(issues) != 1 else "",
                self.repository,
                version.milestone,
            )
        )
        return _header("Full list of fixes and enhancements") + "\n".join(lines) + "\n"

    def _targets(self) -> str:
        return "\n" + "".join(f"{target}\n" for target in self.default_targets)

    def _link_issues(self, text: str) -> str:
        """Replace issue references like ``#123`` with Markdown links."""
        return re.sub(
            r"#(\d+)",
            lambda m: (
                f"[#{m.group(1)}](https://github.com/{self.repository}/issues/{m.group(1)})"
            ),
            text,
        )


def _has_label(label: str) -> Callable[[Issue], bool]:
    return lambda issue: label in issue.labels


def _label_suffix(issue: Issue) -> str:
    labels = [label for label, _ in _SECTION_LABELS if label in issue.labels]
    if not labels:
        return ""
    return f" ({', '.join(label[0].upper() + label[1:] for label in labels)})"


def _row(cells: list[str]) -> str:
    return "| " + " | ".join(cells) + " |"


def _header(header: str, level: int = 2) -> str:
    return f"{'#' * level} {header}\n\n"
