"""Multi-stage approval engine (pure functions of `hub.ux.approval_flow`)."""

from __future__ import annotations

from typing import Any

import pytest

from hub.ux import approval_flow as flow
from hub.ux.inbox import Who, approval_of, can_decide, item_of, targets

ANA = Who(id="u-ana", email="ana@x", name="Ana")
BIA = Who(id="u-bia", email="bia@x", name="Bia")
CAIO = Who(id="u-caio", email="caio@x", name="Caio")
BOSS = Who(id="u-boss", email="boss@x", name="Boss", roles=["Diretoria"])
REQ = Who(id="u-req", email="req@x", name="Req")


def staged_item(stages: list[dict[str, Any]], **kw: Any) -> dict[str, Any]:
    ap = flow.staged_approval(approval_of("ap-1"), stages)
    assert ap is not None
    return item_of("approval", "servicedesk", "t", approval=ap, **({"by": "req@x"} | kw))


def act(item: dict[str, Any], who: Who, decision: str = "approve") -> dict[str, Any]:
    assert flow.eligible(item, who), who.email
    item["approval"] = flow.decide(item["approval"], who, decision, "c", 1)
    return item["approval"]


def users(*emails: str) -> list[dict[str, str]]:
    return [{"user": e} for e in emails]


def test_cascade_of_two_stages_advances_then_approves() -> None:
    it = staged_item([{"approvers": users("ana@x")}, {"approvers": users("bia@x")}])
    assert not flow.eligible(it, BIA)  # stage 2 waits for stage 1
    assert flow.current_approvers(it["approval"]) == {"users": ["ana@x"], "roles": []}
    ap = act(it, ANA)
    assert (ap["stage"], ap["status"], ap["outcome"]) == (1, "pending", "")
    assert not flow.eligible(it, ANA) and flow.eligible(it, BIA)
    ap = act(it, BIA)
    assert (ap["status"], ap["outcome"]) == ("sending", "approved")
    assert [(h["stage"], h["email"], h["decision"]) for h in ap["history"]] == [
        (0, "ana@x", "approve"),
        (1, "bia@x", "approve"),
    ]
    assert flow.current_approvers(ap) == {"users": [], "roles": []}


def test_all_rule_needs_every_listed_approver() -> None:
    it = staged_item([{"approvers": users("ana@x", "bia@x", "caio@x"), "rule": "all"}])
    act(it, ANA)
    assert act(it, BIA)["status"] == "pending"
    assert act(it, CAIO)["outcome"] == "approved"


def test_min_rule_closes_with_n_approvals() -> None:
    it = staged_item([{"approvers": users("ana@x", "bia@x", "caio@x"), "rule": {"min": 2}}])
    assert act(it, ANA)["status"] == "pending"
    assert act(it, CAIO)["outcome"] == "approved"
    assert not flow.eligible(it, BIA)  # closed


def test_any_rejection_rejects_the_whole_request() -> None:
    it = staged_item([{"approvers": users("ana@x", "bia@x"), "rule": "all"}, {"approvers": users("caio@x")}])
    act(it, ANA)
    ap = act(it, BIA, "reject")
    assert (ap["status"], ap["outcome"], ap["stage"]) == ("sending", "rejected", 0)
    assert not flow.eligible(it, CAIO)


def test_requester_and_repeat_deciders_are_not_eligible() -> None:
    it = staged_item([{"approvers": users("req@x", "ana@x"), "rule": "all"}])
    assert not flow.eligible(it, REQ)
    act(it, ANA)
    assert not flow.eligible(it, ANA)  # same person, same stage
    by_id = staged_item([{"approvers": users("ana@x")}], by="", by_id="u-ana")
    assert not flow.eligible(by_id, ANA)


def test_role_entry_is_satisfied_by_one_member() -> None:
    it = staged_item([{"approvers": [{"role": "diretoria"}, {"user": "ana@x"}], "rule": "all"}])
    assert flow.current_approvers(it["approval"]) == {"users": ["ana@x"], "roles": ["diretoria"]}
    assert not flow.eligible(it, BIA)
    assert act(it, BOSS)["status"] == "pending"
    assert act(it, ANA)["outcome"] == "approved"


