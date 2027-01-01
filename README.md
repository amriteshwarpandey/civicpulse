# CivicPulse

Residents photograph a fault in the street. CivicPulse recognises it, joins reports of the same fault, works out how urgent it is, and sends it to the right department.

![Faults on the city map, most urgent first](docs/map.png)

![One fault with its joined reports and the parts of its priority](docs/incident.png)

## Try it

### With Docker

```
docker compose up --build -d
docker compose exec api python -m app.seed
```

Open http://localhost:3000. The API documentation is at http://localhost:8000/docs.

### Without Docker

You need [uv](https://docs.astral.sh/uv/) and Node.js 22. SQLite and threads stand in for PostgreSQL, Redis and the workers.

```
cd backend
uv sync
uv run alembic upgrade head
uv run python -m app.seed
uv run uvicorn app.main:app
```

In a second terminal:

```
cd frontend
npm ci
npm run dev
```

### Demo accounts

| Email | Role |
|---|---|
| citizen@example.com | resident |
| roads@example.com | staff of the roads department |
| admin@example.com | administrator |

The password is `demo-password`. The seed script refuses to run with `ENVIRONMENT=production`.

### Photo recognition

In Docker the worker downloads the image model (89 MB) on its first start. Without Docker, fetch it once:

```
cd backend
uv run python -m app.vision.download
```

Without the model everything else works, and people choose the kind of fault themselves.

## How it works

```mermaid
flowchart LR
    phone([Browser]) --> web[Next.js] --> api[FastAPI]
    api -- photo --> files[(Folder or S3)]
    api -- report --> db[(PostgreSQL and PostGIS)]
    api -- job --> redis[(Redis)] --> worker[Celery worker]
    worker --> model[CLIP image encoder]
    worker -- match, prioritise, assign --> db
    worker -- live update --> redis
    redis --> api
    scheduler[Celery beat] -- hourly priorities --> redis
```

**Recognition without training.** CLIP turns photos and sentences into vectors that can be compared. Each kind of fault is described by a few sentences, and a photo gets the kind whose sentences are closest. The sentence vectors are computed once by `scripts/build_labels.py`, so only the image half of the model runs, on a CPU. If the model is not sure, a person decides.

**One fault, many reports.** A new report is compared with open faults of the same kind nearby. Distance counts 60% and the likeness of the photos 40%. Distance leads because one pothole looks different from two sides, while two potholes on two streets look the same. The fault page says why reports were joined.

**Priority that can be explained.** The number is a sum of five named parts: hazard, people reporting, waiting time, sensitive places nearby, and faults that keep coming back. Each doubling of reporters adds the same number of points, so a crowd matters but cannot drown out danger.

**Photos are cleaned.** Each upload is decoded and written again as a new JPEG. That removes hidden data such as the owner's location, after the location was read for the report.

More about the choices is in [docs/decisions.md](docs/decisions.md).

## Tests

```
cd backend
uv run pytest
uv run ruff check .
```

48 tests run against a real, migrated database. CI runs them twice, on SQLite without Redis and on PostgreSQL with Redis, then builds the web app and starts the whole system with Docker Compose.

## Limits

- Recognition was tried on about 30 real street photos, and the sentences were adjusted on the same photos. It named 29 of 30 correctly, which says little about a whole city. Measure it on your own photos before you rely on it.
- The demo city is invented, and its photos are drawings.
- The map uses the public OpenStreetMap tile server, which is meant for light use. Use your own tile provider for a real city.

## Layout

| Folder | Content |
|---|---|
| `backend/app/vision` | photo cleaning, recognition and likeness |
| `backend/app/matching.py`, `priority.py`, `geo.py` | the rules, without any web code |
| `backend/app/incidents.py` | the life of a fault |
| `backend/app/api` | the HTTP API, version 1 |
| `frontend` | the web app |

The code in `backend/app/core` (settings, database, sessions, cache, tasks, live updates, errors, logs) is small and knows nothing about this project.
