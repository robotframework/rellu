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

import os
from collections.abc import Iterator, Sequence
from datetime import UTC, datetime
from typing import Any, NoReturn

import requests
from invoke.exceptions import Exit

GRAPHQL_URL = "https://api.github.com/graphql"
TIMEOUT = 30
TOKEN_HELP = (
    "See the 'GitHub token' section in the rellu README: "
    "https://github.com/robotframework/rellu#github-token"
)
ACCESS_ERRORS = {"FORBIDDEN", "INSUFFICIENT_SCOPES"}
FIELD_VALUES_HELP = (
    "The token cannot read issue field values such as Priority. Its resource "
    "owner must be the user or organization that owns the repository."
)


def resolve_token(token: str | None = None) -> str | None:
    """Resolve the GitHub token: the ``token`` argument, then ``GITHUB_TOKEN``."""
    return token or os.getenv("GITHUB_TOKEN") or None


def require_token(token: str | None = None) -> str:
    """Resolve the GitHub token and end the run if there is none."""
    resolved = resolve_token(token)
    if not resolved:
        raise Exit("GitHub token required: give --token or set GITHUB_TOKEN.")
    return resolved


def graphql(
    query: str,
    variables: dict[str, Any],
    token: str,
    *,
    allow_not_found: bool = False,
) -> dict[str, Any]:
    """Send a GraphQL query or mutation to GitHub and return its ``data``.

    Every error ends the run with an ``Exit``. With ``allow_not_found``,
    NOT_FOUND errors are let through and the missing objects are ``None`` in
    the returned data. A missing repository always ends the run.
    """
    try:
        response = requests.post(
            GRAPHQL_URL,
            json={"query": query, "variables": variables},
            headers={"Authorization": f"Bearer {token}"},
            timeout=TIMEOUT,
        )
    except requests.Timeout:
        raise Exit(f"GitHub did not respond within {TIMEOUT} seconds.") from None
    except requests.RequestException as error:
        raise Exit(f"Could not connect to GitHub: {error}") from None
    if response.status_code == 401:
        raise Exit(f"GitHub rejected the token: it is invalid or expired. {TOKEN_HELP}")
    try:
        body = response.json()
    except requests.JSONDecodeError:
        body = None
    if response.status_code == 429 or (
        response.status_code == 403 and _is_rate_limit(response)
    ):
        _rate_limited(response)
    if response.status_code == 403:
        message = body.get("message") if isinstance(body, dict) else None
        _fail(
            "The GitHub token lacks access needed for this request:",
            [{"message": message or "HTTP 403 Forbidden"}],
            TOKEN_HELP,
        )
    if response.status_code != 200 or not isinstance(body, dict):
        raise Exit(f"GitHub GraphQL request failed with HTTP {response.status_code}.")
    errors = body.get("errors") or []
    if errors and _is_rate_limit(response):
        _rate_limited(response)
    if any(error.get("type") == "RATE_LIMITED" for error in errors):
        _rate_limited(response)
    if any(error.get("type") in ACCESS_ERRORS for error in errors):
        field_values = any(
            "issueFieldValues" in (error.get("path") or []) for error in errors
        )
        _fail(
            "The GitHub token lacks access needed for this request:",
            errors,
            f"{FIELD_VALUES_HELP}\n{TOKEN_HELP}" if field_values else TOKEN_HELP,
        )
    missing_repository = [
        error
        for error in errors
        if error.get("type") == "NOT_FOUND" and error.get("path") == ["repository"]
    ]
    if missing_repository:
        _fail(
            "GitHub repository not found. Check the repository name and that "
            "the token can see the repository:",
            missing_repository,
        )
    if allow_not_found and all(error.get("type") == "NOT_FOUND" for error in errors):
        errors = []
    if errors:
        _fail("GitHub GraphQL request failed:", errors)
    data: dict[str, Any] = body["data"]
    return data


def paged(
    query: str, variables: dict[str, Any], token: str, path: Sequence[str]
) -> Iterator[dict[str, Any]]:
    """Send ``query`` once per page and yield the ``data`` of each page.

    ``path`` leads from ``data`` to the paged connection, which must select
    ``pageInfo { hasNextPage endCursor }``. The query takes the page as a
    ``$cursor`` variable, which starts from the first page unless ``variables``
    gives a cursor.
    """
    variables = {"cursor": None, **variables}
    while True:
        data = graphql(query, variables, token)
        connection = data
        for key in path:
            connection = connection[key]
        yield data
        if not connection["pageInfo"]["hasNextPage"]:
            return
        variables["cursor"] = connection["pageInfo"]["endCursor"]


def _is_rate_limit(response: requests.Response) -> bool:
    headers = response.headers
    return headers.get("x-ratelimit-remaining") == "0" or "retry-after" in headers


def _rate_limited(response: requests.Response) -> NoReturn:
    reset = response.headers.get("x-ratelimit-reset")
    if reset:
        at = datetime.fromtimestamp(int(reset), UTC).strftime("%Y-%m-%d %H:%M:%S")
        raise Exit(f"GitHub rate limit hit. It resets at {at} UTC.")
    raise Exit("GitHub rate limit hit. GitHub did not say when it resets.")


def _fail(intro: str, errors: list[dict[str, Any]], outro: str = "") -> NoReturn:
    messages = dict.fromkeys(f"- {error.get('message', error)}" for error in errors)
    lines = [intro, *messages]
    if outro:
        lines.append(outro)
    raise Exit("\n".join(lines))
