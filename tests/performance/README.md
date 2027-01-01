# Tests de performance (k6)

Deux scénarios k6, exécutés avec l'image Docker `grafana/k6` (aucune
installation locale requise) :

- `smoke.js` : 1 utilisateur virtuel pendant 30 s, vérifie que les
  endpoints répondent dans des délais nominaux.
- `load.js` : montée en charge jusqu'à 30 utilisateurs virtuels
  (~4 minutes au total), seuils de latence p95 et de taux d'erreur.

## Usage

```bash
make perf-smoke
make perf-load
```

Variables optionnelles (valeurs par défaut locales) :

- `BASE_URL` (défaut `http://127.0.0.1:8000`)
- `K6_ISSUER` (défaut `http://127.0.0.1:4444`)
- `K6_CLIENT_ID` / `K6_CLIENT_SECRET` : identifiants d'un client Hydra
  en `client_credentials` (scopes `users:read`, `users:write`). Sans
  identifiants, les scénarios tournent anonymement (réponses 401).

## Seuils par défaut

| Scénario | Métrique | Seuil |
| --- | --- | --- |
| smoke + load | `http_req_failed` | < 1% |
| smoke + load | `checks` | > 99% |
| health (p95) | `http_req_duration` | < 200 ms (smoke) / < 150 ms (load) |
| users list (p95) | `http_req_duration` | < 400 ms |

En CI, le job `performance` tourne sur les PRs (smoke uniquement), sur
`main` (smoke + load), la nuit (`schedule`) et à la demande
(`workflow_dispatch`). Il est non bloquant (`continue-on-error`).

## Comparaison entre runs

En CI, le job `performance` :

- tourne sur les PRs (smoke uniquement) **et** sur `main` (smoke + load),
- compare les métriques du run à la baseline du dernier run `main`
  (persistée via le cache Actions : `k6-baseline-*`),
- publie un tableau de delta (requêtes, taux d'échec, checks, latences
  p95) en commentaire de la PR et dans le résumé du run.

Localement, la comparaison se fait à la main :

```bash
k6 run --summary-export baseline.json tests/performance/smoke.js
k6 run --summary-export current.json tests/performance/smoke.js
uv run python tests/performance/compare.py baseline.json current.json
```
