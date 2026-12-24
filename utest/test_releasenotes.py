import datetime
import io
import locale
import re

import pytest
from approvaltests import verify
from invoke.exceptions import Exit

from rellu import milestone
from rellu.releasenotes import ReleaseNotesGenerator
from rellu.version import Version
from utest.helpers import FakeDisplayNames, comment, issue_data, listed_issue

DATE = datetime.date(2026, 12, 20)


def render(
    *issues, version="1.0", title="Notes {version}", intro="Intro", date=DATE, **config
):
    generator = ReleaseNotesGenerator("org/repo", title, intro, **config)
    return generator._render(list(issues), Version(version), date)


def section(notes, header):
    return notes.split(f"## {header}\n")[1].split("\n## ")[0]


def link(number):
    return f"[#{number}](https://github.com/org/repo/issues/{number})"


def test_release_notes_of_a_release():
    issues = [
        listed_issue(
            1,
            "bug",
            "critical",
            release_notes_comments=["Fixes a crash in #7.\n\nThanks @alice!"],
        ),
        listed_issue(2, "enhancement", "high", labels=["backwards incompatible"]),
        listed_issue(3, "enhancement", "medium", labels=["deprecation"]),
        listed_issue(
            4,
            "enhancement",
            "low",
            labels=["acknowledge"],
            release_notes_comments=["Thanks Alice Smith (@alice) for the idea."],
        ),
        listed_issue(5, "bug", "low", release_notes_comments=["Worth a mention."]),
        listed_issue(6, "bug", summary="Plain fix"),
    ]
    verify(
        render(
            *issues,
            intro="Rellu {version} was released on {date}.",
            default_targets=["[Robot Framework]: https://robotframework.org"],
        )
    )


def test_release_notes_of_a_preview_release():
    issues = [
        listed_issue(1, "enhancement", "high", labels=["alpha 1"]),
        listed_issue(2, "bug", "medium", labels=["beta 1"]),
        listed_issue(
            3, "bug", labels=["beta 1"], release_notes_comments=["Explained."]
        ),
    ]
    verify(render(*issues, version="1.0b1"))


def test_intro_gets_version_and_date_without_zero_padding():
    notes = render(
        title="T", intro="{version} on {date}.", date=datetime.date(2026, 12, 6)
    )
    assert notes.startswith("# T\n\n1.0 on Sunday December 6, 2026.\n\n")


def test_explained_section_gives_each_issue_a_heading():
    notes = render(
        listed_issue(2, priority="critical"), listed_issue(1, priority="high")
    )
    assert section(notes, "Most important enhancements") == (
        "\n**EXPLAIN** or remove these.\n\n"
        f"### Issue 2 ({link(2)})\n\n"
        f"### Issue 1 ({link(1)})\n"
    )


def test_most_important_enhancements_are_critical_and_high_priority():
    priorities = ["critical", "high", "medium", "low", "---"]
    notes = render(*(listed_issue(n, priority=p) for n, p in enumerate(priorities, 1)))
    highlights = section(notes, "Most important enhancements")
    assert [n for n in range(1, 6) if f"### Issue {n} " in highlights] == [1, 2]


def test_release_notes_comments_are_written_under_the_issue_heading():
    notes = render(
        listed_issue(
            1, priority="high", release_notes_comments=["First.\n\n- A\n- B", "Second."]
        )
    )
    assert section(notes, "Most important enhancements") == (
        "\n**EXPLAIN** or remove these.\n\n"
        f"### Issue 1 ({link(1)})\n\n"
        "First.\n\n- A\n- B\n\nSecond.\n"
    )


def test_most_important_enhancements_has_issues_with_release_notes_comments_in_no_other_section():
    notes = render(
        listed_issue(1, release_notes_comments=["Worth a mention."]),
        listed_issue(2, priority="high"),
        listed_issue(3, labels=["acknowledge"], release_notes_comments=["Thanks."]),
        listed_issue(4),
        listed_issue(5, release_notes_comments=["Also worth it."]),
    )
    highlights = section(notes, "Most important enhancements")
    assert [n for n in range(1, 6) if f"### Issue {n} " in highlights] == [1, 2, 5]


