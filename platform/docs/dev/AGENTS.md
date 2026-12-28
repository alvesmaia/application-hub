# Instructions for agents

You are a coding agent. Follow these steps to create and publish an app on this Application Hub
(`@HUB@`). If the request is a **new** app and does not say what it does, ask before starting. If the app
**already exists**, read [Adapting an existing app](#adapting-an-existing-app) first: the goal is the same app,
with the same pages, URLs, layout, design and behavior, now inside the hub.

`@HUB@` is this hub's address (the hub fills it in when it serves this page). Reading this file from the
repository instead? Ask the user for the hub's address; with no hub at hand, build the CLI from the repository
(step 1).

## 1. Install the CLI

Prerequisite: **uv** and Python 3.12. The CLI comes from this hub's public index:

```bash
uv tool install --reinstall hub-cli --index @HUB@/dev/cli/simple/
hub --version   # hub-cli … (hub X, hub-sdk …): X must be the hub's version (@HUB@/healthz)
```

From 0.47.0 on, the CLI then follows the hub of `hub login` by itself, and so does a `hub dev` left open (it restarts
in an idle moment). Before each commit and when resuming work, run `hub update --check`. If it (or `hub check`) says the
**project's SDK** differs from the hub's, propose the update to the user and run `hub update --sdk` only after they
accept: the SDK goes to production with the app. If it says `AGENTS.md` has no update instructions, suggest
`hub update --setup` in the same way.

**How to use something of the hub: ask the CLI.** `hub docs` reads the documentation of the hub in use (the same
text as @HUB@/developers, always current), so prefer it to memory:

```bash
hub docs                               # index: topic ids (the page path under /developers) and titles
hub docs --search "staging"            # topics that mention every word, with the matching line
hub docs cli/hub-check guias/publicar  # the topics in Markdown
hub docs AGENTS contrato sdk --save    # copies in .hub/docs/ (--all: every page)
```

It also works when your own web fetch refuses the hub's address (an internal host): the CLI uses its own TLS.

Behind a corporate proxy that inspects TLS (the hub's certificate comes from a company CA): install with
`uv tool install --native-tls …` (uv then uses the system's certificate store). The CLI trusts the system store and
the public CAs; if the company CA is not in the system store, point `SSL_CERT_FILE` to a `.pem` file with it. Never
turn certificate checks off. A refused certificate shows "certificado TLS do hub não confiável" with the reason.

`--reinstall` matters: an older CLI can keep the same `hub-cli` number while missing newer SDK features. The
`hub X` part tells which hub it came from. On Windows, stop every `hub dev` before reinstalling ("Access is denied"
on a `.pyd`); in a OneDrive folder add `--link-mode=copy` ("incompatible hardlinks"). Without a hub, from a clone of the repository:
`bash platform-py/scripts/build-cli.sh && uv tool install --reinstall platform-py/dist/cli/hub_cli-*.whl`.

## 2. Create the project

Choose an id (2–32 characters: `a-z`, `0-9`, `-`) and generate the project without prompts:

```bash
hub project create <id-do-app> --stack python-fastapi --yes --json
cd <id-do-app> && uv sync
```

### Version control

`hub project create` starts a git repository with a first commit (`"git"` in the JSON output). Then:

- `"git": "init"` (git has no identity): ask the user for name and e-mail, set them, commit.
- `"git": "skipped"` (git missing): suggest installing git and running `git init`; adapting an existing app without a
  repository: suggest `git init` before changing anything.
- No remote (`git remote` is empty): **suggest** creating one and ask where (GitHub, GitLab, Azure DevOps…). Never
  create a remote repository or push on your own: it needs the user's account and credentials.
- Commit after each step that passes `hub check`, before publishing.

## 3. Read the rules

- The `AGENTS.md` generated at the project root: structure, commands and template rules.
- The app contract: [@HUB@/dev/docs/contrato.md](@HUB@/dev/docs/contrato.md) - what the hub requires of every app.
- References: [CLI](@HUB@/dev/docs/cli.md) and [SDK](@HUB@/dev/docs/sdk.md).

## 4. Develop

- No app JavaScript of your own: screen behaviors use `data-hub-*` attributes.
- Links always use the app's public base (`{{ base }}` in the templates), never a raw `/<id>/…`.
- Every new screen and route comes with a test.
- **Sidebar names that do not fit:** the default sidebar (204 px) shows about 18 characters of a name. When the app has
  longer ones, **ask the developer** how to show them, with these options (`AppInfo`, hub 0.43+; guide:
  [Screens](/developers/guias/telas#names-wider-than-the-sidebar)):
  - widen the sidebar: `nav_width=204` to `320` (px; about 37 characters at 320);
  - and, for what still does not fit, `nav_overflow="marquee"` (default: one line, the name slides to its end and back on hover),
    `"popup"` (one line, the full name in a box beside it on hover) or `"wrap"` (more lines).

  No answer: keep the default and say so. Never cut or abbreviate the names, or style the sidebar in `app.css`.
- **How the collapsed sidebar opens:** by default like the hub's own menu, with nothing to declare: the mouse on its left or
  right edge opens it and the page moves aside. When the developer wants another behavior, offer the options of
  `AppInfo(nav_reveal=…)` (hub 0.45+; guide: [Screens](/developers/guias/telas#how-the-collapsed-sidebar-opens)):
  `"overlay"` (opens over the page), `"hidden"` (no icons, the page gets the whole width) or `"click"` (only the round
  button and Ctrl+B). `nav_collapsed=True` starts it collapsed. Never write JavaScript or CSS of your own for this.
- E-mail: `await hub_sdk.mail.send(to, subject, html=..., attachments=[mail.Attachment(...)])` sends from the
  hub's single service mailbox (Microsoft 365); the app must be bound to the hub's e-mail connection
  ([Contract §22.2](@HUB@/dev/docs/contrato.md)). Never bring your own SMTP/Graph credentials.
- Aprovações (approvals in the hub's Inbox, [Contract §20](@HUB@/dev/docs/contrato.md); SDK of hub 0.26+):
  - single step: `outbox.approval_request(user, approval_id, title, link=…, to_roles=[…])` written in the action's
    transaction, and `sdk.approvals = decide` applying the result once (`approvals.AlreadyDecided` → 409);
  - stages: `stages=[approvals.stage(roles=[…]), approvals.stage(users=[e-mail, …], rule="all")]` (`rule` =
    `"any"`, `"all"` or a number); the app is called once, with the final result and `d.history`;
  - attachments: `att = await approvals.upload_attachment(name, data, content_type)` before the transaction, then
    `approval_request(..., attachments=[att])` (25 MB each, up to 10; production only; every app has the broker);
  - page: by default the app has its own, in the hub's format: `render.install_approvals(app)` (route
    `/<id>/approvals`) and `NavItem("approvals", "Aprovações", "check")` in `AppInfo.nav`. The hub draws the list
    and the side panel (files, stages, comment, Approve/Reject) inside it. `<div data-hub-approvals></div>` puts the
    same list in a template of yours. Only if the user prefers the hub's page: `approvals_nav(app_id)` in the
    sidebar, which opens `/approvals?app=<id>`. Never write a list, a panel or approve buttons of your own;
  - deadline: `approval_request(..., expires_at=datetime(..., tzinfo=UTC))`; past it the request is `expired` and
    `decide` gets `d.status == "expired"` (`decision="expire"`): undo what waited for it, as on a rejection;
  - modal: `approval_request(..., open_in_app=True)` makes the e-mail open the request in a side panel over
    the app's own screen (`?hub-approval=<approval_id>`), instead of the hub's request page;
  - Outlook card (Actionable Messages): optional, per app - `"approvals": {"outlook_card": true}` in the manifest.
    It shows only when the admin also turned it on in the hub (`HUB_AM_*`); otherwise the usual e-mail. The app's
    code is the same with or without it (the decision arrives through `sdk.approvals`); never build e-mails or
    cards of its own.
  - Example: the Service Desk sample app (single step when opening a ticket; 2 stages + attachment from its menu).

## 5. Verify

```bash
hub check   # lint, types, tests, manifest, openapi.json and conformance
hub dev     # local hub with the app in the shell: http://localhost:4173/apps/<id-do-app>
```

`hub dev` shows the app with the **appearance of the connected hub** (Settings › Appearance: colors, font, logo,
favicon, name), read when it starts from the hub of `hub login` (or `HUB_URL`). So run `hub login --hub @HUB@`
before judging a screen, and read the `Aparência:` line it prints: it says whose look is on screen (the hub's, the
last copy when the hub is out of reach, or the default). After a change in Settings › Appearance, restart `hub dev`.
Check with that look, in light and dark: names still fit (the font may be wider) and the app's own `--app-*` colors
read well beside the company's. Only the look is copied: data, users and connections stay local. If it warns that the
CLI and the hub have different versions, run `hub update`.

Repeat until `hub check` is green.

## 6. Publish

Sign the CLI in once: `hub login` prints a link and a code. **Show both to the user** (they approve in the browser,
signed in to the hub); the CLI then acts as that person, with their permissions, for every command. Whenever a
command answers "não autenticado" or "a sessão do CLI expirou", run `hub login` again and relay the link and code.

```bash
hub login --hub @HUB@
hub deploy --env staging --yes
```

CI (no one to approve): a personal token with the **upload** and **status** actions from My account › Access in
`HUB_TOKEN`.

Without access to the hub, generate the package and deliver the `.hubapp` file:

```bash
hub pack --build-dir .
```

Whoever imports it uses Operations › Deployments › Import package in the hub: choose the `.hubapp`, check the preview
(id, version, what it updates), fill in the `requires.variables`/`requires.secrets` fields (empty = keep the hub's
value), choose the environment and deploy. Step by step in the [Publishing guide](/developers/guias/publicar).

### Through the hub MCP (no CLI token)

If you are connected to `@HUB@/mcp` (OAuth or a personal token with the scopes `mcp` and `api:write`) but have no
CLI token: run `hub pack --build-dir .`, call the MCP tool `deployments_upload` (`env` = `staging` or `producao`) and
run the `curl` it returns with the `.hubapp` (one-time link, 10 minutes). Follow with `jobs_get` and
`deployments_list`; production waits for `deployments_approve`, which asks for a `confirm_token`: confirm with the
user before calling again. Step by step in [Publish and operate](/developers/mcp/publish-and-operate).

## Adapting an existing app

The person expects to open the hub and find **their app as it was**: the same pages, URLs, data, layout,
look and behavior. Rewriting it in the template's look, leaving pages out or "improving" its CSS is a failure
even when `hub check` is green. `hub check` and `hub compare` hold you to this - read their messages and fix
what they say; never lower a limit or tick an item you did not do.

### Order of work

1. **Inventory** (`port-inventory.md`, below) with the original running.
2. **Skeleton:** create the project (step 2) next to the original, copy the CSS (`port.json`), fonts, images and
   the sidebar; port **one** page and make it pass `hub compare` (style, structure and components).
3. **The other pages**, one by one, each passing `hub compare` before the next.
4. **Behaviors:** every JavaScript behavior of the inventory, tried by hand on both sides (drag, menus,
   collapse, filters, forms valid and invalid, delete).
5. **Done** (definition below), then publish to staging and write the report.

### 1. Inventory - `port-inventory.md`

At the project root, a checklist `hub check` reads: `- [x]` done, `- [~] … - reason` a deviation (the reason is
required: how the hub does it differently), `- [ ]` still to do (`hub check` fails while one is left).
**The whole app is ported in one go** - there is no "first pass": a page or feature left out stays `- [ ]` and
the work is not done. List, from the running original:

- **Routes** (under a `## Routes` heading): every page, including nested ones (`/tickets/{id}`, `/wiki/new`), with
  the path in backticks and what it shows. A route is never a deviation: `- [x]` (and it must pass `hub compare`),
  or `- [h] … - reason` only when the hub itself provides it (sign-in, API, MCP, notifications, account).
  A deviation that says "not ported" is pending work: `hub check` fails on it.
- **Behaviors:** every piece of the original's JavaScript, with the hub equivalent you will use. Find them in
  the templates and static JS with
  `grep -rnE "addEventListener|onclick=|fetch\(|localStorage|draggable|classList|aria-expanded|showModal|new Chart"`.
  One line each: `- [x] board: drag cards between columns → data-hub-drag`.
- **States:** what the page shows without a click - a column collapsed by default, an open tab, a selected
  filter, an empty state.
- **Data:** the same records on both sides (point the port at a copy of the original's database in `hub dev`).

### 2. The original CSS stays untouched - `port.json`

Copy each original stylesheet byte for byte into the project (e.g. `assets/original/`) and put **every** change
the hub needs (theme selector additions, `.workspace-content` rules, removing the top bar) in one overrides file.
`port.json` at the root:

```json
{
  "original": "../my-original-app",
  "css": [["app/static/css/themes.css", "src/my_app/assets/original/themes.css"],
          ["app/static/css/components.css", "src/my_app/assets/original/components.css"]],
  "app_css": "src/my_app/assets/app.css",
  "overrides": "src/my_app/assets/hub-overrides.css"
}
```

`hub port css` writes `app_css` (the copies in cascade order, then the overrides); `hub check` fails when a copy
differs from the original or `app_css` was edited by hand. A Tailwind app keeps its build: its output is the
"original" CSS, rebuilt with the `content` paths pointing at the new templates.

### 3. Return fragments, keep the layout and the markup

- **Fragments:** drop the app's own `<html>`/`<head>`/`<body>` and top bar: the page is the `workspace`
  fragment (§3 of the [contract](@HUB@/dev/docs/contrato.md)).
- **Markup:** each page template keeps the original page's HTML (the same elements, classes and text) inside
  `{% block content %}`, wrapped in an element with **`data-hub-original`**; the original sidebar's HTML goes in
  `{% block sidebar %}` of `workspace.html`, also inside `data-hub-original` (the hub keeps only its collapse
  button, back link and phone drawer around it). `data-hub-original` keeps the hub's element defaults (heading
  weight and others) out of the original markup. `NavItem`/`AppInfo` remain for the default sidebar of new apps.
- **URLs:** each route keeps its path under `/{id}/…`; nested paths work. Build links with `{{ base }}` (the
  public base, from `hub_sdk.render.public_base`); never flatten routes to `?id=`.
- **Top bar:** what it showed goes where the hub already has it - never a second header inside the app:

  | The app's top bar had | In the hub |
  |---|---|
  | search box (global) | the hub has no global search: keep the app's search as a page of its own (a sidebar item) or, inside a list, as its filter bar (`data-hub-filter` or a `GET` form) |
  | notifications bell, unread counter | the hub's Inbox: `hub_sdk.outbox.notification(user, title, link=…, to_roles=[…] or to_users=[…])` (§20; empty = only the user who caused it), written with `sdk.outbox.in_transaction(conn, ev)` in the action's transaction; no bell of its own. Alerts the original had for other people need `to_roles`; under `hub dev` the user has one role (`hub dev --role "<role>"`, default `Administrador`) |
  | approval workflow (approve/reject, chain of approvers) | the hub's Inbox - see «Aprovações» in [4. Develop](#4-develop) |
  | user menu, profile, logout, language, theme | the hub's header (identity from `x-hub-user`); the app shows none of them |
  | company name / logo | the sidebar brand of the original markup, or `AppInfo(name, tagline, icon)` (tile colors `--app-brand`/`--app-on-brand`, §29) |
  | settings, help, "about" links | items of the app's sidebar |

- **Fonts, icon fonts and images:** copy the files into `assets/files/` (served by `asset_file`, see the
  template's `/{id}/assets/files/{name}` route) and keep the `@font-face` rules with relative URLs
  (`url(files/inter.woff2)`): the hub loads the app's own fonts (the family is renamed `app-<name>` for you).
  Fonts from a CDN must be downloaded (external URLs are refused). A logo inlined as `data:image/svg+xml` is
  refused by the sanitizer: save it as `assets/files/logo.svg` and use `<img src="{{ base }}/assets/files/logo.svg">`.
- **Tokens (§29):** declare `--app-primary`/`--app-on-primary`, `--app-brand`/`--app-on-brand` and the
  `--app-chrome*` roles from the original palette (in the overrides) so the hub's parts around the app match it,
  with their dark values. An app that never had a dark theme may stay light: `#app-root{color-scheme:light}`.
- **Themes:** keep the original's theme selectors as they are; the hub's `<html data-theme>` is `light`, `dark`
  or `auto` (follow the system): where the original has a "system" theme, add `:root[data-theme="auto"]` next to
  it (in the overrides) - never add `light`/`dark` to another theme's block.
- **Full-height pages** (a board whose columns scroll inside): the app's content area in the hub is
  `.workspace-content` (already the viewport's height below the hub header, and it scrolls); rules the original
  aims at its own content wrapper (`calc(100vh - header)`) go to `.workspace-content:has(…)`.
- **Sidebar width and long names:** an original with a wider sidebar keeps its width with `AppInfo(nav_width=…)` (up to
  320 px); if its names wrap onto more lines, `nav_overflow="wrap"`.
- **Sidebar as a rail:** an original whose sidebar opens collapsed keeps it so with `AppInfo(..., nav_collapsed=True)`
  (until the person expands it); the original's own font on buttons and fields is kept (no `!important` needed).
- **Users and roles:** the hub sends the user's login (text) in `x-hub-user` and its roles: store the login as
  text (no foreign key to a `users` table of your own) and map the hub's roles to the original's permissions in one
  place. Ask the owner for the role names; never invent them.
- **Copying the original's data:** a SQLAlchemy `Enum` column stores the member's **name** (`SUBMISSION`), not its
  value (`submission`): convert it when copying, or the hub's code fails on the first read.
- Keep the original `@keyframes` names (the hub prefixes them and their references) and inline SVG.

### 4. Replace the JavaScript, not the behavior

No app JS by default. Each row has a full recipe (original → ported code, the CSS to map, the trap) in
[Adapting recipes](/developers/guias/receitas-adaptacao):

| The app did (JS) | In the hub |
|---|---|
| sidebar collapse, hamburger/drawer | the SDK sidebar has a collapse button on the desktop (`data-hub-menu="collapse"`, remembered per browser) and the drawer on phones (`data-hub-menu="open\|close"`) |
| tabs | `[data-hub-tabs] > [data-hub-tab="#panel"]` |
| modal with a form | keep it a modal: `data-hub-modal="#tpl"` on the button; in `<template id="tpl">` a `<form id="f" data-hub-post="{{ base }}/…" data-hub-target="#f">` with `data-hub-close` on Cancel. Invalid: answer `422` with the form (it replaces itself in the modal). Valid: answer `303` to the page - the modal closes and that page shows |
| "are you sure?" before delete | `data-hub-confirm="Text"` on the form or button, with `data-hub-confirm-title`, `-label` and `-danger` to keep the original wording and color |
| select that filters on change | `<select data-hub-autosubmit>` |
| dropdown, split button ("New ▾"), "⋮" menu | `<button data-hub-dropdown="#menu">` + `<div id="menu" hidden>` with the original markup and CSS |
| collapse/expand kept by the browser (kanban columns, panels; localStorage) | `data-hub-state-class="is-collapsed" data-hub-remember="key"` on the element, `data-hub-class="add\|remove\|toggle"` on the chevron/strip; render the original's default class on the server |
| drag and drop (kanban cards, reordering) with a placeholder | `data-hub-drag="{{ base }}/…"` + `data-hub-drag-id` on the items, `data-hub-dropzone` + `data-hub-drop-name`/`-value` (+ `data-hub-drop-indicator="<original placeholder class>"`) on the lists (§25); map the original's dragging classes to `hub-dragging`/`hub-drop-over` in the overrides; the route answers the move (`before_id`) |
| filter/sort in the table header (funnel per column, spreadsheet style) | `<table data-hub-colfilter>` with `data-hub-col="key"` on each `<th>` (§25): keep the same columns and headers; never swap it for filter fields above the table |
| big list loaded later | `data-hub-get="{{ base }}/…" data-hub-trigger="load"` |
| markdown rendered in the browser | render it on the server |
| dismissible flash message | keep it as it is: the app's own cookies pass through the hub both ways (any name except `hub_*`, no `Domain`), so a cookie flash set on the `303` shows on the next page; a close "×" can be a CSS checkbox (no JS) |
| chart drawn with CSS/JS | keep the CSS bars, or `data-hub-chart` |
| anything else | §25 attributes; only then the reviewed exception of §13.1; otherwise a `- [~]` deviation saying how it works in the hub (never "not ported") |

### 5. Keep Post/Redirect/Get

A valid `POST` answers `303` to the list or the detail (the public base or the app's own path both work): the
hub follows the redirect, shows that page and updates the address bar. Validation errors answer `422` with the
form (use `data-hub-target` to replace only the form). A dependency down (database, broker) answers `503` with
the app's own message (the page, or the row/form with a notice): the hub shows it at once; only its own "app
unavailable" page makes it retry. Audit and notifications go in the same transaction as the
change: `with engine.begin() as conn:` … `sdk.outbox.in_transaction(conn, ev)`. Template variables cannot be
named `conn`, `template`, `active` or `status` (parameters of `render.page`).

### 6. Compare with the original - `hub compare`

With `hub dev` and the original running, for every route of the inventory:

```bash
hub compare <original-url> --routes / /tickets /tickets/60 … --login /auth/login --original-selector .layout
```

(`HUB_COMPARE_USER`/`HUB_COMPARE_PASSWORD` for the original's login form; `--original-selector` = the original's
sidebar + content, without its top bar; when it is only the content, e.g. `main`, add
`--hub-selector .workspace-content` so the hub side also leaves out its sidebar and shell controls.) Per page it measures, and fails on any of:

- **style** (fonts, palette, radii, counts) above `--max-diff` (15%);
- **structure:** a table column missing or added, a field the original does not have (or lost), a broken image
  (a field is known by what the reader sees - its label, `aria-label` or placeholder - so the `name` a
  server-driven form needs is not a difference);
- **components** below `--min-components` (90%): each element of the original, paired with the hub's by tag,
  classes and own text, must have the same computed style (color, background, font, size, weight, padding,
  border, radius; sizes within a few pixels). The report lists each one that differs, e.g.
  `h2|lookups: weight 700 → 800` - fix it in the overrides (or the markup) and run again.

`.hub/compare/index.html` shows each page side by side with what differs. Never lower a limit to pass.
Each run is saved in `.hub/compare/results.json` with a stamp of the project's files: **`hub check` fails while a
`- [x]` route has no passing compare, or the code changed after it** - run `hub compare` on every route again at
the end.

Pieces of the original the hub itself provides (its sidebar collapse button, the original's header filter icons
replaced by the `data-hub-colfilter` funnel, an environment badge) are declared in `port.json`, each with its
reason, and left out of the component match (the run prints how many):

```json
"compare_ignore": [{"key": "button.sidebar-collapse-btn|", "reason": "the hub's collapse button"},
                   {"key": "span.ms|filter_alt*", "reason": "data-hub-colfilter funnel"}]
```

Only for those pieces - never for something you did not port.

### Traps seen in real ports

- Re-implementing `public_base` (or any SDK helper): links lose `/staging` and staging pages land in production.
- Editing the original CSS "to fit": every change goes to the overrides (`hub check` fails otherwise).
- Adding `light`/`dark` to the original's "system" theme block: the light theme's colors are lost.
- A board or a full-height page growing to the tallest column: map its height rule to `.workspace-content:has(…)`.
- Filter fields above a table whose original had filters in the header: use `data-hub-colfilter`.
- Invented sample data: compare against the original's own records. Copying them again into the `hub dev` SQLite
  database: stop `hub dev` first (concurrent writes corrupt the copy).
- Several agents on one port: one agent per area, each with its own files; only the coordinator edits `app.py`,
  `port.json`, `manifest.json` and `port-inventory.md`, and nobody edits while the final tests run.
- A class of the original with the same name as one of the hub kit's (`data-table`, `card`, `btn`…): the kit's
  rules apply too; `hub compare` shows the differing properties - neutralize them in the overrides.
- Dropping small things that need JS (a "+" in a column header, a caret, a kebab): they are in the inventory and
  have a kit equivalent.
- An old `hub dev` still holding the port: the new one stops with "a porta … já está em uso" and the command that
  finds the process; stop it before starting again.
- Comparing only the first page: every route of the inventory goes through `hub compare`.
- Stopping after the easy pages and marking the rest `- [~] not ported`: the work is the whole app; `hub check`
  fails on it.

### Done

- `hub check` green: every route `- [x]` (or `- [h]`), no `- [ ]`, the original CSS untouched, and a passing
  `hub compare` of the current code on every `- [x]` route.
- Every behavior tried on both sides; dark theme and phone layout checked.
- Published to staging; the final report has: the routes with their `hub compare` numbers, every `- [~]` deviation
  with its reason, and what you could not verify.

A full example, with the code that changed: [Adapting an existing app: the Frota+ example](/developers/guias/adaptar-app).

## Rules

- Never commit secrets (`.env`, tokens, keys); never write the token to project files.
- Production (`--env production`) only with approval in the hub - publish to staging and request the approval.
  A port (`port.json`) goes to production only when the port step of `hub check` passes; staging takes it before.
