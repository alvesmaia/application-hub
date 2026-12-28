# Changelog

Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions: [SemVer](https://semver.org/).
The hub version lives in `platform-py/hub/__init__.py` (= `platform-py/pyproject.toml`) and appears in `GET /healthz`.
Update procedure: [`docs/ATUALIZACAO.md`](docs/ATUALIZACAO.md). New release: `bash platform-py/scripts/release.sh <version>`.
Versions 0.x = pre-1.0: the API may change between minor versions.

## [Unreleased]

## [0.49.0] - 2026-12-28

### Added

- Connections: a red dot beside the name of a connection whose last test failed.

## [0.48.1] - 2026-12-28

### Fixed

- Users: the buttons of the Actions column are centered in the row and aligned with the column's title, and the line
  between rows no longer has a step there.
- `hub pack` and `hub deploy` leave out what the project's `.dockerignore` excludes: local spreadsheets, notes and data
  no longer travel in the package.
- Installer on Windows (Git Bash): the diagnosis no longer reports network failures that do not exist.
- Service Desk: the notice of a decision reads "aprovou/recusou o seu pedido".

## [0.48.0] - 2026-12-28

### Added

- Apps: an approvals page of their own in the hub's format, with only their requests. `Renderer.install_approvals(app)`
  in the SDK, or `<div data-hub-approvals></div>` in any template. The hub's page filtered by the app
  (`approvals_nav`) stays as an option.
- Inbox and Approvals: a click on any item opens a side panel with the description, status, files, stages, history and,
  for whoever may decide, the comment and Approve/Reject. The list shows how many files a request has.

### Changed

- Inbox and Approvals: cleaner rows in two lines. "Mark as read" and "Archive" are icons shown with the mouse on the row;
  the unread bar no longer joins one row to the next; "Awaiting decision" is now "Pending".
- `?hub-approval=<id>` on an app page opens the side panel instead of a modal.
- Service Desk: "Approvals" is the app's own page, with real requests instead of the made-up ones.

## [0.47.0] - 2026-12-24

### Added

- CLI: follows the version of the connected hub (`hub login`) by itself. It checks at most once an hour, installs the
  new version beside the one in use and never stops a command; off in CI and with `hub update --auto off`.
- `hub dev` left open restarts itself on the new version in an idle moment, and goes back if it does not start.
- `hub update` (CLI now), `--check` (what is out of date), `--sdk` (the project's SDK, then its tests) and `--setup`
  (update instructions in the project's `AGENTS.md`; new projects already have them).
- `hub check` warns when the project's SDK differs from the hub's.

## [0.46.1] - 2026-12-24

### Added

- Approvals guide: how to test a request in `hub dev`, and that staging does not generate requests.

## [0.46.0] - 2026-12-24

### Added

- Connections: a click on a row opens a side panel with the whole connection (last test step by step, links, target,
  credential without the secret, limits) and its actions. A failed test keeps its steps there.

### Changed

- Connections: the table shows only name, description, type and links; the actions moved to the row's "⋯" menu.
- Connections: storage provisioned by the hub is listed with the others, as "Hub storage", and created from
  "New connection"; the separate section is gone. Editing it changes the description and limits only.
- Connection forms: links, anonymous links and allowed operations are lists in a box that scrolls (a column per
  environment, the chosen ones first, a search when there are many applications).
- API: deleting or rotating a connection that belongs to a provisioned storage answers 409 (use deprovision).

### Fixed

- Connections: with connections registered, the action buttons piled up and were cut.

## [0.45.0] - 2026-12-23

### Added

- Hub menu and app sidebars: collapsed, they open while the mouse is on their left or right edge and close when it leaves;
  the right edge glows softly in the sidebar's color. The round button and Ctrl+B still keep them open or collapsed.
- SDK: `AppInfo(nav_reveal=…)` chooses how the app's collapsed sidebar opens: `"edge"` (default, as the hub's menu),
  `"overlay"` (over the page), `"hidden"` (no icons, over the page from the window's edge) or `"click"` (only the button).
- Developer guide for agents: the options above, to offer when the developer wants another behavior.

### Changed

- Collapsed hub menu and app sidebars: the mouse on an icon shows the option's name beside it. Apps built with an older
  SDK get this and the opening on the edge too.

## [0.44.0] - 2026-12-23

### Added

- `hub dev` shows the app with the appearance of the connected hub (Settings › Appearance: colors, font, logo, favicon,
  name, subtitle, collapse icon), read at start from the hub of `hub login` or `HUB_URL`. Out of reach: the last copy;
  signed out: the default look. It warns when the CLI and the hub have different versions.
- Hub: public `GET /assets/look.json` with the appearance fields and the hub's version (no other setting).
- Developer guide for agents: check the screens with the company's look, in light and dark.

### Fixed

- A partial `admin.json` (missing sections) no longer stops the hub from starting.

## [0.43.0] - 2026-12-22

### Added

- SDK: `AppInfo(nav_width=…)` widens the app's sidebar (204 to 320 px) and `AppInfo(nav_overflow=…)` chooses what
  happens to a name that still does not fit: `"marquee"` (default, slides to its end and back on hover), `"popup"` (full name beside it) or
  `"wrap"` (more lines).
- Developer guide for agents: when names do not fit the sidebar, ask the developer which of these options to use.
- SDK: a subpage (`NavItem` in `children`) shows its icon when it has one.

### Changed

- App sidebars: names stay on one line, cut with "…", and slide to their end and back while the mouse is over them. Apps built with
  an older SDK get it too; `nav_overflow="wrap"` keeps the line breaks.

## [0.42.1] - 2026-12-21

### Fixed

- Developer portal: the custom sidebar background (Settings › Appearance) now applies in the light theme; the portal's
  own transparent background used to win the cascade and left light text on a light page.
- E2E: the table no-wrap check skips empty tables (fresh instance with no tasks).

## [0.42.0] - 2026-12-21

### Added

- `hub project create` starts a git repository with a first commit (never a remote); `"git"` in the JSON output.
- Developer guide for agents: version control step - suggest a remote repository when there is none, never create
  one or push on their own; commit after each green `hub check`.

## [0.41.0] - 2026-12-18

### Added
- Settings › Appearance (first tab): platform name, subtitle, logo (wide logos allowed), favicon, header color, brand
  color (the whole palette follows it), sidebar color and selected item, collapse button icon and color, font (preset
  or custom family) and font file, with a live preview and a "Code" box (`key: value` per line) to paste a whole look.
  The theme reaches the developer portal and the apps' shell; apps that declare their own `--app-*` tokens keep them.
- Brand files are served at `/assets/brand/{logo|favicon|font}` (type checked by content, sandboxed SVG).
- Governance › Versions: what changed in each version (from this CHANGELOG), each item linked to its commit, the
  installed version marked and, with `HUB_UPDATE_CHECK=1`, the newer releases and their notes on top.

### Changed
- Settings: "General" is now "Language and region". In-page tab keys are English (`?tab=appearance`, `language`,
  `applications`, `security`, `usage`, `observability`, `pre-restore`, `history`); the old keys still work.
- Hub CSS no longer hard-codes the default blue: accent fills come from tokens.
- Page header: the section name above the title is gone, and the title itself opens the page's info panel (the
  "i" beside it is gone; the small "i" inside sections lost its circle). The header has no bottom border.
- Tables never wrap: long text ends in "…" with the full value on hover, and columns fit the width (no horizontal
  scrollbar on desktop).
- Developer portal (`/developers` and its pages): English in every language, like the hub screens - sidebar,
  breadcrumbs, "On this page", "Copy prompt", page titles, the agent prompt and `/dev/llms.txt`. URLs stay the same.

### Fixed
- Styled file inputs inside tabs that are closed when the page opens.

## [0.40.6] - 2026-12-18

### Changed
- User menu: the environment is a dropdown (Production / Staging) and the sections (who, environment, links, sign
  out) are split by one full-width line each.
- Temporary password (new user, read-only database account): "Generate another" and "Copy" are icon buttons beside
  the field, as tall as it.
- Applications: the card's "i" is gone; a click on the card (or its title, by keyboard) opens a side panel with the
  app's description, version and, for admins, its stack, plus "Open application".

## [0.40.5] - 2026-12-17

### Changed
- In-page tabs are English in every language too: Settings (General, Applications, Security and keys, Usage),
  Health (Services, SLOs, Observability), Backups (Policies, History, Pre-restore copies), Deployments (History,
  Import package, Pipeline and CI) and the container panel (Overview, Linked variables, Logs, Inspect).

## [0.40.4] - 2026-12-17

### Fixed
- Collapsed sidebar: the groups show their icon again, so hovering them opens their items (the expanded sidebar
  keeps groups without icons).

## [0.40.3] - 2026-12-17

### Changed
- Every hub screen uses English names in every language: sidebar groups (Access, Applications, Operations,
  Governance) and items, page titles, the line above the title and the tabs (Variables/Connections,
  Inbox/Approvals, Profile/Security/Access). The developer portal keeps its own languages.

## [0.40.2] - 2026-12-17

### Changed
- Screen names are the same in every language: "App settings" (Variables), "Deployments", "Users and roles"
  (tabs Users, Roles, Database access), "Tasks", "Health" and "Logs and audit" (tabs Logs, Audit) - sidebar,
  page title and tabs.

### Fixed
- Variables page: the Variable column has a fixed width and long names end in an ellipsis (full name on hover);
  Description takes the remaining width again (a leftover rule shrank it to 68 px).
- Variables page: truncated values show the full shown value on hover (secrets stay masked).

## [0.40.1] - 2026-12-17

### Fixed
- Deploys page without history shows an empty state instead of bare table headers.
- Conformance suite: waiting for the hub to come back accepts a container without a healthcheck (isolated
  instance: about 3 minutes less).
- `iso-instance.sh down` also removes the `app-hub-iso-*` images it built.

## [0.40.0] - 2026-12-17

### Changed
- Variables page (`/admin/env`): a row opens a side panel already in edit mode; no actions column, no separate
  search box. Columns Variable, Type, Application (a counter with the apps and environments on hover), Value and
  Description; 25 per page. Deleting asks for confirmation.
- Variables have an optional description (up to 500 characters) in the screen, `/api/v1` and MCP.
- Type names are the same in every language: Public, Secret, Connection string, Internal.
- Platform variables (`HUB_APP_ID`, `PORT`) and the ones the hub keeps (`DATABASE_URL_<APP>`,
  `HUB_INTERNAL_TOKEN_<APP>`, …) are listed read-only as "Internal", with a built-in description.
- Column filters work like a spreadsheet: the header is the button (count, sort mark), the menu sorts, searches,
  has a tri-state "Select all" and applies each click at once; "Clear filters" sits right above the table.
  `HubKit.paginate` shows the server pager (range, pages, items per page with `data-hub-page-sizes`).
- Variable names: one limit of 80 characters for the screen, `/api/v1` and MCP (the screen took 128).
- Restart-pending panel lists only apps with a running container; with none, it is hidden.
- Sidebar section groups have no icon.

### Fixed
- Kit texts (`js.kit_*`) now follow the page language.

## [0.39.3] - 2026-12-17

### Changed
- Outlook card on approval e-mails is now opt-in per app: manifest `"approvals": {"outlook_card": true}` (default
  `false`), on top of `HUB_AM_*` in the hub. Apps that did not ask get the usual e-mail even with the hub configured.
  The deploy's Manifest step and `hub check` refuse a malformed `approvals`. The Service Desk sample app opts in.

### Fixed
- An app's page answering its own 503 (e.g. a dependency down) shows the app's message at once instead of
  "restarting" and retrying; the rule lives in one place (`Policy.retriable` in `hub.js`) for pages and forms.

### Docs
- App contract: an app's own 503 is final; only the gateway's "app unavailable" page, 502/504 and network failures
  are retried.
- Approvals guide: the Entra app must issue v1 tokens; "Test Users" scope to try Outlook cards; the card on a staged
  request.
- Agents guide (`AGENTS.md`): deadline, modal (`open_in_app`), the Outlook card per app, and the app's own 503.

## [0.39.2] - 2026-12-16

### Fixed
- An app's own 503 answer to a form (e.g. the Service Desk's two-stage request without the storage broker) shows its
  message at once; before, the shell sent the form again four times (~15 s) as if the app were restarting. Only the
  gateway's "app unavailable" page (and 502/504/network failures) is retried.
- A plain-text refusal from the hub (e.g. the gate's 403) shows its own message instead of a generic error.

### Docs
- `docs/IMPLANTACAO.md`: load measurement of 16/12 for v0.38.0 and v0.39.1 on the isolated instance.

## [0.39.1] - 2026-12-16

### Fixed
- Outlook approval card: on a staged request it shows the stage it waits on ("Etapa 2 de 2") and keeps
  Approve/Reject only for who may decide that stage now; "Decidido por" only on the final result.

## [0.39.0] - 2026-12-16

### Added
- Approval deadline: `approval_request(..., expires_at=…)`; past it the request becomes `expired`, the requester
  gets an e-mail and the app's decision endpoint gets `{"decision": "expire"}` (retried for a day). The request's
  page shows the deadline; `approvals.status()` returns `expires_at`.
- Approval as a modal over the app: `?hub-approval=<approval_id>` on any app page opens the request's card (approve or
  reject there, in the hub); `approval_request(..., open_in_app=True)` makes the e-mail's button open the app's link
  that way. The service desk uses it.
- Outlook Actionable Messages on the approval e-mails (optional, off by default): with `HUB_AM_ORIGINATOR`,
  `HUB_AM_AUDIENCE` and `HUB_AM_TENANT`, the pending e-mail carries a card that refreshes on open and approves or
  rejects inside Outlook (`POST /am/approvals/{ticket}`, Entra token + per-recipient ticket).

### Fixed
- The runtime probe no longer shares an in-flight daemon read across event loops ("attached to a different loop"
  on a second test client).
- Service desk: the requester may approve their own ticket when `HUB_APPROVALS_ALLOW_SELF=1` (the hub's switch).

## [0.38.0] - 2026-12-16

### Added
- Approval e-mail status: the hub keeps the result of each e-mail about a request - pending to the approvers and
  the outcome to the requester - with the HTTP status, Graph's `request-id` and the reason; the app reads it on
  the broker (`GET /_hub/approvals/{approval_id}`) or with `hub_sdk.approvals.status(approval_id)`.

## [0.37.0] - 2026-12-16

### Added
- Outbox receipt: the hub's confirmation carries what became of each event - `recorded`, `published` (with the
  Inbox item), `discarded` (with the reason) or `ignored`; the SDK keeps it in `hub_outbox.receipt` and
  `Outbox.receipt(event_id)` returns it, so an app knows whether its approval request reached anyone.
- E-mail receipt: `POST /_hub/mail` answers with a receipt (id also in the audit trail, Graph's status and
  `request-id`, recipients, time) and `hub_sdk.mail.send` returns it as `MailReceipt`.
- `hub docs` is the hub's documentation for agents, always the one of the hub in use and the same Markdown as
  /developers: `hub docs` lists every topic (id = the page path under /developers), `hub docs <id>…` prints them,
  `hub docs --search "texto"` finds the topics that mention every word (`--json` for both), `--save [--all]` writes
  copies to `.hub/docs/`. Hub endpoints: `/dev/docs/index.json`, `/dev/docs/topic/<id>`, `/dev/docs/search.json`
  (public like `/dev/docs`). The agent guides tell agents to ask the CLI how to use something.

### Changed
- `hub docs <names>` prints the topics instead of saving them; saving is `--save` (old: `hub docs AGENTS contrato
  sdk` wrote `.hub/docs/`).
- Environment mode in the user menu: **Env: Produção | Staging** (only with `editar_configuracoes`) replaces
  "Abrir em staging / Voltar à produção" and the staging bar. On the hub's screens it shows only the apps of that
  environment (Applications, Home, apps menu), linked there and with that environment's version, and filters
  Connections and Variables by their bindings (unbound items always show; the pending-restart panel and the APIs are
  not filtered; whoever manages them without the permission sees everything). Home's status widget is production
  only.

### Fixed
- An app could not open from Applications: the staging cookie redirected every `/apps/<id>` to staging, apps
  without a staging version included, and apps deployed only in staging were listed as production apps. Now the URL
  fixes the environment (`/apps/<id>` = production, `/staging/apps/<id>` = staging), opening a staging link never
  changes the mode, and switching inside an app goes to Applications when the app does not exist in the target.
  A stale staging cookie of someone without the permission is ignored.

## [0.36.0] - 2026-12-15

### Fixed
- App WebSockets that only push to the browser (live feeds) no longer drop every `HUB_WS_IDLE_SECS`: the idle clock
  now counts messages in both directions, and dead peers are found by the protocol ping (20 s).

## [0.35.0] - 2026-12-15

### Added
- Inbox flood limit: items from an app's outbox are capped per app (`HUB_INBOX_APP_RATE`, 120/min) and per app and
  recipient (`HUB_INBOX_RCPT_RATE`, 30/min); the excess is confirmed, discarded and logged as WARN.

### Fixed
- The app contract and the architecture FAQ described protections the Python hub does not have (WebSocket ping
  `HUB_WS_PING_SECS`, upload memory ceiling `HUB_STORAGE_BUFFER_MB`, `HUB_GRAPH_CONTENT_HOSTS`, per-app Inbox
  retention): now they say what the hub does.

## [0.34.0] - 2026-12-15

### Added
- User menu inside an app: **Abrir em staging** (same page in staging, when the app has a staging version) and, in
  staging, **Voltar à produção** - for whoever may see staging (`editar_configuracoes`). The publishing guide's
  "environment selector" now exists.

### Fixed
- **Aplicar (reiniciar)** after a variable change ignored the environment: the button always targeted production, so
  an app deployed only in staging recreated nothing it should (or, with a base spec, could create a production
  container), and the staging row of Containers also restarted production. Now the restart-pending mark is per app ×
  environment (a variable bound only to staging marks only staging), the Variables and Connections panels list each
  pending environment with the container it recreates, the button only appears where that container exists ("sem
  container ativo" otherwise), the apply refuses with 409 when the container is missing (never creates one) and the
  mark is cleared only after that target's apply succeeds. Marks saved by older versions count for both environments.

## [0.33.0] - 2026-12-15

### Added
- `HUB_APPROVALS_ALLOW_SELF=1` (off by default): the requester may decide their own approval request, single-step
  or staged, and gets the "pending" e-mail - to test a flow with one account. The audit trail marks it
  ("auto-aprovação"). Access requests are never self-granted. An app with its own requester rule (like the Service
  Desk sample) still refuses it.

## [0.32.0] - 2026-12-15

### Added
- Developer portal: **MCP** section (`/developers/mcp`) - connect Claude Code, GitHub Copilot or VS Code to the hub,
  personal token and `hub mcp`, publish and operate, destructive tools, errors, the tool list and the app's tools.
  The app guide (`/developers/guias/mcp-api`) keeps only the app's side.
- Developer portal: **Aprovações** guide (`/developers/guias/aprovacoes`) - asking, stages, receiving the decision,
  attachments, e-mail and where people decide.
- Developer portal: **Parâmetros** section (`/developers/parametros`) - every environment variable of the hub, the
  apps (SDK), the CLI and the installation. A test fails when the code reads a variable the page does not list.

## [0.31.1] - 2026-12-15

### Changed
- Keyboard walkthrough (`platform/docs/A11Y-TECLADO.md`) covers the app page's apps menu (9 dots), the round
  collapse button and Ctrl+B.

## [0.31.0] - 2026-12-15

### Changed
- App page: only the app's own sidebar shows; the hub's rail and its header button are gone there. The header
  carries an apps menu (9 dots: Home, the apps the user can open with the current one marked, all applications), the
  app's name after the brand and, for whoever manages apps, "Manage this app" in the user menu. The app's back link
  goes to Home.
- Collapse button: a round button on the right edge of the bar, near the top, shown while the bar is pointed at, for
  the hub's rail and for every app sidebar (apps of older SDKs get it too). The hub's rail has two modes, expanded and
  collapsed (a stored "hidden" reads as collapsed); Ctrl+B also folds the app's sidebar.
- Hub rail, collapsed: the menus beside a section look like a speech balloon pointing at it; a single page (Home,
  Applications, a section with one page) opens with no menu or hint beside it.

### Fixed
- Collapsing an app sidebar no longer flashes every menu beside it for a moment.

## [0.30.0] - 2026-12-15

### Added
- SDK: `NavSection(..., icon="settings")` makes the section one entry of the collapsed sidebar; its pages open in a
  menu beside it, under the section's name. Sections without an icon keep one icon per page.
- SDK: `max_visible=N` on a `NavSection` or on a `NavItem` with `children` shows N items; the rest scroll.
- `hub check`: an app sidebar outside the contract's markup (a title of its own, an item label outside a
  `<span>`) fails, with the fix in the message (contract §30, new). The app template's `AGENTS.md` says so.
- Material Symbols for the apps: the hub serves the full font (Outlined, Rounded, Sharp; `FILL` axis kept) and
  Google's standard classes, so an app writes `<span class="material-symbols-rounded">toggle_off</span>` and brings no
  icon font. A name that does not exist draws a marker the size of an icon, never text; `hub check` fails on it and
  `hub dev` prints it in the terminal (contract §31, new). Font build: `platform-py/scripts/build_icon_fonts.py`.

### Changed
- App sidebar: the menus beside it (a `popup` item, and in the collapsed sidebar every item with subpages) sit
  at a fixed spot next to their item and always fit in the window. The sidebar keeps its own scroll, so a long one no
  longer runs past the window. Their title reads as a header (smaller, dimmer, a rule under it), not as an option.
- Shell: the sidebar code moved from `hub-kit-mount.js` to `hub-kit-sidebar.js`.

### Fixed
- Collapsed app sidebar with markup of the app's own: a title or a loose item label stuck out of it, cut, with a
  sideways scroll. The collapsed sidebar now shows icons only and never scrolls sideways.
- App with its own cut of Material Symbols: an icon missing from the cut (e.g. `toggle_off`) showed its name as
  text and broke the layout. The hub now drops that copy and uses its full font.

## [0.29.4] - 2026-12-15

### Fixed
- Docs: the architecture FAQ said external databases were backed up when registered with a backup credential.
  The hub never backs them up; only the app's own database, bucket and volumes. The FAQ now says so.

## [0.29.3] - 2026-12-14

### Added
- SDK: app sidebar with sections and nested pages. `AppInfo(nav=(NavSection("Operação", items), …))` gives
  sections that fold under their title (the one holding the current page opens; `collapsed=True` starts folded;
  the shell keeps the person's choice). `NavItem(children=…)` nests pages: under the item (opened while one is
  current) or, with `popup=True`, in a menu beside it. In the collapsed sidebar every item with subpages opens as
  that menu. Automations gives admins both kinds.

### Fixed
- Metric cards (`metric-card`): a label and number written as `<span>`/`<strong>` sat glued on one line; they
  now stack like the `<div>` ones.

### Removed
- SDK: the "Precisa de ajuda?" card at the bottom of the app sidebar (`workspace.html`). Its button only showed a
  toast and contacted no one. An app that needs a help card writes its own; "Conectado como …" stays and
  `AppInfo(help_card=False)` still hides it.

## [0.29.2] - 2026-12-14

### Changed
- The approval e-mails link to the stable address by the app's id (`/approvals/app/{app}/{approval_id}`) instead
  of `/approvals/i:N`: a restored Inbox that reissues numbers can no longer send an old e-mail to another request.

### Removed
- The platform menu's **Aprovações** item and its counter (0.29.0). Requests are reached through the e-mail, the
  Inbox and the app's own sidebar item (`approvals_nav`); the `/approvals` pages are unchanged.

## [0.29.1] - 2026-12-14

### Fixed
- A `<select>` inside an app's `.form-field` showed the chosen option cut in half and stood lower than the
  text field beside it (the shell's fixed 32px height plus the form's 10px padding). It now matches the text field.
  Apps need no change; drop any own `height`/`padding` workaround on those selects.

## [0.29.0] - 2026-12-11

### Added
- **Aprovações** in the platform menu for every role, with the count of requests the person decides now.
- Stable link to a request by the app's own id: `/approvals/app/{app}/{approval_id}` (303 to the request's page;
  404 to non-participants) and `hub_sdk.approvals.approval_url()`.
