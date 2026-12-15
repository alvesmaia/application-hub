"""Multi-stage approvals (pure engine; `inbox.py` stores the state).

A staged request keeps, in its `approval`: `stages` (ordered; each `{"approvers": [{"user": e-mail} |
{"role": name}], "rule": "any" | "all" | {"min": N}}`), `stage` (current index), `history` (every decision),
`outcome` (`""` until final: `approved` / `rejected`) and `attachments` (reserved). Who may decide: whoever is
listed in the current stage (e-mail, case-insensitive, or role), has not decided in it and is not the requester
(unless `HUB_APPROVALS_ALLOW_SELF=1`).
No `aprovar_solicitacoes` and no app access needed: the approver may be someone whose hub account only appears
at the first SSO sign-in, matched by e-mail. Any rejection is final; a met rule advances; the last stage approves."""

from __future__ import annotations

import os
from collections.abc import Callable
from typing import TYPE_CHECKING, Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

if TYPE_CHECKING:
    from hub.ux.inbox import Who

MAX_STAGES, MAX_APPROVERS = 10, 50


class Approver(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user: Annotated[str, Field(min_length=1, max_length=120)] | None = None
    role: Annotated[str, Field(min_length=1, max_length=120)] | None = None

    @model_validator(mode="after")
    def _exactly_one(self) -> Approver:
        if (self.user is None) == (self.role is None):
            raise ValueError(f'approver needs exactly one of "user"/"role", got {self.model_dump()}')
        return self


class MinRule(BaseModel):
    model_config = ConfigDict(extra="forbid")
    min: int = Field(ge=1, le=MAX_APPROVERS)


class Stage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    approvers: list[Approver] = Field(min_length=1, max_length=MAX_APPROVERS)
    rule: Literal["any", "all"] | MinRule = "any"

    @model_validator(mode="after")
    def _min_in_range(self) -> Stage:
        """With only users listed, `min` cannot exceed them (a role may have any number of members)."""
        n = self.rule.min if isinstance(self.rule, MinRule) else 0
        if n > len(self.approvers) and all(a.role is None for a in self.approvers):
            raise ValueError(f"rule min={n} exceeds the {len(self.approvers)} listed approvers")
        return self


_STAGES = TypeAdapter(Annotated[list[Stage], Field(min_length=1, max_length=MAX_STAGES)])


def _norm(s: str) -> str:
    return s.strip().lower()


def _stage_json(s: Stage) -> dict[str, Any]:
    approvers = [{"user": _norm(a.user)} if a.user else {"role": (a.role or "").strip()} for a in s.approvers]
    rule = s.rule.model_dump() if isinstance(s.rule, MinRule) else s.rule
    return {"approvers": approvers, "rule": rule}


def parse_stages(raw: object) -> list[dict[str, Any]]:
    """Validated, normalized stages; raises `ValueError` (pydantic) with the offending value."""
    return [_stage_json(s) for s in _STAGES.validate_python(raw)]


def _keep_roles(
    stages: list[dict[str, Any]], allow: Callable[[list[str]], list[str]]
) -> list[dict[str, Any]]:
    asked = [a["role"] for s in stages for a in s["approvers"] if "role" in a]
    ok = {_norm(r) for r in allow(asked)}
    return [
        s | {"approvers": [a for a in s["approvers"] if _norm(a.get("role", "")) in ok | {""}]}
        for s in stages
    ]


def staged_approval(
    base: dict[str, Any], raw: object, allow_roles: Callable[[list[str]], list[str]] | None = None
) -> dict[str, Any] | None:
    """`base` (from `approval_of`) turned staged; `None` when the stages are invalid or a stage is left
    without approvers once the roles the app may not address are dropped (`allow_roles`)."""
    try:
        stages = parse_stages(raw)
        if allow_roles is not None:
            stages = parse_stages(_keep_roles(stages, allow_roles))
    except ValueError:
        return None
    return base | {"stages": stages, "stage": 0, "history": [], "outcome": "", "attachments": []}


def is_staged(ap: dict[str, Any] | None) -> bool:
    return bool(ap and ap.get("stages"))


def _me(who: Who) -> set[str]:
    return {x for x in (_norm(who.email), _norm(who.id)) if x}


def _key(a: dict[str, str]) -> str:
    return f"user:{a['user']}" if "user" in a else f"role:{_norm(a['role'])}"


def matched(stage: dict[str, Any], who: Who) -> list[str]:
    """Keys (`user:…`/`role:…`) of the stage's entries `who` answers for."""
    me, roles = _me(who), {_norm(r) for r in who.roles}
    hit = [a for a in stage["approvers"] if a.get("user", "\0") in me or _norm(a.get("role", "")) in roles]
    return [_key(a) for a in hit]


def requester(item: dict[str, Any], who: Who) -> bool:
    by = item["by"].strip()
    return bool(item["by_id"] and item["by_id"] == who.id) or bool(by and _norm(by) in _me(who))


def self_allowed() -> bool:
    """`HUB_APPROVALS_ALLOW_SELF=1` (off by default): the requester may decide their own approval - to test a
    flow with one account. Access requests never follow it (that would be self-granting)."""
    return os.getenv("HUB_APPROVALS_ALLOW_SELF", "").strip() == "1"


def locked_requester(item: dict[str, Any], who: Who) -> bool:
    return requester(item, who) and not self_allowed()


def _decided(ap: dict[str, Any], who: Who, stage: int | None = None) -> bool:
    me = _me(who)
    return any(h["who"] in me and stage in (None, h["stage"]) for h in ap["history"])


def eligible(item: dict[str, Any], who: Who) -> bool:
    """May `who` decide now? In `error` (the app did not take the final result) a current-stage approver
    may resend it."""
    ap = item["approval"]
    if locked_requester(item, who) or ap["status"] not in ("pending", "error"):
        return False
    if not matched(ap["stages"][ap["stage"]], who):
        return False
    return bool(ap["status"] == "error" or not _decided(ap, who, ap["stage"]))


def sees(item: dict[str, Any], who: Who) -> bool:
    """Inbox visibility: listed in the current stage, or already decided on it."""
    ap = item["approval"]
    return bool(matched(ap["stages"][ap["stage"]], who)) or _decided(ap, who)


def involved(item: dict[str, Any], who: Who) -> bool:
    """Participant: requester, listed in any stage or decided on it."""
    ap = item["approval"]
    return requester(item, who) or _decided(ap, who) or any(matched(s, who) for s in ap["stages"])


def current_approvers(ap: dict[str, Any]) -> dict[str, list[str]]:
    """E-mails and roles that may decide now (empty once final): for notifications."""
    if ap["outcome"]:
        return {"users": [], "roles": []}
    entries = ap["stages"][ap["stage"]]["approvers"]
    return {
        "users": [a["user"] for a in entries if "user" in a],
        "roles": [a["role"] for a in entries if "role" in a],
    }


def _met(ap: dict[str, Any]) -> bool:
    stage = ap["stages"][ap["stage"]]
    yes = [h for h in ap["history"] if h["stage"] == ap["stage"] and h["decision"] == "approve"]
    rule = stage["rule"]
    if rule == "any":
        return bool(yes)
    if rule == "all":
        return {_key(a) for a in stage["approvers"]} <= {k for h in yes for k in h["via"]}
    return len(yes) >= int(rule["min"])


def decide(ap: dict[str, Any], who: Who, decision: str, comment: str, now: int) -> dict[str, Any]:
    """New state after `who`'s decision (eligibility checked by the caller): stays `pending` (same or next
    stage) or turns final, `sending` with `outcome` set, until the app takes it."""
    i = ap["stage"]
    entry = {
        "stage": i,
        "who": _norm(who.email or who.id),
        "email": who.email,
        "name": who.name,
        "decision": decision,
        "comment": comment,
        "at": now,
        "via": matched(ap["stages"][i], who),
    }
    new = ap | {"history": [*ap["history"], entry], "decided_by": who.email or who.name, "decided_at": now}
    new |= {"comment": comment, "error": ""}
    if decision == "reject":
        return new | {"status": "sending", "outcome": "rejected"}
    if not _met(new):
        return new
    if i + 1 < len(ap["stages"]):
        return new | {"stage": i + 1}
    return new | {"status": "sending", "outcome": "approved"}


def view(ap: dict[str, Any] | None) -> dict[str, Any]:
    """Extra fields an Inbox entry shows for a staged request (`{}` for a single-step one)."""
    if not ap or not is_staged(ap):
        return {}
    return {"stage": ap["stage"], "stage_count": len(ap["stages"]), "history": ap["history"]}


def _state(i: int, ap: dict[str, Any]) -> str:
    if i < ap["stage"] or (i == ap["stage"] and ap["outcome"] == "approved"):
        return "done"
    if i == ap["stage"]:
        return "rejected" if ap["outcome"] == "rejected" else "current"
    return "waiting"


def stage_rows(ap: dict[str, Any]) -> list[dict[str, Any]]:
    """Stages with their state (`done`, `current`, `rejected`, `waiting`) for the detail page."""
    return [s | {"state": _state(i, ap)} for i, s in enumerate(ap["stages"])]
