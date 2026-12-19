import io
from types import SimpleNamespace

import pytest
from github import UnknownObjectException
from invoke.exceptions import Exit

from rellu import releasenotes
from rellu.releasenotes import Issue, ReleaseNotesGenerator
from rellu.version import Version


def comment(body, author_association="MEMBER", login="someone"):
    return SimpleNamespace(
        body=body,
        author_association=author_association,
        user=SimpleNamespace(login=login),
    )


def github_issue(number=1, labels=(), fields=(), comments=(), pull_request=None):
    field_values = [
        {
            "issue_field_name": name,
            "data_type": "single_select",
            "value": 1000 + index,
            "single_select_option": {"id": 1000 + index, "name": value},
        }
        for index, (name, value) in enumerate(fields)
    ]
    return SimpleNamespace(
        number=number,
        milestone=SimpleNamespace(title="v1.0"),
        title=f"Issue {number}",
        type=None,
        get_labels=lambda: [SimpleNamespace(name=label) for label in labels],
        comments=len(comments),
        get_comments=lambda: list(comments),
        _rawData={
            "number": number,
            "issue_field_values": field_values,
            "pull_request": pull_request,
        },
    )


def test_priority_from_priority_field():
    issue = Issue(github_issue(fields=[("Priority", "High")]), "org/repo")
    assert issue.priority == "high"


def test_urgent_priority_field_maps_to_critical():
    issue = Issue(github_issue(fields=[("Priority", "Urgent")]), "org/repo")
    assert issue.priority == "critical"


def test_priority_from_label_when_field_not_set():
    issue = Issue(github_issue(labels=["priority: low"]), "org/repo")
    assert issue.priority == "low"


def test_priority_field_wins_over_priority_label():
    github = github_issue(labels=["priority: low"], fields=[("Priority", "High")])
    assert Issue(github, "org/repo").priority == "high"


def test_priority_not_set_without_field_or_label():
    assert Issue(github_issue(), "org/repo").priority == "---"


def test_effort_field_is_ignored():
    github = github_issue(fields=[("Effort", "High")])
    assert Issue(github, "org/repo").priority == "---"


def test_unknown_priority_option_warns_and_falls_back_to_label(capsys):
    github = github_issue(
        number=7, labels=["priority: low"], fields=[("Priority", "P0")]
    )
    assert Issue(github, "org/repo").priority == "low"
    warning = capsys.readouterr().err
    assert "#7" in warning
    assert "P0" in warning


def test_unknown_priority_option_without_label_is_not_set(capsys):
    github = github_issue(fields=[("Priority", "P0")])
    assert Issue(github, "org/repo").priority == "---"
    assert "label" not in capsys.readouterr().err


def test_unknown_priority_option_warns_only_once(capsys):
    issue = Issue(github_issue(fields=[("Priority", "P0")]), "org/repo")
    assert [issue.priority, issue.priority] == ["---", "---"]
    assert capsys.readouterr().err.count("Warning") == 1


def test_cleared_priority_field_falls_back_to_label():
    github = github_issue(labels=["priority: low"])
    github._rawData["issue_field_values"] = [
        {"issue_field_name": "Priority", "value": None, "single_select_option": None}
    ]
    assert Issue(github, "org/repo").priority == "low"


def test_priority_mapping_to_unknown_priority_is_rejected():
    with pytest.raises(Exit):
        ReleaseNotesGenerator("o/r", "T", "I", priority_mapping={"p0": "urgent"})


def section(notes, header):
    return notes.split(f"## {header}\n")[1].split("\n## ")[0]


def fake_github(issues, users=None, lookups=None):
    milestone = SimpleNamespace(title="v1.0")
    repository = SimpleNamespace(
        full_name="org/repo",
        get_milestones=lambda state: [milestone],
        get_issues=lambda milestone, state: issues,
    )

    def get_user(login):
        if lookups is not None:
            lookups.append(login)
        if login not in (users or {}):
            raise UnknownObjectException(404)
        return SimpleNamespace(login=login, name=users[login])

    return SimpleNamespace(get_repo=lambda name: repository, get_user=get_user)


def explanation(notes, header, number):
    heading = f"### Issue {number} ([#{number}](https://github.com/org/repo/issues/{number}))\n\n"
    return section(notes, header).split(heading)[1].split("\n### ")[0]


def generate_release_notes(monkeypatch, issues, users=None, lookups=None, **config):
    github = fake_github(issues, users, lookups)
    monkeypatch.setattr(releasenotes, "get_github", lambda *args: github)
    output = io.StringIO()
    generator = ReleaseNotesGenerator("org/repo", "Title", "Intro", **config)
    generator.generate(Version("1.0"), file=output)
    return output.getvalue()