- The app can style the approval e-mail: `approval_request(..., mail_subject=, mail_html=)` with `{{link}}`,
  `{{title}}`, `{{body}}`, `{{requester}}`, `{{app}}`, `{{stage}}`, `{{stage_count}}`; the hub keeps the
  recipients, the link and the outcome e-mails.

## [0.28.2] - 2026-12-11

### Fixed
- A variable deleted (or unbound) in Administração › Variáveis stayed in the app's container after the next
  "Aplicar": the blue/green candidate carried it as if compose had injected it. The hub now labels the containers
  with the names (never the values) of the variables it injected (`hub.vars`) and carries only the rest.

### Validated
- Real GitHub Actions run of `deploy-hub.yml` (private repository, self-hosted Windows runner, 11/12/2026): first
  install, Environment variable + secret applied with no downtime (553 health checks, all 200), "nothing changed"
  rerun, and a protected infrastructure password refused (exit 2, nothing written).
- First sign-in through Microsoft Entra ID (real tenant) of an approver known only by e-mail: the account is
  created on that sign-in, the request's e-mail stage becomes theirs and the 2-stage approval completes in the app.

## [0.28.1] - 2026-12-11

### Fixed
- Blue/green rollout dropped requests (HTTP 502, 3 to 98 of ~3,000 under load per run) while the candidate booted:
  it already answered to the shared names (the final name and the compose aliases), and Docker's DNS split them
  between the active container and the candidate that was not ready yet. The route now goes by IP on the apps'
  network: the active container's before the candidate exists, then the ready candidate's.
