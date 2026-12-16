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
_STATUS_KEY = {"approved": "approved", "rejected": "rejected", "expired": "expired", "error": "error"}


def inbox_tabs(on_approvals: bool) -> list[tuple[str, str, bool]]:
    """Tabs under the title of the Inbox and of the Approvals pages (labels translated by `_tabs.html`)."""
    return [("/inbox", "Inbox", not on_approvals), ("/approvals", "Aprovações", on_approvals)]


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


def _shown(row: dict[str, Any], lang: str, now: int) -> dict[str, Any]:
    status = row["status"]
    return row | {
        "when": ago(row["at"], now, lang),
        "stage_text": stage_text(row, lang),
        "pill": _PILL.get(status, "status-pill status-review"),
        "status_text": t("inbox." + _STATUS_KEY.get(status, "pending"), lang),
    }


def list_rows(rows: list[dict[str, Any]], f: str, app: str, lang: str, now: int) -> list[dict[str, Any]]:
    return [_shown(r, lang, now) for r in rows if keep(r, f, app)]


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
