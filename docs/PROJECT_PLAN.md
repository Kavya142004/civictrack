# Project plan

**Problem.** People do not know which department handles a problem, the same problem is reported
many times, deadlines are missed without anyone noticing, and complaints are closed although
nothing was fixed.

**Solution.** One form for every problem. The system suggests the category (and so the
department), shows duplicates before sending, tracks a deadline per category, and lets the
reporter confirm the result.

**Users.** Citizens, department officers, city administrators.

## Functional requirements

1. Register, sign in, manage profile and settings.
2. Report a problem with text, place on a map and an optional photo.
3. Get suggestions for category, duplicates and expected time.
4. Officers change status, move complaints to another category and write messages.
5. Reporters rate the result or open the complaint again.
6. Dashboards, map with hotspots, search, filters, CSV export.
7. Admins manage users, categories, deadlines and read the audit log.

## Non-functional requirements

- Security: Argon2 passwords, short access tokens, role and department checks on the server.
- Reliability: database constraints, migrations, transactions, health checks.
- Usability: works on phones, keyboard and in dark mode.
- Honest AI: every number shown comes from a saved evaluation on unseen data.

## Status flow

```
submitted -> in_progress -> resolved -> closed
     \            \             \-> in_progress (reopened)
      \-> rejected  \-> rejected
```

## Priority (0 to 100)

`severity x 12` (up to 60) `+ 20` if the text has a danger word `+ 2 per supporter` (up to 20).
80 or more is critical, 56 high, 36 medium. This is a rule, not a model, so officers can check it.

## Data sources

- NYC 311 requests, October 2013: `cookbook/data/311-service-requests.csv` in
  https://github.com/jvns/pandas-cookbook
- Sentence model: all-MiniLM-L6-v2 (Apache 2.0), https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2,
  made smaller for the CPU (8-bit numbers, 23 MB)
- Borough borders: https://github.com/codeforgermany/click_that_hood (simplified by us)

## Folder structure

```
iot/              code for the ESP32, wires and a test without hardware
mqtt/             settings of the broker
backend/
  app/api/        routes: check input and role, call services
  app/services/   business rules, predictions, notifications
  app/db/         tables and database session
  app/core/       settings, security, errors, cache, logging
  app/ml/         sentence embeddings and trained models
  ml/             data preparation and training scripts
  alembic/        database migrations
  tests/
frontend/src/
  pages/          one file per page
  components/     buttons, tables, charts, layout
  lib/            API client, login state, helpers
  test/
frontend/e2e/     browser test
```