- Resilience and DR scripts (`platform/loadtest/py-dr.mjs`, `py-resilience.mjs`) still used the app ids from before
  the English rename; E2E tests out of date with the approvals sidebar item and the copied prompt's CLI fallback.

### Validated
- Heavy validation (11/12/2026, isolated instance): E2E 165 passed (3 skipped: no SharePoint simulator or source
  URL); full ui-sweep (2,212 visits, 4 roles × 4 themes) with no finding outside the allowlist; DR (database
  530 MB restored in 36 s, attachments byte by byte); zero downtime 3 × ~3,250 requests with no error after the fix;
  chaos (app kill, hub and database restart) with no data loss.

## [0.28.0] - 2026-12-11

### Added

- Deployment from a GitHub repository (docs/IMPLANTACAO.md "Deploy from a GitHub repository"):
  `platform-py/deploy-template/` is the private deployment repo a company copies. It holds `hub-version`,
  `environments/<environment>.env`, the `Deploy hub` workflow (self-hosted runner per server) and CODEOWNERS.
  Secrets go in GitHub Environment secrets.
- `scripts/deploy.sh`: installs on the first run. Afterwards it runs `hub_update.py --build` (no downtime) only
  when the hub version or `.prod.env` changed; otherwise it does nothing.
- `scripts/deploy_env.py` applies the repo file, GitHub variables and secrets to `.prod.env`:
  - takes only `HUB_*`/`APP_HUB_*`/`OTEL_*`/`COMPOSE_PROFILES`/`DOCKER_GID`;
  - prints key names, never values;
  - refuses secrets in the repo file and values unsafe for bash/compose;
  - after the install, refuses changes to the infrastructure passwords and tokens.
- `hub_update.py --config`: swaps the hub without downtime even when the image is the same, so a change made only to
  `.prod.env` reaches it. Before, `--build` with unchanged code answered "nada a fazer" and the new value never
  arrived. `deploy.sh` always passes it.
- `release.sh` also bumps `deploy-template/hub-version`.

## [0.27.0] - 2026-12-10

### Added
- Service Desk sample app: "Pedir aprovação em 2 etapas" in an open ticket's menu uploads the ticket summary and
  publishes a two-stage request (role Administrador, then `leitor@demo.local`; `HUB_SERVICEDESK_FINAL_APPROVERS`);
  its sidebar "Aprovações" now opens the hub page (`approvals_nav`). E2E `44-approvals-stages`.

### Changed
- Every app × environment now has a broker token and address (`HUB_STORAGE_TOKEN`, `HUB_STORAGE_URL`), with or
  without a bound connection, so any app can upload approval attachments; `GET /_hub/storage` lists no connections
  for an unbound app, and `HUB_CONNECTIONS` still exists only while something is bound. Unbinding no longer removes
  the token. **After upgrading**, the tokens are created at boot without marking a restart: a running app gets them
  on its next Apply (restart) or deployment; a new app gets its token when its first deployment registers it.

## [0.26.0] - 2026-12-10

### Added
- Approval attachments: the app uploads each file through the broker (`POST /_hub/approvals/attachments?name=…`,
  raw body; SDK `hub_sdk.approvals.upload_attachment`) and lists the ids in `approval_request(..., attachments=[...])`.
  The hub keeps them in its own bucket (`hub-approvals`), up to 25 MB per file and 10 per request; at ingest every
  id must come from the same app in production and be unused, else the request is dropped (WARN). Participants
  download them from `/approvals/{id}` (`GET /approvals/{id}/attachments/{att}`, always as a download, audited);
  e-mails only mention the count. Unused uploads go after 24 h, and the files of pruned Inbox items with the
  leader's minute sweep. Contract §20.

### Fixed
- An approval decision stuck in `sending` (the app never answered, or the hub restarted midway) now goes back to
  "Failed to notify the app" after 60 s, so it can be decided again, as the contract (§20) already stated.

## [0.25.0] - 2026-12-10

### Added
- Approvals pages: `/approvals` (To decide / Requested by me / Decided, `?app=<id>` for one app) and
  `/approvals/{id}` (stage timeline, history, Approve/Reject with a comment; others get 404), as a tab next to the
  Inbox; Inbox approval items open it and show "Stage X of N". SDK: `hub_sdk.render.approvals_nav(app_id)` adds
  the page to an app's sidebar (`NavItem.href`).
- Approval e-mail through the `mail` connection (best effort, after the decision): the approvers of the stage a
  request reaches (listed e-mails, even without an account, and members of the listed roles; never the requester)
  and the requester at the final result. Link to `/approvals/{id}` (login required, no action links), in the
  person's language; account holders can turn it off in their notification preferences (new `mail` channel flag,
  on by default; the unused `email` placeholder was dropped). Contract §20.

## [0.24.0] - 2026-12-10

### Added
- Multi-stage approvals: `approval_request(..., stages=[...])` (SDK helper `hub_sdk.approvals.stage`) with up to
  10 ordered stages, each with users (e-mail) and/or roles and a rule `any`, `all` or `{"min": N}`. Any rejection is
  final; approvers are matched by e-mail or role (no permission or app access needed, so a person who has not signed
  in yet sees it on the first SSO access). Every decision is kept in a history; the app is called once with the
  final result and `history`. JSON for participants: `GET /api/me/approvals`, `GET /api/me/approvals/{id}`.
  Single-step requests are unchanged. Contract §20.

## [0.23.0] - 2026-12-10

### Added
- E-mail through Microsoft Graph: a new connection type `mail` (at most one) with the hub's service mailbox
  (tenant, client ID, secret or certificate, sender, e-mails per hour per app). Bound apps send through the broker
  (`POST /_hub/mail`, SDK `hub_sdk.mail.send`) without seeing the credential; every send is audited with the
  recipient count and subject, never the body. Hub features reuse `hub.connections.mail.send`. The Graph simulator
  records sent messages (`GET /_sim/outbox`). Setup: Contract §22.2.

## [0.22.0] - 2026-12-07

### Added
- `hub docs [names…] --hub URL`: saves the hub's guides (`/dev/docs/<name>.md`) in `.hub/docs/` through the CLI's
  TLS - for an agent whose web fetch refuses an internal host. The "Copiar prompt" text points to it.

### Changed
- Port guide: stop `hub dev` before copying data into its SQLite again; one agent per area on a shared port.

## [0.21.0] - 2026-12-07

### Added
- `hub compare --hub-selector`: narrows the hub side like `--original-selector` does the original's
  (`.workspace-content` = the app's content without its sidebar and the shell's controls).
- `AppInfo(nav_collapsed=True)` (SDK): the app's sidebar opens as a rail until the person expands it - for an adapted
  app whose original opens that way.

### Fixed
- `hub dev`/`hub check` failed on every request when `uv tool install` resolved `opentelemetry-api` 1.46.0
  (`get_logger() takes 1 positional argument`): that release is excluded.
- The shell's font no longer overrides an app's own buttons and fields (`!important` on `button`/`input` reached
  `#app-root`).
- `hub dev` on a port still held by an old `hub dev`: a clear error with the command that finds the process.
- `filelock` updated to 4.3.0 (security advisories).

## [0.20.0] - 2026-12-01

### Changed
- `hub_update.py` keeps only the 2 newest update backups in `--backup-dir` after a successful update (`--keep N`,
  `0` = keep all): nothing reads them and each one takes a few GB. Other folders in that directory are left alone.

## [0.19.0] - 2026-12-01

### Changed
- Deprovisioning storage no longer asks for the user's password to delete a bucket with objects (Entra users have
  none in the hub): typing the bucket name and ticking "force" confirm it.

### Fixed
- "Remover aplicação": once clicked, "Remover" (and the name field) stay locked while the removal runs; disabled
  buttons now look disabled.

## [0.18.0] - 2026-11-30

### Removed
- "Remover apps de exemplo" (bulk removal of the sample apps) in Containers, and its route
  `POST /api/ops/apps/remove-samples`: each app is removed on its own, from its details.

## [0.17.0] - 2026-11-30

### Changed
- Removing an application no longer asks for the user's password (users who sign in through Entra have none in the
  hub): typing the app's name confirms it.
- Containers › app details: the app's actions (check/provision the database, staging database, rotate token,
  rotate database password, remove) live in one "Ações" menu instead of loose buttons.

## [0.16.0] - 2026-11-28

### Fixed
- `data-hub-autosubmit` submitted its form 2 to 4 times (three listeners); now once (the kit inside an app, the
  shell on hub screens).
- The gateway dropped the app's `X-Hub-Toast` response header; it passes now (no other `x-hub-*`), and `hub.js` shows
  it on regular navigation too, not only on `data-hub-get/post`.
- `data-hub-colfilter` undid the paging of `data-hub-table`: filtered rows now leave the pages (`HubKit.paginate`).
- `hub compare` knew a field by its `name`: a server-driven form (the page-size `<select name="size">` of a pager the
  original built in JS) failed as "a field the original does not have"; a field is now known by its label.

### Changed
- `hub deploy --env production` refuses a port (`port.json`) whose port step of `hub check` fails; staging takes it.

## [0.15.0] - 2026-11-28

