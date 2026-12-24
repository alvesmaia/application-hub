# Getting started

Create a platform app, run it on your computer and publish it to this hub. Prerequisites: **uv** and Python 3.12 -
no Docker, no Postgres, no access to the repository.

> **Coding agents:** read [`/dev/llms.txt`](@HUB@/dev/llms.txt). It lists the original Markdown of each page
> (`/dev/docs/<página>.md`), with the complete code. A summary of the HTML loses the examples.

## Install the CLI

```bash
uv tool install hub-cli --index @HUB@/dev/cli/simple/
hub --help
```

The index `@HUB@/dev/cli/simple/` is public and read-only (wheels of `hub-cli` and `hub-sdk`). Today there is one
stack: `python-fastapi` (`hub project stacks`).

Behind a corporate proxy that inspects TLS (the hub's certificate comes from a company CA): install with
`uv tool install --native-tls …` (uv then uses the system's certificate store). The CLI trusts the system store and
the public CAs; if the company CA is not in the system store, point `SSL_CERT_FILE` to a `.pem` file with it. Never
turn certificate checks off. A refused certificate shows "certificado TLS do hub não confiável" with the reason.

## Updates

After `hub login`, the CLI follows the version of that hub on its own: it checks at most once an hour, installs the new
version beside the one in use and runs the command in it (`CLI atualizada: 0.47.0 → 0.47.1`). If the hub is out of
reach or the download fails, it goes on with the version it has.

- **`hub dev` left open** restarts itself on the new version, on the same port, after 5 minutes with no page used and no
  file saved. `.hub/` (database, files, settings) is kept; what is only in memory is lost (a running task, an approval
  request not collected yet). A version that does not start is given up and the previous one returns.
- **The project's SDK never changes by itself**, because it goes to production with the app. `hub check` warns when it
  differs from the hub's; `hub update --sdk` replaces it and runs the tests.
- **`hub update --check`** shows what is out of date; `hub update` brings the CLI to the hub's version now;
  `hub update --auto off` turns the automatic update off (`on` brings it back). In CI it is always off.
- **Existing projects:** `hub update --setup` adds the update instructions for agents to `AGENTS.md` (new projects
  already have them).

A CLI older than 0.47.0 does not have this: update it once with
`uv tool install --reinstall hub-cli --index @HUB@/dev/cli/simple/` (close every `hub dev` first).

## First app in 5 commands

```bash
hub project create estoque --stack python-fastapi --yes
cd estoque && uv sync
hub check
hub dev
hub deploy --env staging --yes
```

1. `hub project create` generates the app from the template (manifest, screens, API, tests, `AGENTS.md`).
2. `uv sync` installs the dependencies (the SDK comes in `vendor/`).
3. `hub check` runs lint, types, tests with coverage, manifest, `openapi.json` and local conformance.
4. `hub dev` starts a local hub with the app inside the shell at `http://localhost:4173/apps/estoque`.
5. `hub deploy` packages and sends it; production (`--env production`) stays pending approval. No token? `hub pack --build-dir .`
   and import the `.hubapp` on the Deployments screen ([Publishing](/developers/guias/publicar)).

## Login (only to publish)

`project create`, `check` and `dev` work without login. To publish, sign the CLI in once: it prints a link and a
code, you approve them in the browser (signed in to the hub) and the CLI stays signed in as you, with your
permissions, for every command (`deploy`, `mcp` and the others). The session renews itself and ends after 30 days
unused or 90 days in total; see or revoke it in [My account › Access](@HUB@/account/access).

```bash
hub login --hub @HUB@
```

An AI agent that gets "não autenticado: rode `hub login`" runs `hub login` and shows you the link and the code.
In CI there is nobody to approve: create a personal token with the deploy actions (**upload** and **status**) in
[My account › Access](@HUB@/account/access) (ideally of an account made for the pipeline) and pass it with
`--token-file` or the `HUB_TOKEN` variable; never write the token to project files.

## Rules that `hub check` enforces

- **Mandatory API** (Contract §23): keep `install_api` in `app.py` and `"api": {"enabled": true}` in the manifest,
  even if the app only has screens. Changed a route? `hub check` regenerates `openapi.json`; only `pytest` fails with the old one.
- **Formatting**: `uv run ruff format . && uv run ruff check --fix .` fixes what `hub check` reports.
- **No app JavaScript of your own**: screen behavior comes from `data-hub-*` attributes
  ([Screen patterns](/developers/guias/telas)); real-time in [Real-time](/developers/guias/tempo-real).
- `hub dev` uses the appearance (colors, font, logo, name) of the hub you signed in to with `hub login`; restart it to pick up a change.
- `hub dev` reloads when you change `src/`; changed `pyproject.toml` or `manifest.json`? Run `uv sync` and start `hub dev` again.

## Next steps

- [CLI reference](/developers/cli) and [SDK reference](/developers/sdk)
- [MCP](/developers/mcp): connect an AI client to the hub, publish and operate through it
- [Guides](/developers/guias): first app, publishing, database, storage, screens, app API, approvals
- [Parameters](/developers/parametros): every environment variable of the hub, the apps and the CLI
- [App contract](/developers/contrato): what the hub requires of every app
