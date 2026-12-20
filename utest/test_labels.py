import pytest

from rellu import initialize_labels, labels, repo


class FakeGraphQL:
    """Stands in for the request function with canned GraphQL responses."""

    def __init__(self, existing=(), page_size=100):
        self.existing = list(existing)
        self.page_size = page_size
        self.queries = []
        self.created = []
        self.updated = []
        self.tokens = set()

    def __call__(self, query, variables, token, **kwargs):
        self.tokens.add(token)
        if query is labels.CREATE_LABEL:
            self.created.append(variables)
            return {"createLabel": {"label": {"id": "new"}}}
        if query is labels.UPDATE_LABEL:
            self.updated.append(variables)
            return {"updateLabel": {"label": {"id": variables["id"]}}}
        assert query is labels.LABELS_QUERY
        self.queries.append(dict(variables))
        start = int(variables["cursor"] or 0)
        end = start + self.page_size
        nodes = [
            {"id": f"L{index}", "name": name}
            for index, name in enumerate(self.existing)
        ][start:end]
        return {
            "repository": {
                "id": "R1",
                "labels": {
                    "nodes": nodes,
                    "pageInfo": {
                        "hasNextPage": end < len(self.existing),
                        "endCursor": str(end),
                    },
                },
            }
        }

    def created_labels(self):
        return [
            (v["repositoryId"], v["name"], v["color"], v["description"])
            for v in self.created
        ]

    def updated_labels(self):
        return [
            (v["id"], v["name"], v["color"], v["description"]) for v in self.updated
        ]


@pytest.fixture
def github(monkeypatch):
    def use(*existing, page_size=100):
        fake = FakeGraphQL(existing, page_size)
        monkeypatch.setattr(repo, "graphql", fake)
        initialize_labels("org/repo", token="token")
        return fake

    return use


def test_missing_labels_are_created(github):
    fake = github()
    created = fake.created_labels()
    assert len(created) == 28
    assert ("R1", "bug", "d73a4a", "") in created
    assert (
        "R1",
        "acknowledge",
        "bc82e0",
        "To be acknowledged in release notes",
    ) in created
    assert ("R1", "priority: critical", "00441b", "") in created
    assert fake.updated == []


def test_repository_is_queried_by_owner_and_name(github):
    fake = github()
    assert fake.queries == [{"owner": "org", "name": "repo", "cursor": None}]
    assert fake.tokens == {"token"}


def test_existing_labels_are_updated_to_match(github):
    fake = github("Bug", "Priority:High", "GoodFirstIssue")
    assert sorted(fake.updated_labels()) == [
        ("L0", "bug", "d73a4a", ""),
        ("L1", "priority: high", "006d2c", ""),
        ("L2", "good first issue", "7057ff", "Good for newcomers"),
    ]
    created = [name for _, name, _, _ in fake.created_labels()]
    assert len(created) == 25
    assert not {"bug", "priority: high", "good first issue"} & set(created)


def test_unrelated_existing_labels_are_left_alone(github):
    fake = github("demo")
    assert fake.updated == []
    assert "demo" not in [name for _, name, _, _ in fake.created_labels()]


def test_labels_past_the_first_page_are_found(github):
    existing = [f"other {index}" for index in range(150)] + ["Bug", "Wont Fix"]
    fake = github(*existing)
    assert [query["cursor"] for query in fake.queries] == [None, "100"]
    assert sorted(fake.updated_labels()) == [
        ("L150", "bug", "d73a4a", ""),
        ("L151", "wont fix", "000000", ""),
    ]
    assert len(fake.created) == 26
