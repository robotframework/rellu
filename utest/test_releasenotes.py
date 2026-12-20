import io

import pytest
from invoke.exceptions import Exit

from rellu import releasenotes, repo
from rellu.releasenotes import ReleaseNotesGenerator
from rellu.version import Version


def comment(body, author_association="MEMBER", login="someone"):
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
        self.lookups = []

    def __call__(self, query, variables, token, **kwargs):
        self.requests.append((query, dict(variables), token, kwargs))
        if query is releasenotes.MILESTONES_QUERY:
            nodes = [
                {"number": index + 1, "title": title}
                for index, title in enumerate(self.milestones)
                if variables["title"] in title
            ]
            return {"repository": {"milestones": self._page(nodes, variables)}}
        if query is releasenotes.ISSUES_QUERY:
            issues = self._page(self.issues, variables)
            issues["nodes"] = [
                {**issue, "comments": self._comments(issue, {"cursor": None})}
                for issue in issues["nodes"]
            ]
            return {"repository": {"milestone": {"issues": issues}}}
        if query is releasenotes.ISSUE_COMMENTS_QUERY:
            [issue] = [i for i in self.issues if i["number"] == variables["number"]]
            comments = self._comments(issue, variables)
            return {"repository": {"issue": {"comments": comments}}}
        if query is releasenotes.PULL_REQUESTS_QUERY:
            pull_requests = self._page(self.pull_requests, variables)
            return {"repository": {"milestone": {"pullRequests": pull_requests}}}
        assert "repositoryOwner" in query
        assert kwargs == {"allow_not_found": True}
        self.lookups.extend(variables.values())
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


def generate_release_notes(
    monkeypatch, issues=(), pull_requests=(), users=None, fake=None, **config
):
    fake = fake or FakeGraphQL(issues, pull_requests, users)
    monkeypatch.setattr(repo, "graphql", fake)
    output = io.StringIO()
    generator = ReleaseNotesGenerator("org/repo", "Title", "Intro", **config)
    generator.generate(Version("1.0"), file=output, token="token")
    return output.getvalue()


def table_row(notes, number):
    link = f"[#{number}](https://github.com/org/repo/issues/{number})"
    [row] = [line for line in notes.splitlines() if line.startswith(f"| {link} |")]
    return row.removeprefix(f"| {link} | ")


def priority_of(monkeypatch, issue, **config):
    notes = generate_release_notes(monkeypatch, [issue], **config)
    return table_row(notes, issue["number"]).split(" | ")[1]


def test_priority_from_priority_field(monkeypatch):
    issue = github_issue(fields=[("Priority", "High")])
    assert priority_of(monkeypatch, issue) == "high"


def test_urgent_priority_field_maps_to_critical(monkeypatch):
    issue = github_issue(fields=[("Priority", "Urgent")])
    assert priority_of(monkeypatch, issue) == "critical"


def test_priority_from_label_when_field_not_set(monkeypatch):
    issue = github_issue(labels=["priority: low"])
    assert priority_of(monkeypatch, issue) == "low"


def test_priority_field_wins_over_priority_label(monkeypatch):
    issue = github_issue(labels=["priority: low"], fields=[("Priority", "High")])
    assert priority_of(monkeypatch, issue) == "high"


def test_priority_not_set_without_field_or_label(monkeypatch):
    assert priority_of(monkeypatch, github_issue()) == "---"


def test_effort_field_is_ignored(monkeypatch):
    issue = github_issue(fields=[("Effort", "High")])
    assert priority_of(monkeypatch, issue) == "---"


def test_unknown_priority_option_warns_and_falls_back_to_label(monkeypatch, capsys):
    issue = github_issue(
        number=7, labels=["priority: low"], fields=[("Priority", "P0")]
    )
    assert priority_of(monkeypatch, issue) == "low"
    warning = capsys.readouterr().err
    assert "#7" in warning
    assert "P0" in warning


def test_unknown_priority_option_without_label_is_not_set(monkeypatch, capsys):
    issue = github_issue(fields=[("Priority", "P0")])
    assert priority_of(monkeypatch, issue) == "---"
    assert "label" not in capsys.readouterr().err


def test_unknown_priority_option_warns_only_once(monkeypatch, capsys):
    issue = github_issue(labels=["enhancement"], fields=[("Priority", "P0")])
    priority_of(monkeypatch, issue)
    assert capsys.readouterr().err.count("Warning") == 1


