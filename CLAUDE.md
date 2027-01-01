# concerts_db — Reference

## Deploy

- **URL:** `https://concerts.mathieubon.com` · **VPS port:** 8082 (nginx → Docker Compose)
- **Deploy:** push `main` → GH Actions `test` job (pytest, type-check, build, `nginx -t`) → `deploy` job, only if it passes → SSH VPS → `git fetch origin && git checkout main && git reset --hard origin/main` + `docker compose -f docker-compose.prod.yml up -d --build`
- **VPS dir:** `~/apps/concerts_db/` · **DB:** `/data/concerts_db.sqlite` (volume `./data:/data`) · **Files:** `/data/media/`
- **GH secrets:** `VPS_SSH_KEY`, `VPS_HOST=51.91.98.35`, `VPS_USER=ubuntu`, `SECRET_KEY` (JWT signing, `openssl rand -hex 32`)
- **Branches:** `dev` = development (GitHub default branch), `main` = production. Work on `dev` (or a short-lived branch merged into it), then a pull request `dev` → `main` to deploy. Never delete `dev`; bring it level with `main` after each deploy.
- **CI on pull requests:** the `test` job only, no secrets needed. Workflow: `.github/workflows/deploy.yml`
- **Infra docs:** `/Users/mathieugood/guru_code/vps/CLAUDE.md`
- **Admin login:** `bon.mathieu@gmail.com` / (password changed via `/admin`)

### One-off commands (VPS)
```bash
# Full backup: consistent copy of the SQLite file, in /data/backups (= ~/apps/concerts_db/data/backups on the host)
docker exec concerts_db-backend-1 uv run python src/scripts/backup_db.py
# CSV import (default file: /data/concerts_import.csv; default owner: the only admin)
docker exec concerts_db-backend-1 uv run python src/scripts/import_csv.py [--file /data/x.csv] [--user-email someone@example.com]
# CSV export: written to stdout, everybody's events
docker exec concerts_db-backend-1 uv run python src/scripts/export_csv.py > ~/apps/concerts_db/backups/concerts_$(date +%Y%m%d).csv
```

### Backups
The VPS crontab (not touched by a deploy, edit with `crontab -e`) runs the CSV export at 03:00 to `~/apps/concerts_db/backups/` and the full backup at 03:30:
```
30 3 * * * docker exec concerts_db-backend-1 uv run python src/scripts/backup_db.py >> /home/ubuntu/apps/concerts_db/backups/backup_db.log 2>&1
```
- The CSV is not a full backup: it has no users, event owners, artist countries or unused entities.
- `backup_db.py` never deletes old copies.
- CSV exports made while SQL echo was on contain SQL logs mixed with the rows (e.g. `dataset/concerts_20260419.csv`); the importer rejects them.

## Local run

```bash
cd backend && uv run uvicorn main:app --reload --app-dir src   # :8000
cd frontend && npm run dev                                      # :5173, proxies /api/ → :8000
```

`backend/.env`: `DATABASE_URI=sqlite+pysqlite:////tmp/concerts_db.sqlite`, `SECRET_KEY=...` required. Optional: `DEV=true` (see below), `SQL_ECHO=true` (logs SQL to stdout; keep it off when running `export_csv.py`).

### Checks

```bash
cd backend && uv run pytest            # temporary DB, ignores backend/.env
cd frontend && npm run type-check && npm run build-only
```

### Dev seed automatique (`dataset/`)

Activer avec `DEV=true` dans `backend/.env` (déjà présent en local).  
Placer un CSV d'export dans `dataset/` à la racine (gitignored).  
À chaque démarrage du backend : **reset complet de la DB** (celle de `DATABASE_URI`) + import du CSV le plus récent.  
Compte admin créé automatiquement : `dev@dev.com` / `dev`

```bash
# Exporter depuis la prod puis déposer dans dataset/
scp ubuntu@51.91.98.35:~/apps/concerts_db/backups/<fichier>.csv dataset/
```

`DEV` absent ou `DEV=false` → no-op. Le `.env` prod sur le VPS ne contient pas `DEV=true`.

