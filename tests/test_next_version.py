"""Tests for the calculation of the release version."""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "scripts" / "next_version.py"
_SPEC = importlib.util.spec_from_file_location("next_version", SCRIPT)
assert _SPEC is not None
assert _SPEC.loader is not None
next_version = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(next_version)


@pytest.mark.parametrize(
    ("messages", "level"),
    [
        ([], next_version.NONE),
        (["ci: a", "docs: b", "chore(deps): c", "test: d"], next_version.NONE),
        (["docs: a", "fix(parser): b"], next_version.PATCH),
        (["refactor: a"], next_version.PATCH),
        (["feat: a", "fix: b"], next_version.MINOR),
        (["fix: b", "feat(client)!: a"], next_version.MAJOR),
        (["fix: a\n\nBREAKING CHANGE: b"], next_version.MAJOR),
        # Only the subject and the footer count, not the squashed subjects.
        (["ci: a\n\n* feat!: b\n* mentions a BREAKING CHANGE: c"], next_version.NONE),
        (["feature: a", "Fix something"], next_version.NONE),
    ],
)
def test_change_level(messages: list[str], level: int) -> None:
    """The most important change wins."""
    assert next_version.change_level(messages) == level


@pytest.mark.parametrize(
    ("version", "level", "expected"),
    [
        ((0, 1, 2), next_version.PATCH, (0, 1, 3)),
        ((0, 1, 2), next_version.MINOR, (0, 2, 0)),
        ((0, 1, 2), next_version.MAJOR, (0, 2, 0)),
        ((1, 2, 3), next_version.PATCH, (1, 2, 4)),
        ((1, 2, 3), next_version.MINOR, (1, 3, 0)),
        ((1, 2, 3), next_version.MAJOR, (2, 0, 0)),
    ],
)
def test_raise_version(
    version: tuple[int, int, int], level: int, expected: tuple[int, int, int]
) -> None:
    """Versions follow Semantic Versioning, with 0.x being unstable."""
    assert next_version.raise_version(version, level) == expected


@pytest.mark.parametrize(
    ("tags", "level", "minimum", "channel", "expected"),
    [
        ([], next_version.MINOR, (0, 1, 0), "stable", "0.1.0"),
        ([], next_version.MINOR, (0, 1, 0), "beta", "0.1.0-beta.1"),
        (["v0.1.0"], next_version.PATCH, (0, 1, 0), "beta", "0.1.1-beta.1"),
        (
            ["v0.1.0", "v0.1.1-beta.9", "v0.1.1-beta.10"],
            next_version.PATCH,
            (0, 1, 0),
            "beta",
            "0.1.1-beta.11",
        ),
        # A feature after a beta of a patch starts the betas of the next minor.
        (
            ["v0.1.0", "v0.1.1-beta.1"],
            next_version.MINOR,
            (0, 1, 0),
            "beta",
            "0.2.0-beta.1",
        ),
        (
            ["v0.1.0", "v0.2.0-beta.3"],
            next_version.MINOR,
            (0, 1, 0),
            "stable",
            "0.2.0",
        ),
        # pyproject.toml can ask for a higher version, but never a lower one.
        (["v0.9.0"], next_version.MINOR, (1, 0, 0), "stable", "1.0.0"),
        (["v1.0.0"], next_version.PATCH, (1, 0, 0), "stable", "1.0.1"),
        (["v0.9.0", "v0.10.0", "nightly"], 1, (0, 1, 0), "stable", "0.10.1"),
    ],
)
def test_next_version(
    tags: list[str],
    level: int,
    minimum: tuple[int, int, int],
    channel: str,
    expected: str,
) -> None:
    """The last stable tag, the changes and the lower limit give the version."""
    assert next_version.next_version(tags, level, minimum, channel) == expected


def test_latest_tag() -> None:
    """Tags are compared by number, and a stable release beats its betas."""
    tags = ["v0.9.0", "v0.10.0-beta.2", "v0.10.0-beta.10", "0.99.0", "v1", "other"]
    assert next_version.latest_tag(tags, stable_only=False) == "v0.10.0-beta.10"
    assert next_version.latest_tag(tags, stable_only=True) == "v0.9.0"
    assert next_version.latest_tag([*tags, "v0.10.0"], stable_only=False) == "v0.10.0"
    assert next_version.latest_tag([], stable_only=False) == ""


@pytest.mark.parametrize("version", ["1.0.0b1", "1.0.0-beta.1", "1.0"])
def test_minimum_version_must_be_stable(tmp_path: Path, version: str) -> None:
    """A beta in pyproject.toml is an error, not a silent guess."""
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text(f'[project]\nversion = "{version}"\n', encoding="utf-8")
    with pytest.raises(ValueError, match="Not a stable version"):
        next_version.minimum_version(pyproject)


def test_release_cycle(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Follow beta and main with release commits that only the tags reach."""

    def git(*args: str) -> None:
        subprocess.run(  # noqa: S603
            ["git", *args],  # noqa: S607
            cwd=tmp_path,
            check=True,
            capture_output=True,
        )

    def commit(message: str) -> None:
        git("commit", "--allow-empty", "-m", message)

    def tag(name: str) -> None:
        git("checkout", "--detach")
        commit(f"chore(release): {name}")
        git("tag", name)
        git("checkout", "-")

    def run(channel: str) -> dict[str, str]:
        monkeypatch.setattr(sys, "argv", ["next_version.py", channel])
        next_version.main()
        lines = capsys.readouterr().out.splitlines()
        return dict(line.split("=", 1) for line in lines)

    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text('[project]\nversion = "0.1.0"\n', encoding="utf-8")
    monkeypatch.setattr(next_version, "PYPROJECT", pyproject)
    monkeypatch.chdir(tmp_path)
    git("init", "-b", "main")
    git("config", "user.name", "Test")
    git("config", "user.email", "test@example.com")
    git("config", "commit.gpgsign", "false")
    commit("feat: first")
    assert run("stable") == {
        "release": "true",
        "version": "0.1.0",
        "previous": "",
    }
    git("tag", "v0.1.0")

    git("checkout", "-b", "beta")
    commit("ci: no change in the package")
    assert run("beta") == {"release": "false"}
    commit("fix: second")
    assert run("beta")["version"] == "0.1.1-beta.1"
    tag("v0.1.1-beta.1")
    assert run("beta") == {"release": "false"}
    git("checkout", "-b", "dev")
    commit("feat: third")
    commit("fix: another one in the same beta")
    git("checkout", "beta")
    git("merge", "--no-ff", "-m", "chore(release): beta (#8)", "dev")
    assert run("beta")["version"] == "0.2.0-beta.1"
    tag("v0.2.0-beta.1")

    git("checkout", "main")
    git("merge", "--no-ff", "-m", "chore(release): third (#9)", "beta")
    assert run("stable") == {
        "release": "true",
        "version": "0.2.0",
        "previous": "v0.1.0",
    }
    tag("v0.2.0")
    assert run("stable") == {"release": "false"}

    git("checkout", "beta")
    assert run("beta") == {"release": "false"}
    commit("fix: fourth")
    assert run("beta")["version"] == "0.2.1-beta.1"
