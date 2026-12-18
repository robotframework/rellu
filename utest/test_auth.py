import io
from types import SimpleNamespace
from typing import ClassVar

import pytest
from invoke.exceptions import Exit

from rellu import ReleaseNotesGenerator, Version, initialize_labels, repo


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


def used_token():
    [github] = FakeGithub.instances
    return github.token


def generate(*args, **kwargs):
    generator = ReleaseNotesGenerator("org/repo", "Title", "Intro")
    generator.generate(Version("1.0"), *args, **kwargs)


def test_token_argument_is_used():
    initialize_labels("org/repo", token="arg-token")
    assert used_token() == "arg-token"


def test_token_from_environment(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "env-token")
    initialize_labels("org/repo")
    assert used_token() == "env-token"


def test_token_argument_wins_over_environment(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "env-token")
    initialize_labels("org/repo", token="arg-token")
    assert used_token() == "arg-token"


def test_initialize_labels_requires_token():
    with pytest.raises(Exit) as error:
        initialize_labels("org/repo")
    assert error.value.message == (
        "GitHub token required: give --token or set GITHUB_TOKEN."
    )
    assert FakeGithub.instances == []


def test_deprecated_password_is_used_as_token():
    with pytest.deprecated_call(match="token"):
        initialize_labels("org/repo", "user", "password-token")
    assert used_token() == "password-token"


def test_deprecated_password_from_environment_is_used_as_token(monkeypatch):
    monkeypatch.setenv("GITHUB_PASSWORD", "password-token")
    with pytest.deprecated_call(match="GITHUB_TOKEN"):
        initialize_labels("org/repo")
    assert used_token() == "password-token"


@pytest.mark.filterwarnings("error")
def test_token_wins_over_deprecated_password(monkeypatch):
    monkeypatch.setenv("GITHUB_PASSWORD", "env-password")
    initialize_labels("org/repo", password="arg-password", token="arg-token")
    assert used_token() == "arg-token"


def test_deprecated_password_argument_wins_over_environment_token(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "env-token")
    with pytest.deprecated_call():
        initialize_labels("org/repo", password="arg-password")
    assert used_token() == "arg-password"


@pytest.mark.filterwarnings("error")
def test_environment_token_wins_over_environment_password(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "env-token")
    monkeypatch.setenv("GITHUB_PASSWORD", "env-password")
    initialize_labels("org/repo")
    assert used_token() == "env-token"


def test_release_notes_use_token_argument(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "env-token")
    generate(file=io.StringIO(), token="arg-token")
    assert used_token() == "arg-token"


def test_release_notes_positional_arguments_keep_their_meaning():
    output = io.StringIO()
    with pytest.deprecated_call():
        generate("user", "password-token", output)
    assert used_token() == "password-token"
    assert output.getvalue().startswith("# Title\n")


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
