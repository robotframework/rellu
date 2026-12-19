# 🛠️ rellu – Utilities to Ease Creating Releases

This project provides **tooling and templates** to ease the creation of releases on **GitHub** and their publication on **PyPI**. It is primarily designed for **Robot Framework** and the tools and libraries in its ecosystem, but can naturally be used by other projects as well.

To successfully adopt this project, you should be familiar with at least the **basics of Python packaging**.

## ✨ Main Features

The core features of `rellu` are organized into reusable utilities and generic `Invoke` tasks:

### 1. **Utilities (`rellu` module)**

These utilities can be used by custom `Invoke` tasks and are directly importable from the `rellu` module:

* **Setting the project version**, either in a Python source file or as a static `[project].version` in `pyproject.toml`, including automatically setting it to the next suitable **development version**. If the project has a `uv.lock` next to `pyproject.toml`, it is updated as well.
* **Setting common labels** in the issue tracker.
* **Generating release notes** based on issues in the tracker. This requires the project to use predefined labels.

### 2. **Generic `Invoke` Tasks (`rellu.tasks` module)**

* **Cleaning up** temporary files and directories.
* **`tasks.py`:** An example file implementing `Invoke` tasks using the aforementioned utilities. Other projects can use it as an **example or template**.
* **[`CONTRIBUTING.md`](https://github.com/robotframework/rellu/blob/main/CONTRIBUTING.md):** The **Releasing** section is the place for instructions on creating releases using the `Invoke` tasks defined in `tasks.py`, Git, and other tools.
* **`pyproject.toml`:** A file that follows general good practices and can also serve as a **template**.

## 🔗 Dependencies

`Rellu` is designed to be used **together with [`Invoke`](https://www.pyinvoke.org)**, which is also utilized internally. Its other runtime dependency is **[`PyGithub`](https://pygithub.readthedocs.io)**. Both are installed automatically with `rellu`.

### System Requirements:

* **Python:** `Rellu` itself works only with **Python 3.11+**. Projects that use it can, of course, also support older Python releases.
* **Operating System:** It is developed and tested on **Linux**, but ought to work just fine on **OSX**. Using it on **Windows** may work, but this is **neither tested nor officially supported**.



## ⚙️ Required Project Setup

To be able to **automatically generate release notes**, the project's issue tracker must be configured using these rules:

1.  **Milestones** must match project versions and use the format **`v1.2`** or **`v1.2.1`**.
2.  **Labels** must be configured using the provided utility.
3.  **Milestones and labels** must be used consistently:
    * Valid issues must have their **type** defined as a label: **`bug`**, **`enhancement`**, or **`task`**. Issues with the `task` type are **not** included in the release notes.
    * Issues should have their **priority** set using either the organization level **Priority** issue field or the appropriate **`priority:`** labels. If both are set, the field wins. Field options are mapped to rellu priorities by default as `Urgent` → `critical`, `High` → `high`, `Medium` → `medium` and `Low` → `low`. Use the `priority_mapping` argument of `ReleaseNotesGenerator` to map other options. It extends the default mapping and overrides it for options given in both, for example `priority_mapping={"P0": "critical"}`. Other issue fields, such as **Effort**, are ignored.
    * Issues belonging to a certain milestone should have that **milestone set**.
    * Issues included in certain preview releases should have a **matching label** set (e.g., **`a1`**, **`b2`**, **`rc3`**).

### Release notes comments

The release notes give each issue in the explained sections (*Most important enhancements*, *Backwards incompatible changes*, *Deprecated features*, *Acknowledgements* and *Other notable changes*) a level-3 heading. To write an explanation under the heading, add an issue comment that contains the **`#releasenotes`** marker:

```markdown
Thanks to @octocat for reporting the issue and fixing it in #43.

#releasenotes
```

* The marker can be anywhere in the comment, in any case and also in backticks. It can also be singular and have a `-` or `_` between the words, so `#releasenote`, `#release-notes` and `#release_note` work too. A letter, digit, `_`, `-` or `:` cannot follow it directly: `#releasenotes-foo` and `#releasenotes:` are not the marker, nor is `#release notes`, but `#releasenotes.` at the end of a sentence is. It is removed from the text, together with the surrounding whitespace and any line it leaves empty.
* Only comments on the issue itself by the repository's **owners, members and collaborators** count. A release notes comment by someone else is ignored with a warning.
* All release notes comments of an issue are included, oldest first. `@login` mentions in them become `First Last (@login)` when the user has a display name.
* An issue that has a release notes comment but belongs to no other explained section is listed under *Other notable changes*.
* Tasks and issues labelled `no notes` stay out of the release notes even with a release notes comment. rellu warns about them.

### GitHub token

rellu authenticates to GitHub with a personal access token. Give it with the `token` argument (`--token` in tasks) or set it in the `GITHUB_TOKEN` environment variable. An explicit argument always wins over an environment variable.

* The recommended token is a [fine-grained personal access token](https://github.com/settings/personal-access-tokens/new) limited to the project repository with the **Issues: read and write** permission. Write access is needed only for initializing labels. Read access covers milestones, issues and issue field values.
* Alternatively, use a [classic personal access token](https://github.com/settings/tokens/new) with the **`public_repo`** scope.

Initializing labels requires a token. Generating release notes works without one, but a token is **required** when the project uses issue fields, such as the **Priority** field, because anonymous requests cannot see issue field values. Without a token, rellu warns and uses priority labels only. A token is recommended anyway because anonymous requests are limited to 60 an hour, which fetching comments and user names can use up, and because anonymous requests do not see private organization membership, so release notes comments by private members would be ignored.

Username/password authentication is deprecated and will be removed in rellu 3.0. Until then, a given password (the `password` argument or the `GITHUB_PASSWORD` environment variable) is used as the token and the username is ignored. A token wins over a password given the same way.

## 🤝 Contributing

See [`CONTRIBUTING.md`](https://github.com/robotframework/rellu/blob/main/CONTRIBUTING.md) for how to set up a development environment and propose changes.
