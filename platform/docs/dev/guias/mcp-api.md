# App API and MCP

Every app exposes a JSON API at `/<id>/api/v1/*` and the `openapi.json` document.

- Each route has an `operation_id`: it becomes the app's MCP tool name in the hub MCP.
- Reads are `GET`; every mutation (`POST`/`PUT`/`PATCH`/`DELETE`) requires approval when called through MCP.
- Errors in RFC 9457 (`hub_sdk.api.problem`); without identity, `401`.
- `hub check` regenerates `openapi.json`; the package is refused without it.

## The app's tools in the hub MCP

The hub lists each operation as the tool `<app>.<operation_id>`, only for users who reach the app. Mutations need
confirmation in the client. Turn it off with `mcp.enabled: false` in the manifest or `HUB_MCP_ENABLED=0`.

Connecting an agent, publishing through MCP and the hub's own tools: [MCP](/developers/mcp).

Details: Contract §23 and §24 ([Contract](/developers/contrato)).
