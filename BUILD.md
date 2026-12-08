# Building and running the site

Version 0: the home page, a leaderboard page for each age group, and a private form for entering times.

## The files

| File | What it does |
|---|---|
| `league.py` | The league's rules: places, points, ties, PBs, best 3 race days. No web, no database. |
| `store.py` | Where the data lives: Firestore on Google Cloud, a JSON file on a laptop. |
| `app.py` | The website: the pages and the private form. |
| `templates/`, `static/` | What the pages look like. |
| `tests/` | The checks from the ticket. |

## Run it on a laptop

```
pip install flask pytest
set DBL_ADMIN_PASSWORD=choose-something      (PowerShell: $env:DBL_ADMIN_PASSWORD="choose-something")
python app.py
```

Open http://127.0.0.1:8080. The form is at `/admin`. Data is saved in `league-data.json`, which git ignores.

## Run the checks

```
python -m pytest
```

## Settings on Google Cloud Run

These are set in the Cloud Run service, never in the code or the repo.

| Setting | Value |
|---|---|
| `DBL_STORE` | `firestore` (the Dockerfile sets this) |
| `DBL_ADMIN_PASSWORD` | The shared form password |
| `DBL_SECRET_KEY` | A long random string, so sign-ins survive a restart |

The Cloud project needs Firestore switched on in Native mode, and the Cloud Run service account needs the "Cloud Datastore User" role.
