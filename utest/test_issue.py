import pytest
from invoke.exceptions import Exit

from rellu import milestone
from rellu.issue import Issue, IssueSettings, release_notes_issues
from rellu.milestone import Comment, IssueData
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


class FakeDisplayNames:
    """Stands in for looking up display names from GitHub."""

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

    def logins(self):
        return [login for logins, _ in self.lookups for login in logins]


@pytest.fixture
def display_names(monkeypatch):
    fake = FakeDisplayNames()
    monkeypatch.setattr(milestone, "display_names", fake)
    return fake


def issues(*data, version="1.0", **settings):
    return release_notes_issues(
        data, Version(version), IssueSettings("org/repo", **settings), "token"
    )


def test_issue_is_built_with_resolved_release_notes_comments(display_names):
    display_names.users = {"alice": "Alice Smith"}
    data = issue_data(
        7,
        labels=["bug", "priority: high"],
        comments=[comment("Plain."), comment("Thanks @alice. #releasenotes")],
    )
    assert issues(data) == [
        Issue(
            number=7,
            summary="Issue 7",
            milestone="v1.0",
            labels=("bug", "priority: high"),
            type="bug",
            priority="high",
            url="https://github.com/org/repo/issues/7",
            release_notes_comments=("Thanks Alice Smith (@alice).",),
        )
    ]


def one(*data, **settings):
    [issue] = issues(*data, **settings)
    return issue


def comments_of(*comments, labels=("bug",)):
    return one(issue_data(labels=labels, comments=comments)).release_notes_comments


def test_priority_from_priority_field(display_names):
    assert one(issue_data(priority="High")).priority == "high"


def test_urgent_priority_field_maps_to_critical(display_names):
    assert one(issue_data(priority="Urgent")).priority == "critical"


def test_priority_from_label_when_field_not_set(display_names):
    assert one(issue_data(labels=["priority: low"])).priority == "low"


def test_priority_field_wins_over_priority_label(display_names):
    data = issue_data(labels=["priority: low"], priority="High")
    assert one(data).priority == "high"


def test_priority_not_set_without_field_or_label(display_names):
    assert one(issue_data()).priority == "---"


def test_unknown_priority_option_warns_and_falls_back_to_label(display_names, capsys):
    data = issue_data(number=7, labels=["priority: low"], priority="P0")
    assert one(data).priority == "low"
    assert capsys.readouterr().err == (
        "Warning: Issue #7 has unknown Priority field value 'P0'.\n"
    )


def test_unknown_priority_option_without_label_is_not_set(display_names, capsys):
    assert one(issue_data(priority="P0")).priority == "---"
    assert capsys.readouterr().err.count("Warning") == 1


def test_custom_priority_mapping_extends_default_mapping(display_names):
    mapping = {"P0": "critical"}
    custom, default = issues(
        issue_data(1, priority="p0"),
        issue_data(2, priority="High"),
        priority_mapping=mapping,
    )
    assert (custom.priority, default.priority) == ("critical", "high")


def test_priority_mapping_to_unknown_priority_ends_the_run():
    with pytest.raises(Exit) as error:
        IssueSettings("o/r", priority_mapping={"p0": "urgent"})
    assert error.value.message == (
        "Priority field option 'p0' mapped to unknown priority 'urgent'. "
        "Valid priorities are: critical, high, medium, low."
    )


def test_issue_type_wins_over_type_labels(display_names):
    assert one(issue_data(labels=["bug"], type="Feature")).type == "feature"


def test_type_from_label_when_issue_type_not_set(display_names):
    assert one(issue_data(labels=["help wanted", "enhancement"])).type == (
        "enhancement"
    )
    assert one(issue_data(2)).type == "---"


