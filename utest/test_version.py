import subprocess
import tomllib

import pytest
from invoke.exceptions import Exit

from rellu.version import Version


def test_version():
    for release in ("1.0", "10.9.2017"):
        for preview in (None, "a1", "b2", "rc3"):
            version = release + (preview or "")
            v = Version(version)
            assert v.version == version
            assert v.release == release
            assert v.milestone == "v" + release
            assert v.preview == preview
            assert v.dev is None
            v = Version(version + ".dev1")
            assert v.version == version + ".dev1"
            assert v.release == release
            assert v.milestone == "v" + release
            assert v.preview == preview
            assert v.dev == ".dev1"


def test_invalid_version():
    for invalid in ("invalid", "1", "1.x", "1.0beta1", "1.0b"):
        with pytest.raises(Exit):
            Version(invalid)


def test_to_dev():
    v = Version("1.0").to_dev()
    assert v.version == "1.0.1.dev1"
    assert v.release == "1.0.1"
    assert v.preview is None
    assert v.dev == ".dev1"
    v = Version("1.0a1").to_dev()
    assert v.version == "1.0a2.dev1"
    assert v.release == "1.0"
    assert v.preview == "a2"
    assert v.dev == ".dev1"
    v = Version("1.0a1.dev1").to_dev()
    assert v.version == "1.0a1.dev2"
    assert v.release == "1.0"
    assert v.preview == "a1"
    assert v.dev == ".dev2"


def test_is_included():
    for version, data in [
        (
            "1.0a1",
            [("alpha 1", True), ("alpha 2", False), ("beta 1", False), ("rc 2", False)],
        ),
        (
            "1.0a2",
            [("alpha 1", True), ("alpha 2", True), ("beta 1", False), ("rc 2", False)],
        ),
        (
            "1.0b2",
            [("alpha 1", True), ("alpha 2", True), ("beta 1", True), ("rc 2", False)],
        ),
        (
            "1.0rc2",
            [("alpha 1", True), ("alpha 2", True), ("beta 1", True), ("rc 2", True)],
        ),
        (
            "1.0",
            [("alpha 1", True), ("alpha 2", True), ("beta 1", True), ("rc 2", True)],
        ),
    ]:
        is_included = Version(version).is_included
        for preview, expected in data:
            assert is_included(IssueStub("v1.0", preview)) is expected
        assert is_included(IssueStub("v1.0", None)) is (version == "1.0")


class IssueStub:
    def __init__(self, milestone, preview):
        self.milestone = milestone
        self.preview = preview


PYPROJECT = """\
# Project metadata
[build-system]
requires = ["setuptools"]

[tool.ruff]
target-version = "py311"

[tool.decoy]
version = "0.0.1"

[project]
name = "example"
version = "1.2.0"  # keep in sync
description = "Example"

[tool.other]
version = "9.9"
"""


def write_pyproject(tmp_path, content=PYPROJECT):
    path = tmp_path / "pyproject.toml"
    path.write_text(content)
    return path


def test_read_version_from_pyproject(tmp_path):
    path = write_pyproject(tmp_path)
    assert Version(path=path).version == "1.2.0"
    assert Version.from_file(path).version == "1.2.0"


def test_init_py_path_works_unchanged(tmp_path):
    path = tmp_path / "__init__.py"
    path.write_text('"""Docs."""\n\n__version__ = "2.0"\n')
    v = Version("dev", path)
    assert v.version == "2.0.1.dev1"
    v.write()
    assert path.read_text() == '"""Docs."""\n\n__version__ = "2.0.1.dev1"\n'


def test_version_not_found_with_pattern_raises_exit(tmp_path):
    path = tmp_path / "__init__.py"
    path.write_text('"""No version here."""\n')
    with pytest.raises(Exit, match="Version not found"):
        Version(path=path)


@pytest.mark.parametrize("version", [None, "dev"])
def test_reading_version_without_path_raises_exit(version):
    with pytest.raises(Exit, match="Version must be given"):
        Version(version)