## Tech stack

- **Backend:** Python 3.12, FastAPI (`root_path="/api"` for Swagger behind nginx), SQLAlchemy 2.0, Pydantic v2, SQLite, uv
- **Auth:** JWT HS256 7-day tokens (python-jose), bcrypt; pytest in the `dev` dependency group (`UV_NO_DEV=1` in the image)
- **Frontend:** Vue 3 `<script setup>`, TypeScript, Vite 7, Vue Router 4, PrimeVue 4 (Aura, pink accent, French locale), Tailwind 4, fetch API

## Project structure (essentials)

```
backend/
├── src/
│   ├── main.py              # FastAPI + lifespan + routers + CORS (root_path="/api"), error envelopes
│   ├── config.py            # DATABASE_URI, SECRET_KEY, SQL_ECHO
│   ├── csv_transfer.py      # CSV export/import, shared by the routes, the scripts and the dev seed
│   ├── event_api.py         # name-based event operations behind /v1 (API keys)
│   ├── name_api.py          # search, correct and delete names behind /v1/names
│   ├── media_files.py       # files on disk: originals, display copies (Pillow, ffmpeg, pdfium)
│   ├── dev_seed.py          # DEV=true only
│   ├── database/database.py # engine (NullPool, foreign keys enforced), SessionLocal, get_db
│   ├── auth/                # jwt.py, password.py (bcrypt), dependencies.py (get_current_user, get_optional_user, require_admin)
│   ├── models/              # user, country, city, artist, venue, festival, event, concert, attendee, event_attendee_association, media, api_key (ApiKey, ApiLog)
│   ├── schemas/             # Pydantic; name.py = non-blank names; EventResponse includes user_id
│   ├── crud/                # one per entity; names.py = case-insensitive name comparison and duplicate check
│   ├── routes/              # one per entity + auth, admin, transfer, root
│   └── scripts/             # import_csv, export_csv, backup_db
└── tests/                   # pytest: auth, entities, events, CSV, v1, media, places, races (requests at the same time)

tools/media.py               # sends files, and backs up the originals (runs on the Mac)

frontend/
├── nginx.conf               # prod: SPA fallback, /api proxy, cache headers
└── src/
    ├── main.ts / App.vue
    ├── composables/         # useAuth, useTheme, useNavigation, useGoBack, useAsk (confirm), useNotify (toasts),
    │                        # useListState (URL), useSortedSearch, useInfiniteScroll, useRowEditing
    ├── router/index.ts      # meta.public | requiresAuth | adminOnly | eventList; scroll restoration
    ├── services/            # api.ts (Bearer, GET cache, errors), session.ts (localStorage), *Service
    ├── components/          # AppHeader, AppTabBar (mobile), EventDetails, MiniMap, ConcertRow, EntityPicker,
    │   │                    # MediaGallery (files of an event), *SelectOrCreate, AttendeeMultiSelect, LoadError, LinkedText, PasswordField
    │   └── library/         # LibraryPage (generic entity page), EntityForm, EventLinks, FormField, SuggestInput, helpers
    ├── utils/               # search.ts (normalize), format.ts (dates, plurals, labels)
    └── views/               # EventList (home + event dialog), EventForm (dialog content), LibraryView, six entity views,
                             # StatsView, ProfileView, AdminView, ImportView, LoginView
```

## Routes

| Path | View | Access |
|---|---|---|
| `/login` | LoginView | public |
| `/` | EventList | **public read** |
| `/event/:id` | EventList + EventForm dialog | **public read**; `?edit=true` if owner or admin |
| `/event/new` | EventList + EventForm dialog | auth |
| `/map` | MapView (`?vue=chaleur`, `?annee=2019`, `?salle=ID`) | **public read** |
| `/artists/:id` | ArtistView (timeline, concerts, edit) | **public read** |
| `/library`, `/artists`, `/venues`, `/cities`, `/countries`, `/festivals`, `/stats` | *ListView | **public read** |
| `/attendees` | AttendeesView | auth (user-scoped) |
| `/profile` | ProfileView (password, API keys, theme, sign out) | auth |
| `/admin`, `/import` | Admin/Import | admin |
| anything else | redirect to `/` | |

