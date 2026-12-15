"""`hub check` and `hub dev`: Material Symbols names the hub's font does not have (CONTRATO-APP §31)."""

import asyncio

from hub_cli.icon_check import icon_problems, warn_unknown_icons


def test_known_names_pass_in_every_style():
    html = (
        '<span class="material-symbols-rounded">home</span>'
        '<i class="x material-symbols-outlined big">toggle_off</i>'
        '<span class="material-symbols-sharp"> settings </span>'
    )
    assert icon_problems([html]) == []


def test_unknown_name_is_reported_once_with_the_name():
    html = '<span class="material-symbols-rounded">toggel_off</span>' * 2
    assert icon_problems([html, html]) == ["toggel_off"]


def test_other_classes_and_empty_icons_are_not_checked():
    html = '<span class="minha-fonte">toggel_off</span><span class="material-symbols-rounded"></span>'
    assert icon_problems([html]) == []


class FakeApp:
    """ASGI app answering one HTML page."""

    def __init__(self, html: str, content_type: bytes = b"text/html; charset=utf-8") -> None:
        self.html, self.content_type = html, content_type

    async def __call__(self, scope, receive, send):
        await send(
            {"type": "http.response.start", "status": 200, "headers": [(b"content-type", self.content_type)]}
        )
        body = self.html.encode()
        await send({"type": "http.response.body", "body": body[:10], "more_body": True})
        await send({"type": "http.response.body", "body": body[10:], "more_body": False})


def call(app, path="/_frag/demo/") -> list[dict[str, object]]:
    sent: list[dict[str, object]] = []

    async def send(msg):
        sent.append(msg)

    asyncio.run(app({"type": "http", "path": path}, None, send))
    return sent


def test_dev_warns_in_the_terminal_once_and_keeps_the_response(capsys):
    html = '<p>x</p><span class="material-symbols-rounded">toggel_off</span>'
    app = warn_unknown_icons(FakeApp(html))
    sent = call(app)
    call(app)
    err = capsys.readouterr().err
    assert err.count("toggel_off") == 1
    assert "não existe na Material Symbols" in err
    assert b"".join(b for m in sent if isinstance(b := m.get("body"), bytes)).decode() == html


def test_dev_ignores_what_is_not_an_app_page(capsys):
    html = '<span class="material-symbols-rounded">toggel_off</span>'
    call(warn_unknown_icons(FakeApp(html, b"application/json")))
    call(warn_unknown_icons(FakeApp(html)), path="/assets/hub.css")
    assert capsys.readouterr().err == ""
