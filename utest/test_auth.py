import io

import pytest
from invoke.exceptions import Exit

from rellu import (
    ReleaseNotesGenerator,
    Version,
    initialize_labels,
    labels,
    releasenotes,
)


@pytest.fixture(autouse=True)
def no_token_in_environment(monkeypatch):
    for name in ["GITHUB_TOKEN", "GITHUB_PASSWORD"]:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture(autouse=True)
def graphql_tokens(monkeypatch):
    tokens = []

    def fake_graphql(query, variables, token, **kwargs):
        tokens.append(token)
        page_info = {"hasNextPage": False, "endCursor": None}
        page = {"nodes": [], "pageInfo": page_info}
        if query is releasenotes.MILESTONES_QUERY:
            milestones = {
                "nodes": [{"number": 1, "title": "v1.0"}],
                "pageInfo": page_info,
            }
            return {"repository": {"milestones": milestones}}
        if query is releasenotes.ISSUES_QUERY:
            return {"repository": {"milestone": {"issues": page}}}
        if query is releasenotes.PULL_REQUESTS_QUERY:
            return {"repository": {"milestone": {"pullRequests": page}}}
        return {"repository": {"id": "R1", "labels": page}}

    monkeypatch.setattr(labels, "graphql", fake_graphql)
    monkeypatch.setattr(releasenotes, "graphql", fake_graphql)
    return tokens


def used_graphql_token(tokens):
    assert tokens, "No GraphQL request was sent."
    assert len(set(tokens)) == 1
    return tokens[0]


def generate(*args, **kwargs):
    generator = ReleaseNotesGenerator("org/repo", "Title", "Intro")
    generator.generate(Version("1.0"), *args, **kwargs)


def test_token_argument_is_used(graphql_tokens):
    initialize_labels("org/repo", token="arg-token")
    assert used_graphql_token(graphql_tokens) == "arg-token"


def test_token_from_environment(monkeypatch, graphql_tokens):
    monkeypatch.setenv("GITHUB_TOKEN", "env-token")
    initialize_labels("org/repo")
    assert used_graphql_token(graphql_tokens) == "env-token"


def test_token_argument_wins_over_environment(monkeypatch, graphql_tokens):
    monkeypatch.setenv("GITHUB_TOKEN", "env-token")
    initialize_labels("org/repo", token="arg-token")
    assert used_graphql_token(graphql_tokens) == "arg-token"


def test_initialize_labels_requires_token(graphql_tokens):
    with pytest.raises(Exit) as error:
        initialize_labels("org/repo")
    assert error.value.message == (
        "GitHub token required: give --token or set GITHUB_TOKEN."
    )
    assert graphql_tokens == []


def test_password_environment_variable_is_ignored(monkeypatch, graphql_tokens):
    monkeypatch.setenv("GITHUB_PASSWORD", "password-token")
    with pytest.raises(Exit):
        initialize_labels("org/repo")
    assert graphql_tokens == []


@pytest.mark.parametrize("name", ["username", "password"])
def test_initialize_labels_rejects_username_and_password(name):
    with pytest.raises(TypeError):
        initialize_labels("org/repo", **{name: "value"})


def test_initialize_labels_rejects_positional_credentials():
    with pytest.raises(TypeError):
        initialize_labels("org/repo", "user", "password-token")  # type: ignore[call-arg]


def test_release_notes_use_token_argument(monkeypatch, graphql_tokens):
    monkeypatch.setenv("GITHUB_TOKEN", "env-token")
    generate(file=io.StringIO(), token="arg-token")
    assert used_graphql_token(graphql_tokens) == "arg-token"


def test_release_notes_use_token_from_environment(monkeypatch, graphql_tokens):
    monkeypatch.setenv("GITHUB_TOKEN", "env-token")
    generate(file=io.StringIO())
    assert used_graphql_token(graphql_tokens) == "env-token"


def test_release_notes_require_token(graphql_tokens):
    with pytest.raises(Exit) as error:
        generate(file=io.StringIO())
    assert error.value.message == (
        "GitHub token required: give --token or set GITHUB_TOKEN."
    )
    assert graphql_tokens == []


@pytest.mark.parametrize("name", ["username", "password"])
def test_release_notes_reject_username_and_password(name):
    with pytest.raises(TypeError):
        generate(file=io.StringIO(), **{name: "value"})


def test_release_notes_reject_positional_arguments_after_version():
    with pytest.raises(TypeError):
        generate("user", "password-token", io.StringIO())
    with pytest.raises(TypeError):
        generate(io.StringIO())


def test_release_notes_ignore_password_environment_variable(
    monkeypatch, graphql_tokens
):
    monkeypatch.setenv("GITHUB_PASSWORD", "password-token")
    with pytest.raises(Exit):
        generate(file=io.StringIO())
    assert graphql_tokens == []


def test_release_notes_with_token_do_not_warn(capsys):
    generate(file=io.StringIO(), token="arg-token")
    assert capsys.readouterr().err == ""
