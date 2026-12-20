import importlib
import tomllib
from importlib import metadata
from pathlib import Path

import pytest

import rellu


@pytest.fixture
def reload_rellu():
    yield lambda: importlib.reload(rellu)
    importlib.reload(rellu)


def test_version_matches_pyproject():
    pyproject = Path(__file__).parent.parent / "pyproject.toml"
    project = tomllib.loads(pyproject.read_text(encoding="UTF-8"))["project"]
    assert rellu.__version__ == project["version"]


def test_version_is_placeholder_when_not_installed(reload_rellu):
    def not_installed(name):
        raise metadata.PackageNotFoundError(name)

    with pytest.MonkeyPatch.context() as monkeypatch:
        monkeypatch.setattr(metadata, "version", not_installed)
        assert reload_rellu().__version__ == "0+unknown"


def test_public_interface():
    assert sorted(rellu.__all__) == [
        "ReleaseNotesGenerator",
        "Version",
        "initialize_labels",
    ]
    assert not hasattr(rellu, "Issue")
