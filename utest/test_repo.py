import pytest
import requests
from invoke.exceptions import Exit

from rellu import repo


class FakeResponse:
    def __init__(self, status=200, json=None, headers=None):
        self.status_code = status
        self._json = json
        self.headers = headers or {}

    def json(self):
        if self._json is None:
            raise requests.JSONDecodeError("Expecting value", "", 0)
        return self._json


@pytest.fixture
def respond(monkeypatch):
    sent = []

    def use(response):
        def post(url, **kwargs):
            sent.append({"url": url, **kwargs})
            if isinstance(response, Exception):
                raise response
            return response

        monkeypatch.setattr(requests, "post", post)
        return sent

    return use


def error(message, type=None, path=None):
    entry = {"message": message}
    if type:
        entry["type"] = type
    if path:
        entry["path"] = path
    return entry


def exit_message(query="query { viewer { login } }", variables=None, **kwargs):
    with pytest.raises(Exit) as exit:
        repo.graphql(query, variables or {}, "token", **kwargs)
    return exit.value.message


def test_request_sends_query_variables_and_token(respond):
    sent = respond(FakeResponse(json={"data": {"viewer": {"login": "me"}}}))
    data = repo.graphql("query { viewer { login } }", {"x": 1}, "secret")
    assert data == {"viewer": {"login": "me"}}
    assert sent == [
        {
            "url": "https://api.github.com/graphql",
            "json": {"query": "query { viewer { login } }", "variables": {"x": 1}},
            "headers": {"Authorization": "Bearer secret"},
            "timeout": 30,
        }
    ]


def test_graphql_errors_end_the_run_even_with_status_200(respond):
    respond(
        FakeResponse(
            json={
                "data": {"viewer": None},
                "errors": [error("Field 'x' is wrong"), error("Field 'y' too")],
            }
        )
    )
    assert exit_message() == (
        "GitHub GraphQL request failed:\n- Field 'x' is wrong\n- Field 'y' too"
    )


TOKEN_HELP = (
    "See the 'GitHub token' section in the rellu README: "
    "https://github.com/robotframework/rellu#github-token"
)


def test_rejected_token_points_to_readme(respond):
    respond(FakeResponse(401, json={"message": "Bad credentials"}))
    assert exit_message() == (
        f"GitHub rejected the token: it is invalid or expired. {TOKEN_HELP}"
    )


@pytest.mark.parametrize("type", ["FORBIDDEN", "INSUFFICIENT_SCOPES"])
def test_lack_of_access_points_to_readme(respond, type):
    respond(
        FakeResponse(
            json={
                "data": {"createLabel": None},
                "errors": [error("Resource not accessible by integration", type)],
            }
        )
    )
    assert exit_message() == (
        "The GitHub token lacks access needed for this request:\n"
        f"- Resource not accessible by integration\n{TOKEN_HELP}"
    )


def test_lack_of_access_lists_each_message_once(respond):
    message = "Resource not accessible by personal access token"
    respond(
        FakeResponse(
            json={
                "data": None,
                "errors": [
                    error(message, "FORBIDDEN"),
                    error("Other", "FORBIDDEN"),
                    error(message, "FORBIDDEN"),
                ],
            }
        )
    )
    assert exit_message() == (
        "The GitHub token lacks access needed for this request:\n"
        f"- {message}\n- Other\n{TOKEN_HELP}"
    )


def test_forbidden_issue_field_values_tell_resource_owner(respond):
    message = "Resource not accessible by personal access token"
    path = ["repository", "milestone", "issues", "nodes", 14, "issueFieldValues"]
    respond(
        FakeResponse(
            json={
                "data": None,
                "errors": [
                    error(message, "FORBIDDEN", [*path, "nodes", 0]),
                    error(message, "FORBIDDEN", [*path, "nodes", 1]),
                ],
            }
        )
    )
    assert exit_message() == (
        "The GitHub token lacks access needed for this request:\n"
        f"- {message}\n"
        "The token cannot read issue field values such as Priority. Its "
        "resource owner must be the user or organization that owns the "
        "repository.\n"
        f"{TOKEN_HELP}"
    )


RESET = {"x-ratelimit-reset": "1798200000"}  # 2026-12-25 12:00:00 UTC


@pytest.mark.parametrize("status", [403, 429])
def test_rate_limit_status_says_when_it_resets(respond, status):
    headers = {"x-ratelimit-remaining": "0", **RESET}
    respond(FakeResponse(status, json={"message": "rate limit"}, headers=headers))
    assert exit_message() == (
        "GitHub rate limit hit. It resets at 2026-12-25 12:00:00 UTC."
    )