def test_issue_in_several_sections_repeats_its_release_notes_comments():
    labels = ["backwards incompatible"]
    notes = render(
        listed_issue(
            4, priority="high", labels=labels, release_notes_comments=["Twice."]
        )
    )
    for header in "Most important enhancements", "Backwards incompatible changes":
        assert section(notes, header).endswith(f"### Issue 4 ({link(4)})\n\nTwice.\n")


def test_issue_table_lists_every_issue():
    notes = render(listed_issue(1, "bug", "high"))
    assert section(notes, "Full list of fixes and enhancements") == (
        "\n| ID | Type | Priority | Summary |\n"
        "|---|---|---|---|\n"
        f"| {link(1)} | bug | high | Issue 1 |\n"
        "\n"
        "Altogether 1 issue. View on the [issue tracker]"
        "(https://github.com/org/repo/issues?q=milestone%3Av1.0).\n"
        "\n"
    )
    assert "Altogether 2 issues." in render(listed_issue(1), listed_issue(2))


def test_issue_table_shows_label_suffix_in_page_order():
    labels = [
        "acknowledge",
        "good first issue",
        "deprecation",
        "backwards incompatible",
    ]
    notes = render(listed_issue(1, "bug", "low", labels=labels))
    assert (
        f"| {link(1)} | bug | low | "
        "Issue 1 (Backwards incompatible, Deprecation, Acknowledge) |\n"
    ) in section(notes, "Full list of fixes and enhancements")


def test_preview_release_shows_when_each_issue_was_added():
    issue = listed_issue(1, priority="high", labels=["beta 1"])
    preview = render(issue, version="1.0b1")
    assert f"### Issue 1 ({link(1)}, beta 1)\n" in preview
    assert f"| {link(1)} | bug | high | Issue 1 | beta 1 |\n" in preview
    final = render(issue)
    assert f"### Issue 1 ({link(1)})\n" in final
    assert f"| {link(1)} | bug | high | Issue 1 |\n" in final


def test_issue_references_are_linked_everywhere():
    notes = render(
        listed_issue(1, summary="Fix #2", release_notes_comments=["See #3."]),
        title="Notes for #4",
        intro="Follows #5.",
        default_targets=["Target #6"],
    )
    for number in range(1, 7):
        assert link(number) in notes
    assert re.findall(r"(?<!\[)#\d", notes) == []


def test_default_targets_end_the_release_notes():
    notes = render(default_targets=["[a]: https://a", "[b]: https://b"])
    assert notes.endswith(").\n\n[a]: https://a\n[b]: https://b\n")


class FakeMilestone(FakeDisplayNames):
    """Stands in for reading the milestone and display names from GitHub."""

    def __init__(self, issues=(), users=None):
        super().__init__(users)
        self.issues = list(issues)
        self.reads = []

    def read_milestone(self, repository, title, token):
        self.reads.append((repository, title, token))
        return list(self.issues)

    def display_names(self, logins, token):
        return self(logins, token)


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


def test_release_notes_are_written_to_the_stream(fake_milestone):
    notes = generate_release_notes(fake_milestone, [issue_data(labels=["bug"])])
    assert notes.startswith("# Title\n\nIntro\n\n")
    assert f"| {link(1)} | bug | --- | Issue 1 |\n" in notes


def test_release_notes_written_to_formatted_path(fake_milestone, tmp_path, capsys):
    fake_milestone.issues.append(issue_data())
    template = tmp_path / "notes-{version}.md"
    generator = ReleaseNotesGenerator("org/repo", "Title {version}", "Intro")
    generator.generate(Version("1.0"), file=template, token="token")
    path = tmp_path / "notes-1.0.md"
    assert path.read_text().startswith("# Title 1.0\n")
    assert capsys.readouterr().out == f"{path}\n"