def test_email_approver_without_account_becomes_eligible_on_first_sign_in() -> None:
    it = staged_item([{"approvers": users("New.Person@X")}])
    assert flow.current_approvers(it["approval"])["users"] == ["new.person@x"]
    # first SSO sign-in: a brand-new account, no permissions, no apps
    newcomer = Who(id="u-new", email="new.person@x", perms=[], apps=[])
    assert targets(it, newcomer) and can_decide(it, newcomer) and flow.eligible(it, newcomer)
    assert act(it, newcomer)["outcome"] == "approved"


def test_visibility_follows_the_current_stage_and_history() -> None:
    it = staged_item([{"approvers": users("ana@x")}, {"approvers": users("bia@x")}])
    assert targets(it, ANA) and not targets(it, BIA)
    assert flow.involved(it, BIA) and flow.involved(it, REQ) and not flow.involved(it, CAIO)
    act(it, ANA)
    assert targets(it, ANA) and targets(it, BIA)  # ANA keeps seeing what she decided


def test_legacy_item_keeps_todays_rule() -> None:
    it = item_of("approval", "servicedesk", "t", by="req@x", to_users=["ana@x"], approval=approval_of("a"))
    assert not flow.is_staged(it["approval"]) and flow.view(it["approval"]) == {}
    assert not can_decide(it, ANA)  # no permission `aprovar_solicitacoes`
    assert can_decide(it, Who(id="u-ana", email="ana@x", perms=["aprovar_solicitacoes"]))


def test_view_and_stage_states() -> None:
    it = staged_item([{"approvers": users("ana@x")}, {"approvers": users("bia@x"), "rule": "all"}])
    act(it, ANA)
    v = flow.view(it["approval"])
    assert (v["stage"], v["stage_count"], len(v["history"])) == (1, 2, 1)
    assert [s["state"] for s in flow.stage_rows(it["approval"])] == ["done", "current"]
    act(it, BIA, "reject")
    assert [s["state"] for s in flow.stage_rows(it["approval"])] == ["done", "rejected"]


@pytest.mark.parametrize(
    "bad",
    [
        [],
        [{"approvers": []}],
        [{"approvers": [{"user": "a@x", "role": "r"}]}],
        [{"approvers": [{}]}],
        [{"approvers": users("a@x"), "rule": "most"}],
        [{"approvers": users("a@x"), "rule": {"min": 0}}],
        [{"approvers": users("a@x", "b@x"), "rule": {"min": 3}}],
        [{"approvers": users("a@x")}] * 11,
        [{"approvers": users(*[f"u{i}@x" for i in range(51)])}],
        "not a list",
    ],
)
def test_invalid_stages_are_refused(bad: Any) -> None:
    assert flow.staged_approval(approval_of("a"), bad) is None


def test_min_may_exceed_entries_when_a_role_is_listed() -> None:
    ok = [{"approvers": [{"role": "Diretoria"}], "rule": {"min": 3}}]
    assert flow.staged_approval(approval_of("a"), ok) is not None


def test_roles_not_allowed_for_the_app_are_dropped() -> None:
    mixed = [{"approvers": [{"role": "Admin"}, {"user": "a@x"}]}]
    ap = flow.staged_approval(approval_of("a"), mixed, lambda rs: [r for r in rs if r != "Admin"])
    assert ap is not None and ap["stages"][0]["approvers"] == [{"user": "a@x"}]
    only_role = [{"approvers": [{"role": "Admin"}]}]
    assert flow.staged_approval(approval_of("a"), only_role, lambda rs: []) is None


def test_self_approval_switch_frees_approvals_but_never_access(monkeypatch: pytest.MonkeyPatch) -> None:
    """`HUB_APPROVALS_ALLOW_SELF=1` (off by default) lets the requester decide their own approval, staged or
    single-step - for testing a flow with one account. Access requests stay locked: that would be self-granting."""
    me = Who(id="u-req", email="req@x", perms=["aprovar_solicitacoes", "gerenciar_usuarios"], apps=None)
    staged = staged_item([{"approvers": users("req@x")}])
    single = item_of("approval", "servicedesk", "t", by="req@x", to_users=["req@x"])
    access = item_of("access", "servicedesk", "t", by="req@x", by_id="u-req")
    assert not flow.eligible(staged, me) and not can_decide(single, me)
    monkeypatch.setenv("HUB_APPROVALS_ALLOW_SELF", "1")
    assert flow.eligible(staged, me) and can_decide(single, me)
    assert not can_decide(access, me)