### Changed
- `hub check` (adapting an existing app): a route of `port-inventory.md` can no longer be a `- [~]` deviation
  (`- [x]`, or `- [h] … - reason` when the hub provides it); a deviation saying "not ported" is pending work; every
  `- [x]` route needs a passing `hub compare` of the current code (`.hub/compare/results.json`, stamped with the
  project's files).
- `hub compare` saves each run per route and accepts `compare_ignore` in `port.json` (keys of the original's
  components the hub itself provides, each with a reason).

## [0.14.0] - 2026-11-27

### Added
- Applications › Containers: **Remover aplicação** (Remove application) in an app's details removes any app (deployed
  or sample) as a background job: optional "Pré-remoção" backup, then catalog, containers, images, connections and
  storage, databases (only hub-marked ones), variables and configuration, deployments, files, tokens and preferences;
  one audit entry with the steps (the trail is never deleted). The modal asks for the app's name and the password;
  "Manter os dados" keeps database, storage and backups. Refused while a deployment, rollout, backup or restore runs or
  the app is in maintenance. Also in the API/MCP (`apps_remove`, destructive) and, for the sample apps,
  **Remover apps de exemplo** in the page header (they stay hidden through `<data>/apps.removed.json`).

### Changed
- No em dashes in the hub, its apps, templates and documentation: a plain hyphen everywhere (a test guards the
  catalog, templates, docs and shell scripts).
- Faster navigation: an app opened again in the same tab session skips the 3.5 s loader (the skeleton shows only
  until the content arrives); the English catalog answers 304 when unchanged; CSS/JS/JSON assets travel gzipped
  (hub.css 108 KB → 24 KB) and are linked with their version (`?v=`), cached for a year instead of revalidated
  on every page (≈19 requests); the translation of a text out of the catalog checks each template's literal parts
  before its regex (a 4,000-character miss: 12 ms → 0.6 ms) and caches results.
- Reading `admin.json`/`auth.json` takes no lock (writes are atomic): every authenticated request used to queue
  behind a cross-replica Postgres lock (4 round trips) about six times. `ops.json` is parsed once per change on
  the request path and keeps the last 25 deployments per app and environment (never the active, pending or
  in-progress ones, nor rollback targets).
- Tasks: no Attempts column (it stays in the side panel); the duration reads `20m3s` (`57s` under a minute).
- Containers: the "Últimos 5 minutos" chart opens already drawn (the host is sampled in the background every 5 s,
  not only while someone looks at the page).

## [0.13.0] - 2026-11-27

### Added
- Apps: spreadsheet-style column filters (`<table data-hub-colfilter>` + `<th data-hub-col>`, §25) in app
  fragments, mounted by `HubKit.mount` - an adapted app keeps the per-column filter/sort of its header.
- Adapting an existing app: `port.json` keeps the original CSS untouched (copies byte for byte, the hub's changes
  in one overrides file, `hub port css` builds the served CSS) and `port-inventory.md` lists the routes and
  behaviors; `hub check` (step `porte`) fails on an edited copy or a pending item. AGENTS.md: order of work,
  inventory, traps seen in real ports, definition of done; new guide "Receitas de adaptação" (JS → data-hub-*).
- `hub compare` per component: each element of the original, paired with the hub's by tag, classes and text,
  must keep its computed style (`--min-components`, 90%); the report lists what differs. It waits for the hub's
  skeleton to go away and for the page to settle.
- `data-hub-original` on an adapted app's markup keeps the hub's element defaults (heading weight) out of it.
- `hub compare` checks the structure apart from the style: a table column missing or added, a field the
  original does not have (or lost) or a broken image fails the page whatever the difference.
- Apps: `data-hub-dropdown` (split buttons, "⋮" menus) and drag and drop (`data-hub-drag` +
  `data-hub-dropzone`, posts the move; a refused answer puts the item back; a placeholder marks the landing
  spot), and a remembered class (`data-hub-state-class` + `data-hub-class`, e.g. collapsed kanban columns), §25.

### Fixed
- The hub's font rule (`!important` on every element) overrode the `font-family` an app declares: inside
  `#app-root` the app's own fonts win (elements without one still inherit the hub's).
- `{{ base }}/assets/…` (an app's files at its public base, e.g. its logo) answered 404; a `303` to the app's
  public base (`/apps/<id>/…`) answered to a fragment fetch opened the whole hub page inside the app.
- `hub compare`: the CLI's default limit is 15% (the docs said 25%).
- The Deployments page in English froze the whole hub for seconds: every build-log line (`<pre>`) was matched
  against every template of the translation catalog. Preformatted text is no longer translated (its tag's
  attributes still are).
- Connections: a long description pushed the page wider than the screen; the tables scroll inside their panel.
- Staging: without a session, `/staging/apps/<id>/…` sent the login back to production; the trailing-slash
  redirect did the same. Both keep the staging URL.
- Staging: `data-hub-get`/`-post`/SSE of an app went to `/_frag/…` instead of `/staging/_frag/…` (hub-kit.js
  loads before the tag that carried the prefix) and the page's CSP refused them.

## [0.12.0] - 2026-11-27

### Added
- `hub compare <original-url>`: the original app and the adapted one (in `hub dev`) page by page - screenshots
  side by side and a style difference (fonts, palette, radii, counts of buttons/fields/rows/links/icons);
  fails above `--max-diff` (25%) and says what to fix. Optional dependency: Playwright.
- SDK: `{% block sidebar %}` in `workspace.html` takes the original sidebar's markup (the hub keeps collapse,
  back link and the phone drawer); `asset_file` serves the app's own fonts and images by name; the project
  templates expose them at `/{id}/assets/files/{name}`.

### Changed
- The token bridge of the app area (`#app-root`) has zero specificity: an app variable with a common name
  (`--font-body`, `--ink`, `--line`, `--color-*`…) set in its `:root` wins in its area instead of being
  silently replaced by the hub's.
- The app's CSS keeps `@font-face` of its own files (family renamed `app-<name>`); relative `url()`s resolve
  against the CSS file, as from a `<link>`.
- AGENTS.md (adapting an existing app): copy the original CSS and markup unchanged instead of re-creating them,
  keep fonts and icon fonts, run `hub compare` until it passes, and port every route (or list what is missing
  before publishing).

## [0.11.0] - 2026-11-26

### Fixed
- Inside apps the hub overwrote the app's `--app-ink` (text-ink role, CONTRATO-APP §29) with the catalog's identity
  color, so form fields showed text in the app's color; the identity is now published as `--app-identity-ink`
  (loader only) and the sample apps' icon/eyebrow use `--app-primary`.
- `select.hub-select-plain`: opt-out of the hub's arrow for an app that draws its own (no double arrow).
- Apps on Tailwind/Bootstrap rendered at 81% inside the hub: the hub's 13px moved from `:root` to `<body>`, so
  `1rem` is 16px again; the hub's `<select>` look now has zero specificity, so the app's own classes win.
- E2E `39-compat-frameworks`: native controls under plain HTML, Tailwind (with/without preflight) and Bootstrap 5,
  measured outside and inside the app area; fails on what the hub breaks.
- CONTRATO-APP §29 says what each role paints (`control` = border of controls, `ink`, `primary`) and how native
  selects and buttons behave; the Entra tests use their own data dir, ignore an exported `HUB_PUBLIC_URL` and say why a login failed.

### Added
- Inside an app the header serves that app: the app's own search box (manifest `search`, e.g. `"assets?q="`: the
  hub only opens the app's page with the term; validated at the Manifest step) and the bell with only that app's
  notifications plus "Ver todas na Inbox". Sample app Gestão de Ativos declares its search.

### Changed
- The GitHub link and the hub's version moved from the header to the foot of the side menu.

## [0.10.0] - 2026-11-26

### Changed
- Governança › Configurações: tabs Geral · Aplicações · Segurança e chaves · Uso; per app two switches (status page,
  visible in the catalog) instead of two boxes of checkboxes; the keys as one row each.
- Backups: tabs Políticas · Histórico · Cópias pré-restauração (the old "Bancos de lado", now loaded when the tab
  opens); no hint lines under the metrics nor in the empty history.
- Health › Observabilidade: one compact bar of selects (application, environment, window) instead of three rows of
  buttons; no repeated heading.

## [0.9.0] - 2026-11-26

### Changed
- Variables: no arrow and no "gerida" next to the name; a lock (hint "Mantida pelo hub") marks the variables the hub
  maintains, and the name the app receives shows below in grey.
- Tasks: clicking a row opens the side panel with the task's details (id, progress, attempts, error, result) and the
  app's log while it ran; the "Tarefa" column shows a running number instead of the job id.
- Pagination: previous/next in the middle and "items per page" on the right; every paged table shows 10 per page
  by default (audit, backups, containers, tasks, users, Inbox…).

## [0.8.0] - 2026-11-26

### Changed
- Sample apps' databases and roles are `app_<id>`, like any app (they were the bare ids). Existing installs move
  by themselves on the update: the `app-hub-db-roles` job renames database, role and read group and updates the read
  accounts (data kept); `hub_update.py` runs it before recreating the apps; the hub rewrites the stored connections
  at boot. SQL clients: use `app_<id>` as the database.
- Application catalog cards no longer show the operational state ("Operacional/Degradado"); it stays in Status.
- Database access screen without explanatory texts: no "external access on/off" lines, no copy in the new-account and
  credentials dialogs, no hint under "Banco do hub".

## [0.7.0] - 2026-11-26

### Removed
- Search: the hub no longer has a global search - no Ctrl+K palette, no `/search` page, no `GET/POST /api/me/search`,
  no `search` operation in `/api/v1` and MCP, no "Use the search" step in the tutorial and tour. The usage analytics
  no longer count searches nor keep terms without results (`PUT /api/v1/analytics/terms` is gone; data saved by
  older versions drops those fields on load). Apps: the hub no longer calls `GET /{app}/_hub/search`; the SDK drops
  `sdk.search`/`hub_sdk.search` and the sample apps their search providers. Each app keeps its own list filters.

### Fixed
- Tutorial: the "notifications" step pointed to `/inbox#prefs`, where there is no form, so it could not be
  completed; it now leads to My account › Preferences (`/account#prefs`), where saving the channels completes it.

### Added
- Database read accounts may also read the hub's own database, through a separate "Banco do hub" option (never
  as one more app; the audit line says so). Sessions and tokens there are hashes; the vault, users and audit live in
  files. `postgres` and the templates stay closed.

### Changed
- Database access texts name no particular tool ("SQL clients").
- The read account's credentials also show the databases it reads (one connection per database in the client).
- `hub-check` runs the hub's tests in parallel (pytest-xdist, `HUB_CHECK_WORKERS`, default 4: ~5 min instead of ~11)
  and does not test the same code twice: a green full run records the code's identity (docs and the release's
  version line do not count), so the push hook and the release's push skip it (`HUB_CHECK_FORCE=1` forces).

## [0.6.1] - 2026-11-25

### Changed
- Database read access: the allowed networks are optional (`--db-allowed-cidrs` or an empty answer): without them,
  read accounts connect from any origin that reaches the port, for servers reachable only from the corporate
  network or VPN. TLS, password and read-only stay; Docker gateways stay refused; a typed-but-invalid network
  still shuts the door.

## [0.6.0] - 2026-11-25

### Added
- Read access to the apps' database from other machines (dashboards, SQL clients) by host and port: off by default;
  `install.sh --db-public-port 5432 --db-allowed-cidrs …` (or the installer's question, also asked once on an existing
  install). Only read accounts get in from outside, over TLS, from the allowed networks; the service roles stay on the
  Docker networks; the hub writes `pg_hba.conf` and the certificate. Administração › Usuários › **Acesso ao banco**:
  accounts with a responsible person, chosen databases (never `hub`), validity, read only; new password, removal;
  suspended when the person is deactivated or loses every access.

## [0.5.1] - 2026-11-25

### Fixed
- CLI behind a corporate proxy that inspects TLS: `hub login`, `hub deploy` and `hub mcp` trust the system's
  certificate store (and `SSL_CERT_FILE`/`SSL_CERT_DIR`) besides the public CAs, and a refused certificate says why
  ("certificado TLS do hub não confiável (…)") and how to fix it instead of a bare `ConnectError`. Install docs
  mention `uv tool install --native-tls`.

## [0.5.0] - 2026-11-25

