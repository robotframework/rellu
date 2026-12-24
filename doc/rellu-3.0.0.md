# Rellu 3.0.0


Rellu provides utilities to ease creating releases.
Rellu 3.0.0 is a new release with support GraphQL and
switching from username/password to GitHub persona
access token.


All issues targeted for Rellu v3.0.0 can be found from the
[issue tracker](https://github.com/robotframework/rellu/issues?q=milestone%3Av3.0.0).

If you have `pip` installed, run:

```bash
pip install --upgrade rellu
```

to install the latest available release or use

```bash
pip install rellu==3.0.0
```

to install exactly this version. Alternatively you can download the source
distribution from [PyPI](https://pypi.python.org/pypi/rellu) and install it manually.

Rellu 3.0.0 was released on Thursday December 24, 2026.


## Most important enhancements

### Support `pyproject.toml` in `Version` ([#50](https://github.com/robotframework/rellu/issues/50))

`Version` can now read and write the version in `pyproject.toml`:

```python
Version(version, "pyproject.toml").write()
```

If your project has a `uv.lock` file, rellu also updates it. The version must be static.

### Add text from issue comments to release notes ([#60](https://github.com/robotframework/rellu/issues/60))

You can now write the release notes text in the issue. Add a comment that contains the `releasenotes` hashtag. rellu puts the text of the comment below the heading of the issue and removes the hashtag.

rellu uses only comments from owners, members and collaborators of the repository. The [README](https://github.com/robotframework/rellu#release-notes-comments) has an example.

### Generate release notes faster with the GitHub GraphQL API ([#83](https://github.com/robotframework/rellu/issues/83))

In rellu 2, the generation of release notes was slow. rellu sent one or more requests to GitHub for each issue, and waited for each answer. A large milestone could also use all the requests that GitHub permits in one hour without a token.

rellu now uses the GitHub GraphQL API. One request gets the data of many issues. For Robot Framework 3.2, the number of requests decreased from 116 to 4, and the time decreased from 79 seconds to 5 seconds.

GraphQL does not permit requests without a token. Thus, a token is now mandatory ([#89](https://github.com/robotframework/rellu/issues/89)).

rellu does not install PyGithub now. If your project uses PyGithub, add it to your dependencies.

### Support the Priority issue field ([#109](https://github.com/robotframework/rellu/issues/109))

rellu now reads the priority from the **Priority** issue field of your organization. If the field is not set, rellu uses the priority label.

If your field has other options than `Urgent`, `High`, `Medium` and `Low`, use the new `priority_mapping` argument:

```python
ReleaseNotesGenerator(..., priority_mapping={"P0": "critical"})
```

## Backwards incompatible changes

### Require Python 3.11 or newer ([#51](https://github.com/robotframework/rellu/issues/51))

rellu now works only with Python 3.11 or newer. If you must use an older Python version, use rellu 2.0.2.

### Require a GitHub token and remove username/password authentication ([#89](https://github.com/robotframework/rellu/issues/89))

rellu now must have a GitHub token. Use the `token` argument or the `GITHUB_TOKEN` environment variable. Username and password do not work, and you cannot use rellu without authentication.

If you copied `tasks.py` from rellu 2, change these calls:

```python
generator.generate(version, file=file, token=token)
initialize_labels(REPOSITORY, token=token)
```

The [README](https://github.com/robotframework/rellu#github-token) shows the permissions that the token must have.

### Remove `Issue` from the public API ([#100](https://github.com/robotframework/rellu/issues/100))

You cannot import `Issue` from `rellu`. The `tasks.py` file of rellu 2 has this import, but does not use it. If you copied the file, change the import:

```python
from rellu import ReleaseNotesGenerator, Version, initialize_labels
```

## Full list of fixes and enhancements

| ID | Type | Priority | Summary |
|---|---|---|---|
| [#50](https://github.com/robotframework/rellu/issues/50) | enhancement | high | Support `pyproject.toml` in `Version` |
| [#60](https://github.com/robotframework/rellu/issues/60) | enhancement | high | Add text from issue comments to release notes |
| [#83](https://github.com/robotframework/rellu/issues/83) | enhancement | high | Generate release notes faster with the GitHub GraphQL API |
| [#109](https://github.com/robotframework/rellu/issues/109) | enhancement | high | Support the Priority issue field |
| [#51](https://github.com/robotframework/rellu/issues/51) | enhancement | medium | Require Python 3.11 or newer (Backwards incompatible) |
| [#53](https://github.com/robotframework/rellu/issues/53) | enhancement | medium | Ship type hints |
| [#63](https://github.com/robotframework/rellu/issues/63) | enhancement | medium | Show section labels in the full list of issues |
| [#89](https://github.com/robotframework/rellu/issues/89) | enhancement | medium | Require a GitHub token and remove username/password authentication (Backwards incompatible) |
| [#100](https://github.com/robotframework/rellu/issues/100) | enhancement | medium | Remove `Issue` from the public API (Backwards incompatible) |

Altogether 9 issues. View on the [issue tracker](https://github.com/robotframework/rellu/issues?q=milestone%3Av3.0.0).
