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


"""Read a milestone and the people mentioned in it from GitHub.

Everything release notes need from GitHub is read here, and the GraphQL
responses are parsed into the typed objects below. No other module sees
GraphQL data shapes.
"""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from typing import Any

from invoke.exceptions import Exit

from . import repo
from .repo import paged

MILESTONES_QUERY = """
query ($owner: String!, $name: String!, $title: String!, $cursor: String) {
  repository(owner: $owner, name: $name) {
    milestones(query: $title, first: 100, after: $cursor) {
      nodes { number title }
      pageInfo { hasNextPage endCursor }
    }
  }
}
"""

ISSUES_QUERY = """
query ($owner: String!, $name: String!, $number: Int!, $cursor: String) {
  repository(owner: $owner, name: $name) {
    milestone(number: $number) {
      issues(first: 100, after: $cursor) {
        nodes {
          number
          title
          labels(first: 100) { nodes { name } }
          issueType { name }
          issueFieldValues(first: 100) {
            nodes {
              ... on IssueFieldSingleSelectValue {
                name
                field { ... on IssueFieldSingleSelect { name } }
              }
              ... on IssueFieldTextValue {
                value
                field { ... on IssueFieldText { name } }
              }
            }
          }
          comments(first: 100) {
            nodes { body authorAssociation author { login } }
            pageInfo { hasNextPage endCursor }
          }
        }
        pageInfo { hasNextPage endCursor }
      }
    }
  }
}
"""

# The rest of the comments of an issue with more than 100 comments.
ISSUE_COMMENTS_QUERY = """
query ($owner: String!, $name: String!, $number: Int!, $cursor: String) {
  repository(owner: $owner, name: $name) {
    issue(number: $number) {
      comments(first: 100, after: $cursor) {
        nodes { body authorAssociation author { login } }
        pageInfo { hasNextPage endCursor }
      }
    }
  }
}
"""

PULL_REQUESTS_QUERY = """
query ($owner: String!, $name: String!, $number: Int!, $cursor: String) {
  repository(owner: $owner, name: $name) {
    milestone(number: $number) {
      pullRequests(first: 100, after: $cursor) {
        nodes {
          number
          title
          labels(first: 100) { nodes { name } }
        }
        pageInfo { hasNextPage endCursor }
      }
    }
  }
}
"""

# One aliased `repositoryOwner` per mentioned login: organizations can be
# mentioned too. Aliases are generated, because a login is not always a valid
# GraphQL name, and the logins are passed as variables.
USERS_QUERY = "query ({variables}) {{\n{lookups}\n}}\n"
USER_LOOKUP = (
    "  {alias}: repositoryOwner(login: ${alias}) "
    "{{ ... on User {{ name }} ... on Organization {{ name }} }}"
)


@dataclass(frozen=True)
class Comment:
    body: str
    author: str
    author_association: str


@dataclass(frozen=True)
class IssueData:
    """An issue or a pull request in a milestone, as release notes use it."""

    number: int
    title: str
    milestone: str
    labels: tuple[str, ...]
    type: str | None = None
    priority_field: str | None = None
    comments: tuple[Comment, ...] = ()


def read_milestone(repository: str, milestone: str, token: str) -> list[IssueData]:
    """Read the issues and pull requests of the milestone titled ``milestone``.

    Issues come first, then pull requests. Ends the run if the repository has
    no milestone with exactly that title.
    """
    owner, _, name = repository.partition("/")
    variables: dict[str, Any] = {"owner": owner, "name": name}
    variables["number"] = _milestone_number(repository, milestone, variables, token)
    return [
        *(
            _parse_issue(_with_all_comments(node, variables, token), milestone)
            for node in _milestone_nodes(ISSUES_QUERY, variables, token, "issues")
        ),
        *(
            _parse_pull_request(node, milestone)
            for node in _milestone_nodes(
                PULL_REQUESTS_QUERY, variables, token, "pullRequests"
            )
        ),
    ]


def display_names(logins: Iterable[str], token: str) -> dict[str, str | None]:
    """Look up the display names of ``logins`` in one request.

    Logins are matched case-insensitively, and each is looked up once, as it
    was first written. A login with no name or no account maps to ``None``.
    """
    unique: dict[str, str] = {}
    for login in logins:
        unique.setdefault(login.lower(), login)
    if not unique:
        return {}
    aliases = {f"u{index}": login for index, login in enumerate(unique.values())}
    query = USERS_QUERY.format(
        variables=", ".join(f"${alias}: String!" for alias in aliases),
        lookups="\n".join(USER_LOOKUP.format(alias=alias) for alias in aliases),
    )
    data = repo.graphql(query, aliases, token, allow_not_found=True)
    return {login: (data[alias] or {}).get("name") for alias, login in aliases.items()}


def _milestone_number(
    repository: str, milestone: str, variables: dict[str, Any], token: str
) -> int:
    variables = {**variables, "title": milestone}
    path = ["repository", "milestones"]
    for data in paged(MILESTONES_QUERY, variables, token, path):
        for node in data["repository"]["milestones"]["nodes"]:
            if node["title"] == milestone:
                number: int = node["number"]
                return number
    raise Exit(f"Milestone '{milestone}' not found from repository '{repository}'.")


def _milestone_nodes(
    query: str, variables: dict[str, Any], token: str, connection: str
) -> Iterator[dict[str, Any]]:
    """Yield the issues or pull requests of the milestone from all pages."""
    path = ["repository", "milestone", connection]
    for data in paged(query, variables, token, path):
        yield from data["repository"]["milestone"][connection]["nodes"]


def _with_all_comments(
    node: dict[str, Any], variables: dict[str, Any], token: str
) -> dict[str, Any]:
    """Return the issue node with the comments past the first page added.

    ``variables`` give the repository's ``owner`` and ``name``.
    """
    comments = node["comments"]
    if not comments["pageInfo"]["hasNextPage"]:
        return node
    variables = {
        **variables,
        "number": node["number"],
        "cursor": comments["pageInfo"]["endCursor"],
    }
    path = ["repository", "issue", "comments"]
    rest = [
        comment
        for data in paged(ISSUE_COMMENTS_QUERY, variables, token, path)
        for comment in data["repository"]["issue"]["comments"]["nodes"]
    ]
    return {**node, "comments": {"nodes": [*comments["nodes"], *rest]}}


def _parse_issue(node: dict[str, Any], milestone: str) -> IssueData:
    priority_field = None
    for value in node["issueFieldValues"]["nodes"]:
        field = value.get("field") or {}
        if field.get("name", "").lower() == "priority":
            # A single select option has a name, a text field a value.
            priority_field = value.get("name") or value.get("value")
    issue_type = node["issueType"]
    return IssueData(
        number=node["number"],
        title=node["title"],
        milestone=milestone,
        labels=tuple(label["name"] for label in node["labels"]["nodes"]),
        type=issue_type["name"] if issue_type else None,
        priority_field=priority_field,
        comments=tuple(
            Comment(
                body=comment["body"],
                author=(comment["author"] or {}).get("login", "ghost"),
                author_association=comment["authorAssociation"],
            )
            for comment in node["comments"]["nodes"]
        ),
    )


def _parse_pull_request(node: dict[str, Any], milestone: str) -> IssueData:
    # Pull requests are listed in release notes, but their comments do not count.
    return IssueData(
        number=node["number"],
        title=node["title"],
        milestone=milestone,
        labels=tuple(label["name"] for label in node["labels"]["nodes"]),
    )
