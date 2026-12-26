---
name: release-notes-comment
description: Draft, post and verify the release notes comment of an issue whose pull request is merged.
argument-hint: "[issue or pull request number]"
disable-model-invocation: true
---

Explain a merged change in a **release notes comment** on each issue it fixes. The argument is an issue or a pull request in robotframework/rellu. Without one, use the pull request of the current branch.

## Steps

1. **Read the change.** Find the merged pull request and the issues it fixes, and read the diff and each issue with its comments. Done when the pull request is confirmed merged and every fixed issue is listed.

2. **Check each issue.** It needs an open milestone, and critical or high Priority or a section label. Read the Priority field too: `gh issue view` shows only labels. A comment on an issue without these is either left out of the release notes or makes rellu warn. Ask the maintainer to fix the issue or skip it. Done when every issue is ready or skipped.

3. **Draft.** Write the comment by the rules in [The text](#the-text). Show it in a fenced block, with questions about anything the diff and the issue leave open. Done when the maintainer approves the exact text.

4. **Post** the approved text with `gh issue comment <number> --repo robotframework/rellu --body-file <file>`. If the issue already has a release notes comment, ask whether to edit that one, because rellu includes them all.

5. **Verify.** Print the release notes of the milestone's version, written exactly as in the milestone title (`v3.1.0` is `3.1.0`, `v3.1` is `3.1`):

   ```bash
   GITHUB_TOKEN=$(gh auth token) uv run invoke release-notes --version <version>
   ```

   Done when the comment reads correctly under the heading of its issue and rellu prints no warning about the issue. Report the link to the comment.

## The text

- **Ready to publish.** It goes into the release notes unedited, under the issue title as its heading.
- **For users of rellu.** Say what changed, how rellu worked before, and what the user must do, if anything. Include the exact output or a usage example when the change has one.
- **ASD-STE100 Simplified Technical English**, with the terms of `GLOSSARY.md`.
- **Only the change.** Leave out credits.
- **The marker `#releasenotes` alone on the last line**, and nowhere else. rellu removes every marker, also in code, so call it the "release notes marker" in the text.
- **Example issue numbers in code**, because rellu links every other `#123`.