def test_issues_are_sorted_by_priority_then_type_then_id(display_names):
    sorted_issues = issues(
        issue_data(1, labels=["enhancement"]),
        issue_data(2, labels=["bug", "priority: low"]),
        issue_data(3, labels=["enhancement", "priority: high"]),
        issue_data(4, labels=["bug"]),
        issue_data(5, labels=["bug", "priority: high"]),
    )
    assert [issue.number for issue in sorted_issues] == [5, 3, 2, 4, 1]


def test_custom_type_order(display_names):
    sorted_issues = issues(
        issue_data(1, labels=["bug"]),
        issue_data(2, labels=["enhancement"]),
        type_order=("enhancement", "bug"),
    )
    assert [issue.number for issue in sorted_issues] == [2, 1]


def test_type_missing_from_custom_type_order_is_an_error(display_names):
    with pytest.raises(ValueError, match="Issue type 'bug' not found"):
        issues(issue_data(1, labels=["bug"]), type_order=("enhancement",))


def test_title_backticks_after_backslash_are_escaped(display_names):
    assert one(issue_data(title="Fix `\\`` escaping")).summary == (
        "Fix `\\\N{ZERO WIDTH SPACE}`` escaping"
    )


def test_tasks_and_no_notes_issues_are_left_out(display_names):
    kept = issues(
        issue_data(1, labels=["task"]),
        issue_data(2, labels=["bug", "no notes"]),
        issue_data(3, type="Task"),
        issue_data(4, labels=["bug", "wont fix"]),
    )
    assert [issue.number for issue in kept] == [4]


def test_preview_release_has_only_issues_of_that_preview_or_earlier(display_names):
    kept = issues(
        issue_data(1, labels=["bug", "alpha 1"]),
        issue_data(2, labels=["bug", "beta 1"]),
        issue_data(3, labels=["bug", "beta 2"]),
        issue_data(4, labels=["bug"]),
        version="1.0b1",
    )
    assert [(issue.number, issue.preview) for issue in kept] == [
        (1, "alpha 1"),
        (2, "beta 1"),
    ]


def test_excluded_issue_with_release_notes_comment_warns(display_names, capsys):
    note = [comment("Should be here? #releasenotes")]
    kept = issues(
        issue_data(1, labels=["task", "alpha 1"], comments=note),
        issue_data(2, labels=["bug", "no notes", "alpha 1"], comments=note),
        issue_data(3, labels=["task", "alpha 1"], comments=[comment("Plain.")]),
        # Not in this preview, so not excluded by the task or no notes rule.
        issue_data(4, labels=["task", "beta 1"], comments=note),
        version="1.0a1",
    )
    assert kept == []
    assert capsys.readouterr().err.splitlines() == [
        f"Warning: Issue #{number} has a release notes comment, but the issue "
        f"is excluded from the release notes because it is a task or has the "
        f"'no notes' label."
        for number in (1, 2)
    ]


def test_release_notes_comments_keep_their_order_without_the_marker(display_names):
    assert comments_of(
        comment("Not for the notes."),
        comment("Thanks to everyone.\n\n- First\n- Second\n\n#releasenotes"),
        comment("Second. #releasenotes"),
    ) == ("Thanks to everyone.\n\n- First\n- Second", "Second.")


def test_marker_is_found_anywhere_in_any_case_and_removed(display_names):
    assert comments_of(
        comment("The #releasenotes marker mid-sentence."),
        comment("Mixed case.\n\n  #ReleaseNotes  \n\nAfter. #releasenotes"),
        comment("Not a #releasenotesfoo marker, nor foo#releasenotes."),
    ) == ("The marker mid-sentence.", "Mixed case.\n\n\nAfter.")


def test_comment_with_only_the_marker_adds_no_text(display_names):
    assert comments_of(comment("#releasenotes")) == ()


def test_marker_cannot_be_followed_by_word_character_hyphen_or_colon(
    display_names,
):
    assert comments_of(
        comment("Not #releasenotes-foo, #releasenotes_foo nor #releasenotesfoo."),
        comment("#releasenotes: Not a marker."),
        comment("`#release-notes:` Not a marker in backticks either."),
        comment("In backticks `#releasenotes` is the marker."),
        comment("`#releasenotes`"),
        comment("`#releasenotes`: Colon after backticks stays."),
    ) == ("In backticks is the marker.", ": Colon after backticks stays.")


