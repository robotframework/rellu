import pytest
from invoke.exceptions import Exit

from rellu import milestone, repo
from rellu.milestone import Comment, IssueData


def github_comment(body, author_association="MEMBER", login="someone"):
    return {
        "body": body,
        "authorAssociation": author_association,
        "author": {"login": login},
    }


def single_select(field, option):
    return {"name": option, "field": {"name": field}}


def github_issue(number=1, labels=(), fields=(), comments=(), type=None, title=None):
    return {
        "number": number,
        "title": title or f"Issue {number}",
        "labels": {"nodes": [{"name": label} for label in labels]},
        "issueType": {"name": type} if type else None,
        "issueFieldValues": {
            "nodes": [single_select(name, value) for name, value in fields]
        },
        "comments": list(comments),
    }


def github_pull_request(number=1, labels=(), title=None):
    return {
        "number": number,
        "title": title or f"Issue {number}",
        "labels": {"nodes": [{"name": label} for label in labels]},
    }


class FakeGraphQL:
    """Stands in for the request function with canned GraphQL responses."""

    def __init__(
        self,
        issues=(),
        pull_requests=(),
        users=None,
        milestones=("v1.0",),
        page_size=100,
    ):
        self.issues = list(issues)
        self.pull_requests = list(pull_requests)
        self.users = users or {}
        self.milestones = list(milestones)
        self.page_size = page_size
        self.requests = []

    def __call__(self, query, variables, token, **kwargs):
        self.requests.append((query, dict(variables), token, kwargs))
        if query is milestone.MILESTONES_QUERY:
            nodes = [
                {"number": index + 1, "title": title}
                for index, title in enumerate(self.milestones)
                if variables["title"] in title
            ]
            return {"repository": {"milestones": self._page(nodes, variables)}}
        if query is milestone.ISSUES_QUERY:
            issues = self._page(self.issues, variables)
            issues["nodes"] = [
                {**issue, "comments": self._comments(issue, {"cursor": None})}
                for issue in issues["nodes"]
            ]
            return {"repository": {"milestone": {"issues": issues}}}
        if query is milestone.ISSUE_COMMENTS_QUERY:
            [issue] = [i for i in self.issues if i["number"] == variables["number"]]
            comments = self._comments(issue, variables)
            return {"repository": {"issue": {"comments": comments}}}
        if query is milestone.PULL_REQUESTS_QUERY:
            pull_requests = self._page(self.pull_requests, variables)
            return {"repository": {"milestone": {"pullRequests": pull_requests}}}
        assert "repositoryOwner" in query
        assert kwargs == {"allow_not_found": True}
        return {
            alias: {"name": self.users[login]} if login in self.users else None
            for alias, login in variables.items()
        }

    def _comments(self, issue, variables):
        # GitHub gives issue comments 100 at a time, as the queries ask.
        return self._page(issue["comments"], variables, page_size=100)

    def _page(self, nodes, variables, page_size=None):
        start = int(variables["cursor"] or 0)
        end = start + (page_size or self.page_size)
        return {
            "nodes": nodes[start:end],
            "pageInfo": {"hasNextPage": end < len(nodes), "endCursor": str(end)},
        }

    def queried(self, query):
        return [variables for sent, variables, _, _ in self.requests if sent is query]

    @property
    def lookups(self):
        return [
            variables
            for query, variables, _, _ in self.requests
            if "repositoryOwner" in query
        ]


@pytest.fixture
def github(monkeypatch):
    fake = FakeGraphQL()
    monkeypatch.setattr(repo, "graphql", fake)
    return fake


def read(github, *issues, pull_requests=()):
    github.issues.extend(issues)
    github.pull_requests.extend(pull_requests)
    return milestone.read_milestone("org/repo", "v1.0", "token")


def read_one(github, issue):
    [data] = read(github, issue)
    return data


def test_issues_and_pull_requests_of_the_milestone_are_read(github):
    issue = github_issue(1, labels=["bug"], comments=[github_comment("Hi.")])
    pull_request = github_pull_request(2, title="PR 2")
    assert read(github, issue, pull_requests=[pull_request]) == [
        IssueData(
            1,
            "Issue 1",
            "v1.0",
            ("bug",),
            comments=(Comment("Hi.", "someone", "MEMBER"),),
        ),
        IssueData(2, "PR 2", "v1.0", ()),
    ]


def test_priority_field_is_read_from_single_select_option(github):
    issue = github_issue(fields=[("Effort", "Low"), ("Priority", "High")])
    assert read_one(github, issue).priority_field == "High"


def test_priority_field_is_read_from_text_field(github):
    issue = github_issue()
    issue["issueFieldValues"]["nodes"] = [
        {"value": "High", "field": {"name": "Priority"}}
    ]
    assert read_one(github, issue).priority_field == "High"


