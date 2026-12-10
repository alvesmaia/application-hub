# Conformidade do contrato de app - 2026-12-10T17:32:25-03:00

Suíte `platform/conformance` (pytest, caixa-preta por HTTP; ver `platform/docs/CONTRATO-APP.md`)
rodando dentro das redes internas de cada app do compose, com o app-hub-iso-web parado (a suíte confere
o outbox) e o teste de desligamento gracioso (`docker stop -t 10` → saída 0).

| App | Stack | pytest | SIGTERM | Resultado |
|---|---|---|---|---|
| servicedesk | python | 25 passed, 4 skipped in 1.77s | saída 0 em 0.9 s | ✅ |

Logs e JUnit por app nesta pasta.
