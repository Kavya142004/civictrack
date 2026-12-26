# CivicTrack: Smart City Complaint Intelligence Platform

Citizens report city problems. CivicTrack suggests the right category, finds duplicates nearby,
sends the report to the responsible department, watches the deadline and asks the citizen at the
end if the problem is really solved. City sensors (IoT) find full bins, high water, broken lamps and bad air
by themselves, open a complaint and check the repair.

![Dashboard](docs/screenshots/dashboard.png)

| City sensor | Map with hotspots | Solved before |
| --- | --- | --- |
| ![Sensor](docs/screenshots/sensor.png) | ![Map](docs/screenshots/map.png) | ![Solved before](docs/screenshots/solved-before.png) |

## Features

- **Three roles:** citizen, department officer and admin, each with their own view and permissions.
- **Category suggestion:** a text model suggests the 3 most likely categories. The citizen decides.
- **Duplicate check by meaning:** finds open complaints within 250 m that describe the same thing, also in
  other words ("hole in the asphalt" and "pothole"). Citizens
  support the existing complaint instead of creating a copy, which raises its priority.
- **Solved before:** officers see similar complaints from the past and what helped (vector search with pgvector).
- **City sensors (IoT):** an ESP32 sends signed values over MQTT. Three bad values in a row open a complaint or
  confirm the report of a citizen. After the repair the same sensor closes the complaint, or opens it again.
- **Forecast:** a trend line says when a bin will be full.
- **Time estimate:** the chance that a complaint is solved within 7 days, learned from real data.
- **Hotspots:** DBSCAN clustering marks places with many complaints on a map.
- **Deadlines:** a background job escalates overdue complaints to the officers.
- **Feedback loop:** a resolved complaint is closed only when the reporter agrees. Otherwise it opens again.
- Photos (location data removed), timeline, comments, notifications, search, filters, CSV export,
  audit log, user management, dark and light theme, mobile layout.

## Machine learning results

All numbers are written by the training scripts into `backend/app/ml/artifacts/*.json`.

| Model | Data | Result on unseen data |
| --- | --- | --- |
| Category (MiniLM sentence embeddings + logistic regression) | 594 official descriptions from 86,678 NYC 311 complaints + 260 everyday phrases written for this project | **89.4%** accuracy, **99.0%** top-3, on 104 separate sentences (only counting words: 73.1%) |
| Duplicates (cosine similarity of the embeddings) | 80 pairs of sentences written for this project, 40 to choose the limit, 40 for the test | finds **78%** with no false alarm, ROC AUC **0.94** (comparing words: 0.56) |
| Solved within 7 days (gradient boosting) | 38,565 complaints for training, 19,219 from the following week for testing | ROC AUC **0.795**, compared with 0.772 for the category average alone |

What we learned: the first model (TF-IDF, only official wording) scored 0.97 in cross-validation, but 52% on
sentences written the way people talk. Adding 260 everyday phrases and word vectors gave 82% in version 1.
Version 2 uses a small transformer that understands whole sentences and reaches 89%.

Limits: the 260 training phrases, the 104 test sentences and the 80 pairs were written for this project, not
collected from real users. With 104 sentences the accuracy is uncertain by about 6 points. The 311 data covers one city and one month (October 2013).

## Technology

| Part | Used |
| --- | --- |
| Frontend | React 19, TypeScript, Tailwind CSS, TanStack Query, Leaflet, Vite |
| Backend | Python 3.13, FastAPI, SQLAlchemy 2, Alembic, Pydantic |
| Database | PostgreSQL 17 with pgvector, Redis (optional: cache and rate limits) |
| IoT | MQTT (Mosquitto), MicroPython on the ESP32, HMAC signatures, simulator for the demo |
| Machine learning | MiniLM (transformer, ONNX Runtime, 23 MB), scikit-learn, pandas |
| Testing | Pytest with a real PostgreSQL, Vitest, Playwright |
| Delivery | Docker, Docker Compose, GitHub Actions |

## Architecture

```mermaid
flowchart LR
  B[React app in the browser] -->|JSON over HTTPS| A[FastAPI routes]
  A --> S[Services: business rules]
  S --> M[ML models loaded from files]
  S --> D[(PostgreSQL)]
  A --> R[(Redis cache)]
  J[Deadline job, every 5 minutes] --> S
  E[ESP32 in a bin, drain or lamp] -->|signed values, MQTT| Q[Mosquitto broker]
  Q --> L[Sensor listener, own process]
  L --> S
```

- `api/` checks the request and the role, `services/` holds the rules, `db/` holds the tables.
- FastAPI also serves the built React files, so there is one server, one address and no CORS setup.

## Database

```mermaid
erDiagram
  DEPARTMENTS ||--o{ CATEGORIES : owns
  DEPARTMENTS ||--o{ USERS : employs
  CATEGORIES ||--o{ COMPLAINTS : groups
  USERS ||--o{ COMPLAINTS : reports
  SENSORS ||--o{ READINGS : sends
  SENSORS ||--o{ COMPLAINTS : finds
  COMPLAINTS ||--o{ COMPLAINT_UPDATES : timeline
  COMPLAINTS ||--o| PHOTOS : has
  COMPLAINTS ||--o{ SUPPORTS : receives
  USERS ||--o{ SUPPORTS : gives
  USERS ||--o{ NOTIFICATIONS : receives
  USERS ||--o{ REFRESH_TOKENS : has
  USERS ||--o{ AUDIT_LOGS : causes
```