def test_other_fields_give_no_priority_field(github):
    issue = github_issue(fields=[("Effort", "High")])
    # Fields of a type the query has no fragment for come back as empty objects.
    issue["issueFieldValues"]["nodes"].append({})
    assert read_one(github, issue).priority_field is None


def test_issue_type_is_read(github):
    typed, untyped = read(github, github_issue(1, type="Feature"), github_issue(2))
    assert typed.type == "Feature"
    assert untyped.type is None


def test_comment_by_deleted_user_has_ghost_as_author(github):
    note = github_comment("Ghosted.", "NONE")
    note["author"] = None
    [read_comment] = read_one(github, github_issue(comments=[note])).comments
    assert read_comment == Comment("Ghosted.", "ghost", "NONE")


def test_pull_request_comments_are_not_read(github):
    pull_request = github_pull_request(2)
    pull_request["comments"] = {"nodes": [github_comment("On a PR. #releasenotes")]}
    [data] = read(github, pull_requests=[pull_request])
    assert data.comments == ()


def test_issues_and_pull_requests_past_the_first_page_are_read(github):
    github.page_size = 2
    issues = [github_issue(number) for number in range(1, 6)]
    pull_requests = [github_pull_request(number) for number in range(6, 9)]
    data = read(github, *issues, pull_requests=pull_requests)
    assert [issue.number for issue in data] == list(range(1, 9))
    for query, expected in [
        (milestone.ISSUES_QUERY, [None, "2", "4"]),
        (milestone.PULL_REQUESTS_QUERY, [None, "2"]),
    ]:
        assert [v["cursor"] for v in github.queried(query)] == expected


def test_issues_are_read_from_the_milestone_with_the_exact_title(github):
    github.milestones = ["v1.0.1", "v1.0", "v1.0rc"]
    read(github, github_issue())
    [lookup] = github.queried(milestone.MILESTONES_QUERY)
    assert lookup == {"owner": "org", "name": "repo", "title": "v1.0", "cursor": None}
    numbers = [v["number"] for v in github.queried(milestone.ISSUES_QUERY)]
    assert numbers == [2]


def test_milestone_past_the_first_page_is_found(github):
    github.milestones = [f"v1.0.{n}" for n in range(5)] + ["v1.0"]
    github.page_size = 2
    read(github, github_issue())
    numbers = [v["number"] for v in github.queried(milestone.ISSUES_QUERY)]
    assert numbers == [6]


def test_missing_milestone_ends_the_run(github):
    github.milestones = ["v1.0.1", "v2.0"]
    with pytest.raises(Exit) as error:
        read(github, github_issue())
    assert error.value.message == (
        "Milestone 'v1.0' not found from repository 'org/repo'."
    )
    assert github.queried(milestone.ISSUES_QUERY) == []


def test_comments_past_the_first_100_are_read(github):
    comments = [github_comment(f"Chatter {index}.") for index in range(130)]
    issues = [github_issue(1, comments=comments), github_issue(2)]
    first, second = read(github, *issues)
    assert [c.body for c in first.comments] == [c["body"] for c in comments]
    assert second.comments == ()
    follow_ups = github.queried(milestone.ISSUE_COMMENTS_QUERY)
    assert [(v["number"], v["cursor"]) for v in follow_ups] == [(1, "100")]


def test_issues_with_at_most_100_comments_cause_no_extra_request(github):
    comments = [github_comment(f"Chatter {index}.") for index in range(100)]
    read(github, github_issue(comments=comments))
    assert github.queried(milestone.ISSUE_COMMENTS_QUERY) == []


def test_every_request_uses_the_token(github):
    read(github, github_issue())
    milestone.display_names(["alice"], "token")
    assert {token for _, _, token, _ in github.requests} == {"token"}
    assert len(github.requests) == 4


def test_display_names_are_looked_up_once_per_login_in_one_request(github):
    github.users = {"alice": "Alice", "Bob": "Bob Builder"}
    names = milestone.display_names(["alice", "Bob", "ALICE"], "token")
    assert names == {"alice": "Alice", "Bob": "Bob Builder"}
    assert github.lookups == [{"u0": "alice", "u1": "Bob"}]


def test_organization_gets_its_display_name(github):
    github.users = {"acme": "Acme Inc."}
    assert milestone.display_names(["acme"], "token") == {"acme": "Acme Inc."}


def test_login_without_account_or_name_has_no_display_name(github):
    github.users = {"nameless": None}
    names = milestone.display_names(["ghost-user", "nameless"], "token")
    assert names == {"ghost-user": None, "nameless": None}


def test_no_logins_cause_no_request(github):
    assert milestone.display_names([], "token") == {}
    assert github.requests == []
