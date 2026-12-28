"""Rows and side panel of the Connections page (pure: connection records in, display rows out)."""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Iterable
from typing import Any

from hub.connections.conn_model import MASK, blank
from hub.connections.sql import KIND_LABEL, SQL_KINDS
from hub.connections.store import view
from hub.ux.texts import ago

Tr = Callable[[str], str]
Facts = list[tuple[str, str]]
_KIND = {"sharepoint": "SharePoint", "s3": "S3 / MinIO"}


def connection_row(
    c: dict[str, Any], by_id: dict[str, dict[str, Any]], tr_: Tr, now: int, lang: str, managed: str = ""
) -> dict[str, Any]:
    """`managed` = "app|env" of the storage the hub provisioned behind this connection ("" = an ordinary one)."""
    label, cls = _test_status(c["last_test"], tr_, now, lang)
    links = _links(c["bindings"], by_id, tr_)
    kind = KIND_LABEL.get(c["kind"]) or _KIND.get(c["kind"]) or tr_("conn.opt_mail")
    return {
        "name": c["name"],
        "description": c["description"],
        "kind": tr_("conn.managed") if managed else kind,
        "managed": managed,
        "bucket": c["bucket"],
        "links": links,
        "links_title": "\n".join(f"{app}: {envs}" for app, envs in links),
        "sections": [
            (tr_("conn.sec_target"), _target(c, tr_)),
            (tr_("conn.sec_credential"), _credential(c, tr_, lang)),
            (tr_("conn.sec_limits"), _limits(c, tr_)),
        ],
        "failed": bool(c["last_test"]) and not c["last_test"]["ok"],
        "test_label": label,
        "test_class": cls,
        "item": json.dumps(view(c), ensure_ascii=False, separators=(",", ":")),
    }


def managed_names(storage: Iterable[dict[str, Any]]) -> dict[str, str]:
    """Connection name → "app|env" of each provisioned storage."""
    return {p["connection"]: f"{p['app']}|{p['env']}" for p in storage}


def lost_storage(storage: Iterable[dict[str, Any]], names: set[str]) -> list[dict[str, Any]]:
    """Provisioned storage whose connection is gone: still listed, so it can be deprovisioned."""
    return [
        blank(p["created_at"])
        | {
            "name": p["connection"],
            "kind": "s3",
            "bucket": p["bucket"],
            "access_key": p["user"],
            "bindings": [{"app": p["app"], "env": p["env"]}],
        }
        for p in storage
        if p["connection"] not in names
    ]


def _links(
    bindings: list[dict[str, str]], by_id: dict[str, dict[str, Any]], tr_: Tr
) -> list[tuple[str, str]]:
    """One line per application, with its environments."""
    envs: dict[str, list[str]] = {}
    for b in bindings:
        label = tr_("conn.env_staging") if b["env"] == "staging" else tr_("conn.env_prod")
        envs.setdefault(b["app"], []).append(label)
    return [(by_id.get(app, {}).get("short", app), ", ".join(e)) for app, e in envs.items()]


def _target(c: dict[str, Any], tr_: Tr) -> Facts:
    if c["kind"] in SQL_KINDS:
        keys = [
            ("js.conn_sql_host", "host"),
            ("js.conn_sql_port", "port"),
            ("js.conn_sql_database", "database"),
        ]
        ssl = (tr_("js.conn_sql_ssl"), tr_(f"js.conn_sql_ssl_{c['ssl']}"))
        return [*((tr_(k), str(c[f])) for k, f in keys), ssl]
    if c["kind"] == "mail":
        return [(tr_("conn.f_sender"), c["sender"])]
    if c["kind"] == "sharepoint":
        facts = [
            (tr_("conn.f_site"), c["site"]),
            (tr_("conn.f_drive"), c["drive"] or tr_("conn.f_drive_default")),
        ]
    else:
        keys = [("js.conn_endpoint", "endpoint"), ("js.conn_bucket", "bucket"), ("js.conn_region", "region")]
        facts = [(tr_(k), c[f]) for k, f in keys]
    return [(k, v) for k, v in [*facts, (tr_("conn.f_base"), c["base_folder"])] if v]


def _credential(c: dict[str, Any], tr_: Tr, lang: str) -> Facts:
    if c["kind"] in SQL_KINDS:
        facts = [(tr_("js.conn_sql_user"), c["username"]), (tr_("js.conn_sql_password"), MASK)]
    elif c["kind"] == "s3":
        facts = [(tr_("js.conn_access_key"), c["access_key"]), (tr_("js.conn_secret_key"), MASK)]
    else:
        facts = [("Tenant ID", c["tenant_id"]), ("Client ID", c["client_id"]), _entra_secret(c, tr_, lang)]
    return [*facts, (tr_("conn.f_changed"), _day(c["credential_updated_at"] / 1000, lang))]


def _entra_secret(c: dict[str, Any], tr_: Tr, lang: str) -> tuple[str, str]:
    if c["auth"] != "certificate":
        return tr_("conn.secret"), MASK
    expires = f" · {tr_('conn.expires')} {_day(c['cert_not_after'], lang)}" if c["cert_not_after"] else ""
    return tr_("conn.certificate"), f"{c['cert_subject'] or c['cert_thumbprint'] or MASK}{expires}"


def _limits(c: dict[str, Any], tr_: Tr) -> Facts:
    up_to = lambda v: tr_("conn.f_up_to").replace("{n}", v)  # noqa: E731
    if c["kind"] in SQL_KINDS:
        access = tr_("conn.sql_readonly") if c["readonly"] else tr_("conn.sql_readwrite")
        return [
            (tr_("conn.f_access"), access[:1].upper() + access[1:]),
            (tr_("conn.f_rows"), up_to(str(c["max_rows"]))),
            (tr_("conn.f_time"), up_to(f"{c['timeout_s']} s")),
        ]
    if c["kind"] == "mail":
        return [(tr_("conn.f_mails"), up_to(str(c["max_per_hour"])))]
    facts = [
        (tr_("conn.f_ops"), ", ".join(tr_(f"js.conn_op_{o}") for o in c["allowed_ops"])),
        (tr_("conn.f_max_file"), up_to(f"{c['max_upload_mb']} MB")),
        (tr_("conn.f_link_hours"), up_to(f"{c['max_link_hours']} h")),
    ]
    if c["kind"] == "sharepoint":
        scope = {"organization": "org", "users": "users", "anonymous": "anon"}.get(c["share_scope"], "org")
        facts.append((tr_("conn.f_scope"), tr_(f"js.conn_scope_{scope}")))
    return facts


def _day(seconds: float, lang: str) -> str:
    return time.strftime("%d/%m/%Y" if lang == "pt-BR" else "%Y-%m-%d", time.localtime(seconds))


def _test_status(lt: dict[str, Any] | None, tr_: Tr, now: int, lang: str) -> tuple[str, str]:
    if lt is None:
        return tr_("conn.never_tested"), "status-pill status-draft"
    if lt["ok"]:
        return f"{tr_('conn.test_ok')} · {ago(lt['at'], now, lang)}", "status-pill status-active"
    return f"{tr_('conn.test_failed')} · {ago(lt['at'], now, lang)}", "status-pill status-maintenance"
