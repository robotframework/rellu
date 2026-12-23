# rellu

Tooling for creating releases of GitHub projects and generating their release notes from the issue tracker.

## Issue metadata

**Issue field**:
A structured value defined at the GitHub organization level and attached to an issue, such as Priority or Effort.
_Avoid_: Field label, custom field

**Label**:
A free-form tag on an issue in a single repository.
_Avoid_: Field, tag

**Priority field**:
The organization-level issue field that holds an issue's priority as one of a set of options.
_Avoid_: Priority label

**Priority label**:
A label of the form `priority: <level>` that records an issue's priority without using issue fields.
_Avoid_: Priority field

**Priority**:
The issue's priority as rellu resolves it: critical, high, medium, low, or not set. It comes from the Priority field when that is set, and otherwise from a priority label.
_Avoid_: Prio

**No notes label**:
The label `no notes`. An issue with it is left out of the release notes, even when it has a release notes comment. Issues of type `task` are left out the same way. Other labels, such as `wont fix`, do not affect what goes into the release notes.
_Avoid_: Skip label, hidden label

**Effort field**:
The organization-level issue field that records how much work an issue takes. It plays no part in release notes.

## Release notes content

**Milestone**:
The GitHub milestone whose title is the version's milestone, such as `v3.2`. Its issues and pull requests are what the release notes list.

**Release notes marker**:
The hashtag `#releasenotes` written in an issue comment to mark that comment for the release notes. Its singular form and forms with `-` or `_` between the words, such as `#release-notes`, are accepted too. A letter, digit, `_`, `-` or `:` cannot follow it directly, so `#releasenotes-foo` and `#releasenotes:` are not the marker.
_Avoid_: Release notes tag, release notes label

**Release notes comment**:
An issue comment that contains the release notes marker. Its text, without the marker, is written into the release notes under the issue.
_Avoid_: Notes comment, marked comment

**Explained section**:
A release notes section that gives each of its issues a heading for an explanation: Most important enhancements, Backwards incompatible changes, Deprecated features and Acknowledgements. The full list of fixes and enhancements is not one.
_Avoid_: Special section, highlighted section

**Section label**:
A label that gives an issue its own explained section. In page order they are `backwards incompatible` (Backwards incompatible changes), `deprecation` (Deprecated features) and `acknowledge` (Acknowledgements).
_Avoid_: Special label, release notes label

**Label suffix**:
An issue's section labels, written in brackets after its summary in the full list of fixes and enhancements, such as `(Backwards incompatible, Acknowledge)`. Each label is written with its first letter capitalised, in the page order of the section labels. An issue with no section labels has no label suffix.
_Avoid_: Label tag, label info

**Most important enhancements**:
The explained section for critical and high priority issues, and for issues that have a release notes comment but belong to no other explained section.

**Display name**:
The name of a user or organization, written before a mention in a release notes comment as `Name (@login)`. A login with no name, or no account, stays a plain mention.
_Avoid_: Full name, real name