## Run it

### With Docker (easiest)

```bash
cp .env.example .env
```

Fill in `JWT_SECRET`, `POSTGRES_PASSWORD`, `MQTT_PASSWORD`, `MQTT_DEVICE_PASSWORD` and `DEMO_PASSWORD` in `.env`, then:

```bash
docker compose up --build -d
```

```bash
docker compose exec app python -m app.cli seed
```

Open http://localhost:8000. The seed command prints the demo accounts: `citizen@`, `officer@` and
`admin@civictrack.dev`.

### City sensors

The demo has eight **simulated** sensors, and the app marks them. They sign their messages and use the same broker as a
real device. The bin at Times Square is almost full after the start: wait until it opens a complaint, sign in as admin,
start the work and mark it as resolved. The sensor then closes the complaint.

The code and the wires for a real ESP32 are in [iot/README.md](iot/README.md). The code runs in MicroPython on a computer.
It was not tested with real hardware.

### On a phone, tablet or another computer

1. Connect both devices to the same Wi-Fi and open **Settings** in the app.
2. Type the IP address of the computer (Windows: `ipconfig`, Linux: `hostname -I`) and scan the QR code with the phone.
3. The phone opens `https://<IP address>:8401`. The first time it warns about the certificate, because the
   computer made it itself: choose "Advanced" and continue.

The layout changes with the screen: a bar at the bottom on phones, a menu button on tablets, a fixed menu on laptops.
"Add to Home Screen" puts the app on the phone. A real installation with an offline copy needs a trusted certificate,
so it works on `localhost` and after a deployment. A browser test opens every page in five sizes, from 360 to 1920 pixels.
If the phone finds no page, allow port 8401 in the firewall of the computer.

### Without Docker

You need Python 3.13, Node 22 and PostgreSQL. Create a database called `civictrack` and set
`DATABASE_URL` and `JWT_SECRET` in `.env`.

```bash
cd backend && python -m venv .venv && source .venv/bin/activate && pip install -r requirements-dev.txt
```

```bash
alembic upgrade head && python -m app.cli seed && uvicorn app.main:app --reload
```

In a second terminal:

```bash
cd frontend && npm install && npm run dev
```

Open http://localhost:5173.

### Environment variables

| Name | Needed | Meaning |
| --- | --- | --- |
| `DATABASE_URL` | yes | PostgreSQL address |
| `JWT_SECRET` | yes | At least 32 random characters |
| `ENVIRONMENT` | no | `production` turns on secure cookies (needs HTTPS) |
| `MQTT_HOST`, `MQTT_PASSWORD`, `MQTT_DEVICE_PASSWORD` | for sensors | The broker and its passwords for the server and for the sensors |
| `REDIS_URL` | no | Without it, cache and limits stay in memory |
| `DEMO_PASSWORD` | no | Password for the demo accounts |

## Tests

```bash
cd backend && pytest
```

```bash
cd frontend && npm test
```

```bash
cd frontend && BASE_URL=http://localhost:8000 DEMO_PASSWORD=your-demo-password npm run e2e
```

`pytest` needs a PostgreSQL server at `postgres:postgres@localhost:5432` (or set
`TEST_DATABASE_URL`). It creates its own test database. See
[DEVELOPMENT_PROGRESS.md](DEVELOPMENT_PROGRESS.md) for the last results.

## API

Interactive documentation is at `/api/docs` while the app is running. Main routes (all start with `/api/v1`):

| Method and path | Who | What |
| --- | --- | --- |
| `POST /auth/register`, `/auth/login`, `/auth/refresh`, `/auth/logout` | everyone | Sessions |
| `GET /complaints` | signed in | Search, filter, sort, pages |
| `POST /complaints/suggest` | signed in | Category, time estimate, duplicates |
| `POST /complaints` | signed in | Create |
| `GET /complaints/{id}/solved-before` | officer, admin | Similar solved complaints with the solution |
| `PATCH /complaints/{id}` | officer of the department, admin | Status, category, message |
| `POST /complaints/{id}/support`, `/comments`, `/review` | signed in | Support, comment, confirm the result |
| `GET /sensors`, `GET /sensors/{id}` | signed in | City sensors with readings and forecast |
| `POST /sensors`, `POST /sensors/{id}/new-key`, `DELETE /sensors/{id}` | admin | Manage sensors and their keys |
| `GET /stats`, `GET /map`, `GET /model-metrics` | signed in | Dashboard, map, model quality |
| `GET /complaints/export.csv` | officer, admin | CSV |
| `/admin/users`, `/admin/audit`, `PATCH /categories/{key}` | admin | Administration |

## Train the models again

```bash
cd backend && python -m ml.prepare_data 311-service-requests.csv
```

```bash
python -m ml.train_category && python -m ml.train_resolution && python -m ml.test_duplicates
```

The link to the data is in the comments at the top of the scripts and in
[docs/PROJECT_PLAN.md](docs/PROJECT_PLAN.md).

## Deploy

See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md). To publish the code, see [docs/GITHUB.md](docs/GITHUB.md).

## License

MIT for the code. Data: NYC Open Data (311 Service Requests), sentence model
all-MiniLM-L6-v2 (Apache 2.0). Map tiles: OpenStreetMap contributors.
