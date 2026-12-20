import io
from types import SimpleNamespace
from typing import ClassVar

import pytest
from invoke.exceptions import Exit

from rellu import ReleaseNotesGenerator, Version, initialize_labels, labels, repo


class FakeGithub:
    instances: ClassVar[list["FakeGithub"]] = []

    def __init__(self, auth=None):
        self.token = auth.token if auth else None
        FakeGithub.instances.append(self)

    def get_repo(self, name):
        milestone = SimpleNamespace(title="v1.0")
        return SimpleNamespace(
            full_name=name,
            get_labels=list,
            create_label=lambda name, color, description: None,
            get_milestones=lambda state: [milestone],
            get_issues=lambda milestone, state: [],
        )


@pytest.fixture(autouse=True)
def fake_github(monkeypatch):
    for name in ["GITHUB_TOKEN", "GITHUB_PASSWORD"]:
        monkeypatch.delenv(name, raising=False)
    FakeGithub.instances = []
    monkeypatch.setattr(repo, "Github", FakeGithub)


@pytest.fixture(autouse=True)
def graphql_tokens(monkeypatch):
    tokens = []

    def fake_graphql(query, variables, token, **kwargs):
        tokens.append(token)
        labels = {"nodes": [], "pageInfo": {"hasNextPage": False, "endCursor": None}}
        return {"repository": {"id": "R1", "labels": labels}}

    monkeypatch.setattr(labels, "graphql", fake_graphql)
    return tokens


def used_token():
    [github] = FakeGithub.instances
    return github.token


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


def test_release_notes_use_token_argument(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "env-token")
    generate(file=io.StringIO(), token="arg-token")
    assert used_token() == "arg-token"


@pytest.mark.parametrize("name", ["username", "password"])
def test_release_notes_reject_username_and_password(name):
    with pytest.raises(TypeError):
        generate(file=io.StringIO(), **{name: "value"})


def test_release_notes_reject_positional_arguments_after_version():
    with pytest.raises(TypeError):
        generate("user", "password-token", io.StringIO())
    with pytest.raises(TypeError):
        generate(io.StringIO())


def test_release_notes_ignore_password_environment_variable(monkeypatch, capsys):
    monkeypatch.setenv("GITHUB_PASSWORD", "password-token")
    generate(file=io.StringIO())
    assert used_token() is None
    assert "No GitHub token given" in capsys.readouterr().err


def test_release_notes_without_token_warn_about_issue_fields(capsys):
    generate(file=io.StringIO())
    assert used_token() is None
    warning = capsys.readouterr().err
    assert "Warning:" in warning
    assert "Priority" in warning
    assert "labels" in warning


def test_release_notes_with_token_do_not_warn(capsys):
    generate(file=io.StringIO(), token="arg-token")
    assert capsys.readouterr().err == ""


def test_release_notes_without_token_warn_about_release_notes_comments(capsys):
    generate(file=io.StringIO())
    warning = capsys.readouterr().err
    assert "release notes comments" in warning
    assert "rate limit" in warning