Router guard in `router/index.ts`: `public` → allow; else require auth; `adminOnly` → require `is_admin`.

## Authentication & authorization

- **JWT** in `localStorage`. `services/api.ts` injects `Authorization: Bearer`; on 401 it clears the session and goes to `/login?expired=1&redirect=…`.
- **Token = password:** the token carries an HMAC of the password hash (`pwd` claim), so changing or resetting a password invalidates every token of that user. `PUT /auth/change-password` returns a fresh `access_token`. Tokens without the claim are refused.
- **Passwords:** 72 bytes at most (bcrypt), otherwise 422. Emails are compared ignoring case.
- **Read access:** GET on events + shared entities (artists/venues/cities/countries/festivals) is **public**; there an invalid token counts as a guest, so the app checks `/auth/me` once at startup. GET `/attendee/` requires auth and is user-scoped.
- **Privacy:** event comments, concert comments and attendees are only returned to the event's owner and admins (others get `""` / `[]`). Stripping is done on the response object in `routes/event.py`. Setlists and `i_played` are public.
- **Files:** private ones (tickets by default) are for the event's owner and admins. Visitors get the display copies, without metadata; the original of a photo, video or sound (GPS position included) is only given to who can edit the event. PDF and plain files are given as they are, except a photo, video or sound that could not be read (its name or first bytes show it): its original stays private too. `GET /files/…` has no auth, since an `<img>` or `<video>` cannot send the token: the random name is the secret, and making a file private renames it. Responses go through `crud.media.visible()`.
- **Write access:** POST/PUT/DELETE require auth.
- **Per-user scoping:** `events.user_id`, `attendees.user_id`.
  - Events are **visible to all** but only editable/deletable by owner or admin.
  - Attendees are strictly **private per-user**.
- **Ownership checks in `crud/event.py`:**
  - Owner or admin may update/delete: 403 otherwise, 404 if the event does not exist.
  - Added attendees must belong to the **event owner** (403 otherwise), also when an admin edits. Those already on the event may stay whoever owns them: old imports left rows without `user_id`. On an event without an owner, the admin adds their own people.
  - Concerts are scoped to the event being updated, to prevent hijacking.
  - Everything is validated before a single commit. Same date + venue + owner: 409.
  - `PUT /event/{id}` replaces everything: the form reads the event again when editing starts and sends back its `version` (only given to who can edit). 412 if the event changed meanwhile; without `version`, no check.

### Frontend gating

- `EventForm.vue`: `canEdit = isAdmin || event.user_id === user.id`. `?edit=true` is the only source of edit mode, and is removed when not `canEdit`.
- `LibraryPage.vue`: add, edit and delete are hidden for guests.
- Unauthenticated browsing skips the attendee fetch.

### Auth & admin endpoints

| Method | Path | Auth | Description |
|---|---|---|---|
| POST | `/auth/login` | — | Returns JWT + user |
| GET | `/auth/me` | yes | Current user |
| PUT | `/auth/change-password` | yes | Change own pwd; returns a new token |
| GET/POST/DELETE | `/auth/keys` | yes | Own API keys; the key itself is only in the POST answer |
| GET/POST | `/admin/users` | admin | List/create |
| PUT | `/admin/users/{id}/password` | admin | Force reset |
| DELETE | `/admin/users/{id}` | admin | 400 for self, or if the user still owns events or attendees linked to one; unlinked attendees are deleted too |
| GET | `/transfer/export` | admin | CSV of own events |
| POST | `/transfer/import?dry_run=true` | admin | CSV import; the dry run does the real import, then rolls back |

## Data model

```
User ── Event ── Festival (optional, shared)
         ├── Venue ── City ── Country
         ├── Concert ── Artist ── Country (optional, shared)
         └── Attendees (M2M, private per user)
```