### Added
- `hub login` signs the CLI in through the browser (OAuth device flow, RFC 8628): the CLI prints a link and a code,
  the person approves them signed in to the hub, and the CLI then acts as that person (with their permissions) on
  every surface: `hub deploy`, the API v1, `hub mcp` and the apps' APIs. The session renews itself, ends after 30 days
  unused or 90 days in total, and is listed and revocable in My account › Access; `hub logout` ends it. An agent that
  gets "não autenticado" runs `hub login` and relays the link and the code (MCP instructions and the agents' guide
  say so).
- Users: "Revogar todos os acessos" ends a person's sessions, personal tokens and authorized apps (CLI, MCP) at once
  (`POST /api/admin/users/{id}/revoke-access`, MCP `users_revoke_access`).

### Removed (breaking)
- Access › Credentials (`/admin/tokens`) and `/api/admin/tokens` (API v1/MCP `tokens_list`, `tokens_revoke`,
  `tokens_delete`): every credential now belongs to a person. A deploy/CI token is a personal token with the
  `upload` and `status` actions (My account › Access), limited by its owner's permissions; `/admin/tokens` redirects
  there. On start-up each existing owner-less CI token goes to the person who created it (by name; revoked when
  that is not exactly one person), so pipelines keep working. The administration's list of AI clients went with the
  page: each person sees and revokes their own authorized apps.

### Fixed
- Entra ID: a first sign-in never gets an admin role from `HUB_ENTRA_DEFAULT_ROLE` (a role that manages users falls
  back to `User`; admin only through a mapped group or an administrator); the installer no longer offers it.
- Entra ID: the installer's account ("Administrador") takes the person's real name on the first sign-in with the
  same e-mail.

### Changed
- No banners on hub screens: the Status page's overall state, a degraded container, an app in maintenance
  (Backups), the update notice (Health) and sign-in errors are a muted line instead of a coloured strip.
- Users: one's own SSO account shows the ⋯ disabled, with the reason, instead of an empty menu.
- Containers (`/admin/runtime`): the host's CPU and memory bars slide to the new values instead of jumping.

## [0.4.2] - 2026-11-24

### Added
- App sidebar collapse on the desktop: the SDK sidebar has a "Recolher menu" button (`data-hub-menu="collapse"`);
  icons only, labels kept as hints and for screen readers; one choice per browser for every app. Phones keep the
  drawer.
- App tokens `--app-brand`/`--app-on-brand` color the logo tile of the app's sidebar (light and dark).
- SDK: `sdk.outbox.in_transaction(conn, ev)` writes audit events and Inbox notifications in the action's SQLAlchemy
  transaction (Postgres; in-memory under `hub dev`); the app's own SVG icons can be passed as plain strings
  (no `Markup`, no ruff S704).
- `hub --version` shows the CLI, the hub it was built from and the bundled SDK.
- Guide "Adaptar um app existente": a real port (Frota+) with what went where and the code that changed.

### Changed
- Template: a valid form POST answers `303` (Post/Redirect/Get) and writes its audit event in the same
  transaction; the agent guide, the template's `AGENTS.md` and the contract agree on POST responses, colors only
  in token declarations, notification recipients (`to_roles`, `hub dev --role`) and reserved template names.

### Fixed
- Contract §29 and §16/§17 pointed to sample apps and files that no longer exist.
- Staging pages never loaded the app ("Aplicação indisponível"): their CSP allowed only the production fragment URL;
  it now allows the `/staging/…` fragment, WebSocket and form URLs and the scripts approved for staging.
- A "⋯" row menu that fits neither below nor above inside its panel (e.g. a table with one row) was cut by the panel
  and its items could not be clicked; it now opens as a fixed layer next to the button (scrolling closes it).
- `hub` CLI without the platform package: building the parser imported `hub` for `--version` and every command
  failed with `ModuleNotFoundError`; `--version` now says "(not installed)" and `hub dev` explains what is missing.
- Variables: the type label ("Connection string") shows its full text as a hint when the column cuts it.
- Isolated validation instance (`iso-instance.sh`): creates each sample app's own database role, as the stack does;
  apps deployed by the hub no longer fail to sign in to their database.

## [0.4.1] - 2026-11-24

### Fixed
- MCP sign-in (OAuth) behind a corporate proxy: the client document (e.g. GitHub Copilot desktop's
  `client-metadata.json`) failed with "certificate verify failed" because the hub pinned the vetted IP in the URL and,
  through the proxy tunnel, TLS checked the certificate against that IP. Through the proxy the hub now connects by name
  (the public-IP vetting still runs first); direct connections keep the pinned IP.

### Changed
- `hub_update.py`: after the hub swap, applies the rest of the compose (apps, edge, databases) without recreating the
  hub; only services whose configuration changed are recreated. `--hub-only` keeps the old behavior. Builds (here and
  in `install.sh`) skip the buildx provenance attestation: it carries the build time, so every build got a new image
  id and compose recreated every app.
- The hub header no longer has a search box (users took it for the open app's own search); Ctrl+K still opens the
  search palette.
- Agent guide (`platform/docs/dev/AGENTS.md`, porting an app): where each item of the app's own top bar goes (global
  search → federated `/_hub/search`, bell → Inbox events, user menu → the hub header, logo → page header).
- No banners on hub screens: admin/tasks no longer shows "No response from: …" (an app that does not answer just
  lists no tasks; the reason stays in `/api/ops/tasks` → `errors`); "Runtime unavailable" and the Connections notices
  are a muted line under the title.
- admin/deploys: each deployment keeps its validation pipeline and its log ("[date time]: …" lines: steps, build output,
  rollout result; a later approval or rollback appends) and the History side panel shows it per version; a failed import or action
  shows a short notice pointing there instead of the long message at the bottom of the page. The Import package tab
  lost its manifest.json note.
- admin/runtime: CPU and memory always as x / y (a stopped container uses 0); where the engine cannot measure each
  container (rootless Podman without cgroup delegation) the hub reads the container's own /proc (sum of its
  processes). The host panel shows the bars with a 25% scale and, in a second panel, a stacked area chart of the last
  5 minutes (system, platform, apps; the top is the total) with the value of each instant on hover.
- Sample apps: buttons that only pretended to save now say they are a demo (or open the real form); the inventory list
  reloads with the current filters after a create; dashboard numbers come from the database where it exists;
  supplier contract status is computed from the due date; times follow the configured zone (`hub_sdk.locale.zone()`,
  `HUB_TZ`); missing English texts added.
- The platform default language (Settings) applies to users without a preference of their own, before the browser's
  language ("Automático", the default, keeps the browser deciding; saving other settings no longer pins pt-BR); numbers in translated texts follow the language; `/status` counts a new app's availability since its
  first check ("since dd/mm"); every registered app is monitored in Health; a fresh install no longer shows "restart
  pending" (the boot syncs mirror what compose already gave the containers) nor example variables bound to nothing;
  one display name per app on every screen.
- admin/runtime: the "Runtime unavailable" banner names the likely cause (socket missing, no permission, connection
  refused, timeout) instead of the raw engine exception.

## [0.4.0] - 2026-11-23

### Attention
- **Sample apps renamed to English ids and routes:** `ativos`→`inventory`, `fornecedores`→`suppliers`,
  `servicos`→`servicedesk`, `coletor`→`collector`, `automacoes`→`automations` (URLs `/apps/<id>/…`, containers,
  databases, roles, secrets, buckets, job kinds; in-app routes in English too, e.g. `catalogo`→`catalog`,
  `execucoes`→`runs`, `folha`→`sheet`, `escanear`→`scan`, `itens`→`items`). Screens keep following each user's
  language. An existing install migrates once with `scripts/rename-sample-apps.sh` (below); old bookmarks to
  `/apps/<old-id>` stop working. The audit chain keeps the old ids in past events (it is signed).
- App-specific variables follow the ids (e.g. `AUTOMACOES_ADMIN_ROLES`→`AUTOMATIONS_ADMIN_ROLES`,
  `HUB_SERVICOS_APPROVER_ROLES`→`HUB_SERVICEDESK_APPROVER_ROLES`); the migration renames them in the hub's variables
  and in `.prod.env`.

### Upgrade from 0.3.x
From `platform-py/` (the sample apps and the hub stop for a few minutes):

1. Backup (`docs/ATUALIZACAO.md` §1).
2. `git fetch --tags && git checkout v0.4.0`
3. `bash scripts/install.sh --config-only --yes` (new secret names are generated only if missing).
4. `dc build` - the new images (hub and sample apps).
5. `bash scripts/rename-sample-apps.sh --yes` - dumps the apps' Postgres and `.prod.env` to `.secrets/rename-apps/`,
   stops the hub and the old sample containers, renames databases/roles/job kinds, copies the buckets, renames the
   `.prod.env` keys and the hub data, removes the old containers. Safe to run again.
6. `dc up -d` - the hub and the sample apps under the new ids.
7. Check: `/healthz` answers `"version":"0.4.0"`, every `<project>-app-*` container is `(healthy)`, the catalog opens
   `/apps/inventory`, and staging of a sample app (if you used it) is deployed again from Implantações.

Rollback: `bash scripts/rename-sample-apps.sh --yes --reverse`, then `git checkout v0.3.2 && dc build && dc up -d`
(or restore the step 1 backup). Not using the sample apps (`--no-demo-apps`)? Run step 5 anyway: it renames only
what exists.

## [0.3.2] - 2026-11-23

### Upgrade from 0.3.1
Only the hub changes. From `platform-py/`: `git fetch --tags && git checkout v0.3.2`, then
`python scripts/hub_update.py --build --project <project>` (no downtime). Check that `/healthz` answers
`"version":"0.3.2"`. Coming from 0.2.0 or 0.3.0, follow those versions' steps first.

### Changed
- Containers page: the host panel says when it was measured ("Atualizado às HH:MM:SS" / "Updated at …", GMT-3 like
  the other screens) instead of "current usage · updates itself".
- Menu icons: Status shows the gauge; the Operação group (tasks, backups, health, logs) shows a wrench.

## [0.3.1] - 2026-11-23

### Upgrade from 0.3.0
Only the hub changes (no compose, secrets or sample app change). From `platform-py/`:

1. `git fetch --tags && git checkout v0.3.1`
2. `python scripts/hub_update.py --build --project <project>` - swaps the hub without downtime (backup, copy, watch,
   automatic rollback). Measured: one lost check of ~0.3 s; the apps are not touched.
3. Check: `curl -s http://127.0.0.1:<port>/healthz` answers `"version":"0.3.1"`.

Coming from 0.2.0, follow the 0.3.0 steps first. Rollback: `python scripts/hub_update.py --rollback`.

### Fixed
- **Rootless Podman:** `hub_update.py`, the install guard (`install.sh`, `hub-start.sh`, `dev.sh`) and `db-merge.sh`
  looked for the old `<project>-db` container with an untyped `docker inspect`, which also matches volumes (and, on
  Podman, name prefixes). With the leftover `<project>-db-data` volume, the zero-downtime update refused to run
  ("still on two servers") and a rerun of `install.sh` or a reboot (`hub-start.sh`) could stop the same way. They now
  inspect containers only. Measured on a RHEL-like server with rootless Podman: the hub swap had one lost check
  (~0.3 s) instead of the ~19 s stop of `dc up -d`.

