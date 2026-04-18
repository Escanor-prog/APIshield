# APIShield

Mini **API Gateway** : point d’entrée unique vers des APIs HTTP avec **clés API**, **rate limiting** (fenêtre glissante Redis), **journalisation** (PostgreSQL), **cache GET** optionnel (Redis), et un **dashboard** React pour le suivi et la gestion des clés.

## Fonctionnalités

| Domaine | Comportement |
|--------|----------------|
| **Authentification client** | Header `X-API-Key` (UUID) — vérification en base (`api_keys`). `401` si absente/invalide, `403` si clé désactivée. |
| **Rate limiting** | Fenêtre glissante **60 s**, limite **par minute** configurable par clé (`rate_limit`). Clé Redis : `gateway:{uuid}:window`. `429` + `Retry-After` si dépassement. |
| **Proxy HTTP** | Transfert via **httpx** (méthode, corps, en-têtes filtrés hop-by-hop). Erreur réseau → `502` JSON. |
| **Logs** | Insertion asynchrone dans `request_logs` (endpoint gateway, méthode, statut, durée ms). |
| **Cache** | Requêtes **GET** : clé `cache:{api_key}:{chemin?query}`, TTL **30 s**. |
| **Admin** | Header `X-Admin-Key` (valeur = `ADMIN_API_KEY`) pour `/admin/*` et `/stats/*`. |
| **Limitation admin** | **slowapi** + Redis (`limits`) sur les routes admin/stats (anti abus). |
| **JWT** | `JWT_SECRET` validé au démarrage (round-trip PyJWT) ; clés client = UUID en base, pas des JWT. |

## Stack