def test_priority_from_text_field(monkeypatch):
    issue = github_issue(labels=["priority: low"])
    issue["issueFieldValues"]["nodes"] = [
        {"value": "High", "field": {"name": "Priority"}}
    ]
    assert priority_of(monkeypatch, issue) == "high"


def test_other_field_types_fall_back_to_label(monkeypatch):
    issue = github_issue(labels=["priority: low"])
    # Fields of a type the query has no fragment for come back as empty objects.
    issue["issueFieldValues"]["nodes"] = [{}]
    assert priority_of(monkeypatch, issue) == "low"


def test_issue_type_wins_over_type_labels(monkeypatch):
    issue = github_issue(labels=["bug"], type="Feature")
    assert table_row(generate_release_notes(monkeypatch, [issue]), 1).startswith(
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


def test_release_notes_written_to_formatted_path(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(repo, "graphql", FakeGraphQL([github_issue()]))
    template = tmp_path / "notes-{version}.md"
    generator = ReleaseNotesGenerator("org/repo", "Title {version}", "Intro")
    generator.generate(Version("1.0"), file=template, token="token")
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
    fake = FakeGraphQL(issues, users={"alice": "Alice Smith", "nameless": ""})
    notes = generate_release_notes(monkeypatch, fake=fake)
    assert explanation(notes, "Acknowledgements", 1) == (
        "Thanks Alice Smith (@alice), @nobody, @nameless and "
        "Alice Smith (@alice) again.\n"
        "Not @org/team nor foo@example.com.\n"
    )
    assert sorted(fake.lookups) == ["alice", "nameless", "nobody"]


def test_mentions_outside_release_notes_comments_are_left_alone(monkeypatch):
    issue = github_issue(1, labels=["bug", "acknowledge"], title="Fix @alice's bug")
    fake = FakeGraphQL([issue], users={"alice": "Alice"})
    notes = generate_release_notes(monkeypatch, fake=fake)
    assert "### Fix @alice's bug" in notes
    assert fake.lookups == []


def test_comment_with_only_the_marker_adds_no_text(monkeypatch):
    issues = [github_issue(1, labels=["bug"], comments=[comment("#releasenotes")])]
    notes = generate_release_notes(monkeypatch, issues)
    assert "Other notable changes" not in notes


def test_pull_requests_are_listed_but_their_comments_do_not_count(monkeypatch):
    pull_request = github_pull_request(2, labels=["bug", "priority: high"])
    pull_request["comments"] = {"nodes": [comment("On a PR. #releasenotes")]}
    notes = generate_release_notes(
        monkeypatch, [github_issue(1, labels=["bug"])], [pull_request]
    )
    assert "On a PR." not in notes
    assert table_row(notes, 2) == "bug | high | Issue 2 |"
    assert "Altogether 2 issues." in notes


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


def test_issues_and_pull_requests_past_the_first_page_are_listed(monkeypatch):
    issues = [github_issue(number, labels=["bug"]) for number in range(1, 6)]
    pull_requests = [github_pull_request(number) for number in range(6, 9)]
    fake = FakeGraphQL(issues, pull_requests)
    fake.page_size = 2
    notes = generate_release_notes(monkeypatch, fake=fake)
    assert "Altogether 8 issues." in notes
    for number in range(1, 9):
        table_row(notes, number)
    for query in releasenotes.ISSUES_QUERY, releasenotes.PULL_REQUESTS_QUERY:
        cursors = [variables["cursor"] for variables in fake.queried(query)]
        assert cursors == (
            [None, "2", "4"] if query is releasenotes.ISSUES_QUERY else [None, "2"]
        )


def test_issues_are_fetched_from_the_milestone_with_the_exact_title(monkeypatch):
    fake = FakeGraphQL([github_issue()], milestones=["v1.0.1", "v1.0", "v1.0rc"])
    generate_release_notes(monkeypatch, fake=fake)
    [lookup] = fake.queried(releasenotes.MILESTONES_QUERY)
    assert lookup == {"owner": "org", "name": "repo", "title": "v1.0", "cursor": None}
    numbers = [
        variables["number"] for variables in fake.queried(releasenotes.ISSUES_QUERY)
    ]
    assert numbers == [2]


def test_milestone_past_the_first_page_is_found(monkeypatch):
    fake = FakeGraphQL(
        [github_issue()], milestones=[f"v1.0.{n}" for n in range(5)] + ["v1.0"]
    )
    fake.page_size = 2
    generate_release_notes(monkeypatch, fake=fake)
    numbers = [
        variables["number"] for variables in fake.queried(releasenotes.ISSUES_QUERY)
    ]
    assert numbers == [6]


def test_missing_milestone_ends_the_run(monkeypatch):
    fake = FakeGraphQL([github_issue()], milestones=["v1.0.1", "v2.0"])
    with pytest.raises(Exit) as error:
        generate_release_notes(monkeypatch, fake=fake)
    assert error.value.message == (
        "Milestone 'v1.0' not found from repository 'org/repo'."
    )
    assert fake.queried(releasenotes.ISSUES_QUERY) == []


def test_every_request_uses_the_token(monkeypatch):
    issue = github_issue(1, labels=["bug"], comments=[comment("@alice #releasenotes")])
    fake = FakeGraphQL([issue], users={"alice": "Alice"})
    generate_release_notes(monkeypatch, fake=fake)
    assert {token for _, _, token, _ in fake.requests} == {"token"}
    assert len(fake.requests) == 4


def test_mentioned_users_are_looked_up_in_one_request(monkeypatch):
    issues = [
        github_issue(1, labels=["bug"], comments=[comment("@alice #releasenotes")]),
        github_issue(
            2, labels=["bug"], comments=[comment("@Bob and @ALICE #releasenotes")]
        ),
    ]
    fake = FakeGraphQL(issues, users={"alice": "Alice", "Bob": "Bob Builder"})
    notes = generate_release_notes(monkeypatch, fake=fake)
    lookups = [
        variables
        for query, variables, _, _ in fake.requests
        if "repositoryOwner" in query
    ]
    assert lookups == [{"u0": "alice", "u1": "Bob"}]
    assert explanation(notes, "Other notable changes", 2) == (
        "Bob Builder (@Bob) and Alice (@ALICE)\n"
    )


def test_mentioned_user_not_found_stays_a_plain_mention(monkeypatch):
    issue = github_issue(
        1, labels=["bug"], comments=[comment("Thanks @ghost-user. #releasenotes")]
    )
    notes = generate_release_notes(monkeypatch, [issue], users={})
    assert explanation(notes, "Other notable changes", 1) == "Thanks @ghost-user.\n"


def test_mentioned_organization_gets_its_name(monkeypatch):
    issue = github_issue(
        1, labels=["bug"], comments=[comment("Sponsored by @acme. #releasenotes")]
    )
    notes = generate_release_notes(monkeypatch, [issue], users={"acme": "Acme Inc."})
    assert explanation(notes, "Other notable changes", 1) == (
        "Sponsored by Acme Inc. (@acme).\n"
    )


def test_comment_by_deleted_user_is_reported_as_ghost(monkeypatch, capsys):
    note = comment("Ghosted. #releasenotes", "NONE")
    note["author"] = None
    generate_release_notes(
        monkeypatch, [github_issue(1, labels=["bug"], comments=[note])]
    )
    assert "by 'ghost'" in capsys.readouterr().err


def test_release_notes_comment_after_first_100_comments_is_found(monkeypatch):
    comments = [comment(f"Chatter {index}.") for index in range(130)]
    comments.append(comment("Late but important. #releasenotes"))
    issues = [github_issue(1, labels=["bug"], comments=comments), github_issue(2)]
    fake = FakeGraphQL(issues)
    notes = generate_release_notes(monkeypatch, fake=fake)
    assert explanation(notes, "Other notable changes", 1) == "Late but important.\n"
    follow_ups = fake.queried(releasenotes.ISSUE_COMMENTS_QUERY)
    assert [(v["number"], v["cursor"]) for v in follow_ups] == [(1, "100")]


def test_issues_with_at_most_100_comments_cause_no_extra_request(monkeypatch):
    comments = [comment(f"Chatter {index}.") for index in range(100)]
    fake = FakeGraphQL([github_issue(1, labels=["bug"], comments=comments)])
    generate_release_notes(monkeypatch, fake=fake)
    assert fake.queried(releasenotes.ISSUE_COMMENTS_QUERY) == []