def test_writing_version_without_path_raises_exit():
    with pytest.raises(Exit, match="without a path"):
        Version("1.0").write()


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_write_to_pyproject_keeps_rest_of_file(tmp_path, newline):
    content = PYPROJECT.replace("description", "# Ä\ndescription")
    path = tmp_path / "pyproject.toml"
    path.write_bytes(content.replace("\n", newline).encode("UTF-8"))
    Version("1.3.0", path).write()
    expected = content.replace(
        'version = "1.2.0"  # keep in sync', 'version = "1.3.0"  # keep in sync'
    )
    assert path.read_bytes() == expected.replace("\n", newline).encode("UTF-8")
    assert 'target-version = "py311"' in expected


def test_single_quoted_version_in_pyproject(tmp_path):
    path = write_pyproject(tmp_path, "[project]\nname = 'x'\nversion = '1.0'\n")
    v = Version(path=path)
    assert v.version == "1.0"
    Version("1.1", path).write()
    assert path.read_text() == "[project]\nname = 'x'\nversion = '1.1'\n"


@pytest.mark.parametrize(
    "content",
    [
        '[project]\nname = "x"\ndynamic = ["version"]\n',
        '[project]\nname = "x"\n',
        '[tool.ruff]\ntarget-version = "py311"\n',
    ],
)
def test_pyproject_without_static_version_raises_exit(tmp_path, content):
    path = write_pyproject(tmp_path, content)
    with pytest.raises(Exit, match="(?i)pass the file .* as 'path'"):
        Version(path=path)
    with pytest.raises(Exit, match="(?i)pass the file .* as 'path'"):
        Version("dev", path)


def test_dev_bump_through_pyproject(tmp_path):
    path = write_pyproject(tmp_path)
    v = Version("dev", path)
    assert v.version == "1.2.1.dev1"
    v.write()
    assert Version(path=path).version == "1.2.1.dev1"
    assert '[tool.other]\nversion = "9.9"' in path.read_text()


def test_custom_pattern_with_pyproject_uses_regex_mode(tmp_path):
    path = write_pyproject(tmp_path)
    pattern = r'target-version = "py(.*)"'
    with pytest.raises(Exit, match="Invalid version '311'"):
        Version(path=path, pattern=pattern)
    v = Version("3.12", path, pattern)
    v.write()
    assert path.read_text() == PYPROJECT.replace("py311", "py3.12")


def test_non_string_version_in_pyproject_raises_exit(tmp_path):
    path = write_pyproject(tmp_path, "[project]\nversion = 1.0\n")
    with pytest.raises(Exit, match="must be a string"):
        Version(path=path)


@pytest.fixture
def pyproject(tmp_path):
    path = tmp_path / "pyproject.toml"
    path.write_text(
        '[project]\nname = "example"\nversion = "1.0"\nrequires-python = ">=3.11"\n'
    )
    return path


@pytest.fixture
def uv_lock(pyproject):
    subprocess.run(["uv", "lock"], cwd=pyproject.parent, check=True)
    return pyproject.parent / "uv.lock"


def locked_version(uv_lock):
    (package,) = tomllib.loads(uv_lock.read_text())["package"]
    return package["version"]


def test_write_updates_uv_lock(pyproject, uv_lock):
    assert locked_version(uv_lock) == "1.0"
    Version("1.1", pyproject).write()
    assert locked_version(uv_lock) == "1.1"


def test_write_does_not_need_uv_without_uv_lock(pyproject, monkeypatch):
    monkeypatch.setenv("PATH", "")
    Version("1.1", pyproject).write()
    assert Version(path=pyproject).version == "1.1"
    assert not (pyproject.parent / "uv.lock").exists()


def test_write_does_not_need_uv_when_version_is_not_in_pyproject(
    pyproject, uv_lock, monkeypatch
):
    monkeypatch.setenv("PATH", "")
    path = pyproject.parent / "__init__.py"
    path.write_text('__version__ = "1.0"\n')
    Version("1.1", path).write()
    assert Version(path=path).version == "1.1"


def test_write_fails_when_uv_lock_cannot_be_updated(pyproject, uv_lock, monkeypatch):
    monkeypatch.setenv("PATH", "")
    with pytest.raises(Exit, match="uv lock"):
        Version("1.1", pyproject).write()
    assert Version(path=pyproject).version == "1.1"
