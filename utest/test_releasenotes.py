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


def priority_of(fake_milestone, issue, **config):
    notes = generate_release_notes(fake_milestone, [issue], **config)
    return table_row(notes, issue.number).split(" | ")[1]


def test_priority_from_priority_field(fake_milestone):
    issue = issue_data(priority="High")
    assert priority_of(fake_milestone, issue) == "high"


def test_urgent_priority_field_maps_to_critical(fake_milestone):
    issue = issue_data(priority="Urgent")
    assert priority_of(fake_milestone, issue) == "critical"


def test_priority_from_label_when_field_not_set(fake_milestone):
    issue = issue_data(labels=["priority: low"])
    assert priority_of(fake_milestone, issue) == "low"


def test_priority_field_wins_over_priority_label(fake_milestone):
    issue = issue_data(labels=["priority: low"], priority="High")
    assert priority_of(fake_milestone, issue) == "high"


def test_priority_not_set_without_field_or_label(fake_milestone):
    assert priority_of(fake_milestone, issue_data()) == "---"


def test_unknown_priority_option_warns_and_falls_back_to_label(fake_milestone, capsys):
    issue = issue_data(number=7, labels=["priority: low"], priority="P0")
    assert priority_of(fake_milestone, issue) == "low"
    warning = capsys.readouterr().err
    assert "#7" in warning
    assert "P0" in warning


def test_unknown_priority_option_without_label_is_not_set(fake_milestone, capsys):
    issue = issue_data(priority="P0")
    assert priority_of(fake_milestone, issue) == "---"
    assert "label" not in capsys.readouterr().err


def test_unknown_priority_option_warns_only_once(fake_milestone, capsys):
    issue = issue_data(labels=["enhancement"], priority="P0")
    priority_of(fake_milestone, issue)
    assert capsys.readouterr().err.count("Warning") == 1


def test_issue_type_wins_over_type_labels(fake_milestone):
    issue = issue_data(labels=["bug"], type="Feature")
    assert table_row(generate_release_notes(fake_milestone, [issue]), 1).startswith(
        "feature | "
    )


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


def test_custom_priority_mapping_extends_default_mapping(fake_milestone):
    issues = [issue_data(labels=["bug"], priority="High")]
    notes = generate_release_notes(
        fake_milestone, issues, priority_mapping={"P0": "critical"}
    )
    assert "| bug | high | Issue 1 |" in notes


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


def test_marker_is_found_anywhere_in_any_case_and_removed(fake_milestone):
    comments = [
        comment("The #releasenotes marker mid-sentence."),
        comment("Mixed case.\n\n  #ReleaseNotes  \n\nAfter. #releasenotes"),
        comment("Not a #releasenotesfoo marker, nor foo#releasenotes."),
    ]
    issues = [issue_data(1, labels=["bug", "priority: high"], comments=comments)]
    notes = generate_release_notes(fake_milestone, issues)
    assert explanation(notes, "Most important enhancements", 1) == (
        "The marker mid-sentence.\n\nMixed case.\n\n\nAfter.\n"
    )


def test_release_notes_comments_only_by_owners_members_and_collaborators(
    fake_milestone, capsys
):
    comments = [
        comment("Owner. #releasenotes", "OWNER"),
        comment("Member. #releasenotes", "MEMBER"),
        comment("Collaborator. #releasenotes", "COLLABORATOR"),
        comment("Contributor. #releasenotes", "CONTRIBUTOR", login="outsider"),
        comment("Plain comment.", "NONE", login="bystander"),
    ]
    issues = [issue_data(5, labels=["bug", "priority: high"], comments=comments)]
    notes = generate_release_notes(fake_milestone, issues)
    assert explanation(notes, "Most important enhancements", 5) == (
        "Owner.\n\nMember.\n\nCollaborator.\n"
    )
    warnings = [line for line in capsys.readouterr().err.splitlines() if "#5" in line]
    assert len(warnings) == 1
    assert "outsider" in warnings[0]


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


def test_excluded_issue_with_release_notes_comment_warns(fake_milestone, capsys):
    comments = [comment("Should be here? #releasenotes")]
    issues = [
        issue_data(1, labels=["task"], comments=comments),
        issue_data(2, labels=["bug", "no notes"], comments=comments),
        issue_data(3, labels=["task"], comments=[comment("Plain.")]),
    ]
    notes = generate_release_notes(fake_milestone, issues)
    assert "Should be here?" not in notes
    assert "Other notable changes" not in notes
    warnings = capsys.readouterr().err
    assert "#1" in warnings
    assert "#2" in warnings
    assert "#3" not in warnings