@pytest.fixture
def ascii_locale():
    original = locale.setlocale(locale.LC_CTYPE)
    locale.setlocale(locale.LC_CTYPE, "C")
    yield
    locale.setlocale(locale.LC_CTYPE, original)


def test_release_notes_file_is_utf8_in_any_locale(
    fake_milestone, tmp_path, ascii_locale
):
    fake_milestone.issues.append(issue_data(title="Käyttö"))
    path = tmp_path / "notes.md"
    generator = ReleaseNotesGenerator("org/repo", "Title", "Intro")
    generator.generate(Version("1.0"), file=path, token="token")
    assert "Käyttö" in path.read_text(encoding="UTF-8")


def test_rendering_failure_leaves_existing_file_untouched(fake_milestone, tmp_path):
    fake_milestone.issues.append(issue_data())
    path = tmp_path / "notes.md"
    path.write_text("Edited release notes.")
    generator = ReleaseNotesGenerator("org/repo", "Title", "Intro with a stray {")
    with pytest.raises(ValueError):
        generator.generate(Version("1.0"), file=path, token="token")
    assert path.read_text() == "Edited release notes."


def test_development_version_has_no_release_notes(fake_milestone):
    generator = ReleaseNotesGenerator("org/repo", "Title", "Intro")
    with pytest.raises(Exit) as error:
        generator.generate(Version("1.0.dev1"), file=io.StringIO(), token="token")
    assert error.value.message == (
        "Cannot create release notes for development version '1.0.dev1'."
    )
    assert fake_milestone.reads == []


def test_milestone_of_the_version_is_read_with_the_token(fake_milestone):
    issue = issue_data(1, labels=["bug"], comments=[comment("@alice #releasenotes")])
    generate_release_notes(fake_milestone, [issue], users={"alice": "Alice"})
    assert fake_milestone.reads == [("org/repo", "v1.0", "token")]
    assert fake_milestone.lookups == [(["alice"], "token")]


def test_priority_mapping_to_unknown_priority_is_rejected():
    with pytest.raises(Exit):
        ReleaseNotesGenerator("o/r", "T", "I", priority_mapping={"p0": "urgent"})


def test_issue_listed_only_for_its_release_notes_comment_warns(fake_milestone, capsys):
    note = [comment("Worth a mention. #releasenotes")]
    notes = generate_release_notes(
        fake_milestone,
        [
            issue_data(1, priority="Medium", comments=note),
            issue_data(2, comments=note),
            issue_data(3, priority="Urgent", comments=note),
            issue_data(4, priority="High", comments=note),
            issue_data(5, labels=["backwards incompatible"], comments=note),
            issue_data(6, labels=["deprecation"], comments=note),
            issue_data(7, labels=["acknowledge"], comments=note),
            issue_data(8, comments=[comment("Plain.")]),
        ],
    )
    highlights = section(notes, "Most important enhancements")
    assert [n for n in range(1, 9) if f"### Issue {n} " in highlights] == [1, 2, 3, 4]
    assert capsys.readouterr().err.splitlines() == [
        f"Warning: Issue #{number} has a release notes comment, but its priority "
        f"is not critical or high and it has no label of an explained section."
        for number in (1, 2)
    ]


def test_custom_priority_mapping_and_type_order_are_used(fake_milestone):
    issues = [
        issue_data(1, labels=["bug"], priority="P0"),
        issue_data(2, labels=["enhancement"], priority="P0"),
    ]
    notes = generate_release_notes(
        fake_milestone,
        issues,
        priority_mapping={"P0": "critical"},
        type_order=["enhancement", "bug"],
    )
    rows = [line for line in notes.splitlines() if line.startswith("| [#")]
    assert rows == [
        f"| {link(2)} | enhancement | critical | Issue 2 |",
        f"| {link(1)} | bug | critical | Issue 1 |",
    ]
