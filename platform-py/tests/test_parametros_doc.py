"""Every environment variable read by the hub, the SDK or the CLI is documented in parametros.md."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOC = ROOT / "platform/docs/dev/parametros.md"
TREES = (
    ROOT / "platform-py/hub",
    ROOT / "platform/sdk-python/src/hub_sdk",
    ROOT / "platform-py/cli/hub_cli",
)
ENV_READ = re.compile(r"""os\.(?:getenv\(|environ\.get\(|environ\[)\s*["']([A-Z][A-Z0-9_]*)["']""")


def env_names_in_code() -> set[str]:
    return {
        name
        for tree in TREES
        for path in tree.rglob("*.py")
        for name in ENV_READ.findall(path.read_text(encoding="utf-8"))
    }


def test_every_env_var_read_in_code_is_documented() -> None:
    doc = DOC.read_text(encoding="utf-8")
    # a name ending in "_" is a prefix built per app (`HUB_INTERNAL_TOKEN_` + id): documented as `<APP>`
    missing = sorted(
        n for n in env_names_in_code() if f"`{n}{'<APP>' if n.endswith('_') else ''}`" not in doc
    )
    assert not missing, f"document these in {DOC.name}: {missing}"


def test_scan_finds_the_known_reads() -> None:
    assert {"HUB_PUBLIC_URL", "HUB_APP_ID", "HUB_TOKEN"} <= env_names_in_code()
