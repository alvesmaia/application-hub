# Screen patterns (`data-hub-*`)

Apps have no JavaScript of their own. The hub interprets attributes in the HTML of the fragments.

| Attribute | What it does |
|---|---|
| `data-hub-get` / `data-hub-post` | fetches or sends and inserts the response (`data-hub-target`, `data-hub-swap`) |
| `data-hub-trigger` | `click`, `submit`, `change`, `input`, `load`, `every 5s` |
| `data-hub-confirm` | confirmation before the action |
| `data-hub-modal` | opens a `<template>` in a hub modal |
| `data-hub-toast` | short message after the action |
| `data-hub-filter` | filters the rows of a table |
| `data-hub-table`, `data-hub-sort` | pagination and sorting on the client |
| `data-hub-copy`, `data-hub-copy-from` | copy to the clipboard |
| `data-hub-tabs`, `data-hub-tab` | accessible tabs |
| `data-hub-validate` | validation messages next to the field |
| `data-hub-chart` | hub chart |
| `data-hub-sse`, `data-hub-ws` | real-time via SSE or WebSocket, with fallback polling ([Real-time](/developers/guias/tempo-real)) |

Example:

```html
<form data-hub-get="{{ base }}/lista" data-hub-target="#lista" data-hub-swap="innerHTML" data-hub-trigger="input">
  <input name="q" aria-label="Buscar">
</form>
<div id="lista"></div>
```

`data-hub-confirm="Excluir o cartão?"` goes on the `<form>` or on the submit button (also on links and on buttons with
`data-hub-post`). The hub shows its own dialog before sending.

Ready-made hub classes: buttons `primary-button`, `secondary-button`, `danger-button` and `icon-button`;
panels `hub-panel` and `hub-panel-head`; forms `hub-form-grid`, `form-field` and `hub-actions`; notices
`hub-notice` (+ `hub-notice-error`; in apps only - hub screens use a muted line, never a banner); tables `data-table` inside `hub-table-scroll`; empty `empty-state`. The
model from `hub project create` uses all of them. Colors only through tokens (`var(--…)`).

Fields inside `form-field` (`input`, `select`, `textarea`) take their height, padding and chevron from the hub: do not set `height`, `padding` or `line-height` on them in the app's CSS. Before hub 0.29.1 a `select` there showed its text cut in half; an app that patched it with its own `height`/`padding` rule should drop that rule.

The SDK's sidebar has no help card (removed in hub 0.29.3: its button only showed a toast and contacted no one).
An app that needs one writes it in its own `{% block sidebar %}`, with a real destination (its help page, a support
link). The bottom keeps "Conectado como …" (`AppInfo(help_card=False)` hides it in an adapted app).

## Sidebar sections and nested pages

`AppInfo.nav` takes items (`NavItem`, under the single "Navegação" title) or sections (`NavSection`), not both:

```python
from hub_sdk.render import AppInfo, NavItem, NavSection

nav = (
    NavSection("Operação", (
        NavItem("panel", "Painel", "dashboard"),
        NavItem("_seals", "Lacres", "box", children=(NavItem("stock", "Em estoque"), NavItem("used", "Aplicados"))),
    )),
    NavSection("Administração", (
        NavItem("_access", "Acessos", "users", popup=True, children=(NavItem("users", "Usuários"),)),
    ), collapsed=True),
)
```

- A section folds under its title; the one holding the current page opens, `collapsed=True` starts folded, and
  the hub keeps what the person folded.
- An item with `children` is a toggle, not a page: its subpages show under it while one of them is current, or
  with `popup=True` in a menu beside it (on hover or keyboard focus). On a phone the menu shows under the item.
- With the sidebar collapsed, the section titles become a divider and every item with subpages opens as that menu.

Full list and rules: Contract §25 ([Contract](/developers/contrato)).

## Test without a browser

The right way is to open the screen in the hub (`hub dev` and then `/apps/<id>`). For a quick test from the command line,
call the **fragment**, not the page: the hub's forms send to `/_frag/<id>/…`. The page `/apps/<id>/…`
does not accept POST (`405`), and the fragment requires the headers the shell sends - without them you get `403`, and a POST
without an `Idempotency-Key` of 8 to 128 characters gets `400`.

```bash
hub dev &                                     # http://localhost:4173
H='-H Origin:http://localhost:4173 -H Sec-Fetch-Site:same-origin -H X-Requested-With:XMLHttpRequest'
curl -s $H http://localhost:4173/_frag/<id>/                      # initial fragment
K="-H Idempotency-Key:$(date +%s)-teste"      # POST: key of 8 to 128 characters
curl -s $H $K -d "name=Arroz&quantity=2" http://localhost:4173/_frag/<id>/itens
```

Replace `<id>` with the app id. The `hub check` conformance uses exactly these routes.