- **Backend** : Python 3.12, [FastAPI](https://fastapi.tiangolo.com/), [Uvicorn](https://www.uvicorn.org/), [asyncpg](https://magicstack.github.io/asyncpg/) (SQL brut, pas d’ORM), [Redis](https://redis.io/) async, [httpx](https://www.python-httpx.org/), [PyJWT](https://pyjwt.readthedocs.io/), [slowapi](https://github.com/laurents/slowapi) + [limits](https://limits.readthedocs.io/) \[redis\], [pydantic-settings](https://docs.pydantic.dev/latest/concepts/pydantic_settings/).
- **Frontend** : [Vite](https://vitejs.dev/) + [React](https://react.dev/) + [Recharts](https://recharts.org/).
- **Données** : PostgreSQL 16, Redis 7.
- **Orchestration** : un seul [`docker-compose.yml`](docker-compose.yml) à la racine.

## Architecture (flux proxy)

```mermaid
flowchart LR
  Client[Client]
  GW[FastAPI]
  PG[(PostgreSQL)]
  RD[(Redis)]
  Up[API distante]

  Client -->|X-API-Key| GW
  GW --> PG
  GW --> RD
  GW -->|httpx| Up
  GW -.->|log async| PG
```

## Structure du dépôt

```
APIShield/
├── docker-compose.yml      # postgres, redis, backend:8000, frontend (Vite)
├── .env.example            # Modèle de variables (copier vers .env)
├── test_gateway.sh         # Script de test (clé, requêtes, 429, stats)
├── backend/
│   ├── Dockerfile
│   ├── requirements.txt
│   └── app/
│       ├── main.py         # App, CORS, lifespan, routers
│       ├── core/           # config, limiter (slowapi), jwt_util
│       ├── db/             # pool asyncpg, schéma SQL
│       ├── api/            # admin, stats, proxy, auth_proxy
│       ├── services/       # rate_limit (sliding window), logging_async
│       ├── deps.py
│       └── models/
└── frontend/
    ├── Dockerfile
    ├── package.json
    └── src/                # App.tsx, api.ts, Recharts
```

## Prérequis

- [Docker](https://docs.docker.com/get-docker/) et [Docker Compose](https://docs.docker.com/compose/) (v2 ou `docker-compose`).

## Démarrage rapide

1. **Cloner** le dépôt et se placer à la racine.

2. **Variables d’environnement**  
   Copier `.env.example` vers `.env` et adapter au minimum :

   | Variable | Rôle |
   |----------|------|
   | `DATABASE_URL` | Surchargé en Docker par le compose pour pointer vers le service `postgres`. |
   | `REDIS_URL` | Surchargé en Docker vers le service `redis`. |
   | `JWT_SECRET` | Secret pour la validation PyJWT au démarrage. |
   | `ADMIN_API_KEY` | Clé pour le dashboard et les routes `/admin/*`, `/stats/*`. |
   | `TARGET_API_URL` | URL de base du proxy générique `/proxy/...`. |
   | `WEATHER_API_BASE` | Défaut : `https://wttr.in` — route `/proxy/weather/...`. |
   | `JOKES_API_BASE` | Défaut : `https://official-joke-api.appspot.com` — route `/proxy/jokes/...`. |
   | `FRONTEND_PORT` | (Optionnel) Port **hôte** du dashboard si `5173` est déjà pris (ex. `5174`). |

   Le fichier **`.env` est ignoré par Git** (ne pas committer de secrets).

3. **Lancer la stack**

   ```bash
   docker compose up --build
   ```

   Ou : `docker-compose up --build`

4. **URLs**

   - API : [http://localhost:8000](http://localhost:8000)  
   - Dashboard : [http://localhost:5173](http://localhost:5173) ou `http://localhost:${FRONTEND_PORT}`  
   - Santé : `GET /health` → `{"status":"ok"}`

   **Note :** PostgreSQL et Redis ne sont **pas** exposés sur l’hôte par défaut (accès interne Docker uniquement). Seuls le backend (**8000**) et le frontend ( **5173** ou `FRONTEND_PORT`) sont publiés.

## Schéma PostgreSQL

Créé au démarrage du backend (`CREATE TABLE IF NOT EXISTS`).

- **`api_keys`** : `id`, `key` (UUID), `name`, `is_active`, `rate_limit` (req/min), `created_at`
- **`request_logs`** : `id`, `api_key`, `endpoint`, `method`, `status_code`, `response_time_ms`, `timestamp`  
  Index sur `(timestamp)` et `(api_key, timestamp)`.

## API HTTP (résumé)

Toutes les réponses JSON sont sous forme `{ "data": ... }` sauf erreurs FastAPI.

### Public

| Méthode | Chemin | Description |
|---------|--------|-------------|
| `GET` | `/health` | Statut du service. |

### Proxy (clé client requise)

Header **`X-API-Key: <uuid>`**.

| Méthode | Chemin | Upstream |
|---------|--------|----------|
| `*` | `/proxy` | `TARGET_API_URL` (racine) |
| `*` | `/proxy/{path}` | `TARGET_API_URL` + `path` |
| `*` | `/proxy/weather/{path}` | `WEATHER_API_BASE` + `path` |
| `*` | `/proxy/jokes/{path}` | `JOKES_API_BASE` + `path` |

### Admin (`X-Admin-Key` requis)

| Méthode | Chemin | Description |
|---------|--------|-------------|
| `POST` | `/admin/keys` | Body : `{ "name", "rate_limit" }` — crée une clé, retourne l’UUID une fois. |
| `GET` | `/admin/keys` | Liste des clés (clé affichée masquée). |
| `PATCH` | `/admin/keys/{id}/block` | Désactive la clé. |
| `PATCH` | `/admin/keys/{id}/unblock` | Réactive la clé. |
| `GET` | `/admin/alerts` | Clés ayant eu au moins un **429** dans les **10 dernières minutes**. |

### Statistiques (`X-Admin-Key` requis)

| Méthode | Chemin | Description |
|---------|--------|-------------|
| `GET` | `/stats/summary` | Totaux 24 h, taux d’erreur (4xx/5xx / total), appels dernière minute. |
| `GET` | `/stats/top-endpoints` | Top 5 endpoints par volume (24 h). |
| `GET` | `/stats/timeline` | Appels par minute sur les **30 dernières minutes**. |

## CORS

Le backend autorise les origines **`http://localhost`**, **`http://127.0.0.1`** avec **n’importe quel port** (regex), pour le dashboard Vite sur différents ports.

## Dashboard

- Saisir la **Admin key** (= `ADMIN_API_KEY`) en haut de page (stockée en `sessionStorage` sous le nom `apishield_admin_key`).
- Rafraîchissement automatique des stats **toutes les 5 secondes**.
- Génération de clés, blocage / déblocage.

Variable frontend : `VITE_API_URL` (dans le compose : `http://localhost:8000` pour le navigateur sur la machine hôte).

## Script de test

```bash
chmod +x test_gateway.sh
export ADMIN_API_KEY=...   # même valeur que dans .env
./test_gateway.sh
```

Variables optionnelles : `GATEWAY_URL` (défaut `http://localhost:8000`).

Le script : health → création d’une clé (rate limit bas) → requêtes proxy → déclenchement **429** → lecture `stats/summary` et `admin/alerts`.

## Développement (sans Docker, optionnel)

- Backend : `cd backend && pip install -r requirements.txt && uvicorn app.main:app --reload --host 0.0.0.0 --port 8000`  
  (PostgreSQL et Redis doivent être accessibles selon `DATABASE_URL` / `REDIS_URL`.)
- Frontend : `cd frontend && npm install && npm run dev`  
  Configurer `VITE_API_URL` si l’API n’est pas sur `localhost:8000`.

## Sécurité (production)

- Ne jamais committer `.env` ni de jetons.
- Utiliser **HTTPS**, **secrets longs** pour `ADMIN_API_KEY` et `JWT_SECRET`.
- L’admin est protégé par un seul secret partagé ; pour un usage sérieux, envisager auth renforcée (OIDC, IP allowlist, etc.).

## Licence

Projet exemple / portfolio — adapte la licence selon ton usage.
