import pytest

from rellu.markdown import link_issues, table


def test_table_has_headers_and_rows():
    assert table(["ID", "Summary"], [["1", "First"], ["2", "Second"]]) == (
        "| ID | Summary |\n|---|---|\n| 1 | First |\n| 2 | Second |\n"
    )


def test_pipes_in_table_cells_are_escaped_once():
    # GitHub needs the escape in code too, and reads `\|` as already escaped.
    [row] = table(["A", "B"], [["a | b", r"`c|d` \| e"]]).splitlines()[2:]
    assert row == r"| a \| b | `c\|d` \| e |"


def link(number):
    return f"[#{number}](https://github.com/org/repo/issues/{number})"


@pytest.mark.parametrize(
    "text",
    [
        "{1}",
        "Fixed in {1}, {2} and ({3}).",
        "{1}/{2}",
        "**{1}** and [{2}]",
        "# Notes for {1}\n\n### Title ({2}, beta 1)\n",
        "| {1} | bug | Fix {2} |",
        # A backtick without a pair does not start code.
        "| {1} | Stray ` here |\n| {2} | Another ` here |",
        "Two `` and one ` do not pair: {1}",
        "After `code` {1} and [link](https://x.org) {2} and https://x.org {3}",
        "```\ncode\n```\n{1}\n~~~\ncode\n~~~\n{2}",
        "``` is not closed\n{1}",
        "```code``` on one line\n{1}\n```\ncode\n```\n{2}",
        "Not a link definition [{1}]: {2}",
        "- ```css\n  code\n  ```\n\n{1}\n\n```\ncode\n```\n\n{2}",
        "_{1}_ and __{2}__",
        "[Windows][{1}] crash",
        r"Escaped \` backtick {1} and \` another",
    ],
)
def test_issue_references_are_linked(text):
    plain = text.format(None, "#1", "#2", "#3")
    linked = text.format(None, link(1), link(2), link(3))
    assert link_issues(plain, "org/repo") == linked


@pytest.mark.parametrize(
    "text",
    [
        "[#12](https://github.com/org/repo/issues/12)",
        "[Fix [the] #12 bug](https://x.org/a_(b)#5)",
        "![Screenshot #1](https://x.org/1.png)",
        "[#12][ref] and\n[#13]: https://x.org",
        "https://github.com/org/repo/pull/7#1",
        "<https://x.org/#1>",
        '<a href="https://x.org/#1">x</a>',
        "`#1`",
        "``a ` #1``",
        "```css\ncolor: #123456;\n```",
        "- Item\n\n  ~~~~\n  ~~~\n  #1\n  ~~~~",
        "> ```\n> #1\n> ```",
        "- ```\n  #1\n  ```",
        "1. ```\n   #1\n   ```",
        "www.x.org/#1",
        '<a href="https://x.org">#1</a>',
        "<code>#1</code> and <pre>#1</pre>",
        "other/repo#5",
        "word#5",
        "#12ab34",
        "#12_ab",
        "&#39;",
        r"\#5",
    ],
)
def test_text_that_is_not_an_issue_reference_is_kept(text):
    assert link_issues(text, "org/repo") == text
