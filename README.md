# Roam — Backend API

Roam is a REST API for a travel app: users build a bucket list of places they want to visit, log trips they've taken, write journal entries, upload photos, and follow friends to see where they've been.

Built with **Django + Django REST Framework**, backed by **PostgreSQL** and **Redis**, with **Celery** for background jobs.

## Stack

| Layer | Choice |
|---|---|
| Framework | Django 6 + DRF |
| Auth | JWT (`djangorestframework-simplejwt`) + email OTP verification |
| Database | PostgreSQL 18 (Docker, host port **5433**) |
| Cache / broker | Redis (localhost 6379 — cache on db 1, Celery broker on db 0) |
| Background jobs | Celery |
| Config | `django-environ` + `.env` |
| Testing | pytest + pytest-django + DRF `APIClient` |

## Project layout

```
backend/
├── config/          # settings, urls, celery app
├── core/            # plain shared package (NOT a Django app):
│                    #   abstract models, pagination, exception handler
├── users/           # auth + accounts
│   ├── models/      # user.py, otp.py        (packages, not single files;
│   ├── serializers/ # registration/login/... classes re-exported via __init__.py)
│   ├── views/
│   └── managers.py, tasks.py, urls.py
├── places/          # (upcoming) location database
└── trips/           # (upcoming) bucket list, trips, journal, photos, tags
```

## Getting started

Prereqs: Python 3.14, Docker, Redis reachable on `localhost:6379`.

```powershell
# 1. Install dependencies
python -m venv venv
venv\Scripts\pip install -r requirements.txt

# 2. Environment
copy .env.example .env    # then fill in SECRET_KEY and SMTP credentials

# 3. Database (Postgres in Docker on port 5433)
docker compose up -d db

# 4. Migrations
venv\Scripts\python manage.py makemigrations users
venv\Scripts\python manage.py migrate

# 5. Run API + Celery worker (two terminals)
venv\Scripts\python manage.py runserver
venv\Scripts\celery -A config worker -l info -P solo   # -P solo required on Windows
```

Health check: `GET http://127.0.0.1:8000/health` → `{"status": "ok"}`

## Auth flow

Registration requires email verification: a 6-digit OTP (10-minute expiry, 5 attempts max) is emailed via a Celery task. Login is by **email** and is blocked (403) until the account is verified. Password reset is two-step: verify the emailed OTP, receive a one-time `reset_token`, then set the new password. Logout blacklists the refresh token.

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/auth/register` | Create account, send OTP email |
| POST | `/auth/verify-otp` | Verify email with OTP code |
| POST | `/auth/resend-otp` | Re-send registration OTP |
| POST | `/auth/login` | Get access + refresh JWT pair |
| POST | `/auth/refresh` | Refresh the access token |
| POST | `/auth/forgot-password` | Send password-reset OTP |
| POST | `/auth/forgot-password/verify` | Exchange OTP for one-time reset token |
| POST | `/auth/reset-password` | Set new password with reset token |
| POST | `/auth/logout` | Blacklist refresh token |
| GET | `/auth/me` | Current user's profile |

## Tests

```powershell
venv\Scripts\python -m pytest --no-migrations -q
```

`--no-migrations` builds the test schema directly from models, so the suite runs even before migration files exist. Tests never send real email or touch the Celery broker (task dispatch is mocked).

## Conventions

Architecture and coding conventions live in [SKILL.md](SKILL.md); the full feature roadmap is in [`../project_description.md`](../project_description.md). Highlights:

- `core/` is a plain package, never registered as an app.
- Models/serializers/views are folder packages split by concern, re-exported through `__init__.py`.
- App code logs under the `roam` logger (console + rotating `logs/roam.log`).
- Errors keep DRF's default `{"detail": ...}` shape; a central exception handler in `core/exceptions.py` logs them.
- No account-enumeration: forgot-password and resend-otp always answer with a generic 200.
