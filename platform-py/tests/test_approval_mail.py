"""Approval e-mail (pure builders of `hub.ux.approval_mail`): who receives it, the message and its language."""

from __future__ import annotations

from typing import Any

import pytest

from hub.ux import approval_flow as flow
from hub.ux import approval_mail as am
from hub.ux.inbox import approval_of, item_of
from hub.ux.store import Channel, Prefs

USERS: list[dict[str, Any]] = [
    {"id": "u-ana", "email": "Ana@corp.com", "roles": ["Gestor"], "active": True},
    {"id": "u-bia", "email": "bia@corp.com", "roles": ["gestor"], "active": True},
    {"id": "u-old", "email": "old@corp.com", "roles": ["Gestor"], "active": False},
    {"id": "u-req", "email": "req@corp.com", "roles": ["Gestor"], "active": True},
    {"id": "u-en", "email": "en@corp.com", "roles": [], "active": True},
]


class FakePrefs:
    """Preferences per user id, in memory (`UxStore.prefs` shape)."""

    def __init__(self, **by_id: Prefs) -> None:
        self.by_id = by_id

    def __call__(self, user_id: str) -> Prefs:
        return self.by_id.get(user_id.replace("-", "_"), Prefs())


def staged(stages: list[dict[str, Any]]) -> dict[str, Any]:
    ap = flow.staged_approval(approval_of("ap-1"), stages)
    return item_of("approval", "servicedesk", "Compra <b>", by="req@corp.com", approval=ap)


def test_stage_recipients_users_roles_and_exclusions() -> None:
    it = staged([{"approvers": [{"user": "ext@fora.com"}, {"user": "en@corp.com"}, {"role": "GESTOR"}]}])
    off = Prefs(channels={"approval": Channel(mail=False)})
    got = am.recipients(am.wanted(it), it, USERS, FakePrefs(u_bia=off, u_en=Prefs(lang="en")))
    # listed e-mail without an account; account in English; role members (inactive, opted out and requester out)
    assert got == [("ext@fora.com", "pt-BR"), ("en@corp.com", "en"), ("ana@corp.com", "pt-BR")]


def test_single_step_recipients_are_the_targets() -> None:
    it = item_of(
        "approval", "servicedesk", "t", by="u-req", to_users=["u-en", "nao-e-email"], to_roles=["gestor"]
    )
    got = am.recipients(am.wanted(it), it, USERS, FakePrefs())
    assert [e for e, _ in got] == ["en@corp.com", "ana@corp.com", "bia@corp.com"]
    # a single-step request is decided by holders of `aprovar_solicitacoes` only (`may_decide`)
    only = am.recipients(am.wanted(it), it, USERS, FakePrefs(), lambda u: u["id"] != "u-bia")
    assert [e for e, _ in only] == ["en@corp.com", "ana@corp.com"]


def test_final_outcome_goes_to_the_requester_only() -> None:
    it = staged([{"approvers": [{"user": "ana@corp.com"}]}])
    assert am.requester_of(it, USERS, FakePrefs(u_req=Prefs(lang="en"))) == [("req@corp.com", "en")]
    off = Prefs(channels={"approval": Channel(mail=False)})
    assert am.requester_of(it, USERS, FakePrefs(u_req=off)) == []
    assert am.requester_of(it | {"by": "login-sem-email"}, USERS, FakePrefs()) == []
    outsider = it | {"by": "fora@ext.com"}  # no hub account: always gets it
    assert am.requester_of(outsider, USERS, FakePrefs()) == [("fora@ext.com", "pt-BR")]


def test_pending_message_subject_link_and_language() -> None:
    it = staged([{"approvers": [{"user": "ana@corp.com"}]}])
    subject, html = am.message("pending", it, 7, "https://hub.corp.com", "Central", "pt-BR")
    assert subject == "Aprovação pendente: Compra <b>"
    # the stable link by the app's id: a restored inbox that reissues `i:N` never sends anyone to another request
    assert 'href="https://hub.corp.com/approvals/app/servicedesk/ap-1"' in html
    no_ext = it | {"approval": it["approval"] | {"ext_id": ""}}
    assert (
        'href="https://hub.corp.com/approvals/i:7"'
        in am.message("pending", no_ext, 7, "https://hub.corp.com", "C", "pt-BR")[1]
    )
    assert "Compra &lt;b&gt;" in html and "Central" in html
    assert "approve" not in html and "decide" not in html  # no action links: the page asks for login
    en_subject, en_html = am.message("pending", it, 7, "https://hub.corp.com", "Central", "en")
    assert en_subject == "Approval pending: Compra <b>" and "Open the request" in en_html


def test_final_message_carries_the_comment() -> None:
    it = staged([{"approvers": [{"user": "ana@corp.com"}]}])
    it["approval"] |= {"outcome": "rejected", "comment": "sem verba <x>"}
    subject, html = am.message("rejected", it, 3, "http://h", "Central", "pt-BR")
    assert subject == "Pedido recusado: Compra <b>" and "sem verba &lt;x&gt;" in html
    assert am.message("approved", it, 3, "http://h", "Central", "en")[0] == "Request approved: Compra <b>"


def test_message_counts_the_attachments_without_carrying_them() -> None:
    it = staged([{"approvers": [{"user": "ana@corp.com"}]}])
    assert "anexo" not in am.message("pending", it, 1, "http://h", "S", "pt-BR")[1]
    it["approval"]["attachments"] = [{"id": "att_1", "name": "a.pdf", "size": 3, "content_type": "x"}]
    assert "1 anexo na página do pedido." in am.message("pending", it, 1, "http://h", "S", "pt-BR")[1]
    it["approval"]["attachments"] *= 2
    _, html = am.message("pending", it, 1, "http://h", "S", "en")
    assert "2 attachments on the request page." in html and "a.pdf" not in html


def test_subject_drops_control_characters_and_is_cut() -> None:
    it = item_of("approval", "servicedesk", "a\nb" + "x" * 400)
    subject, _ = am.message("pending", it, 1, "http://h", "S", "pt-BR")
    assert "\n" not in subject and len(subject) <= 255


def test_event_after_a_decision() -> None:
    it = staged([{"approvers": [{"user": "ana@corp.com"}]}, {"approvers": [{"user": "bia@corp.com"}]}])
    ap = it["approval"]
    assert am.event_after(0, it) is None  # same stage, still pending
    assert am.event_after(0, it | {"approval": ap | {"stage": 1}}) == "pending"
    assert am.event_after(1, it | {"approval": ap | {"status": "approved"}}) == "approved"
    assert am.event_after(1, it | {"approval": ap | {"status": "error"}}) is None
    access = item_of("access", "servicedesk", "t", approval=approval_of("x") | {"status": "approved"})
    assert am.event_after(None, access) is None  # access requests already answer in the Inbox


def test_self_approval_switch_also_mails_the_requester(monkeypatch: pytest.MonkeyPatch) -> None:
    it = staged([{"approvers": [{"user": "req@corp.com"}, {"user": "ana@corp.com"}]}])
    assert [e for e, _ in am.recipients(am.wanted(it), it, USERS, FakePrefs())] == ["ana@corp.com"]
    monkeypatch.setenv("HUB_APPROVALS_ALLOW_SELF", "1")
    got = am.recipients(am.wanted(it), it, USERS, FakePrefs())
    assert [e for e, _ in got] == ["req@corp.com", "ana@corp.com"]