def test_release_notes_written_to_formatted_path(monkeypatch, tmp_path, capsys):
    github = fake_github([github_issue(labels=["bug"])])
    monkeypatch.setattr(releasenotes, "get_github", lambda *args: github)
    template = tmp_path / "notes-{version}.md"
    generator = ReleaseNotesGenerator("org/repo", "Title {version}", "Intro")
    generator.generate(Version("1.0"), file=template)
    path = tmp_path / "notes-1.0.md"
    assert path.read_text().startswith("# Title 1.0\n")
    assert capsys.readouterr().out == f"{path}\n"


def test_custom_priority_mapping(monkeypatch):
    issues = [github_issue(labels=["bug"], fields=[("Priority", "P0")])]
    notes = generate_release_notes(
        monkeypatch, issues, priority_mapping={"P0": "critical"}
    )
    assert "| bug | critical | Issue 1 |" in notes


def test_most_important_enhancements_include_priority_field_issues(monkeypatch):
    issues = [
        github_issue(1, labels=["enhancement"], fields=[("Priority", "Urgent")]),
        github_issue(2, labels=["enhancement", "priority: high"]),
        github_issue(3, labels=["enhancement"], fields=[("Priority", "Low")]),
    ]
    notes = generate_release_notes(monkeypatch, issues)
    highlights = section(notes, "Most important enhancements")
    assert "Issue 1" in highlights
    assert "Issue 2" in highlights
    assert "Issue 3" not in highlights


def test_custom_priority_mapping_extends_default_mapping(monkeypatch):
    issues = [github_issue(labels=["bug"], fields=[("Priority", "High")])]
    notes = generate_release_notes(
        monkeypatch, issues, priority_mapping={"P0": "critical"}
    )
    assert "| bug | high | Issue 1 |" in notes


def test_explained_section_gives_each_issue_a_heading(monkeypatch):
    issues = [
        github_issue(1, labels=["enhancement", "priority: high"]),
        github_issue(2, labels=["bug", "priority: critical"]),
    ]
    notes = generate_release_notes(monkeypatch, issues)
    assert section(notes, "Most important enhancements") == (
        "\n**EXPLAIN** or remove these.\n\n"
        "### Issue 2 ([#2](https://github.com/org/repo/issues/2))\n\n"
        "### Issue 1 ([#1](https://github.com/org/repo/issues/1))\n"
    )


def test_release_notes_comment_is_written_under_issue_heading(monkeypatch):
    comments = [
        comment("Not for the notes."),
        comment("Thanks to everyone.\n\n- First\n- Second\n\n#releasenotes"),
    ]
    issues = [github_issue(1, labels=["bug", "priority: high"], comments=comments)]
    notes = generate_release_notes(monkeypatch, issues)
    assert section(notes, "Most important enhancements") == (
        "\n**EXPLAIN** or remove these.\n\n"
        "### Issue 1 ([#1](https://github.com/org/repo/issues/1))\n\n"
        "Thanks to everyone.\n\n- First\n- Second\n"
    )


def test_marker_is_found_anywhere_in_any_case_and_removed(monkeypatch):
    comments = [
        comment("The #releasenotes marker mid-sentence."),
        comment("Mixed case.\n\n  #ReleaseNotes  \n\nAfter. #releasenotes"),
        comment("Not a #releasenotesfoo marker, nor foo#releasenotes."),
    ]
    issues = [github_issue(1, labels=["bug", "priority: high"], comments=comments)]
    notes = generate_release_notes(monkeypatch, issues)
    assert explanation(notes, "Most important enhancements", 1) == (
        "The marker mid-sentence.\n\nMixed case.\n\n\nAfter.\n"
    )


def test_release_notes_comments_only_by_owners_members_and_collaborators(
    monkeypatch, capsys
):
    comments = [
        comment("Owner. #releasenotes", "OWNER"),
        comment("Member. #releasenotes", "MEMBER"),
        comment("Collaborator. #releasenotes", "COLLABORATOR"),
        comment("Contributor. #releasenotes", "CONTRIBUTOR", login="outsider"),
        comment("Plain comment.", "NONE", login="bystander"),
    ]
    issues = [github_issue(5, labels=["bug", "priority: high"], comments=comments)]
    notes = generate_release_notes(monkeypatch, issues)
    assert explanation(notes, "Most important enhancements", 5) == (
        "Owner.\n\nMember.\n\nCollaborator.\n"
    )
    warnings = [line for line in capsys.readouterr().err.splitlines() if "#5" in line]
    assert len(warnings) == 1
    assert "outsider" in warnings[0]


def test_other_notable_changes_has_commented_issues_from_no_other_section(
    monkeypatch,
):
    comments = [comment("Worth a mention. #releasenotes")]
    issues = [
        github_issue(1, labels=["bug"], comments=comments),
        github_issue(2, labels=["bug", "acknowledge"], comments=comments),
        github_issue(3, labels=["bug"]),
    ]
    notes = generate_release_notes(monkeypatch, issues)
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