def test_rate_limited_error_says_when_it_resets(respond):
    respond(
        FakeResponse(
            json={"errors": [error("API rate limit exceeded", "RATE_LIMITED")]},
            headers=RESET,
        )
    )
    assert exit_message() == (
        "GitHub rate limit hit. It resets at 2026-12-25 12:00:00 UTC."
    )


@pytest.mark.parametrize(
    "headers", [{"x-ratelimit-remaining": "0", **RESET}, {"retry-after": "60"}]
)
def test_errors_with_status_200_and_rate_limit_headers_are_a_rate_limit(
    respond, headers
):
    # GitHub documents only the status, an error message and the headers.
    respond(
        FakeResponse(
            json={"errors": [error("API rate limit exceeded")]}, headers=headers
        )
    )
    assert exit_message().startswith("GitHub rate limit hit.")


def test_data_with_no_requests_left_is_returned(respond):
    headers = {"x-ratelimit-remaining": "0", **RESET}
    respond(FakeResponse(json={"data": {"viewer": None}}, headers=headers))
    assert repo.graphql("query { viewer { login } }", {}, "token") == {"viewer": None}


def test_rate_limit_without_reset_header(respond):
    respond(FakeResponse(429, json={"message": "rate limit"}))
    assert exit_message() == (
        "GitHub rate limit hit. GitHub did not say when it resets."
    )


def test_timeout_ends_the_run(respond):
    respond(requests.Timeout("read timed out"))
    assert exit_message() == "GitHub did not respond within 30 seconds."


def test_network_error_ends_the_run(respond):
    respond(requests.ConnectionError("Name or service not known"))
    assert exit_message() == ("Could not connect to GitHub: Name or service not known")


def test_other_http_error_ends_the_run(respond):
    respond(FakeResponse(502))
    assert exit_message() == "GitHub GraphQL request failed with HTTP 502."


def test_response_without_json_ends_the_run(respond):
    respond(FakeResponse(200))
    assert exit_message() == "GitHub GraphQL request failed with HTTP 200."


MISSING_REPOSITORY = error(
    "Could not resolve to a Repository with the name 'org/nope'.",
    "NOT_FOUND",
    ["repository"],
)
MISSING_USER = error(
    "Could not resolve to a RepositoryOwner with the login of 'nobody'.",
    "NOT_FOUND",
    ["user0"],
)


@pytest.mark.parametrize("allow_not_found", [False, True])
def test_missing_repository_ends_the_run(respond, allow_not_found):
    respond(
        FakeResponse(
            json={"data": {"repository": None}, "errors": [MISSING_REPOSITORY]}
        )
    )
    assert exit_message(allow_not_found=allow_not_found) == (
        "GitHub repository not found. Check the repository name and that "
        "the token can see the repository:\n"
        "- Could not resolve to a Repository with the name 'org/nope'."
    )


def test_not_found_ends_the_run_by_default(respond):
    respond(FakeResponse(json={"data": {"user0": None}, "errors": [MISSING_USER]}))
    assert exit_message() == (
        "GitHub GraphQL request failed:\n"
        "- Could not resolve to a RepositoryOwner with the login of 'nobody'."
    )


def test_caller_can_let_not_found_through_as_no_result(respond):
    respond(
        FakeResponse(
            json={
                "data": {"user0": None, "user1": {"name": "Me"}},
                "errors": [MISSING_USER],
            }
        )
    )
    data = repo.graphql("query", {}, "token", allow_not_found=True)
    assert data == {"user0": None, "user1": {"name": "Me"}}


def test_other_errors_end_the_run_when_not_found_is_let_through(respond):
    respond(
        FakeResponse(
            json={"data": {"user0": None}, "errors": [MISSING_USER, error("Boom")]}
        )
    )
    assert exit_message(allow_not_found=True) == (
        "GitHub GraphQL request failed:\n"
        "- Could not resolve to a RepositoryOwner with the login of 'nobody'.\n"
        "- Boom"
    )


def test_secondary_rate_limit_is_a_rate_limit(respond):
    respond(
        FakeResponse(403, json={"message": "secondary"}, headers={"retry-after": "60"})
    )
    assert exit_message() == (
        "GitHub rate limit hit. GitHub did not say when it resets."
    )


def test_forbidden_without_rate_limit_is_lack_of_access(respond):
    respond(
        FakeResponse(
            403,
            json={"message": "Resource protected by organization SAML enforcement."},
            headers={"x-ratelimit-remaining": "4999", **RESET},
        )
    )
    assert exit_message() == (
        "The GitHub token lacks access needed for this request:\n"
        f"- Resource protected by organization SAML enforcement.\n{TOKEN_HELP}"
    )
