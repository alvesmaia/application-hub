# Approvals

An app asks the hub for a person's approval; the hub shows the request, collects the decision (in one or more
stages) and calls the app back **once** with the result. The app keeps the business effect; the hub keeps who may
decide, the e-mails and the history.

- The request goes in the outbox, in the same transaction as the action that needs it.
- People decide in the app's own approvals page, in the hub's Inbox and Approvals, or from the e-mail
  ([Where people decide](#where-people-decide)).
- The app receives the final decision at `POST /<id>/_hub/approvals/<approval_id>`.
- The requester does not decide their own request. To test a flow with a single account, the hub may set
  `HUB_APPROVALS_ALLOW_SELF=1` (off by default): the requester then decides and receives the "pending" e-mail,
  and the audit trail marks it. Access requests are never self-granted.

Rules in full: Contract §20 ([Contract](/developers/contrato)).

## Ask for an approval

`approval_id` is the app's own id for the request (1 to 80 characters, `[A-Za-z0-9_.:-]`). Write the event with the
same connection as the action:

```python
from hub_sdk import approvals, outbox

ev = outbox.approval_request(
    user.login,                      # requester
    f"sd-{ticket_id}",               # approval_id
    f"Aprovar chamado {protocol}",   # title
    f"{user.name} pediu aprovação",  # body
    f"{base('servicedesk')}/requests?protocolo={protocol}",  # link into the app
    to_roles=["Gestor"],
)
await outbox.write(conn, ev)
```

Single step: the targets are `to_users` (login or e-mail) and/or `to_roles`. Only a target with the permission
**Aprovar solicitações** (Approve requests) who can open the app decides.

The roles an app may address come from `notify_roles` in the manifest; without it, any non-administrative role.

## Stages

Up to 10 ordered stages, each with users (e-mail) and/or roles and a rule:

```python
stages = [
    approvals.stage(roles=["Gestor"]),                         # any: the first approval closes the stage
    approvals.stage(users=["diretoria@empresa.com"], rule="all"),  # all: every user, one member per role
    approvals.stage(roles=["Financeiro"], rule=2),             # N approvals
]
ev = outbox.approval_request(user.login, approval_id, title, body, link, stages=stages)
```

- Any rejection is final; a met rule moves to the next stage; the last one approves.
- Who decides: whoever is listed in the **current** stage, has not decided in it yet and is not the requester.
  No permission and no access to the app needed.
- An e-mail approver without a hub account sees the request at their first sign-in (SSO).
- With `stages`, `to_users`/`to_roles` are ignored. At most 50 approvers per stage.

## Receive the decision

Set the handler before `sdk.install(app)`. It runs once per request, with the final result:

```python
async def decide(d: approvals.ApprovalDecision) -> str:
    async with sdk.pool.acquire() as c, c.transaction():
        row = await load_pending(c, d.approval_id)   # lock the row
        if row is None:
            raise approvals.NotFound                  # 404
        if row["status"] != "pending":
            raise approvals.AlreadyDecided(row["status"])  # 409 with the current state
        await apply(c, row, d.status)                 # "approved" | "rejected"
    return d.status

sdk.approvals = decide
```

- `d.approver` is whoever closed it; `d.comment` their comment; `d.history` every decision of a staged request
  (`stage`, `email`, `name`, `decision`, `comment`, `at`).
- Apply it **once**, in one transaction: state, business effect, audit and, if you want, a notification to the
  requester (`outbox.notification`).
- Raise `approvals.Forbidden("reason")` for a business rule (403). An app that refuses the requester as approver
  (like the Service Desk sample) also refuses it with the hub switch on.
- Return the same result as the decision. A different one shows "Falha ao avisar o app" (Failed to notify the app)
  and alerts the administrators.
- No answer, or a 5xx: the request shows "Falha ao avisar o app" and can be decided again. That is why the handler
  must answer 409 when called twice.

## Attachments

Upload each file before the request (up to 10 per request, 25 MB each) and list the ids:

```python
att = await approvals.upload_attachment("resumo.txt", content, "text/plain")
ev = outbox.approval_request(..., attachments=[att])
```

The hub keeps the files in its own storage. Participants download them from the request page, and each download is
audited. An unknown id makes the hub drop the whole request (a warning in its logs). An upload not used within
24 h is deleted.

## E-mail

With a `mail` connection, the hub e-mails the approvers of each stage the request reaches (never the requester)
and the requester at the final result. The e-mail links to the request page and has no approve/reject button:
deciding requires signing in. People with an account can turn it off in their notification preferences.

With `open_in_app=True` (and a `link`), the e-mail's button opens the app's page with the request in a side panel
over it (see below) instead of the hub's request page.

**Outlook cards (optional).** Two switches, both needed: the admin turns Actionable Messages on in the hub
(`HUB_AM_ORIGINATOR`, `HUB_AM_AUDIENCE`, `HUB_AM_TENANT`, setup below) and the app asks for it in its manifest,
`"approvals": {"outlook_card": true}` (default `false`). Nothing else changes in the app: the decision made in
Outlook reaches it through the same `sdk.approvals`. With either switch off the e-mail is the usual HTML one.
Then the pending e-mail also carries an Adaptive Card: in Outlook (Exchange Online)
it refreshes when opened - a decided or expired request shows its result - and lets the approver approve or reject
inside the e-mail. Other clients show the usual e-mail. Setup, once per tenant:

1. In Entra, register an app (single tenant), expose an API (Application ID URI, e.g.
   `api://auth-am-<guid>/<guid>`), add a scope and pre-authorize the Actionable Messages app
   `48af08dc-f6d2-435f-b2a7-069abd99c086` for it. Keep the app on v1 access tokens (manifest
   `requestedAccessTokenVersion` = `null` or `1`): with v2 the token's audience is the app's GUID, not the
   Application ID URI, and the hub refuses it. If the portal generates its own Application ID URI, add it to the
   app's identifier URIs too.
2. In the Actionable Email Developer Dashboard (https://aka.ms/ActionableMessagesPortal), register a provider:
   sender = the mail connection's mailbox, target URL = the hub's public HTTPS address, "MsEntra Auth" with that
   app's id and Application ID URI; scope "Organization" (approved by the tenant's admin). To try it first, scope
   "Test Users" is approved at once and works only for the mailboxes listed in it.
3. On the hub: `HUB_AM_ORIGINATOR` = the provider id, `HUB_AM_AUDIENCE` = the Application ID URI, `HUB_AM_TENANT`
   = the tenant id. Outlook calls `POST /am/approvals/{ticket}`, so the hub must be reachable over HTTPS.

On a staged request the card follows the stage: while it waits it shows "Etapa x de n", and only the people who may
decide the current stage see Approve/Reject (an earlier stage's approver sees the status only); "Decidido por" appears
with the final result.

Only the e-mail's own recipient acts (a random ticket per recipient, checked against the Outlook account in Entra's
token), and the decision follows the Inbox rules for that person's hub account.

## Deadline

`approval_request(..., expires_at=datetime(..., tzinfo=UTC))` (or ms since the epoch, at most a year ahead): past
it, the request becomes `expired` - nobody decides it, the requester gets an e-mail and the app's decision endpoint
gets `decision="expire"` (`ApprovalDecision.status == "expired"`, sent by the hub itself, no permission checked).

The app can style the "pending" e-mail:

```python
ev = outbox.approval_request(
    ...,
    mail_subject="Aprovação: {{title}}",
    mail_html="<p>{{requester}} pediu: {{body}}</p><p><a href='{{link}}'>Abrir</a></p>",
)
```

Placeholders: `{{link}}`, `{{title}}`, `{{body}}`, `{{requester}}`, `{{app}}`, `{{stage}}`, `{{stage_count}}`.
Without `{{link}}` the hub adds its button. Recipients and the final-result e-mails stay the hub's.

## Test in `hub dev`

The whole flow runs in `hub dev`: the request appears at `/approvals` within a few seconds, you decide it there and
the app's handler gets the result. There is a single simulated user, `dev.user`, so:

- **Let the requester decide.** Without this switch, deciding your own request answers 403:

  ```bash
  HUB_APPROVALS_ALLOW_SELF=1 hub dev                       # bash
  $env:HUB_APPROVALS_ALLOW_SELF="1"; hub dev               # PowerShell
  ```

- **Address the request to that user:** `to_users=["dev.user"]` or `approvals.stage(users=["dev.user"])`. A request
  only for `Administrador` is dropped (the app sees no error) unless `notify_roles` in the manifest lists that role.
- **Not available:** attachments and `approvals.status()` need the hub's broker and raise `StorageError` (503).

**Staging does not generate requests:** the hub collects them from production only, so a request made in staging never
reaches `/approvals`. To test with several people, attachments or e-mail, use a separate test hub and deploy the app to
its production environment.

## Where people decide

**Default: the app's own approvals page.** An app that asks for approvals has the page in its sidebar, with the hub's
list and side panel (description, status, files, stages, history, comment, Approve/Reject), only with its own requests:

```python
INFO = AppInfo(..., nav=(..., NavItem("approvals", "Aprovações", "check")))
render = Renderer(INFO, HERE / "templates")
render.install_approvals(app)          # GET /<id>/approvals
```

Nothing else to write: the hub draws the list and the panel, checks who may see and decide, and calls
`sdk.approvals` with the result. The app never lists requests, opens files or decides by itself.

- **A page of your own around the list** (a title, a summary, another place): put `<div data-hub-approvals></div>`
  in any template of the app. `data-hub-approvals="requested"` or `"decided"` opens on that filter instead of
  "To decide".
- **When the app does not want a page:** the hub's own, filtered by the app. Use `approvals_nav(app_id)` in
  `AppInfo.nav` instead of the `NavItem` above; it opens `/approvals?app=<id>`.
- **Everything in one place:** the hub's Inbox and Approvals always list the requests too, whatever the app chose.

An older hub (before 0.48) shows a link to its own page in place of the list. In staging the list is empty: requests
come from production only.

Other ways in:

- **Link from the app:** `approvals.approval_url(approval_id)` gives `/approvals/app/<id>/<approval_id>`, the stable
  page of that request.
- **Panel over the app's screen:** any app page with `?hub-approval=<approval_id>` opens that request in the side
  panel; the decision goes to the hub. Someone who may not see it gets no panel.
- **JSON:** `GET /api/me/approvals` and `GET /api/me/approvals/{id}` for participants.

Example: the Service Desk sample app (`platform/demo-apps-py/servicedesk`, `approvals.py`) asks a single-step
approval when a ticket opens and a two-stage one, with an attachment, from the ticket's menu.
