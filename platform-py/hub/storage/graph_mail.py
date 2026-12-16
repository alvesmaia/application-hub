"""Microsoft Graph mail: sends as the connection's single service mailbox (`POST /users/{sender}/sendMail`)."""

from __future__ import annotations

import json
from typing import Any, override
from urllib.parse import quote

import httpx

from hub.storage import Steps, StorageError
from hub.storage.graph import Endpoints, GraphClient, SharePointConfig

# Graph's simple sendMail takes up to 4 MB per request; the margin covers the JSON envelope and headers.
MAX_MAIL_BYTES = 3 * 1024 * 1024
_FORBIDDEN = (
    "E-mail: o Graph recusou o envio. Confira se o app registration tem Mail.Send (aplicação, com consentimento "
    "do administrador) e se a política de acesso do Exchange inclui a caixa remetente."
)


class MailClient(GraphClient):
    def __init__(
        self,
        ep: Endpoints,
        cfg: SharePointConfig,
        sender: str,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        super().__init__(ep, cfg, transport)
        self.sender = sender

    async def send_mail(self, message: dict[str, Any]) -> str:
        """`message` is a Graph `message` resource; the copy is not kept in Sent Items. Returns Graph's `request-id`
        ("" when absent): with it the tenant's admin finds the message in Microsoft's logs."""
        payload = json.dumps({"message": message, "saveToSentItems": False}).encode()
        if len(payload) > MAX_MAIL_BYTES:
            raise StorageError(
                "too_large", f"E-mail: {len(payload)} bytes; o limite é 3 MB (mensagem + anexos em base64)."
            )
        url = f"{self.ep.graph}/users/{quote(self.sender, safe='@')}/sendMail"
        headers = {"Content-Type": "application/json"}
        r = await self._call("e-mail", "POST", url, content=payload, headers=headers)
        if r.is_success:
            return str(r.headers.get("request-id", ""))[:80]
        err = self._fail("E-mail", r)
        if r.status_code == 403:
            raise StorageError("forbidden", _FORBIDDEN, detail=err.detail)
        raise err

    @override
    async def test(self) -> list[dict[str, Any]]:
        """Only the token: a real message would land in someone's inbox."""
        s = Steps()
        self._token = None

        async def token() -> tuple[None, str]:
            await self.token()
            return None, f"Token app-only obtido; remetente {self.sender}."

        await s.run("token", token)
        return s.steps