| Table | Key columns | Notes |
|---|---|---|
| `users` | id, email, hashed_password, name, is_admin, created_at | email unique |
| `countries` | id, name | unique; shared |
| `cities` | id, name, country_id, latitude, longitude | unique (name, country_id); shared |
| `artists` | id, name, country_id | name unique; country nullable; shared |
| `venues` | id, name, city_id, address, latitude, longitude | unique (name, city_id); shared. Without a position, the map uses that of the city |
| `festivals` | id, name, year | unique (name, year); shared. A database created earlier may still have unique (name): no migration exists |
| `events` | id, name, event_date, comments, venue_id, festival_id, user_id | unique (event_date, venue_id, user_id) |
| `event_attendees` | event_id, attendee_id | M2M |
| `attendees` | id, firstname, lastname, user_id | unique (firstname, lastname, user_id) |
| `concerts` | id, comments, setlist, i_played, event_id, artist_id | cascade with event |
| `media` | id, event_id, kind, caption, is_private, token, original_token, filename, size, sha256, status, type, display, has_thumb, width, height, duration, created_at | kind (`poster`, `photo`, `video`, `ticket`, `other`) is chosen, type (`image`, `video`, `audio`, `pdf`, `file`) is detected; unique (event_id, sha256); deleted with the event, files included |
| `api_keys` | id, name, key_hash, scope, user_id, created_at, last_used_at | SHA-256 of the key; deleted when revoked |
| `api_log` | id, key_name, user_id, event_id, changes, created_at | changes made through /v1 |

At startup `create_all` creates the missing tables and `add_missing_columns` the missing columns (nullable ones only). There are no other migrations: a changed constraint does not reach an existing DB. Old databases may still contain `photos` / `videos` tables without a model: a row left there blocks deleting its concert, so check that they are empty and drop them.

## API

**Response envelope** (`schemas/response.py`): `{ success, data, message? }`. Every GET/POST/PUT declares `response_model=ApiResponse[XxxResponse]`. DELETE exempt. Errors use the same envelope with `success: false` and a `message`, including 422.

**Schemas:** `XxxResponse` omits back-refs to avoid circular serialization. `EventResponse` includes `user_id` (for frontend edit-gating).

**Patterns:**
- Use `joinedload` for nested relationships in CRUD.
- Routes are plain `def` (sync SQLAlchemy runs in the thread pool).
- Names are trimmed; blank → 422, duplicate ignoring case → 400 (`crud/names.py`, not SQLite `lower()`, which is ASCII-only).
- Frontend calls `countryService.findOrCreate` → `cityService.findOrCreate` → `venueService.create`.
- Routes for user-scoped entities pass `current_user.id` from `get_current_user` dependency.

## API v1: driving the app from Claude

Name-based operations under `https://concerts.mathieubon.com/api/v1` (`event_api.py`, `name_api.py`, `routes/v1.py`). **Use this, not the browser or the id-based routes, to read or change concerts.**