def test_mentions_in_release_notes_comments_get_display_names(fake_milestone):
    text = (
        "Thanks @alice, @nobody, @nameless and @alice again.\n"
        "Not @org/team nor foo@example.com. #releasenotes"
    )
    issues = [
        issue_data(1, labels=["bug", "acknowledge"], comments=[comment(text)]),
        issue_data(2, labels=["bug", "acknowledge"], comments=[comment(text)]),
    ]
    users = {"alice": "Alice Smith", "nameless": ""}
    notes = generate_release_notes(fake_milestone, issues, users)
    assert explanation(notes, "Acknowledgements", 1) == (
        "Thanks Alice Smith (@alice), @nobody, @nameless and "
        "Alice Smith (@alice) again.\n"
        "Not @org/team nor foo@example.com.\n"
    )
    assert len(fake_milestone.lookups) == 1
    assert set(fake_milestone.logins) == {"alice", "nameless", "nobody"}


def test_mentions_outside_release_notes_comments_are_left_alone(fake_milestone):
    issue = issue_data(1, labels=["bug", "acknowledge"], title="Fix @alice's bug")
    notes = generate_release_notes(fake_milestone, [issue], users={"alice": "Alice"})
    assert "### Fix @alice's bug" in notes
    assert fake_milestone.logins == []


def test_comment_with_only_the_marker_adds_no_text(fake_milestone):
    issues = [issue_data(1, labels=["bug"], comments=[comment("#releasenotes")])]
    notes = generate_release_notes(fake_milestone, issues)
    assert "Other notable changes" not in notes


def test_issues_are_listed_in_the_table(fake_milestone):
    issues = [
        issue_data(1, labels=["bug"]),
        issue_data(2, labels=["bug", "priority: high"]),
    ]
    notes = generate_release_notes(fake_milestone, issues)
    assert table_row(notes, 2) == "bug | high | Issue 2 |"
    assert "Altogether 2 issues." in notes


def test_marker_cannot_be_followed_by_word_character_hyphen_or_colon(fake_milestone):
    comments = [
        comment("Not #releasenotes-foo, #releasenotes_foo nor #releasenotesfoo."),
        comment("#releasenotes: Not a marker."),
        comment("`#release-notes:` Not a marker in backticks either."),
        comment("In backticks `#releasenotes` is the marker."),
        comment("`#releasenotes`"),
        comment("`#releasenotes`: Colon after backticks stays."),
    ]
    issues = [issue_data(1, labels=["bug", "priority: high"], comments=comments)]
    notes = generate_release_notes(fake_milestone, issues)
    assert explanation(notes, "Most important enhancements", 1) == (
        "In backticks is the marker.\n\n: Colon after backticks stays.\n"
    )


def test_marker_can_be_singular_and_separated_by_hyphen_or_underscore(fake_milestone):
    comments = [
        comment("Singular. #releasenote"),
        comment("Hyphen. #release-notes"),
        comment("Singular hyphen. #release-note"),
        comment("Underscore. #release_notes"),
        comment("Singular underscore. #release_note"),
        comment("Mixed case. #Release-Note"),
        comment("Upper case. #RELEASE_NOTES"),
        comment("Not #release-notes-foo, #releasenote_foo nor #release-notesfoo."),
    ]
    issues = [issue_data(1, labels=["bug", "priority: high"], comments=comments)]
    notes = generate_release_notes(fake_milestone, issues)
    assert explanation(notes, "Most important enhancements", 1) == (
        "Singular.\n\nHyphen.\n\nSingular hyphen.\n\nUnderscore.\n\n"
        "Singular underscore.\n\nMixed case.\n\nUpper case.\n"
    )


def test_space_separated_forms_are_not_markers(fake_milestone):
    comments = [
        comment("See the #release notes."),
        comment("# releasenotes"),
        comment("The marker. #releasenotes"),
    ]
    issues = [issue_data(1, labels=["bug", "priority: high"], comments=comments)]
    notes = generate_release_notes(fake_milestone, issues)
    assert explanation(notes, "Most important enhancements", 1) == "The marker.\n"


def test_milestone_of_the_version_is_read_with_the_token(fake_milestone):
    issue = issue_data(1, labels=["bug"], comments=[comment("@alice #releasenotes")])
    generate_release_notes(fake_milestone, [issue], users={"alice": "Alice"})
    assert fake_milestone.reads == [("org/repo", "v1.0", "token")]
    assert fake_milestone.lookups == [(["alice"], "token")]


def test_display_names_match_mentions_in_any_case(fake_milestone):
    issues = [
        issue_data(1, labels=["bug"], comments=[comment("@alice #releasenotes")]),
        issue_data(
            2, labels=["bug"], comments=[comment("@Bob and @ALICE #releasenotes")]
        ),
    ]
    users = {"alice": "Alice", "Bob": "Bob Builder"}
    notes = generate_release_notes(fake_milestone, issues, users)
    assert explanation(notes, "Other notable changes", 1) == "Alice (@alice)\n"
    assert explanation(notes, "Other notable changes", 2) == (
        "Bob Builder (@Bob) and Alice (@ALICE)\n"
    )


def test_mentioned_user_not_found_stays_a_plain_mention(fake_milestone):
    issue = issue_data(
        1, labels=["bug"], comments=[comment("Thanks @ghost-user. #releasenotes")]
    )
    notes = generate_release_notes(fake_milestone, [issue], users={})
    assert explanation(notes, "Other notable changes", 1) == "Thanks @ghost-user.\n"
