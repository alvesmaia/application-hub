# Application Hub deployment

This repository holds the hub version and configuration of each environment. Every change goes through a pull request.
The `Deploy hub` workflow applies it to the server.

| What | Where |
| --- | --- |
| Hub version | `hub-version` (a release tag, e.g. `v0.28.0`) |
| Plain settings | `environments/<environment>.env` (`KEY=value`, names from the hub's `prod.env.example`) |
| Passwords, tokens, keys | Settings › Environments › `<environment>` › secrets, with the same name |

- **Change a setting or upgrade the hub:** open a pull request that edits `environments/…` or `hub-version`. After the
  merge, the deploy runs. Production waits for the environment's reviewers.
- **Change a secret or an Environment variable:** GitHub does not trigger a run for that. After saving it, start
  Actions › Deploy hub › Run workflow.
- **Roll back:** revert the commit (`git revert`). The deploy runs again with the previous version and configuration.

Setup and rules: `docs/IMPLANTACAO.md` of the Application Hub, section "Deploy from a GitHub repository".
