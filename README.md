# Concerts DB

A personal app to log every concert I've been to — artists, venues, setlists, festivals, who I went with.

Live at [concerts.mathieubon.com](https://concerts.mathieubon.com). Browsing is open to all, writing requires a login. Comments and attendees are only visible to the event's owner and admins.

## Stack

- **Backend** — FastAPI, SQLAlchemy 2.0, SQLite, JWT auth
- **Frontend** — Vue 3 + TypeScript, PrimeVue, Tailwind (UI in French)

## Run locally

### Docker

Same images as production, on http://localhost:8082. `backend/.env` must exist, with the database in the mounted `./data` folder: `DATABASE_URI=sqlite+pysqlite:////data/concerts_db.sqlite`.

```bash
docker compose -f docker-compose.prod.yml up --build
docker compose -f docker-compose.prod.yml down
```

### Manually starting up backend and frontend servers

For this option, you need to have `uv` and `npm` installed on your machine.

```bash
# backend → http://localhost:8000
cd backend && uv run uvicorn main:app --reload --app-dir src

# frontend → http://localhost:5173 (proxies /api → :8000)
cd frontend && npm install && npm run dev
```

`backend/.env` needs at minimum:

```
DATABASE_URI=sqlite+pysqlite:////tmp/concerts_db.sqlite
SECRET_KEY=<openssl rand -hex 32>
```

### Tests

```bash
cd backend && uv run pytest
cd frontend && npm run type-check && npm run build-only
```

GitHub Actions runs them on every pull request, and before each deploy from `main`.

### Seeding dev with a prod CSV snapshot

Set `DEV=true` in `backend/.env`, then drop a CSV export into `dataset/` at the project root (gitignored):

```bash
# Export from prod then place in dataset/
scp ubuntu@<vps>:~/apps/concerts_db/backups/<file>.csv dataset/
```

On every backend start: full DB reset + import of the most recent `*.csv` in `dataset/`. Admin account created automatically: `dev@dev.com` / `dev`.

`DEV` absent or `DEV=false` → no-op.

## What's in it

- Events list with search, filters and infinite scroll
- Event page and form with artist / venue / festival pickers + inline create
- Library pages for artists, venues, cities, countries, festivals
- Per-user private attendees
- Stats: charts and counts
- Profile: password and theme
- Admin panel: user management
- CSV import / export, and `backend/src/scripts/backup_db.py` for full database backups
