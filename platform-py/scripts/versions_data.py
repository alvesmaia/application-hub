"""Writes `hub/web/versions.json` (Versions page) from CHANGELOG.md and the git log between release tags.

Runs at release time (`scripts/release.sh`, before the tag exists: the version being released takes the commits
since the last tag). `cd platform-py && uv run python scripts/versions_data.py`"""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

from hub.ops import changelog as cl

REPO = Path(__file__).resolve().parents[2]
LOG_FORMAT = "--format=%H%x1f%s%x1f%b%x1e"
Git = Callable[..., str]


def run_git(*args: str) -> str:
    exe = shutil.which("git") or "git"
    cmd = [exe, "-C", str(REPO), *args]
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", check=False).stdout  # noqa: S603 - fixed git, internal arguments


def range_of(version: str, tags: set[str], newest: bool, git: Git) -> str:
    """`prev..vX` for a tagged version; the untagged newest one (being released) takes `last..HEAD`."""
    tag = f"v{version}"
    if tag in tags:
        prev = git("describe", "--tags", "--abbrev=0", f"{tag}^").strip()
        return f"{prev}..{tag}" if prev else tag
    if newest and tags:
        return f"{git('describe', '--tags', '--abbrev=0', 'HEAD').strip()}..HEAD"
    return ""


def build(changelog_md: str, git: Git = run_git) -> list[cl.VersionEntry]:
    tags = set(git("tag", "-l", "v*").split())
    out = []
    for i, (version, date, groups) in enumerate(cl.parse_changelog(changelog_md)):
        rng = range_of(version, tags, i == 0, git)
        commits = cl.parse_log(git("log", LOG_FORMAT, rng)) if rng else []
        out.append(cl.entry_of(version, date, groups, commits))
    return out


def main() -> None:
    entries = build((REPO / "CHANGELOG.md").read_text(encoding="utf-8"))
    cl.FILE.write_text(cl.dump(entries), encoding="utf-8", newline="\n")
    print(f"{cl.FILE}: {len(entries)} versions")


if __name__ == "__main__":
    main()
