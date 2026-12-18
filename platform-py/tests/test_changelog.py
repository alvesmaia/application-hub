"""Versions page data: CHANGELOG parsing, English categories, commit per item and the shipped JSON."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

from hub.ops import changelog as cl

MD = """# Changelog

## [Unreleased]

### Added
- Not released yet.

## [0.2.0] - 2026-12-18

### Changed
- Sidebar order changed: `Tasks` first,
  then the **rest**.
- Faster cache lookups.

### Fixed
- Pager keeps the filter.

### Sample apps (optional, `demo-apps` profile)
- Inventory app.

## [0.1.0] - 2026-12-01

### Upgrade from 0.0.9
- Run the migration.

### Removed (breaking)
- Old API.

### Empty
"""

SHA_A, SHA_B, SHA_C = "a" * 40, "b" * 40, "c" * 40


def _commits() -> list[cl.Commit]:
    log = (
        f"{SHA_A}\x1frefactor(ui): sidebar order with tasks first\x1f\x1e"
        f"{SHA_B}\x1fperf: cache lookups faster\x1fbody\x1e"
        f"{SHA_C}\x1ffix: pager keeps filter\x1f\x1e"
        f"{'d' * 40}\x1fchore(release): v0.2.0\x1f\x1e"
    )
    return cl.parse_log(log)


def test_parse_changelog_skips_unreleased_and_empty_sections() -> None:
    rels = cl.parse_changelog(MD)
    assert [(v, d) for v, d, _ in rels] == [("0.2.0", "2026-12-18"), ("0.1.0", "2026-12-01")]
    groups = dict(rels[0][2])
    assert groups["Changed"] == [
        "Sidebar order changed: `Tasks` first, then the **rest**.",
        "Faster cache lookups.",
    ]
    assert "Empty" not in dict(rels[1][2])


def test_labels_are_english_and_follow_the_commit_type_for_changes() -> None:
    assert cl.label_of("Added") == "Feature" and cl.label_of("Fixed") == "Fix"
    assert (
        cl.label_of("Removed (breaking)") == "Breaking change"
        and cl.label_of("Attention") == "Breaking change"
    )
    assert cl.label_of("Sample apps (optional, `demo-apps` profile)") == "Sample apps"
    assert cl.label_of("Upgrade from 0.0.9") == "Upgrade from 0.0.9"
    assert (
        cl.label_of("Changed", "refactor(ui): x") == "Refactor"
        and cl.label_of("Changed", "perf: x") == "Performance"
    )
    assert cl.label_of("Changed", "docs: x") == "Docs" and cl.label_of("Changed", "feat: x") == "Change"
    assert cl.label_of("Fixed", "refactor: x") == "Fix"  # only "Changed" follows the commit


def test_parse_log_drops_release_commits() -> None:
    assert [c.sha for c in _commits()] == [SHA_A, SHA_B, SHA_C]


def test_hash_per_item_by_word_overlap_and_commit_type() -> None:
    cs = _commits()
    assert cl.hash_for("Sidebar order changed: Tasks first", "Changed", cs) == SHA_A
    assert cl.hash_for("Faster cache lookups.", "Changed", cs) == SHA_B
    assert cl.hash_for("Something unrelated", "Fixed", cs) == SHA_C  # the fix commit wins on type
    assert cl.hash_for("anything", "Added", cs[:1]) == SHA_A and cl.hash_for("x", "Added", []) == ""


def test_entry_groups_items_by_english_label() -> None:
    v, d, groups = cl.parse_changelog(MD)[0]
    e = cl.entry_of(v, d, groups, _commits())
    assert [g.label for g in e.groups] == ["Refactor", "Performance", "Fix", "Sample apps"]
    assert e.groups[0].items[0].commit == SHA_A and e.groups[3].items[0].commit in (SHA_A, SHA_B, SHA_C)
    assert cl.entry_of(v, d, groups, []).groups[0].label == "Change"


def test_load_versions_reads_valid_json_and_tolerates_bad_files(tmp_path: Path) -> None:
    v, d, groups = cl.parse_changelog(MD)[0]
    good = tmp_path / "v.json"
    good.write_text(cl.dump([cl.entry_of(v, d, groups, _commits())]), encoding="utf-8")
    assert cl.load_versions(good)[0].version == "0.2.0"
    bad = tmp_path / "bad.json"
    bad.write_text(
        json.dumps([{"version": "x", "groups": [{"label": "A", "items": [{"text": "t", "commit": "zz"}]}]}])
    )
    assert cl.load_versions(bad) == () and cl.load_versions(tmp_path / "missing.json") == ()


def test_shipped_versions_json_matches_the_changelog() -> None:
    from hub import __version__

    entries = cl.load_versions()
    assert entries and entries[0].version == __version__
    assert any(i.commit for e in entries[:5] for g in e.groups for i in g.items)


class FakeGit:
    """Named fake of `git`: tags v0.1.0 and v0.2.0, no commits beyond the last tag."""

    def __init__(self, tags: tuple[str, ...]) -> None:
        self.tags, self.calls = tags, list[tuple[str, ...]]()

    def __call__(self, *args: str) -> str:
        self.calls.append(args)
        if args[:2] == ("tag", "-l"):
            return "\n".join(self.tags)
        if args[0] == "describe":
            return {"v0.2.0^": "v0.1.0", "HEAD": self.tags[-1]}.get(args[-1], "")
        if args[0] == "log":
            return f"{SHA_C}\x1ffix: pager keeps filter\x1f\x1e" if args[-1] == "v0.1.0..v0.2.0" else ""
        return ""


def _script():  # the script is loaded from its path
    path = Path(__file__).parents[1] / "scripts" / "versions_data.py"
    spec = importlib.util.spec_from_file_location("versions_data", path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_build_uses_the_range_between_tags() -> None:
    git = FakeGit(("v0.1.0", "v0.2.0"))
    out = _script().build(MD, git)
    assert ("log", "--format=%H%x1f%s%x1f%b%x1e", "v0.1.0..v0.2.0") in git.calls
    assert out[0].groups[-2].items[0].commit == SHA_C  # Fix
    assert out[1].version == "0.1.0"


def test_build_takes_commits_since_the_last_tag_for_the_version_being_released() -> None:
    git = FakeGit(("v0.1.0",))  # release.sh runs it before tagging v0.2.0
    _script().build(MD, git)
    assert ("log", "--format=%H%x1f%s%x1f%b%x1e", "v0.1.0..HEAD") in git.calls
