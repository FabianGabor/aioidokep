"""
Compute the next release version from the Git tags and the commit subjects.

Tags are Semantic Versions with a ``v`` prefix: ``v0.2.0`` or ``v0.2.0-beta.1``.
The commits since the last stable release decide which number to raise, so betas
count towards the stable version they lead to. ``version`` in ``pyproject.toml``
is a lower limit, which is how 1.0.0 can be reached on purpose.
Prints ``key=value`` lines suitable for ``$GITHUB_OUTPUT``.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import tomllib
from pathlib import Path

type Version = tuple[int, int, int]

TAG_RE = re.compile(r"^v(\d+)\.(\d+)\.(\d+)(?:-beta\.(\d+))?$")
SUBJECT_RE = re.compile(r"^([a-z]+)(?:\([^)]*\))?(!)?: ")
BREAKING_RE = re.compile(r"^BREAKING[ -]CHANGE: ", re.MULTILINE)
# The other types (ci, docs, test, ...) don't change the package.
PATCH_TYPES = frozenset({"build", "fix", "perf", "refactor", "revert"})
NONE, PATCH, MINOR, MAJOR = range(4)
PYPROJECT = Path(__file__).parents[1] / "pyproject.toml"


def parse_tag(tag: str) -> tuple[Version, int | None] | None:
    """Return the version and beta number (``None`` if stable) of a release tag."""
    match = TAG_RE.match(tag)
    if match is None:
        return None
    major, minor, patch, beta = match.groups()
    version = (int(major), int(minor), int(patch))
    return version, None if beta is None else int(beta)


def latest_tag(tags: list[str], *, stable_only: bool) -> str:
    """Return the highest release tag, or an empty string if there is none."""
    candidates = [
        # A stable release is higher than its betas.
        ((version, beta is None, beta or 0), tag)
        for tag in tags
        if (parsed := parse_tag(tag))
        for version, beta in [parsed]
        if beta is None or not stable_only
    ]
    return max(candidates)[1] if candidates else ""


def change_level(messages: list[str]) -> int:
    """Return the level of the most important change in the commit messages."""
    level = NONE
    for message in messages:
        match = SUBJECT_RE.match(message)
        if (match and match.group(2)) or BREAKING_RE.search(message):
            return MAJOR
        if match and match.group(1) == "feat":
            level = max(level, MINOR)
        elif match and match.group(1) in PATCH_TYPES:
            level = max(level, PATCH)
    return level


def raise_version(version: Version, level: int) -> Version:
    """Raise a version; before 1.0.0 a breaking change raises the minor number."""
    major, minor, patch = version
    if level == MAJOR and major > 0:
        return major + 1, 0, 0
    if level >= MINOR:
        return major, minor + 1, 0
    return major, minor, patch + 1


def next_version(tags: list[str], level: int, minimum: Version, channel: str) -> str:
    """Return the next stable or beta version without the ``v`` prefix."""
    parsed = [item for tag in tags if (item := parse_tag(tag))]
    stable = max((version for version, beta in parsed if beta is None), default=None)
    target = minimum
    if stable is not None:
        target = max(raise_version(stable, level), minimum)
    text = ".".join(map(str, target))
    if channel == "stable":
        return text
    betas = [beta for version, beta in parsed if version == target and beta is not None]
    return f"{text}-beta.{max(betas, default=0) + 1}"


def _git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], check=True, capture_output=True, text=True, encoding="utf-8"
    ).stdout


def commit_messages(since: str) -> list[str]:
    """Return the messages of the commits after a tag (all without a tag)."""
    revisions = f"{since}..HEAD" if since else "HEAD"
    log = _git("log", "--no-merges", "--format=%B%x00", revisions, "--")
    return [message.strip() for message in log.split("\0") if message.strip()]


def minimum_version(pyproject: Path) -> Version:
    """Return the stable version in ``pyproject.toml``."""
    version = tomllib.loads(pyproject.read_text(encoding="utf-8"))["project"]["version"]
    parsed = parse_tag(f"v{version}")
    if parsed is None or parsed[1] is not None:
        message = f"Not a stable version in {pyproject.name}: {version}"
        raise ValueError(message)
    return parsed[0]


def main() -> None:
    """Print whether to release, and the version for the requested channel."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("channel", choices=["stable", "beta"])
    channel = parser.parse_args().channel

    tags = _git("tag", "--list").split()
    stable = latest_tag(tags, stable_only=True)
    last = stable if channel == "stable" else latest_tag(tags, stable_only=False)
    if change_level(commit_messages(last)) == NONE:
        print("release=false")
        return
    level = change_level(commit_messages(stable))
    print("release=true")
    print(f"version={next_version(tags, level, minimum_version(PYPROJECT), channel)}")
    print(f"previous={stable}")


if __name__ == "__main__":
    main()