- **Key:** created and revoked by the user in Profil → Clés API, shown once, stored hashed. It is stored in `~/.config/concerts/api_key` (or `CONCERTS_API_KEY`); never print it or ask for it in the chat. Scopes: `read` < `write` < `delete`. A key only opens `/v1`, only on its owner's events and people, even for an admin; artists, places and festivals are shared.
- **`GET /v1/events`**: `date`, `date_from`, `date_to`, `artist`, `venue`, `city`, `missing_setlist=true`, `limit` (20, max 500), `offset`. Returns `total` + `events`.
- **`POST /v1/events`**: creates the event of that date and venue, or completes it. Never removes anything; sending it twice changes nothing. Returns `status` (`created` / `updated` / `unchanged`), `changes`, `warnings`, `event`.
- **`PATCH /v1/events/{id}`**: corrects an event. The values given replace the stored ones (`date`, `venue` + `city`, `name`, `comment`, `festival`), `null` empties `name` or `festival`; `artists` and `attendees` add or correct, `remove_attendees` takes people off. Same `dry_run`, 409 and answer as the POST. 400 if that date and venue are taken.
- **`DELETE /v1/events/{id}`** and **`/v1/events/{id}/concerts/{concert_id}`** (one artist): `delete` scope.
- **Files:** `python3 tools/media.py add EVENT_ID FILE… --kind poster [--caption …] [--private]` (any type, 4 GB at most, the same file twice changes nothing). Behind it: `POST /v1/events/{id}/media` (`filename`, `size`, `kind`, `caption`, `is_private`) → `PUT /v1/media/{id}/content?offset=` in chunks **below 1 MB** (limit of the host's nginx) → `POST /v1/media/{id}/complete`. `PATCH` / `DELETE /v1/media/{id}`. Events list their `media`.
- **`GET /v1/names/{kind}?q=`** (`artists`, `venues`, `cities`, `countries`, `festivals`, `attendees`): `id`, `name`, `detail`, `used`. **`PATCH /v1/names/{kind}/{id}`** `{name, year}` corrects a name everywhere; `address`, `latitude` + `longitude` place a venue (the last two also a city), null empties them; **`DELETE`** (`delete` scope) only if `used` is 0.
- **`GET /auth/keys/log`** (user session, not a key): journal of the changes made with keys, replaced values included.

```bash
curl -sS https://concerts.mathieubon.com/api/v1/events -H "Authorization: Bearer $(cat ~/.config/concerts/api_key)" \
  -H "Content-Type: application/json" -d '{
    "date": "2006-05-18", "venue": "La Laiterie", "dry_run": true,
    "artists": [{"name": "Justice", "comment": "DJ set", "setlist": ["Song 1", "Song 2"], "i_played": false}]
  }'
```
Other fields: `city` (new venue), `country` (new city), `venue_id`, artist `id`, `name`, `comment`, `festival: {name, year}`, `attendees: ["Firstname Lastname"]`.

- **Start with `dry_run: true`**, check `changes` and `warnings`, then send the same body without it.
- **409 with `data.issues`:** nothing was written. `similar` → use a candidate's exact name, or list the new name in `confirm_new`; `ambiguous` → give the city or an id; `conflict` → the value is already filled in, `overwrite: true` replaces it; `missing` → add the field. Ask the user when the right choice is not obvious.

## Key patterns

- **UI language:** French, server messages included (they are shown as is in toasts).
- **Dark theme:** `useTheme` toggles `.dark` on `<html>`, saves to `localStorage`, live-follows `prefers-color-scheme`. An inline script in `index.html` sets the class before the first paint.
- **iPhone bars:** Safari 26 ignores `theme-color` and takes the colour of its bars from the page background and the opaque bars at the screen edges. On mobile, header, tab bar, `html` and `body` share the page background: keep them opaque.
- **GET cache:** `services/api.ts` caches GET promises for 5 minutes (parallel calls share one request) and clears everything after any mutation, login or logout. Views just call the services.
- **Events:** the list stays mounted while an event is open in the dialog above it, which keeps search, filters and scroll. Search, filters and order live in the URL.
- **Inline creation:** `ArtistSelectOrCreate` / `VenueSelectOrCreate` / `FestivalSelectOrCreate` wrap `EntityPicker`; people use `AttendeeMultiSelect`.
- **Entity pages:** each view passes a config (data, columns, form) to `LibraryPage`: one responsive list with sortable headers, expandable rows, add/edit form (`useRowEditing`, one draft at a time).
- **Files:** the original is kept byte for byte in `originals/` and never modified; what the app shows is made from it in `display/`: WebP (2000 px + a 480 px thumbnail), MP4 H.264 or M4A. The type is detected from the content. Images and PDF are converted at once, videos and sounds one at a time in a background thread (`status: processing`, resumed after a restart). Names never change, hence the one-year cache. State changes of a file are made under `_state_lock` (`crud/media.py`, one server process), after reading the row again; PDFium is never used by two threads at once. The same routes serve the app and `/v1` (`routes/media.py`). Only `GET /event/{id}` returns `media`, not the list.
- **Map:** MapLibre with the free OpenFreeMap tiles (no key), loaded only by `/map` and the place form (`utils/map.ts`). Bubbles are native clusters of one point per venue. `PlaceField` finds an address through `GET /geocode` (session), which asks Nominatim from the server: one request per second, never at each key press.
- **Feedback:** `useNotify` for toasts, `useAsk` for confirmations. A failed save keeps the form open. In the event form, missing fields are shown inline (`FieldError`), and an open inline creation form blocks saving (`useNestedForms`).
- **Touch sizes:** the Tailwind variant `touch:` (narrow screen or coarse pointer) gives controls their 44px, see `styles.css`.
- **Stats:** the year and the filter live in the URL (`?annee=2019&scene=oui`). Without a year, the most seen artists, venues, cities and people are shown; with one, its concerts.
- **Concert page:** `EventDetails` is drawn as a ticket, with the first poster (`kind: poster`) on top. The list only gets its thumbnail (`poster_url`).
- **Artist page:** the timeline and the list light each other (`active` in `ArtistView`). A dot opens its concert; a finger first shows its row. Above 5 concerts a year or 16 years, dots become bars, which lead to their year in the list.
- **Logo font:** `font-logo` (DepartureMono) is also the font of dates, years and counts, like on a printed ticket; not for text.
- **After a deploy:** a tab left open reloads the page when a lazy view's chunk is gone (`main.ts`).
- **Accent-insensitive search:** `utils/search.ts` exports `normalize(s)` (NFD decompose + strip diacritics + lowercase).
- **Infinite scroll:** everything is loaded once, filtered and sorted as a whole, then rendered 30 at a time by `useInfiniteScroll(items)`. Its sentinel must come after the list.
- **Bundle:** `vite.config.ts` puts Vue and the PrimeVue base (core, theme) in their own chunks; Rollup splits the rest. Do not group all of `node_modules`: lazy views would lose their benefit.
- **nginx cache:** `/assets/` (hashed names) is immutable for a year and a missing file is a 404; `index.html` is `no-cache`. A `location` with its own `add_header` must repeat the security headers.

## CSV import / export

One format, implemented in `backend/src/csv_transfer.py`: UTF-8, one row per event.
```
event_date,event_name,venue,city,country,festival,artists,concert_comments,setlist,attendees,event_comments,festival_year,i_played
```
- **Lists** separated by `;`: `artists`, `concert_comments` and `setlist` (one entry per artist, same order), `attendees`, `i_played` (names of the artists played with). Setlist lines are separated by `|`.
- **Escaping** inside lists: `\;`, `\|`, `\\`. `\ ` keeps a multi-word firstname together: `Jean\ Paul Dupont`.
- **Required:** `event_date` (ISO), `venue`, `city`, `country`. A blank city or country is only accepted when all 13 columns are present, so that any export can be restored.
- **Older layouts** are accepted, without unescaping: no `festival_year` / `i_played`, or `comments` instead of `event_comments`.
- **`festival_year`:** blank means a festival without a year; if the column is absent, an existing edition is reused.
- Events the owner already has (same date + venue), or that have no owner, are skipped. A bad row is reported and does not stop the others.

## Known gaps

- The CSV has neither addresses nor positions: a database rebuilt from it (dev seed included) loses them.
- Backups stay on the VPS: no email/NAS delivery, no rotation. `/data/media` is not in them: run `python3 tools/media.py pull DIRECTORY` to copy the missing originals to this computer (checked by SHA-256). It only copies the files of the key's owner.
- No database migrations beyond new nullable columns.

---

## Ajouter et corriger des concerts (travail en cours)

**Pour reprendre : lire `~/SynologyDrive/Concerts/SUIVI_NOTE_CONCERTS.md`**, en commençant par « ▶️ Reprendre ici ». C'est la seule référence de l'avancement : soirée suivante, questions en attente, personnes à interroger, journal. Ce dépôt est public : noms de proches et détails des soirées restent dans le suivi, jamais ici.

Règles fixées par l'utilisateur :
- **Une seule soirée par message**, jamais de lot.
- **Rien n'est ajouté, modifié ou supprimé en prod sans sa validation**, entrée par entrée.
- Citer d'abord sa note **mot pour mot** (`backup/note_apple_20261224/note.txt`), ou dire que la soirée n'y figure pas.
- Un billet prouve un achat, pas une présence : demander s'il y était, avec qui, et quels groupes il a vus.
- Donner les preuves (billet, mail, page web ouverte) et dire ce qui reste incertain.
- Gmail et l'app Notes : lecture seule ; demander avant de télécharger une pièce jointe.
- **Visuels :** pour chaque soirée, chercher et joindre sans redemander affiche, flyer, running order et billet, toujours avec `--private` ; au minimum le logo de la bonne édition du festival. Running order : `--kind other --caption "Running order"`. Ouvrir chaque image avant l'envoi (année, ville, groupes) et noter sa source dans `~/SynologyDrive/Concerts/media/affiches_web/SOURCES.csv`.
- **Vidéos :** ne pas les envoyer pour l'instant ; les ajouter à `~/SynologyDrive/Concerts/media/tri_photos/VIDEOS_EN_ATTENTE.csv`.
- **Facebook** (navigateur de l'utilisateur) : lecture seule. Les running orders sont souvent dans la discussion de l'événement. Les archives de La Laiterie (`artefact.org`) donnent aussi des horaires.

Déroulé d'une soirée :
1. Réunir les sources, puis chercher la soirée en base (`GET /v1/events?date=…`, `?artist=…`).
2. Proposer l'entrée et attendre la réponse.
3. `POST` (nouvelle soirée) ou `PATCH` (correction) avec `dry_run: true`, contrôler `changes` et `warnings`, puis envoyer sans.
4. Relire la soirée avec un `GET`.
5. Joindre les photos validées et les visuels, puis relire la soirée.
6. Mettre à jour le suivi : ligne concernée, journal, « ▶️ Reprendre ici ».

## Traitement des billets de concert (ticket processing)

Workflow pour matcher des billets JPEG scannés contre la DB prod et organiser les fichiers.

### Dossiers
- **Billets source :** `~/SynologyDrive/Concerts/scanned_concert_tickets/` — fichiers JPEG (`UUID_…_c.jpeg` / `…_a.jpeg`, format iOS Photos) **ou PDF**
- **Billets PDF et mails à traiter :** `~/SynologyDrive/Concerts/billets_a_traiter/`
- **Matchés prod :** sous-dossier `prod_ok/` — fichiers renommés `YYYY-MM-DD_Artiste1-Artiste2_Salle-Ville.jpeg`
- **Rapport :** `scanned_concert_tickets/RAPPORT_BILLETS.md` — état complet de chaque fichier

### Convention de renommage
`YYYY-MM-DD_Artiste1-Artiste2_Salle-Ville.jpeg` — sans accents, espaces → tirets, caractères spéciaux supprimés.
Doublon (2 billets même event) : suffixe `_b` sur le second.

### Méthode de vérification prod
Interroger l'API v1 : `GET /v1/events?date=…` pour un billet, `GET /v1/events?limit=500` pour tout avoir (enregistrer dans un fichier, puis filtrer).

> ⚠️ **Ne pas utiliser `GET /api/event/` via WebFetch** : la réponse est tronquée et les events les plus anciens manquent.

### Catégories du rapport
- ✅ **Trouvé en prod** → renommer + déplacer dans `prod_ok/`
- 🆕 **À créer en prod** → event réel non encore dans la DB
- ⚠️ **Données incomplètes** → event identifié mais infos manquantes (artistes, date)
- ❌ **Exclus** → non-concerts (sport, musée, clubbing, tourisme)

### Pièges connus
- **Format date sur billets US** : `02/05/2009` en France = 2 mai, mais si billet américain = February 5. Vérifier en base.
- **Billets de festivals multi-jours** : le pass global ≠ les entrées journalières en prod. Vérifier chaque jour séparément.
- **Gap IDs en prod** : des events avec des IDs non-séquentiels (entrées supprimées puis recréées) peuvent exister.

### Rapport précédent (session 2026-04-19)
`~/SynologyDrive/Concerts/scanned_concert_tickets/` — 144 fichiers traités :
- ✅ 107 matchés en prod (dans `prod_ok/`)
- 🆕 7 à créer
- ⚠️ 8 données incomplètes
- ❌ 22 exclus (sport Boston, clubbing, tourisme)