def test_issue_in_several_sections_repeats_its_release_notes_comments(monkeypatch):
    comments = [comment("Explained twice. #releasenotes")]
    labels = ["enhancement", "priority: high", "backwards incompatible"]
    notes = generate_release_notes(
        monkeypatch, [github_issue(4, labels=labels, comments=comments)]
    )
    for header in "Most important enhancements", "Backwards incompatible changes":
        assert explanation(notes, header, 4) == "Explained twice.\n"


def test_excluded_issue_with_release_notes_comment_warns(monkeypatch, capsys):
    comments = [comment("Should be here? #releasenotes")]
    issues = [
        github_issue(1, labels=["task"], comments=comments),
        github_issue(2, labels=["bug", "no notes"], comments=comments),
        github_issue(3, labels=["task"], comments=[comment("Plain.")]),
    ]
    notes = generate_release_notes(monkeypatch, issues)
    assert "Should be here?" not in notes
    assert "Other notable changes" not in notes
    warnings = capsys.readouterr().err
    assert "#1" in warnings
    assert "#2" in warnings
    assert "#3" not in warnings


def test_mentions_in_release_notes_comments_get_display_names(monkeypatch):
    text = (
        "Thanks @alice, @nobody, @nameless and @alice again.\n"
        "Not @org/team nor foo@example.com. #releasenotes"
    )
    issues = [
        github_issue(1, labels=["bug", "acknowledge"], comments=[comment(text)]),
        github_issue(2, labels=["bug", "acknowledge"], comments=[comment(text)]),
    ]
    lookups: list[str] = []
    notes = generate_release_notes(
        monkeypatch,
        issues,
        users={"alice": "Alice Smith", "nameless": ""},
        lookups=lookups,
    )
    assert explanation(notes, "Acknowledgements", 1) == (
        "Thanks Alice Smith (@alice), @nobody, @nameless and "
        "Alice Smith (@alice) again.\n"
        "Not @org/team nor foo@example.com.\n"
    )
    assert sorted(lookups) == ["alice", "nameless", "nobody"]


def test_mentions_outside_release_notes_comments_are_left_alone(monkeypatch):
    issue = github_issue(1, labels=["bug", "acknowledge"])
    issue.title = "Fix @alice's bug"
    notes = generate_release_notes(monkeypatch, [issue], users={"alice": "Alice"})
    assert "### Fix @alice's bug" in notes


def test_comment_with_only_the_marker_adds_no_text(monkeypatch):
    issues = [github_issue(1, labels=["bug"], comments=[comment("#releasenotes")])]
    notes = generate_release_notes(monkeypatch, issues)
    assert "Other notable changes" not in notes


def test_release_notes_comments_on_pull_requests_do_not_count(monkeypatch):
    pull_request = {"url": "https://api.github.com/repos/org/repo/pulls/1"}
    issues = [
        github_issue(
            1,
            labels=["bug"],
            comments=[comment("On a PR. #releasenotes")],
            pull_request=pull_request,
        )
    ]
    notes = generate_release_notes(monkeypatch, issues)
    assert "On a PR." not in notes


def test_marker_cannot_be_followed_by_word_character_hyphen_or_colon(monkeypatch):
    comments = [
        comment("Not #releasenotes-foo, #releasenotes_foo nor #releasenotesfoo."),
        comment("#releasenotes: Not a marker."),
        comment("`#release-notes:` Not a marker in backticks either."),
        comment("In backticks `#releasenotes` is the marker."),
        comment("`#releasenotes`"),
        comment("`#releasenotes`: Colon after backticks stays."),
    ]
    issues = [github_issue(1, labels=["bug", "priority: high"], comments=comments)]
    notes = generate_release_notes(monkeypatch, issues)
    assert explanation(notes, "Most important enhancements", 1) == (
        "In backticks is the marker.\n\n: Colon after backticks stays.\n"
    )


def test_marker_can_be_singular_and_separated_by_hyphen_or_underscore(monkeypatch):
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
    issues = [github_issue(1, labels=["bug", "priority: high"], comments=comments)]
    notes = generate_release_notes(monkeypatch, issues)
    assert explanation(notes, "Most important enhancements", 1) == (
        "Singular.\n\nHyphen.\n\nSingular hyphen.\n\nUnderscore.\n\n"
        "Singular underscore.\n\nMixed case.\n\nUpper case.\n"
    )


def test_space_separated_forms_are_not_markers(monkeypatch):
    comments = [
        comment("See the #release notes."),
        comment("# releasenotes"),
        comment("The marker. #releasenotes"),
    ]
    issues = [github_issue(1, labels=["bug", "priority: high"], comments=comments)]
    notes = generate_release_notes(monkeypatch, issues)
    assert explanation(notes, "Most important enhancements", 1) == "The marker.\n"
