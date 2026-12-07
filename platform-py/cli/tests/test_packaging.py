"""What `uv tool install hub-cli` resolves: the lock does not apply there, so a broken release must be excluded here."""

import tomllib
from pathlib import Path

CLI = Path(__file__).parents[1] / "pyproject.toml"
HUB = Path(__file__).parents[2] / "pyproject.toml"


def test_the_opentelemetry_release_that_breaks_fastapi_is_excluded() -> None:
    # opentelemetry-api 1.46.0: `_logs.get_logger(name, version, provider)` takes 1 positional argument, and the
    # FastAPI telemetry calls it with 3 - every request of `hub dev`/`hub check` failed (1.46.1 fixed it).
    for f in (CLI, HUB):
        deps = tomllib.loads(f.read_text(encoding="utf-8"))["project"]["dependencies"]
        assert "opentelemetry-api!=1.46.0" in deps, f