### Changed
- Containers page (`/admin/runtime`): "Host capacity" shows the **measured usage** of the whole host (its `/proc`)
  split into system, platform and applications from each container's numbers, refreshed every 5 s; each segment's
  hover gives value / total (share); applications are magenta (green read as "free"); the runtime address moved to
  the hover of an "i" next to the title. When containers cannot be measured, the usage shows whole ("In use, no
  per-container detail"). Admission of new apps still uses the reserved limits.
- App status labels follow status pages: Operational, Degraded (was "Unstable") and Outage (pt-BR: Operacional,
  Degradado, Indisponível).

## [0.3.0] - 2026-11-23

### Attention
- **One Postgres only:** the hub's `hub` database now lives in the apps' server (`app-hub-app-db`); the compose no
  longer has `app-hub-db` and `APP_HUB_DB_PASSWORD` is no longer used. An existing install must move its hub database
  once with `scripts/db-merge.sh` (dump, restore into an empty target, row counts compared, old server kept stopped
  for rollback): see «Moving to the single Postgres» in `docs/ATUALIZACAO.md`. Until then `install.sh`, `hub-start.sh`,
  `dev.sh` and `hub_update.py` stop with that instruction instead of starting an empty hub.
- New secrets `APP_HUB_APP_DB_PASSWORD_<APP>` (the sample apps' own roles): `install.sh --config-only --yes` on an
  existing `.prod.env` generates only what is missing.
- Default roles are now three: `Administrador`, `Power User` (everything but managing users) and `User` (apps only;
  the former `Colaborador`). Existing installs keep their roles; SSO sign-ins fall back to `User`, then to the legacy
  `Colaborador`. `install.sh --entra-role` takes `User` (default), `"Power User"` or `Administrador`.
- New sample app `automacoes`: `install.sh --config-only --yes` adds its secrets (`APP_HUB_APP_DB_PASSWORD_AUTOMACOES`,
  `HUB_INTERNAL_TOKEN_AUTOMACOES`); the next `dc up -d` recreates the hub once (new network and broker range, ~10 s).
- Sessions: 24 h without use (was 30 min), renewed at most once per hour while browsing, 3 days after the login at
  most (was 12 h) - `HUB_SESSION_IDLE_MIN`, `HUB_SESSION_RENEW_MIN`, `HUB_SESSION_ABSOLUTE_HOURS`.

### Upgrade from 0.2.0
Run from `platform-py/` with `dc() { docker compose --env-file .prod.env -f docker-compose.yml -f docker-compose.apps.yml -f docker-compose.prod.yml "$@"; }`
(add `--profile demo-apps` only if `COMPOSE_PROFILES` is not set in `.prod.env`):

1. Backup (`docs/ATUALIZACAO.md` §1) and keep the vault master key and `.prod.env` off the server.
2. `git fetch --tags && git checkout v0.3.0`
3. `bash scripts/install.sh --config-only --yes` - adds only the missing secrets (sample apps' database roles,
   `automacoes`); nothing else in `.prod.env` changes.
4. Only if a `<project>-db` container still exists (installs from before the single Postgres): follow «Moving to the
   single Postgres» in `docs/ATUALIZACAO.md` (`dc build`, `dc up -d --no-deps app-hub-app-db`,
   `bash scripts/db-merge.sh --project <project>`, `dc up -d`) and skip step 5.
5. `python scripts/hub_update.py --build --project <project>` - swaps the hub without downtime (backup, copy, watch,
   automatic rollback).
   If it stops with "a borda <project>-edge não está no ar" (installs without the edge yet), skip it: step 6 creates
   the edge and takes over the port (~10 s, once). Podman hosts run it through `podman-docker` (as `install.sh` requires).
6. `dc build && dc up -d` - rebuilds the sample apps, creates `automacoes` and applies this version's compose changes.
   This step recreates the hub once (new app network and broker range) and each sample app.
7. Check: `curl -s http://127.0.0.1:<port>/healthz` answers `"version":"0.3.0"`; `docker ps` shows every
   `<project>-app-*` container `(healthy)`; sign in and open an app; Administração › Saúde has no alert.

Measured on a test install (0.2.0 → 0.3.0, sample apps on): step 5 took 2 min with **no** downtime; step 6 took
~40 s (build + up) with the **hub unavailable ~10 s** and **each sample app ~17 s** (recreated by compose, no
blue/green for them). Signed-in sessions survive. Apps you deploy through the hub (packages) are not touched.

Rollback: `python scripts/hub_update.py --rollback` (hub), then `git checkout v0.2.0 && dc build && dc up -d`
(apps). Data written by 0.3.0 stays readable by 0.2.0 (additive migrations only); the extra roles and the
`automacoes` database are simply unused there.

### Changed
- Sample apps ask for half a CPU each (manifests, registry and compose `cpus: 0.5`).
- Entra ID accounts have no "Reset password" (screen and API: 409) and no "Change password" in the account.
- `admin/runtime`: host capacity on the left, runtime on the right; the "limits above the host" note is gone.

### Fixed
- Signing in again after leaving sent the browser to `GET /logout` ("Method Not Allowed"): a POST that met an ended
  session no longer becomes `next`, and the login never returns to `/logout`.
- Content inserted by the app kit (a partial answer, the page a modal form lands on) now keeps `data-hub-poll` going.
- Checkboxes and radios inside `.form-field` were stretched to the whole row.
- Row hover in tables left a lighter strip under the actions column; the select arrow could render as two triangles.

### Added
- Sample app **Automações** (`automacoes`): a small automation orchestrator - versioned Python packages (upload on the
  screen, through the API with an `app-api` token, or MCP), processes pinned to a package version, scheduled triggers
  (interval or daily, a single fire across processes) and runs (durable jobs, shown in Tasks) with the form generated
  from the package fields and validated on the server. Package code runs in a subprocess without the app's secrets.
  App admins = hub roles in `AUTOMACOES_ADMIN_ROLES` (default `Administrador,Power User`); others run and see their runs.
- Conformance profile key `"roles"`: the hub roles of the suite's identity (for APIs restricted to a role).
- Adapting an existing app: a new section in the agents' guide (`/dev/docs/AGENTS.md`) with the inventory, URLs, layout, identity tokens and a JavaScript → `data-hub-*` table; the "Copy prompt" now also covers adapting. Measured with a sample FastAPI + Jinja app adapted by a fresh agent: 31/36 checks before, 36/36 after.
- App kit: `<select data-hub-autosubmit>` (filter on change); `data-hub-confirm-title`, `-label` and `-danger` (the app's own wording and red button); a partial form (e.g. in a modal) that ends in a redirect closes the modal and shows the destination page.
- SDK: common sidebar icons (truck, wrench, user, users, calendar, list, box, tag, money, map, home, search, bell), the app's own SVG as `Markup` in `NavItem.icon`, and `AppInfo(help_card=False)`.
- `hub check`: every `/apps/<id>/…` link of the screens must open (page and fragment), and own colors (`--app-*`) need the dark theme (§29).
- Page description behind an "i" next to the title: it opens a side panel (also for static notes, e.g. backups); the subtitle line under the title is gone. Status alerts stay on the page.
- Hub version in the header, small and right after the GitHub icon, for signed-in people (hidden on phones under 480 px and for anonymous visitors).
- Staging has its own URL: `/staging/apps/<id>/…` (production stays `/apps/<id>/…`). The path picks the
  environment for pages, fragments, the app API and WebSockets; `x-hub-base` and the app's redirects carry the
  prefix. The `hub_env` cookie (set at `/hub-env`) only sends `/apps/<id>` to the staging URL. A "STAGING" badge
  shows in the header while in staging.
- Apps hidden from the catalog (Settings, "Hidden from the catalog"): only users with access to the app still see
  it; the others no longer find it under "Other applications".
- Status page with a 12-month view (one bar per month). Daily availability is kept for 400 days in
  `uptime-daily.json` (the detailed metrics last 30 days).
- `install.sh` without questions for sign-in with Microsoft: `--entra-tenant`, `--entra-client-id`,
  `--entra-client-secret-file` (secret to the vault), `--entra-domains`, `--entra-role`, `--local-login`; the end of
  the install prints the Redirect URI to register. `--trusted-proxy <CIDR>` for a reverse proxy in front (e.g. an
  existing Nginx with TLS, documented in `docs/REDE-CORPORATIVA.md`).
- Per-app limits on the database role: `statement_timeout`, `idle_in_transaction_session_timeout` and
  `temp_file_limit` (`HUB_APP_DB_*`), applied when provisioning and refreshed on an already provisioned app. The
  Postgres keeps 30 connections for the hub (`superuser_reserved_connections`, `max_connections=200`).
- `install.sh` rerun: secrets added to `prod.env.example` in later versions are generated into the existing
  `.prod.env` (names shown, values never). The install notice says there is one Postgres.

### Fixed
- Deep links of nested app routes (`/apps/<id>/veiculos/12/editar`) opened a 404 on reload or bookmark.
- Post/Redirect/Get inside the hub: a redirect answered to a fragment request now stays a fragment (it embedded the whole hub page in the app screen), and the address bar follows the app's redirects.
- The app name in the sidebar ignored the app's sidebar colors (white on a light sidebar); chart axis labels were cut (compact numbers now); the phone app-menu button has an accessible name.
- `hub-check --all` refreshes the hub copy embedded in the CLI environment before testing it (it was a month old).
- Login: the SSO button reads "Microsoft SSO".
- English screens no longer leak Portuguese: /developers navigation, deploy/backup/runtime labels, the 403 page, the pager count, staging error pages and texts written by the shell JavaScript now have catalog pairs; a test renders every menu screen and every /developers page in English.
- Row "⋯" menus open upwards when a panel with overflow would cut them (e.g. the last row of /admin/users).
- Admin runtime: the host capacity bars no longer paint Platform and Applications in the same color; the engine caveats ("Connected to…", per-container usage, CPU limit) and the Docker/Podman chips, which only relabelled a read-only field, left the page (the caveat stays in `/api/ops/runtime`).
- Signing in with SSO never takes over a local account with admin permissions (e.g. the installer's admin with the
  same e-mail, even if linked before): the SSO login gets its own account with the default role and the person's
  name; admin only by assignment or by the Entra group mapping.
- Status headline said "All systems operational" with an unstable app: it now follows the apps' states.
- A new app deployed only to staging showed as `Unstable` in the catalog: the hub probed its production upstream,
  which does not exist yet. Production probes now start once the app has a production deployment.
- The stack ("i") on the Applications cards is shown only to admins (`editar_configuracoes`); the version stays on
  every card.
- Deploy on rootless Podman answering 502 after reporting success: the candidate is created as `<name>__new` and
  renamed, and Podman's DNS keeps the creation name. The candidate now gets its final name as a network alias; the
  first staging candidate no longer takes production's aliases (they split production traffic); and the deploy only
  routes to the final name once the hub reaches it by that name, else it fails with the cause (alias DNS).
- Containers page on rootless Podman without cgroup delegation: the engine reported the user's whole cgroup for every
  container (same ~2 GiB and ~200 processes everywhere, above each one's limit); usage now shows as unavailable with
  the reason, and a warning says when the CPU limit is not enforced. The page shows the engine socket on the host
  (`HUB_CONTAINER_SOCKET_HOST`) instead of the path mounted inside the hub, local images without `docker.io/library/`,
  and limits above the host as overcommit instead of a negative free share.
- Install behind a corporate proxy: the sample bucket is created again (the temporary `mc` container inherited the
  engine's proxy and sent the internal call to it); a failure now shows how to create it by hand.
- `install.sh --doctor` without systemd: the proof build uses cgroupfs like the hub's own socket (it failed with
  `did not get container create message from subprocess: EOF`, a false negative).
- `--ca-file` with a whole system bundle (`Argument list too long` in the builds) is refused with a clear message.
- The doctor names `--no-proxy <host>` when an internal mirror fails through the proxy.
- An install rerun warns about `--port`/`--bind`/`--public-url`/`--project`/`--subnet`/`--no-demo-apps` that differ from
  the existing `.prod.env` (they were ignored silently).
- Rootless Podman on a server whose administrator disabled the user manager (`user@.service` replaced, e.g.
  `ExecStart=/bin/true`): the install detects it and goes on without systemd (own socket, cron start) instead of
  asking for a `systemctl restart user@<uid>.service` that cannot help.
- Rootless Podman with `--no-systemd` on a systemd host whose user session has no bus (the administrator would not
  restart `user@<uid>.service`): the hub's own socket gets a `systemd-run` that starts aardvark-dns directly
  (`scripts/install/nosystemd/`), and the install's `docker`/`podman` commands go through that socket
  (`CONTAINER_HOST`), so builds no longer fail with `did not get container create message from subprocess: EOF`.
  The install's stop message offers `--no-systemd` when the administrator says no.
- `hub-start.sh` (cron `@reboot`) found no compose: cron's `PATH` lacks `~/.local/bin`, where `--get-compose` puts it.

### Security
- The sample apps no longer connect as the superuser `hub`: each has its own role, owner of its database
  (`app-hub-db-roles` job, `python -m hub.admin demo-db-roles`; an existing install's tables are handed over), and the
  hub moves the seeded superuser `DATABASE_URL_<APP>` variables to the role at boot.
- The hub revokes `PUBLIC` access to its own database at boot, and app backups, restores and staging clones refuse the
  `hub` database.

### Fixed
- Login looped back to `/login` on an `http://` install other than localhost: `docker-compose.prod.yml` fixed the
  session cookie as Secure. It now reads `HUB_COOKIE_SECURE` from `.prod.env`, and `install.sh` writes `auto` for an
  `http://` URL (with a warning that it is for tests only).
- Behind a corporate proxy, the hub's internal calls (apps, MinIO) followed the `HTTP_PROXY` docker injects into
  containers and failed at the proxy ("Access Denied"). See *Added* (hub.httpclients).
- `hub_update.py`: the `/data` backup now uses `--volumes-from`, so a host-folder `/data` is backed up too; the
  edge health probe also works over HTTPS (an update no longer rolls back on a TLS edge).
- `install.sh`: the sample bucket loop no longer retries 60 times in silence (it shows the error and the likely
  cause once); the final message gives absolute paths; a rerun with an existing `.prod.env` asks nothing again.
- MCP OAuth: a dynamically registered client that did not finish the sign-in within one hour was deleted, and every
  later attempt with the cached `client_id` (mcp-remote, Claude, Copilot) failed with "client_id desconhecido";
  unused registrations now last 30 days (still capped by the unused-client limit and the registration rate limits).
- MCP OAuth: a client metadata document listing a private-use redirect scheme (GitHub Copilot desktop:
  `github-app://oauth/callback`) was refused whole; unsupported redirect URIs are now dropped and the usable
  loopback/HTTPS ones kept.

### Changed
- Home without the Inbox and Shortcuts widgets (the bell and the menu already reach both); saved layouts that
  had them still load.
- `install.sh` with options but no `--yes` now asks for consent; without a terminal it requires `--yes`.
- The edge mounts `infra/edge` (Caddyfile + `plain.caddy`/`tls.caddy`) and `/certs`: the next full `up -d` recreates
  `app-hub-edge` once (a few seconds).
- Deployments › Import package: the main flow is choose the `.hubapp` → preview → variables/secrets → environment →
  deploy. The button states its effect ("Implantar em staging" / "Enviar para aprovação (produção)"). The manifest
  validator moved, collapsed and empty (the example is only a placeholder), to the "Pipeline e CI" tab: the
  deployment always used the manifest inside the package. Empty `config` values are dropped (= keep the hub's value).
  Step-by-step manual import in `platform/docs/dev/guias/publicar.md` (and pointers in the other docs).
- Developer docs: the agent instructions (and the copy-prompt button) are served at `/dev/docs/AGENTS.md`, the app
  rules at `/dev/docs/AGENTS-app.md`; the old `agente.md`/`agents.md` answer 308.

### Added
- Install on corporate networks (`docs/REDE-CORPORATIVA.md`): `install.sh --proxy`, `--no-proxy`, `--ca-file`,
  `--pypi-index`, `--registry-mirror`, `--apk-mirror`, `--goproxy` (also asked interactively), passed to every build
  (Dockerfiles of the hub, MinIO, sample apps and the `hub-cli` template take `IMAGE_PREFIX` and `EXTRA_CA_PEM`).
- `install.sh --doctor`: read-only diagnosis (network through the configured path only, TLS inspection with the
  certificate issuer, CA, mirrors, a build inside a container, disks, port, other projects on the engine); it is also
  step 0 of the install (`--skip-doctor`).
- `install.sh`: notice and consent before acting (`Continuar? (s/N)`; `--yes` = consent, required without a terminal).
- `install.sh`: disk choice (writable disks with free space; `--data-dir` for databases, hub data and MinIO files;
  `--engine-store` for the images on rootless Podman), HTTPS at the edge (`--tls-cert`/`--tls-key`, `tls.caddy`),
  rootless Podman with or without a systemd user session (`--no-systemd`, `--autostart cron|systemd|none`,
  `scripts/hub-start.sh`), and `.secrets/install-cmd.txt` with this install as one command.
- `hub.httpclients`: internal calls are always direct; external ones use `HUB_PROXY` (or `*_PROXY`) except for
  `HUB_NO_PROXY`, hosts without a dot and private addresses, and trust the corporate CA mounted at `/config/ca`.
  Apps built and run by the hub get the proxy, the CA and the mirrors (build args and container environment).
- `POST /api/ops/packages/preview` (multipart `package`, `X-Hub-Request: 1`, same permission and token action as the
  upload): reads only `manifest.json` from the package and returns id, name, version, new app or the current version
  per environment, and `requires` (names only). The Import tab shows it before deploying, with one field per
  `requires.variables`/`requires.secrets` (secrets as password fields) sent as `config`, like `hub deploy`.
- MCP and `/api/v1`: every remaining write action of the API (and the reads that go with them) as tools, with the
  same RBAC as the screens and a `confirm_token` round-trip for the destructive ones: users (delete, unlock; create
  and update now exposed, update counts as destructive), roles (create, update, delete, permissions, apps), access
  grants, variables (create, update, delete, rotate token/database password), settings, API tokens (list, revoke,
  delete), health services, SLOs, incidents, feature flags, analytics (retention, terms, key rotation), log stats,
  connections (create, update, delete, bindings, credential and storage-token rotation), container limits/apply/
  logs/inspect, database provisioning, replicas, backup policy, clone/test, set-aside databases, maintenance
  release, and the personal Inbox read/archive and access requests. JSON bodies are validated against their
  Pydantic schema at the edge (400 naming the field); secrets are write-only and never come back.
- MCP tool and API op `deployments_upload` (`POST /api/v1/deployments/upload-link?env=staging|producao[&commit=]`):
  returns a one-time upload link (`<public base>{mcp.path}/uploads/<ticket>`, 10 minutes, bound to who asked) and a
  ready `curl -F package=@…` command, so an agent behind Cloudflare Access can publish a `.hubapp`. The upload needs
  no session or bearer (the ticket is the credential, stored hashed, spent atomically), re-checks that the owner is
  active and still may upload packages (and the token's app scope), keeps the admin-network rule, is rate limited
  per IP and runs the same import as `POST /api/ops/packages` (`?wait=true` waits; production still waits for
  approval). `POST /api/v1/deployments` also accepts `?wait=true`.
- GitHub icon in the global header (new tab, pt-BR/en label) pointing to `HUB_SOURCE_URL` (default
  `https://github.com/alvesmaia/application-hub`; empty or non-`https://` hides it).
- `install.sh`: "Revisar opções avançadas?" with every optional setting (MinIO folder, audit anchor folder and
  webhook, off-site copy none/SharePoint/S3, Entra ID sign-in, admin CIDRs, proxy, telemetry, update notice,
  public docs, build CPUs); the recommended value is the default and Enter keeps it. `--config-only` only writes
  `.prod.env`; `HUB_OBJSTORE_DIR` puts the MinIO data on a host folder.
- `install.sh`: optional SharePoint questions for the off-site backup copy (or `SP_*` + `SP_SECRET_FILE` without a
  terminal); creates the `backups-sharepoint` connection with `python -m hub.admin add-sharepoint` (secret via
  stdin into the vault) and sets `HUB_BACKUP_OFFSITE_URL`.
- Off-site backup copy to SharePoint: `HUB_BACKUP_OFFSITE_URL=sharepoint://<connection>/<folder>` sends each
  backup package through an existing SharePoint connection and reads it back checking the sha256.
- `platform-py/scripts/db-tests.sh`: tests for the SQL broker against real PostgreSQL, MySQL and SQL Server in
  disposable containers.
- Webhook audit anchor: `HUB_AUDIT_HEAD_URL` (+ `HUB_AUDIT_HEAD_TOKEN`) receives the signed audit head on each event,
  in the background; failures appear on the Audit screen.
- `hub check --full`: also runs the full contract suite (`platform/conformance`, bundled in the CLI wheel) against the
  app, using the `conformance.json` profile (`hub project create` generates one). A profile without `mutation` skips
  the idempotency/audit tests; `CONF_PROFILE` points to the profile.
- SDK: `hub_sdk.realtime` (`canal`, `sse`): notification channel for SSE/WebSocket with `LISTEN`/`NOTIFY` across
  replicas; the "Tempo real" (Real time) guide now uses it instead of the copied file.
- `hub check`: when the app is not ready, the message includes the last `/_hub/ready` response and explains the case
  of a 204 sent with a body (the server drops the response and the only sign was the timeout).
- Single sign-out with Entra ID: signing out of a session opened through Entra also ends the Microsoft session and
  returns to `/login` (register `<HUB_PUBLIC_URL>/login` as the app's redirect URI).
- Entra ID client secret in the vault: `python -m hub.admin set-entra-secret` (reads standard input by default);
  without `HUB_ENTRA_CLIENT_SECRET(_FILE)`, the hub reads it from the vault.

### Changed
- Codebase in English: comments, docstrings, CLI help/prompts/output, app templates (`hub project create`) and
  documentation. The main README is now English; Portuguese in `README.pt-BR.md`. UI texts stay translated
  (pt-BR/en/es) through the i18n catalogs.
- SDK: `hub_sdk.realtime` renamed to `Channel`/`channel` with `start()`, `close()`, `notify()`, `messages()`. The
  Portuguese names (`Canal`, `canal`, `iniciar`, `fechar`, `avisar`, `mensagens`) still work as deprecated aliases
  (`DeprecationWarning`) and will be removed in the next minor release.
- Code size rules (AGENTS.md "Code size and clean code"), enforced by `hub-check` in every project: ruff `C901`
  (complexity > 8), `PLR0912` (> 12 branches), `PLR0915` (> 20 statements), `PLR1702` (> 3 nested blocks, via
  explicit preview) and a file-size ratchet (no code file over 500 lines, `platform-py/size-baseline.json`). The
  whole codebase was refactored to fit, without behavior changes (page HTML, OpenAPI, MCP tools and SDK public
  API checked identical): routes are module-level routers with the shared state as a FastAPI dependency (no more
  routes as closures inside `mount_*`), long work in `*_jobs.py`, page rows in pure `*_view.py`; the shell JS files
  are split by responsibility (e.g. `hub-device-camera.js`, `hub-kit-mount.js`, `hub-nav.js`).

### Fixed
- SDK `openapi_of`: no more "Duplicate Operation ID" warnings in the app logs for page routes that answer
  several methods; duplicate operation ids among `/api/` routes now fail with the ids listed.
- Backups: the database dump no longer carries privileges (`pg_dump --no-privileges`). It held production's grants
  (`ALTER DEFAULT PRIVILEGES FOR ROLE <app role>`), so a clone to staging (or a restore) failed with "permission denied
  to change default privileges" when the database admin is not a superuser. The backup role's grants are applied
  again on every backup.
- Scheduled backups: the apps are backed up at the same time and every run copied its SQL to the same
  `/tmp/hub-role.sql` in the apps database container, so most apps failed each night (`HUB-WRONG-DB` or
  `No such file`). Each `psql -f` file (role, admin, restore) now has its own name.
- SDK: `openapi_of` missed routes added with `include_router` (FastAPI wraps them in one route); the apps no
  longer copy routes one by one.
- Sample apps (ativos, fornecedores, servicos): links and forms follow the public base from `x-hub-base`
  (`hub_sdk.render.public_base`; `Renderer.page` passes it as `base`) instead of a fixed `/apps/<id>`.
- `dash-iso-proof.py`: the usage named `bind` (the command is `link`), and an unknown command silently ran `check`.
- Containers page showed "Em execução" right after Stop: a container read already in flight when an action landed
  was served and cached (`rt.Engine` now drops it).
- Several replicas: `auth.json` was written after the cross-replica lock was released, so a concurrent update
  could be lost; the write now happens inside the lock.
- `install.sh`: a `#` or `&` in the SharePoint folder broke the `sed` that writes `HUB_BACKUP_OFFSITE_URL`.
- Blue/green rollout kept the replaced container's network aliases off the candidate: with upstreams that point to
  an alias (installer/compose names), the app answered 502 after the next hub restart.

### Validated
- Heavy validation after the refactor (15/10/2026, isolated instance): full E2E 148 passed; full ui-sweep (1,918
  visits) with no finding; DR, zero downtime and chaos OK (state database restart: hub back in 1.2 s).
- Load (13/10/2026): 1 hub container = 200 simultaneous users; 2 containers behind the edge = 300
  (`docs/IMPLANTACAO.md`). `uvicorn --workers` is not supported (internal broker port).
- MCP login via real Entra ID (13/10/2026): owner's tenant, Claude Code and GitHub Copilot CLI authenticated through
  the browser (hub OAuth 2.1 with SSO session); tokens with `mcp api:write` scopes recorded in the audit log.

### Removed
- Spanish (`es`) language: the hub and the SDK stay in pt-BR and English. Anyone with `es` saved or a Spanish browser
  now sees English; `PUT /api/me/prefs` with `lang: "es"` returns 400.
- Remnants of the previous stack: parity tool (`platform-py/parity`), copies of the old apps in `platform/demo-apps`
  (only `assets/demo.css` and the JS tests' jsdom remain), non-Python SDK examples in the Contract and in the guides;
  the tests' E2E and `hub pack` now use the `app-hub` stack and the Python CLI. Python only.
- In-Hub approval of agent actions in the Inbox (`destructive_actions = "approve_in_hub"`, page
  `/account/agent-approval/{id}`): the default becomes `confirm` - the first destructive MCP call returns a
  `confirm_token` and the second one executes; the AI client is the one that confirms with the person. `approve_in_hub`
  in configuration is now refused at startup (use `confirm` or `deny`). Old agent requests disappear from the Inbox.
- `docs/migracao/` (migration history).

### Added
- Per-user usage (Settings › Per-user usage (Configurações › Uso por usuário), `/admin/usage`): opens, navigations,
  actions, active days and last access per user and per app, with period/user/app filters and CSV. Collected at the
  gateway, requires nothing from the apps; on by default (`HUB_USAGE=0` turns it off), same retention as analytics.
  API `GET /api/v1/usage` (`usage_query`, also in MCP); access with "Edit settings" (Editar configurações) or
  "View audit" (Ver auditoria).
- `install.sh`: interactive mode (no options, in a terminal) - asks for admin, port, bind, public URL, project,
  network range and example apps, with the default in brackets, shows a summary and asks for confirmation; `--yes`
  keeps the non-interactive mode for CI. `--get-compose` downloads the official docker-compose (fixed version, sha256
  checked) into `~/.local/bin`, for RHEL/Rocky without root.
- Declarative real time via SSE: `data-hub-sse` (same message format as `data-hub-ws`, fallback polling, no app
  JavaScript); "Real time" guide with a full channel example (SSE, WebSocket, `LISTEN`/`NOTIFY`).
- Documentation: agent index at `/dev/llms.txt` and `/llms.txt`; CLI, SDK and Contract indexes with a summary and a
  link to the full text; animated active rail in "On this page" (Nesta página); hand tests with `curl` in the
  "First app" guide (Primeiro app).
- Zero-downtime update: edge `app-hub-edge` (Caddy) on `HUB_PORT`, `scripts/hub_update.py` (backup, copy with the new
  version, swap, observation and automatic rollback; `--rollback`), `/readyz` that checks the database and data,
  optional new-version notice on the Health page (Saúde) (`HUB_UPDATE_CHECK=1`). Tested under load: 0 lost requests.

### Attention
- `HUB_PORT` moves from `app-hub-web` to the `app-hub-edge` edge: the first `up -d` of this version has a ~10 s stop.
  Your own proxies in front keep working unchanged (the target is the same port).

### Fixed
- Storage broker: an upload whose input chunks were bigger than the upload blocks (e.g. SharePoint upload
  sessions) lost data and failed with "O corpo terminou antes do tamanho declarado".
- Containers page: a container whose image was removed (e.g. by `docker image prune`) blanked the whole page
  ("Sem conexão" for every app); it now falls back to the image name in the container config.
- `hub_update.py --build` built the code of the folder that created the container, not of the checkout running the
  script; updating from a new clone rebuilt the old code.
- Several replicas on the same volume (zero-downtime update, scaling): `ux.json` (preferences), `usage.json`,
  `analytics.json` and `metrics.json` were rewritten in full by each replica, and one would erase what the other had
  written. Writes now happen under a file lock: preferences are re-read before changing, and telemetry adds to the
  file only what the replica counted since the last write.
- SQL broker: "read and write" connections discarded the write (always rollback, on all three databases) and reported
  success; they now commit. On SQL Server, statements with no rows back (`INSERT`, DDL) failed with "Previous statement
  didn't produce any results"; they now return an empty result.
- Entra ID login for users still holding the temporary password (e.g. the first administrator) fell into the mandatory
  password change, and MCP over OAuth rejected the token; the SSO link now voids a temporary password that was never
  changed.
- `hub_update.py`: on Docker with containerd, `--build` failed at backup because the running image lost its reference
  when it received a new `latest`; it now gets the tag `<proj>-web:pre-update` beforehand (backup, rollback and return
  use the tag). The data-volume backup no longer fails when a file changes during the copy.
- Guided tour on the Home page (Início): Esc closes it with focus anywhere on the screen (before, only inside the tour),
  and there is a Close (Fechar) button (×); both remember the step to resume later.
- MCP 2026-07-28: lists carry `ttlMs` and `cacheScope` (Claude Code refused `tools/list`); the SDK no longer loses the
  types of nested schemas when building tools from the app's OpenAPI.
- Installing without the example apps (`HUB_APPS_JSON=./apps.empty.json`) brought the hub down at boot
  (`Aplicação desconhecida: ativos` (Unknown application: ativos)): initial variable loading now discards app bindings
  outside the catalog.
- `hub deploy`: the hub's refusal comes back with its reason (in the `error` field) - before, a large package only said
  `400`. `hub pack` refuses before sending anything over 20 MB and points to the largest files; the hub reports the
  size and the limit. Limit documented in the publishing guide.
- `hub check`: the `§3 página`/`§3 fragmento` conformance failure shows the status and the last exception from
  `.hub/check-app.log` (and, for `no such column`/`no such table`, the tip to delete `.hub/*.db`).
- Rootless Podman (RHEL/Rocky): apps start - tmpfs `/scratch` with `U` instead of `uid=`/`gid=` (refused by Podman);
  without the `cpu` controller delegated to the user, build and containers run without a CPU limit instead of every
  `RUN` failing; compose socket configurable (`HUB_CONTAINER_SOCKET_HOST`) and `install.sh` detects rootless Podman,
  warns about linger/CPU and records the socket; `HUB_BIND6` avoids the `[::1]` conflict with `--bind 0.0.0.0`;
  `install.sh --clone` uses the public repository. Guide in docs/IMPLANTACAO.md (rootless Podman section).
- `hub dev`: forwards WebSocket; uses the same internal token as the app (no 401 on `/_hub/*`); console in UTF-8.
- CLI templates: `uvicorn[standard]`; formatted even with a 32-character id; clear message for an outdated
  `openapi.json`. `hub check` shows the fix command for lint and formatting.
- Contract §13 aligned with §25 (WebSocket `connect-src`); backup scheduler test no longer depends on the clock.

## [0.2.0] - 2026-10-09

### Added
- Dashboard kit (lightweight BI): SQL connections in Connections (Conexões) - PostgreSQL, MySQL/MariaDB and SQL Server
  (password in the vault, read-only by default, row/time limits, test) - and app queries through the broker
  (`POST /_hub/sql/{conexão}/query`, audit without data).
- SDK: `hub_sdk.sql` (broker in the hub, `.hub/connections.toml` in dev, `from_engine`) and `hub_sdk.dashboards`
  (datasets with cache, filters, KPIs, SVG line/area/bar/pie/donut charts, table, CSV/XLSX export); extra
  `hub-sdk[dashboards]`.
- CLI: `hub project create --template dashboard` (or `--with dashboards`); `hub dev` prepares local SQL connections
  with sample data. Guide `platform/docs/DASHBOARDS.md`; contract §22.1.
- Developer portal at `/developers`: Getting started, CLI, SDK, Guides and Contract, built from versioned Markdown
  (server-side rendering, anchors, copy code, filter, raw Markdown at `/dev/docs/*.md`); generated CLI and SDK
  references (`python -m hub.ops.devdocs`); "Copy prompt" (Copiar prompt) button (`data-hub-copy-prompt`) per language.

### Changed
- `hub`, `hub_sdk` and `hub-cli` unified at 0.2.0 (CLI templates pin `hub-sdk==0.2.0`).

## [0.1.0] - 2026-10-08

First public release (pre-1.0). Hub in Python 3.12 (FastAPI + Jinja2 SSR, asyncpg, PostgreSQL, MinIO, Docker).

### Platform
- Global shell (header + menu) that never goes away; apps composed on the same origin, without iframes and without
  app-owned JavaScript (`data-hub-*` behaviors, `hub-safe.js` sanitizer, per-page CSP, Trusted Types).
- Gateway `/apps/{id}/…` and `/_frag/{id}/…`, signed identity for apps (`x-hub-user`), public base (`x-hub-base`),
  WebSocket through the gateway, mandatory readiness at `/{app}/_hub/ready`.
- Local login with a password policy, sessions, role-based access control (RBAC), personal scoped tokens; single
  sign-on with Microsoft Entra ID (OIDC + PKCE, group/role mapping).
- Administration: users and roles, variables and connections (SharePoint/S3 through the broker - credentials never in
  HTML/API/logs), chained audit with a signed external anchor, vault with master key and rotation.
- Operations: deployments via `.hubapp` packages with image build, blue/green, staging, container supervisor, backups
  with least-privilege credentials and restore, "Provision storage" (Provisionar armazenamento).
- Inbox (approvals, access requests), federated search, Home, onboarding, usage analytics (MAU), health, SLOs, logs and
  observability (OTLP, profile with OTel Collector + Jaeger).
- Public API `/api/v1` (OpenAPI 3.1, `/api/docs`) and MCP `/mcp` with OAuth 2.1 (own authorization server), generated
  from a single operations table.
- i18n pt-BR / en / es; Alvesmaia visual identity (light + dark), PWA, device features (barcode/QR reading with ZXing,
  offline queue, printing).
- Developer kit: `hub-cli` (`hub new|dev|check|pack|mcp|deploy`) and the Python SDK `hub_sdk`, served by the hub itself
  at `/dev/cli/simple/`.

### Sample apps (optional, `demo-apps` profile)
- `ativos` (Asset Management), `fornecedores` (Supplier Network), `servicos` (Service Center), `coletor` (data
  collection by camera/reader).

### Distribution
- Apache-2.0 license (`LICENSE`, `NOTICE`), trademark policy (`TRADEMARKS.md`).
- From-scratch install with `platform-py/scripts/install.sh` (generates secrets, builds everything from source, creates
  the first administrator); project/port/network names configurable for multiple instances on the same host.
- Manual image workflow on GHCR + `docker-compose.ghcr.yml`.
