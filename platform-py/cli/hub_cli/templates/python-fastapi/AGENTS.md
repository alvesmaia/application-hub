# AGENTS.md - __APP_NAME__ (`__APP_ID__`)

Application Hub app. Guide for code agents (Claude Code, Codex…) and people.

## Stack

Python 3.12 (`uv`), FastAPI, Jinja2 (SSR), `hub_sdk` (hub SDK, in `vendor/`), SQLAlchemy Core + Alembic
(`hub_sdk.db`: SQLite in `.hub/dev.db` in dev, Postgres on the hub - same code), Pydantic v2 at the edges.
Quality: ruff (includes the `S` rules), ty, pytest + pytest-cov (80% floor).

## Commands

| Command | What it does |
|---|---|
| `hub dev` | Lightweight local hub (shell, gateway, simulated identity) + app with reload at `http://localhost:4173/apps/__APP_ID__`, with the appearance of the hub of `hub login` - no Docker, no Postgres |
| `hub check` | ruff, formatting, ty, pytest + coverage, manifest, local conformance and `openapi.json` |
| `hub deploy --env staging` | Packs and sends to the hub (production: `--env production`, stays pending approval) |
| `hub pack` | Builds the `.hubapp` for the manual import on the Deployments screen (Import package: preview, variables/secrets, environment) |

First time: `uv sync`. Run `hub check` before every commit.

**How to use something of the hub** (a `data-hub-*` behavior, the SDK, approvals, storage, staging…): ask the CLI,
which reads the documentation of the hub in use - the same text as its /developers page, always current. Prefer it
to memory: `hub docs --search "texto"` finds the topic, `hub docs <id>` prints it, `hub docs` lists every topic.

<!-- app-hub:updates -->
## App Hub updates

The `hub` CLI updates itself to the version of the connected hub. Before each commit and when resuming work, run
`hub update --check`. If the project's SDK is out of date, propose the update to the person and run
`hub update --sdk` only after they accept: the SDK goes to production with the app.
<!-- /app-hub:updates -->

## Conventions

- Routes under `/__APP_ID__/…`; the browser sees `/apps/__APP_ID__/…`. **Every link/`action`** uses `{{ base }}` (comes from the `x-hub-base` header) - never a bare `/__APP_ID__/…`.
- Screens = HTML fragments with the workspace (`templates/*.html` extend the SDK's `workspace.html`) and the hub classes (`app-page-header`, `content-panel`, `data-table`, `form-field`, `primary-button`, `metric-card`…). Colors only through tokens: rules use `var(--…)`; literal colors (hex) appear only where `assets/app.css` declares the app's `--app-*` tokens (contract §29).
- Screen behavior only through `data-hub-*` attributes (contract §25: modal, confirmation, filter, toast, poll…).
- Sidebar only through `AppInfo(nav=…)`: `NavItem` (with `children`, `popup`, `max_visible`) or `NavSection` (with `icon`, `max_visible`, `collapsed`); see the "Telas" guide. Long or rarely used sections get an `icon` (one entry in the collapsed sidebar); long lists get `max_visible`; names over ~18 characters do not fit the default width: ask the developer between a wider sidebar (`AppInfo(nav_width=204–320)`) and what a cut name does (`nav_overflow="marquee"` slides on hover, the default; `"popup"` shows it beside; `"wrap"` breaks the line). How the collapsed sidebar opens: `nav_reveal` (`edge` = like the hub, `overlay`, `hidden`, `click`).
- Icons: the SDK's `icon("name")` (SVG) or your own SVG. Material Symbols are served complete by the hub: write `<span class="material-symbols-rounded">toggle_off</span>` (also `-outlined`, `-sharp`) and never bring a copy of that font; `hub check` refuses a name that does not exist (contract §31).
- `method="post"` forms: the hub submits via XHR. Valid: answer `303` to the list or the detail (Post/Redirect/Get; the hub follows it and updates the address bar). Invalid: `422` with the form and the messages.
- Audit and Inbox notifications: `sdk.outbox.in_transaction(conn, ev)` inside the action's `with engine.begin() as conn:` (see `store.add_item`), so the event commits with the action; `hub_sdk.outbox.notification(..., to_roles=[…])` picks who receives it (empty = only the user who caused it).
- Approvals (`outbox.approval_request`): the app has its own approvals page in the hub's format: `render.install_approvals(app)` and `NavItem("approvals", "Aprovações", "check")`. Never a list, panel or approve buttons of your own. The hub's page (`approvals_nav(app_id)`) only if the person prefers it. Guide: `hub docs guias/aprovacoes`.
- Inputs (forms and API) are validated by Pydantic models. JSON API under `/__APP_ID__/api/v1/*`, each route with an `operation_id` (becomes an MCP tool); RFC 9457 errors (`hub_sdk.api.problem`); `require_user` requires an identity.
- Database schema only through Alembic migrations in `src/__PKG__/migrations/versions/` (applied on startup).
- What the app needs from the hub goes in `manifest.json` → `requires` (`database`, `storage`, `variables`, `secrets`).
- Files: `hub_sdk.storage.connection("<name>")` (under `hub dev` it writes to `.hub/storage/`).
- Readiness: `GET /__APP_ID__/_hub/ready` (already installed by `HubSdk`).

## Dashboards (light BI)

- `hub_sdk.dashboards` (extra `hub-sdk[dashboards]`; ready-made template: `hub project create <id> --template dashboard`):
  `Dataset` (SQL with `:name` parameters against an SQL connection), `Param` (query-string filters, validated), `Dashboard.load` (cache per filter combination, `ttl`), `kpi`/`kpis`, `line_chart`/`area_chart`/`bar_chart`/`pie_chart`/`donut_chart` (SVG rendered on the server, colors via tokens - light/dark), `table` (hub filter and pagination), `filters_form` (`<form method="get">`), `export_links` + `export_response` (CSV/XLSX).
- Data source: `hub_sdk.sql.connection("<name>")` - on the hub, an SQL connection from Administração › Conexões (PostgreSQL, MySQL/MariaDB, SQL Server) bound to app × environment, through the broker (read-only, row and time limits, audit without data; the app never sees the password); under `hub dev`, `.hub/connections.toml` (a copy of `dev/connections.toml`; example SQLite from `dev/<name>.sql`). The app's own database: `hub_sdk.sql.from_engine`.
- Portable, parameterized SQL (no f-strings with user values). The dashboard CSS (`dash.CSS`) ships with the `app.css` the app serves. Export via a `download` link to `/_frag/__APP_ID__/…`.
- Guide: `DASHBOARDS.md` (on the hub: Desenvolvedores).

## Forbidden

- Custom JavaScript, inline `<script>`, `on*=`, or `style=` with literal colors.
- Secrets in code, in `.env.example`, in HTML, logs, or API responses.
- Links without the public base, `<html>/<head>/<body>` in fragments, own `hub_*` cookies.
- Changing the schema without a migration; SQL built with f-strings (use SQLAlchemy Core).
- Running as root or writing outside `/scratch` in the image.
- Writing the sidebar's HTML yourself (`{% block sidebar %}`, own titles or labels outside a `<span>`): it breaks the collapsed sidebar and `hub check` refuses it (contract §30).

Full contract: `CONTRATO-APP.md` (on the hub: Desenvolvedores → Contrato do app).
