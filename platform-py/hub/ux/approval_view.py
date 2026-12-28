"""Rows of the Approvals pages (`/approvals`, `/approvals/{id}`): the filters and the texts each row shows
(pure: the routes give the rows of `approval_routes`)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone
from typing import Any

from hub.ux.texts import ago, t

FILTERS = ("decide", "requested", "decided")
_GMT3 = timezone(timedelta(hours=-3))
FINAL = ("approved", "rejected", "expired", "revoked")
_PILL = {
    "approved": "status-pill status-active",
    "rejected": "status-pill status-draft",
    "revoked": "status-pill status-draft",
    "expired": "status-pill status-draft",
    "error": "status-pill status-maintenance",
}
_STATUS_KEY = {"approved": "approved", "rejected": "rejected", "expired": "expired", "error": "error",
               "revoked": "revoked"}  # fmt: skip


def inbox_tabs(on_approvals: bool) -> list[tuple[str, str, bool]]:
    """Tabs under the title of the Inbox and of the Approvals pages (labels translated by `_tabs.html`)."""
    return [("/inbox", "Inbox", not on_approvals), ("/approvals", "Approvals", on_approvals)]


def keep(row: dict[str, Any], f: str, app: str) -> bool:
    if app and row["app"] != app:
        return False
    if f == "requested":
        return bool(row["requested"])
    if f == "decided":
        return row["status"] in FINAL
    return bool(row["can_decide"])


def stage_text(row: dict[str, Any], lang: str) -> str:
    """ "Etapa X de N" of a staged request (empty for a single-step one)."""
    if not row["stage_count"]:
        return ""
    return (
        t("approvals.stage_of", lang)
        .replace("{x}", str(row["stage"] + 1))
        .replace("{n}", str(row["stage_count"]))
    )


def _status(row: dict[str, Any], lang: str) -> dict[str, Any]:
    status = row["status"]
    return {
        "stage_text": stage_text(row, lang),
        "pill": _PILL.get(status, "status-pill status-review"),
        "status_text": t("inbox." + _STATUS_KEY.get(status, "pending"), lang),
    }


def _shown(row: dict[str, Any], lang: str, now: int) -> dict[str, Any]:
    return row | _status(row, lang) | {"when": ago(row["at"], now, lang)}


def _with_urls(row: dict[str, Any], embedded: bool) -> dict[str, Any]:
    """Where the row's panel is: an app's page may only reach `/approvals/app/{its id}/` (CSP)."""
    base = f"/approvals/app/{row['app']}/{row['ext_id']}" if embedded else f"/approvals/{row['id']}"
    return row | {"href": f"/approvals/{row['id']}", "panel": f"{base}/panel"}


def inbox_row(e: dict[str, Any], lang: str) -> dict[str, Any]:
    """An Inbox entry (`InboxStore.entries`) as a list row: a request, an access request or a notification."""
    ap = e["approval"]
    row = e | {
        "href": f"/approvals/{e['id']}" if e["kind"] == "approval" and ap else e["link"],
        "panel": f"/inbox/{e['id']}/panel",
        "status": ap["status"] if ap else "",
        "stage": ap.get("stage", 0) if ap else 0,
        "stage_count": ap.get("stage_count", 0) if ap else 0,
        "decided_by": ap["decided_by"] if ap else "",
        "files": ap["files"] if ap else 0,
    }
    return row | (_status(row, lang) if ap else {})


def entry_panel(e: dict[str, Any], lang: str) -> dict[str, Any]:
    """The panel of an Inbox entry that is not an app's request (notification, alert, access request)."""
    return inbox_row(e, lang) | (e["approval"] or {})


def list_rows(
    rows: list[dict[str, Any]], f: str, app: str, lang: str, now: int, embedded: bool = False
) -> list[dict[str, Any]]:
    return [_with_urls(_shown(r, lang, now), embedded) for r in rows if keep(r, f, app)]


def rule_text(rule: str | dict[str, int], lang: str) -> str:
    if isinstance(rule, dict):
        return t("approvals.rule_min", lang).replace("{n}", str(rule["min"]))
    return t(f"approvals.rule_{rule}", lang)


def _stage(i: int, s: dict[str, Any], lang: str) -> dict[str, Any]:
    return {
        "n": i + 1,
        "approvers": ", ".join(a.get("user") or a.get("role") or "" for a in s["approvers"]),
        "rule": rule_text(s["rule"], lang),
        "state": s["state"],
        "state_text": t(f"approvals.st_{s['state']}", lang),
    }


def _history(h: dict[str, Any], lang: str, now: int) -> dict[str, Any]:
    return {
        "stage": h["stage"] + 1,
        "who": h.get("name") or h.get("email") or h["who"],
        "decision": t("inbox.approved" if h["decision"] == "approve" else "inbox.rejected", lang),
        "comment": h["comment"],
        "when": ago(h["at"], now, lang),
    }


def size_text(n: int, lang: str) -> str:
    if n < 1024 * 1024:
        return f"{max(1, round(n / 1024))} KB"
    mb = f"{n / 1024 / 1024:.1f} MB"
    return mb if lang == "en" else mb.replace(".", ",")


def _attachment(a: dict[str, Any], item: str, lang: str) -> dict[str, Any]:
    return a | {
        "size_text": size_text(int(a["size"]), lang),
        "href": f"/approvals/{item}/attachments/{a['id']}",
    }


def detail_view(d: dict[str, Any], lang: str, now: int) -> dict[str, Any]:
    """The detail (`approval_detail`) with its stage timeline, history and attachments in the language."""
    return _shown(d, lang, now) | {
        "stages": [_stage(i, s, lang) for i, s in enumerate(d["stages"])],
        "history": [_history(h, lang, now) for h in d["history"]],
        "attachments": [_attachment(a, d["id"], lang) for a in d["attachments"]],
    }


def deadline_text(ms: int) -> str:
    """The request's deadline in Brasília time (`dd/mm/aaaa hh:mm`); empty without one."""
    return (
        datetime.fromtimestamp(ms / 1000, UTC).astimezone(_GMT3).strftime("%d/%m/%Y %H:%M") if ms > 0 else ""
    )
