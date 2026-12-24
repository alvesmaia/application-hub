"""connections.js reads its texts from `data-hub-i18n`, which only carries the keys of shell_i18n.json:
a key missing there shows up as the raw key on the screen (e.g. "mail_sender" as a field label)."""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "platform" / "assets" / "web"
JS = (WEB / "connections.js", WEB / "connections-fields.js")
SHELL = ROOT / "platform-py" / "hub" / "web" / "shell_i18n.json"


def test_every_text_of_the_connections_screen_reaches_the_browser() -> None:
    used = {k for js in JS for k in re.findall(r"\bt\('([a-z0-9_]+)'\)", js.read_text(encoding="utf-8"))}
    shipped = json.loads(SHELL.read_text(encoding="utf-8"))
    missing = sorted(k for k in used if f"js.conn_{k}" not in shipped)
    assert used, "no t('…') call found in connections.js"
    assert missing == [], f"keys used by connections.js but absent from shell_i18n.json: {missing}"
