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

"""Write Markdown as GitHub renders it."""

import re
from collections.abc import Iterable, Sequence

# Matches issue references, and also the text where `#123` is not one, so that
# `link_issues` can step over it. Only fenced code can span lines: a stray
# bracket or backtick must not affect the issues on the lines after it.
_ISSUE_REFERENCE = re.compile(
    r"""
    # Fenced code, also in a quote or directly after a list marker
    ^(?:[ \t>]|[-*+][ ]|\d+[.)][ ])*(?P<fence>`{3,}(?!.*`)|~{3,}).*\n
        (?:.*\n)*?
        [ \t>]*(?P=fence)[`~]*[ \t]*$
    # Escaped character
    | \\[^\w\s]
    # Code
    | (?<!`)(?P<ticks>`+)(?!`).+?(?<!`)(?P=ticks)(?!`)
    # Link: text, then a URL or the name of a link definition. The text and the
    # URL can have brackets one level deep.
    | \[(?:[^\[\]\n]|\[[^\[\]\n]*\])*\]
        (?:\((?:[^()\n]|\([^()\n]*\))*\)|\[(?!\#\d+\])[^\[\]\n]*\])
    # Link definition
    | ^[ ]{0,3}\[[^\[\]\n]+\]:
    # HTML code or link
    | <(?P<tag>a|code|pre)\b.*?</(?P=tag)>
    # Bare URL
    | (?:https?://|\bwww\.)[^\s<>]+
    # Issue reference, which can have `_` around it for emphasis
    | (?<![^\W_])(?<!&)\#(?P<number>\d+)(?!_*[^\W_])
    """,
    re.MULTILINE | re.VERBOSE,
)


def table(headers: Sequence[str], rows: Iterable[Sequence[str]]) -> str:
    """Return a Markdown table, which ends in a newline.

    Pipes in cells are escaped, unless they already are.
    """
    lines = [_row(headers), "|" + "---|" * len(headers), *(_row(row) for row in rows)]
    return "".join(f"{line}\n" for line in lines)


def link_issues(text: str, repository: str) -> str:
    """Replace issue references like ``#123`` with links to ``repository``.

    Code, URLs, existing links and references to other repositories, such as
    ``org/repo#123``, are kept as they are.
    """

    def link(match: re.Match[str]) -> str:
        number = match.group("number")
        if not number:
            return match.group()
        return f"[#{number}](https://github.com/{repository}/issues/{number})"

    return _ISSUE_REFERENCE.sub(link, text)


def _row(cells: Sequence[str]) -> str:
    escaped = [re.sub(r"(?<!\\)\|", r"\|", cell) for cell in cells]
    return "| " + " | ".join(escaped) + " |"
