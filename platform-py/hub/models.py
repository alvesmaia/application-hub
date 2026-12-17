"""Pydantic models for the JSON boundaries (format compatible with the previous hub version)."""

from __future__ import annotations

import re
from typing import Any

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    ValidationError,
    field_validator,
    model_validator,
)


class CompatibleModel(BaseModel):
    model_config = ConfigDict(extra="allow")


class UserRecord(CompatibleModel):
    id: str
    email: str
    name: str
    roles: list[str]
    active: bool
    created_at: int


class RoleRecord(CompatibleModel):
    name: str
    permissions: list[bool] = Field(default_factory=list)


class TokenRecord(CompatibleModel):
    id: str
    name: str
    hash: str
    apps: list[str] = Field(default_factory=list)
    actions: list[str] = Field(default_factory=list)
    created_at: int


class SessionRecord(CompatibleModel):
    id_hash: str
    user_id: str
    created_at: int
    last_seen: int


class AuthDocument(CompatibleModel):
    users: list[UserRecord] = Field(default_factory=list)
    sessions: list[SessionRecord] = Field(default_factory=list)
    tokens: list[TokenRecord] = Field(default_factory=list)
    next_id: int = 0


class KeyringDek(CompatibleModel):
    id: str
    wrapped: str
    created_ms: int


class KeyringFile(CompatibleModel):
    version: int
    kek_fingerprint: str | None = None
    active: str
    deks: list[KeyringDek]
    audit_seed: str | None = None
    audit_public_keys: list[str] = Field(default_factory=list)
    sealed_meta: str | None = None


class AdminDocument(CompatibleModel):
    settings: dict[str, Any] = Field(default_factory=dict)
    env: list[dict[str, Any]] = Field(default_factory=list)
    roles: list[RoleRecord] = Field(default_factory=list)
    health: list[dict[str, Any]] = Field(default_factory=list)
    audit: list[dict[str, Any]] = Field(default_factory=list)
    next_audit_id: int = 0


class AppRequires(BaseModel):
    """Manifest `requires`: what the hub provisions at deployment (database, storage) and the
    variables/secrets the app expects (values set in the hub, never in the package)."""

    model_config = ConfigDict(extra="forbid")
    database: bool = False
    storage: bool = False
    variables: list[str] = Field(default_factory=list, max_length=64)
    secrets: list[str] = Field(default_factory=list, max_length=64)

    @field_validator("variables", "secrets")
    @classmethod
    def _names(cls, v: list[str]) -> list[str]:
        for n in v:
            if not _ENV_NAME.match(n) or n.startswith("HUB_") or n == "DATABASE_URL":
                raise ValueError(
                    f"nome inválido: {n!r} (MAIÚSCULAS_COM_SUBLINHADO, sem HUB_* nem DATABASE_URL)"
                )
        if len(set(v)) != len(v):
            raise ValueError("nomes repetidos")
        return v

    @model_validator(mode="after")
    def _disjoint(self) -> AppRequires:
        both = set(self.variables) & set(self.secrets)
        if both:
            raise ValueError(f"declarado como variável e segredo: {', '.join(sorted(both))}")
        return self


_ENV_NAME = re.compile(r"^[A-Z][A-Z0-9_]{0,63}$")


def _section_error(key: str, model: type[BaseModel], raw: object) -> str | None:
    """Short message if the manifest section `key` is invalid for `model` (None = ok or absent)."""
    if raw is None:
        return None
    try:
        model.model_validate(raw)
    except ValidationError as e:
        err = e.errors()[0]
        where = ".".join(str(x) for x in err["loc"])
        return f"{key}{'.' + where if where else ''}: {err['msg'].removeprefix('Value error, ')}"
    return None


def requires_error(raw: object) -> str | None:
    """Short message if the manifest's `requires` is invalid (None = ok or absent)."""
    return _section_error("requires", AppRequires, raw)


def approvals_error(raw: object) -> str | None:
    """Short message if the manifest's `approvals` is invalid (None = ok or absent)."""
    return _section_error("approvals", AppApprovals, raw)


class AppApprovals(BaseModel):
    """Manifest `approvals`: the app's choices for its approval requests. `outlook_card` = the pending e-mail carries
    Outlook's actionable card (approve/reject inside the e-mail) when the hub has Actionable Messages on."""

    model_config = ConfigDict(extra="forbid")
    outlook_card: StrictBool = False


class AppManifest(CompatibleModel):
    id: str
    name: str | None = None
    version: str | None = None
    limits: dict[str, Any] = Field(default_factory=dict)
    forward_auth_schemes: list[str] = Field(default_factory=list)
    stack: dict[str, Any] | None = None
    runtime: dict[str, Any] | None = None
    api: dict[str, Any] = Field(default_factory=dict)
    mcp: dict[str, Any] = Field(default_factory=dict)
    requires: AppRequires | None = None
    approvals: AppApprovals = Field(default_factory=AppApprovals)
    # the app's own search page for the header box, relative to the app with one parameter left open: "assets?q="
    search: str | None = None

    @field_validator("search")
    @classmethod
    def _search_is_a_page_of_the_app(cls, v: str | None) -> str | None:
        if v is not None and not _SEARCH.fullmatch(v):
            raise ValueError(f"search inválido: {v!r} (página do app com um parâmetro, ex.: assets?q=)")
        return v


_SEARCH = re.compile(r"[a-z0-9][a-z0-9_-]{0,40}(/[a-z0-9][a-z0-9_-]{0,40}){0,3}\?[a-z_][a-z0-9_]{0,30}=")


def search_error(raw: object) -> str | None:
    """Short message if the manifest's `search` is invalid (None = ok or absent): the deployment's Manifest step."""
    if raw is None:
        return None
    return (
        None
        if isinstance(raw, str) and _SEARCH.fullmatch(raw)
        else f"search inválido: {str(raw)[:60]!r} (ex.: assets?q=)"
    )


class AppRecord(CompatibleModel):
    manifest: AppManifest
    upstream: str
    display: dict[str, str] = Field(default_factory=dict)


class AuditEntry(CompatibleModel):
    id: int
    at: int
    actor: str
    icon: str
    title: str
    detail: str
    scope: str


class LoginInput(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=128)


class TokenCreateInput(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    apps: list[str] = Field(default_factory=list)
    actions: list[str] = Field(min_length=1)
    expires_days: int | None = Field(default=None, ge=1, le=365)
