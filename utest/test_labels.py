from types import SimpleNamespace

import pytest

from rellu import initialize_labels, labels


class FakeRepository:
    def __init__(self, existing=()):
        self.existing = list(existing)
        self.created = []
        self.edited = []

    def get_labels(self):
        return [SimpleNamespace(name=name) for name in self.existing]

    def create_label(self, name, color, description):
        self.created.append((name, color, description))

    def get_label(self, name):
        assert name in self.existing, f"Label '{name}' does not exist."

        def edit(new_name, color, description):
            self.edited.append((name, new_name, color, description))

        return SimpleNamespace(edit=edit)


@pytest.fixture
def repository(monkeypatch):
    def use(*existing):
        fake = FakeRepository(existing)
        monkeypatch.setattr(labels, "get_repository", lambda *a, **kw: fake)
        initialize_labels("org/repo", token="token")
        return fake

    return use


def test_missing_labels_are_created(repository):
    repo = repository()
    assert len(repo.created) == 28
    assert ("bug", "d73a4a", "") in repo.created
    assert (
        "acknowledge",
        "bc82e0",
        "To be acknowledged in release notes",
    ) in repo.created
    assert ("priority: critical", "00441b", "") in repo.created
    assert repo.edited == []


def test_existing_labels_are_edited_to_match(repository):
    repo = repository("Bug", "Priority:High", "GoodFirstIssue")
    assert sorted(repo.edited) == [
        ("Bug", "bug", "d73a4a", ""),
        ("GoodFirstIssue", "good first issue", "7057ff", "Good for newcomers"),
        ("Priority:High", "priority: high", "006d2c", ""),
    ]
    created = [name for name, _, _ in repo.created]
    assert len(created) == 25
    assert not {"bug", "priority: high", "good first issue"} & set(created)


def test_unrelated_existing_labels_are_left_alone(repository):
    repo = repository("demo")
    assert repo.edited == []
    assert "demo" not in [name for name, _, _ in repo.created]
