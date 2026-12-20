import io

import pytest
from invoke.exceptions import Exit

from rellu import milestone
from rellu.milestone import Comment, IssueData
from rellu.releasenotes import ReleaseNotesGenerator
from rellu.version import Version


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


class FakeMilestone:
    """Stands in for reading the milestone and display names from GitHub."""

    def __init__(self, issues=(), users=None):
        self.issues = list(issues)
        self.users = users or {}
        self.reads = []
        self.lookups = []

    def read_milestone(self, repository, title, token):
        self.reads.append((repository, title, token))
        return list(self.issues)

    def display_names(self, logins, token):
        logins = list(logins)
        self.lookups.append((logins, token))
        # Like the real lookup: each login once, as first written, case ignored.
        names = {login.lower(): name for login, name in self.users.items()}
        unique: dict[str, str] = {}
        for login in logins:
            unique.setdefault(login.lower(), login)
        return {login: names.get(key) for key, login in unique.items()}

    @property
    def logins(self):
        return [login for logins, _ in self.lookups for login in logins]


@pytest.fixture
def fake_milestone(monkeypatch):
    fake = FakeMilestone()
    monkeypatch.setattr(milestone, "read_milestone", fake.read_milestone)
    monkeypatch.setattr(milestone, "display_names", fake.display_names)
    return fake


def generate_release_notes(fake_milestone, issues=(), users=None, **config):
    fake_milestone.issues.extend(issues)
    fake_milestone.users.update(users or {})
    output = io.StringIO()
    generator = ReleaseNotesGenerator("org/repo", "Title", "Intro", **config)
    generator.generate(Version("1.0"), file=output, token="token")
    return output.getvalue()


def table_row(notes, number):
    link = f"[#{number}](https://github.com/org/repo/issues/{number})"
    [row] = [line for line in notes.splitlines() if line.startswith(f"| {link} |")]
    return row.removeprefix(f"| {link} | ")


def test_priority_mapping_to_unknown_priority_is_rejected():
    with pytest.raises(Exit):
        ReleaseNotesGenerator("o/r", "T", "I", priority_mapping={"p0": "urgent"})


def section(notes, header):
    return notes.split(f"## {header}\n")[1].split("\n## ")[0]


def explanation(notes, header, number):
    heading = f"### Issue {number} ([#{number}](https://github.com/org/repo/issues/{number}))\n\n"
    return section(notes, header).split(heading)[1].split("\n### ")[0]


def test_release_notes_written_to_formatted_path(fake_milestone, tmp_path, capsys):
    fake_milestone.issues.append(issue_data())
    template = tmp_path / "notes-{version}.md"
    generator = ReleaseNotesGenerator("org/repo", "Title {version}", "Intro")
    generator.generate(Version("1.0"), file=template, token="token")
    path = tmp_path / "notes-1.0.md"
    assert path.read_text().startswith("# Title 1.0\n")
    assert capsys.readouterr().out == f"{path}\n"


def test_custom_priority_mapping(fake_milestone):
    issues = [issue_data(labels=["bug"], priority="P0")]
    notes = generate_release_notes(
        fake_milestone, issues, priority_mapping={"P0": "critical"}
    )
    assert "| bug | critical | Issue 1 |" in notes


def test_most_important_enhancements_include_priority_field_issues(fake_milestone):
    issues = [
        issue_data(1, labels=["enhancement"], priority="Urgent"),
        issue_data(2, labels=["enhancement", "priority: high"]),
        issue_data(3, labels=["enhancement"], priority="Low"),
    ]
    notes = generate_release_notes(fake_milestone, issues)
    highlights = section(notes, "Most important enhancements")
    assert "Issue 1" in highlights
    assert "Issue 2" in highlights
    assert "Issue 3" not in highlights


def test_explained_section_gives_each_issue_a_heading(fake_milestone):
    issues = [
        issue_data(1, labels=["enhancement", "priority: high"]),
        issue_data(2, labels=["bug", "priority: critical"]),
    ]
    notes = generate_release_notes(fake_milestone, issues)
    assert section(notes, "Most important enhancements") == (
        "\n**EXPLAIN** or remove these.\n\n"
        "### Issue 2 ([#2](https://github.com/org/repo/issues/2))\n\n"
        "### Issue 1 ([#1](https://github.com/org/repo/issues/1))\n"
    )


def test_release_notes_comment_is_written_under_issue_heading(fake_milestone):
    comments = [
        comment("Not for the notes."),
        comment("Thanks to everyone.\n\n- First\n- Second\n\n#releasenotes"),
    ]
    issues = [issue_data(1, labels=["bug", "priority: high"], comments=comments)]
    notes = generate_release_notes(fake_milestone, issues)
    assert section(notes, "Most important enhancements") == (
        "\n**EXPLAIN** or remove these.\n\n"
        "### Issue 1 ([#1](https://github.com/org/repo/issues/1))\n\n"
        "Thanks to everyone.\n\n- First\n- Second\n"
    )


def test_other_notable_changes_has_commented_issues_from_no_other_section(
    fake_milestone,
):
    comments = [comment("Worth a mention. #releasenotes")]
    issues = [
        issue_data(1, labels=["bug"], comments=comments),
        issue_data(2, labels=["bug", "acknowledge"], comments=comments),
        issue_data(3, labels=["bug"]),
    ]
    notes = generate_release_notes(fake_milestone, issues)
    assert section(notes, "Other notable changes") == (
        "\n**EXPLAIN** or remove these.\n\n"
        "### Issue 1 ([#1](https://github.com/org/repo/issues/1))\n\n"
        "Worth a mention.\n"
    )
    headers = [line for line in notes.splitlines() if line.startswith("## ")]
    assert headers == [
        "## Acknowledgements",
        "## Other notable changes",
        "## Full list of fixes and enhancements",
    ]


def test_issue_in_several_sections_repeats_its_release_notes_comments(fake_milestone):
    comments = [comment("Explained twice. #releasenotes")]
    labels = ["enhancement", "priority: high", "backwards incompatible"]
    notes = generate_release_notes(
        fake_milestone, [issue_data(4, labels=labels, comments=comments)]
    )
    for header in "Most important enhancements", "Backwards incompatible changes":
        assert explanation(notes, header, 4) == "Explained twice.\n"


def test_issues_are_listed_in_the_table(fake_milestone):
    issues = [
        issue_data(1, labels=["bug"]),
        issue_data(2, labels=["bug", "priority: high"]),
    ]
    notes = generate_release_notes(fake_milestone, issues)
    assert table_row(notes, 2) == "bug | high | Issue 2 |"
    assert "Altogether 2 issues." in notes


def test_milestone_of_the_version_is_read_with_the_token(fake_milestone):
    issue = issue_data(1, labels=["bug"], comments=[comment("@alice #releasenotes")])
    generate_release_notes(fake_milestone, [issue], users={"alice": "Alice"})
    assert fake_milestone.reads == [("org/repo", "v1.0", "token")]
    assert fake_milestone.lookups == [(["alice"], "token")]


def test_custom_type_order_orders_the_table(fake_milestone):
    issues = [issue_data(1, labels=["bug"]), issue_data(2, labels=["enhancement"])]
    notes = generate_release_notes(
        fake_milestone, issues, type_order=["enhancement", "bug"]
    )
    rows = [line for line in notes.splitlines() if line.startswith("| [#")]
    assert [row.split(" | ")[1] for row in rows] == ["enhancement", "bug"]
