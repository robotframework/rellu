"""Test helpers shared by the release notes tests."""

from rellu.issue import Issue
from rellu.milestone import Comment, IssueData


def comment(body, author_association="MEMBER", login="someone"):
    return Comment(body, login, author_association)


def issue_data(number=1, labels=(), priority=None, comments=(), type=None, title=None):
    return IssueData(
        number=number,
        title=title or f"Issue {number}",
        milestone="v1.0",
        labels=tuple(labels),
        type=type,
        priority_field=priority,
        comments=tuple(comments),
    )


class FakeDisplayNames:
    """Stands in for ``milestone.display_names``, looking up from ``users``.

    Like the real lookup, it gives each login once, as first written, with
    case ignored, and ``None`` for a login without a name.
    """

    def __init__(self, users=None):
        self.users = users or {}
        self.lookups = []

    def __call__(self, logins, token):
        logins = list(logins)
        self.lookups.append((logins, token))
        names = {login.lower(): name for login, name in self.users.items()}
        unique: dict[str, str] = {}
        for login in logins:
            unique.setdefault(login.lower(), login)
        return {login: names.get(key) for key, login in unique.items()}

    @property
    def logins(self):
        return [login for logins, _ in self.lookups for login in logins]


def listed_issue(
    number=1,
    type="bug",
    priority="---",
    labels=(),
    release_notes_comments=(),
    summary=None,
):
    """An issue as the release notes list it, for tests of the rendering."""
    return Issue(
        number=number,
        summary=summary or f"Issue {number}",
        milestone="v1.0",
        labels=tuple(labels),
        type=type,
        priority=priority,
        url=f"https://github.com/org/repo/issues/{number}",
        release_notes_comments=tuple(release_notes_comments),
    )