def test_marker_can_be_singular_and_separated_by_hyphen_or_underscore(
    display_names,
):
    assert comments_of(
        comment("Singular. #releasenote"),
        comment("Hyphen. #release-notes"),
        comment("Singular hyphen. #release-note"),
        comment("Underscore. #release_notes"),
        comment("Singular underscore. #release_note"),
        comment("Mixed case. #Release-Note"),
        comment("Upper case. #RELEASE_NOTES"),
        comment("Not #release-notes-foo, #releasenote_foo nor #release-notesfoo."),
    ) == (
        "Singular.",
        "Hyphen.",
        "Singular hyphen.",
        "Underscore.",
        "Singular underscore.",
        "Mixed case.",
        "Upper case.",
    )


def test_space_separated_forms_are_not_markers(display_names):
    assert comments_of(
        comment("See the #release notes."),
        comment("# releasenotes"),
        comment("The marker. #releasenotes"),
    ) == ("The marker.",)


def test_release_notes_comments_only_by_owners_members_and_collaborators(
    display_names, capsys
):
    data = issue_data(
        5,
        labels=["bug"],
        comments=[
            comment("Owner. #releasenotes", "OWNER"),
            comment("Member. #releasenotes", "MEMBER"),
            comment("Collaborator. #releasenotes", "COLLABORATOR"),
            comment("Contributor. #releasenotes", "CONTRIBUTOR", login="outsider"),
            comment("Ghosted. #releasenotes", "NONE", login="ghost"),
            comment("Plain comment.", "NONE", login="bystander"),
        ],
    )
    assert one(data).release_notes_comments == ("Owner.", "Member.", "Collaborator.")
    assert capsys.readouterr().err.splitlines() == [
        f"Warning: Issue #5 has a release notes comment by '{login}', who is not "
        f"an owner, member or collaborator of the repository. It is ignored."
        for login in ("outsider", "ghost")
    ]


def test_mentions_in_release_notes_comments_get_display_names(display_names):
    display_names.users = {"alice": "Alice Smith", "nameless": None}
    text = (
        "Thanks @alice, @nobody, @nameless and @alice again.\n"
        "Not @org/team nor foo@example.com. #releasenotes"
    )
    assert comments_of(comment(text)) == (
        (
            "Thanks Alice Smith (@alice), @nobody, @nameless and "
            "Alice Smith (@alice) again.\n"
            "Not @org/team nor foo@example.com."
        ),
    )


def test_display_names_of_all_issues_are_looked_up_in_one_request(display_names):
    display_names.users = {"alice": "Alice", "Bob": "Bob Builder"}
    first, second = issues(
        issue_data(1, labels=["bug"], comments=[comment("@alice #releasenotes")]),
        issue_data(
            2, labels=["bug"], comments=[comment("@Bob and @ALICE #releasenotes")]
        ),
    )
    assert first.release_notes_comments == ("Alice (@alice)",)
    assert second.release_notes_comments == ("Bob Builder (@Bob) and Alice (@ALICE)",)
    assert display_names.lookups == [(["alice", "Bob", "ALICE"], "token")]


def test_mentions_outside_release_notes_comments_are_not_looked_up(display_names):
    data = issue_data(
        1,
        labels=["bug"],
        title="Fix @alice's bug",
        comments=[comment("Thanks @bob."), comment("Done. #releasenotes")],
    )
    assert one(data).summary == "Fix @alice's bug"
    assert display_names.logins() == []


def test_comments_of_left_out_issues_are_not_looked_up(display_names):
    note = [comment("Thanks @alice. #releasenotes")]
    issues(issue_data(1, labels=["task"], comments=note))
    assert display_names.logins() == []
