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
        NavItem("_reg", "Cadastros", "box", max_visible=6, children=CADASTROS),  # a long list: 6 show, the rest scrolls
    ), collapsed=True, icon="settings"),
)
```

- A section folds under its title; the one holding the current page opens, `collapsed=True` starts folded, and
  the hub keeps what the person folded.
- An item with `children` is a toggle, not a page: its subpages show under it while one of them is current, or
  with `popup=True` in a menu beside it (on hover or keyboard focus). On a phone the menu shows under the item.
- With the sidebar collapsed, the section titles become a divider and every item with subpages opens as that menu.
- `NavSection(..., icon="settings")`: with the sidebar collapsed the section is **one** icon, and its pages open in
  a menu beside it (the section's name as a header; an item's subpages under the item's name, or alone when the item
  is the section's only one). Use it for long or rarely used sections; leave the everyday ones without an icon, so
  each page stays one click away.
- `max_visible=N` (2 or more) on a `NavSection` or on an item with `children`: N items show, the rest scroll.
- `NavItem(..., icon=…)` on a subpage shows its icon; without one, only the name.
- The sidebar scrolls when it is taller than the window, and a menu beside it always fits in the window.

### Names wider than the sidebar

The default sidebar (204 px) shows about 18 characters of a name, fewer on an item with `children`. For longer ones the
app chooses, for the whole sidebar:

```python
AppInfo(id="contracts", name="Contratos", nav=nav, nav_width=300, nav_overflow="popup")
```

- `nav_width`: width on the desktop, 204 to 320 px (0 = 204). The collapsed sidebar and the phone menu do not change.
- `nav_overflow`: what happens to a name that still does not fit:

| Value | Look | Choose it when |
|---|---|---|
| `"marquee"` (default) | one line cut with "…"; while the mouse is over it, the name slides to its end and back | few long names |
| `"popup"` | one line cut with "…"; on hover or keyboard focus the full name shows in a box beside it | names that must be read at once |
| `"wrap"` | the name breaks onto more lines, always in full | touch screens (no hover), or names that differ only at the end |

For people who ask the system for less motion, the marquee becomes the box. On a touch screen there is no hover: a cut
name stays cut, unless the app uses `"wrap"`.

### How the collapsed sidebar opens

The person collapses and expands the sidebar with the round button on its edge or Ctrl+B, and the hub remembers it.
While it is collapsed, the app chooses how it opens for a moment:

```python
AppInfo(id="contracts", name="Contratos", nav=nav, nav_reveal="overlay", nav_collapsed=True)
```

| `nav_reveal` | Collapsed | Opens | Choose it when |
|---|---|---|---|
| `"edge"` (default) | icons | the mouse on its left or right edge; the page moves aside | the same behavior as the hub's menu |
| `"overlay"` | icons | same edges, over the page, which does not move | wide tables or boards that should not change width |
| `"hidden"` | a line on the window's edge and the button | the mouse on the window's left edge, over the page | the page needs the whole width |
| `"click"` | icons | only the button or Ctrl+B | the sidebar must never open by itself |

- The mouse on an icon does not open it: the option's name shows beside the icon.
- The right edge glows softly while the mouse is on it, in the sidebar's own color.
- Away from it, or with Esc, it closes; the button (or Ctrl+B) keeps it open.
- `nav_collapsed=True` starts it collapsed until the person chooses. Phones and touch keep the menu button.

**Never write the sidebar's HTML yourself** (`{% block sidebar %}` or your own markup): the collapsed sidebar shows
icons only and hides just what the SDK draws (the section titles, the `<span>` of each item). A title of your own or
a label outside a `<span>` sticks out of it, cut. `hub check` refuses it (Contract §30). An adapted app's original
sidebar inside `data-hub-original` is the exception (§29).

Full list and rules: Contract §25 and §30 ([Contract](/developers/contrato)).

## Icons

- The SDK's `icon("box")` draws an SVG (unknown names fall back to `file`); `icon(Markup('<path d="…"/>'))` draws your own.
- Material Symbols come complete from the hub: `<span class="material-symbols-rounded">toggle_off</span>` (also
  `-outlined` and `-sharp`; filled: `font-variation-settings:'FILL' 1` in your `app.css`). Do not bring a copy
  of that font: the hub drops it. A name from data works the same; a name that does not exist shows a marker, and
  `hub check` / `hub dev` point it out (Contract §31).
- Any other icon font or image is yours: put it in `assets/files/` (Contract §3).

## See it with the company's look

`hub dev` copies Settings › Appearance (colors, font, logo, favicon, name) from the hub of `hub login` or `HUB_URL` when it
starts, so the screen looks as it will in staging and production. The `Aparência:` line in the terminal says where the
look came from; without the hub it uses the last copy, and without a login the default look.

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
