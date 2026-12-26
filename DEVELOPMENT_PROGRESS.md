# Development progress

| Phase | Status |
| --- | --- |
| 1 Planning and architecture | Done |
| 2 Frontend | Done |
| 3 Backend | Done |
| 4 Database | Done |
| 5 Machine learning | Done |
| 6 Security and performance | Done |
| 7 Testing | Done |
| 8 Docker | Done. Online deployment: **not done**, needs your hosting account |
| 9 Documentation | Done. Publishing: `docs/GITHUB.md` |
| 10 Resume and interview | Done |

## Version 2

- Transformer sentence embeddings instead of TF-IDF and GloVe: category accuracy 81.7% to 89.4%.
- Duplicate search by meaning with pgvector, also across categories.
- IoT: city sensors over MQTT with signed messages, automatic complaints, confirmed repairs, forecast, device code for the ESP32.
- Different devices: layouts tested in five sizes, installable app, QR code and HTTPS for the phone.
- Fixed: a very fast login was undone by the late answer of the session check.
- New for officers: "Solved before" shows similar complaints and what helped.

## Last test run

| Tests | Result |
| --- | --- |
| Backend (Pytest, PostgreSQL 17) | 62 passed |
| Frontend (Vitest) | 11 passed |
| Browser (Playwright, against the Docker container) | 6 passed |
| Docker image | builds, container is healthy, migrations and seed work |

## Known limits

- The ESP32 code was tested in MicroPython on a computer, not on a real board. The demo sensors are simulated.
- The app was tested in browser windows with the size of phones and tablets, not on real devices.
- No password reset by email (needs a mail provider).
- The map background comes from openstreetmap.org. Without internet access only the borough borders are shown.
- The GitHub Actions workflow had not run on GitHub yet when this was written. The linter, the tests and the Docker build were run by hand.

## Next step

Publish to GitHub and deploy (see `docs/DEPLOYMENT.md`).
