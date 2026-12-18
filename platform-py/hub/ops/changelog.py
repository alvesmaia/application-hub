"""Versions page data: CHANGELOG.md (Keep a Changelog) into versions with English categories and, at release time,
the commit of each item (`scripts/versions_data.py` writes `hub/web/versions.json`; the running hub has no git)."""

from __future__ import annotations

import re
from functools import cache
from pathlib import Path
from typing import NamedTuple

from pydantic import BaseModel, Field, TypeAdapter, ValidationError

FILE = Path(__file__).parents[1] / "web" / "versions.json"
TYPES = {"Added": "Feature", "Changed": "Change", "Fixed": "Fix", "Removed": "Removal", "Security": "Security",
         "Deprecated": "Deprecation", "Attention": "Breaking change", "Removed (breaking)": "Breaking change",
         "Docs": "Docs", "Validated": "Validation"}  # fmt: skip
# "Changed" follows the item's commit type when it is more specific.
COMMIT_LABEL = {"refactor": "Refactor", "perf": "Performance", "docs": "Docs"}
TYPE_PREF = {"Fixed": "fix", "Added": "feat"}
WORD = re.compile(r"[a-z0-9_]{4,}")
RawRelease = tuple[str, str, list[tuple[str, list[str]]]]  # (version, date, [(section, [item text])])


class Commit(NamedTuple):
    sha: str
    subject: str
    words: frozenset[str]


class VersionItem(BaseModel):
    text: str = Field(max_length=4000)
    commit: str = Field("", pattern=r"^([0-9a-f]{40})?$")


class VersionGroup(BaseModel):
    label: str = Field(max_length=80)
    items: list[VersionItem]


class VersionEntry(BaseModel):
    version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    date: str = Field("", pattern=r"^(\d{4}-\d{2}-\d{2})?$")
    groups: list[VersionGroup]
    url: str = Field(
        "", pattern=r"^(https://github\.com/\S+)?$"
    )  # release page (only for versions newer than the installed one)


_ENTRIES = TypeAdapter(list[VersionEntry])


def parse_groups(body: str) -> list[tuple[str, list[str]]]:
    """`### Section` blocks and their `- item` lines (indented lines continue the item); empty sections dropped."""
    groups: list[tuple[str, list[list[str]]]] = []
    for line in body.splitlines():
        if line.startswith("### "):
            groups.append((line[4:].strip(), []))
        elif re.match(r"^[-*] ", line) and groups:
            groups[-1][1].append([line[2:].strip()])
        elif line.startswith("  ") and line.strip() and groups and groups[-1][1]:
            groups[-1][1][-1].append(line.strip())
    return [(k, [" ".join(i) for i in items]) for k, items in groups if items]


def parse_changelog(md: str) -> list[RawRelease]:
    out: list[RawRelease] = []
    for block in re.split(r"^## ", md, flags=re.M)[1:]:
        head, _, body = block.partition("\n")
        m = re.match(r"\[([^\]]+)\](?:\s*-\s*(\S+))?", head)
        groups = parse_groups(body)
        if m and m[1] != "Unreleased" and groups:
            out.append((m[1], m[2] or "", groups))
    return out


def label_of(kind: str, subject: str = "") -> str:
    base = kind.split(" (")[0]
    label = TYPES.get(kind, TYPES.get(base, base))
    if kind == "Changed":
        return COMMIT_LABEL.get(re.sub(r"[^a-z].*", "", subject, flags=re.S), label)
    return label


def parse_log(out: str) -> list[Commit]:
    """`git log --format=%H%x1f%s%x1f%b%x1e` into commits, without the release commits."""
    rows = [[*c.strip("\n ").split("\x1f"), "", ""][:3] for c in out.split("\x1e") if c.strip("\n ")]
    return [
        Commit(sha, sub, frozenset(WORD.findall(f"{sub} {body}".lower())))
        for sha, sub, body in rows
        if not sub.startswith("chore(release)")
    ]


def hash_for(text: str, kind: str, commits: list[Commit]) -> str:
    """The commit that best matches an item: shared words, plus a bonus when the commit type fits the section."""
    if len(commits) < 2:
        return commits[0].sha if commits else ""
    words, pref = set(WORD.findall(text.lower())), TYPE_PREF.get(kind, "~")
    return max(commits, key=lambda c: len(words & c.words) + (3 if c.subject.startswith(pref) else 0)).sha


def entry_of(
    version: str, date: str, groups: list[tuple[str, list[str]]], commits: list[Commit], url: str = ""
) -> VersionEntry:
    subjects = {c.sha: c.subject for c in commits}
    labeled: dict[str, list[VersionItem]] = {}
    for kind, items in groups:
        for text in items:
            sha = hash_for(text, kind, commits)
            labeled.setdefault(label_of(kind, subjects.get(sha, "")), []).append(
                VersionItem(text=text, commit=sha)
            )
    out = [VersionGroup(label=k, items=v) for k, v in labeled.items()]
    return VersionEntry(version=version, date=date, groups=out, url=url)


def dump(entries: list[VersionEntry]) -> str:
    return _ENTRIES.dump_json(entries, indent=1, exclude_defaults=True).decode() + "\n"


@cache
def load_versions(path: Path = FILE) -> tuple[VersionEntry, ...]:
    """The shipped versions (newest first); a missing or invalid file means none."""
    try:
        return tuple(_ENTRIES.validate_json(path.read_bytes()))
    except (OSError, ValidationError):
        return ()
