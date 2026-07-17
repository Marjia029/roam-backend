# Deploying Roam Backend to Render

This guide walks through deploying the Roam Django REST API to [Render](https://render.com).

The stack requires four Render resources:

| Render resource | Purpose | Provides env var |
|---|---|---|
| **Web Service** | Django API served by gunicorn | — |
| **PostgreSQL** | primary database | `DATABASE_URL` |
| **Key Value (Redis)** | cache + Celery broker | `REDIS_URL`, `CELERY_BROKER_URL` |
| **Background Worker** | Celery worker for background jobs | — |

Keep all resources in the **same region** so they can talk over Render's private network.

---

## Step 1 — Production prep (already applied to the repo)

The following changes have been made so the app runs correctly in production:

- **`requirements.txt`** — added `gunicorn` (WSGI server) and `whitenoise` (static-file serving).
- **`config/settings.py`** — added `STATIC_ROOT`, a `STORAGES` block using WhiteNoise's
  compressed-manifest storage, and inserted `whitenoise.middleware.WhiteNoiseMiddleware`
  immediately after `SecurityMiddleware`.

> Note on `.env`: `settings.py` calls `environ.Env.read_env(BASE_DIR / ".env")`, which does
> nothing if the file is absent. `.env` is gitignored and will not exist on Render, so
> django-environ falls back to real environment variables — exactly what Render injects.
> No code change needed; just define the variables in the dashboard (Step 4).

Commit and push these changes before deploying:

```powershell
git add requirements.txt config/settings.py DEPLOY_RENDER.md
git commit -m "chore: prepare for Render deployment"
git push
```

Render deploys from a connected Git repo, so the code must be on GitHub/GitLab/Bitbucket.

---

## Step 2 — Create the PostgreSQL database

1. Render dashboard → **New +** → **Postgres**.
2. Name: `roam-db`. Choose a region and plan (Free tier works for testing).
3. After it provisions, copy the **Internal Database URL** (`postgres://…`) for `DATABASE_URL`.

`psycopg` v3 is already pinned, and `env.db()` in settings parses the URL automatically.

---

## Step 3 — Create the Redis (Key Value) instance

1. **New +** → **Key Value**.
2. Name: `roam-redis`. Same region, pick a plan.
3. **Maxmemory policy:** `noeviction` (safe for a Celery broker).
4. Copy the **Internal Redis URL** (`redis://…`) — used for both `REDIS_URL` and `CELERY_BROKER_URL`.

---

## Step 4 — Create the Web Service (Django API)

1. **New +** → **Web Service** → connect the repo.
2. Configure:
   - **Runtime:** Python 3
   - **Region:** same as DB/Redis
   - **Build Command:**
     ```
     pip install -r requirements.txt && python manage.py collectstatic --no-input && python manage.py migrate
     ```
   - **Start Command:**
     ```
     gunicorn config.wsgi:application --bind 0.0.0.0:$PORT
     ```
3. Add **Environment Variables**:

   | Key | Value |
   |---|---|
   | `SECRET_KEY` | fresh random 50-char string (see below) |
   | `DEBUG` | `False` |
   | `ALLOWED_HOSTS` | `roam-backend.onrender.com` (your service host; comma-separated for several) |
   | `DATABASE_URL` | Internal DB URL from Step 2 |
   | `REDIS_URL` | Internal Redis URL from Step 3 |
   | `CELERY_BROKER_URL` | same Internal Redis URL |
   | `EMAIL_HOST` | `smtp.gmail.com` (or your provider) |
   | `EMAIL_PORT` | `587` |
   | `EMAIL_USE_TLS` | `True` |
   | `EMAIL_HOST_USER` | your SMTP user |
   | `EMAIL_HOST_PASSWORD` | your SMTP app password |
   | `DEFAULT_FROM_EMAIL` | `Roam <you@example.com>` |

   Generate a secret key locally:
   ```powershell
   python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
   ```

4. **Create Web Service.** Render installs deps, runs `collectstatic` + `migrate`, then starts gunicorn.

---

## Step 5 — Create the Celery Background Worker

Celery tasks need their own service; the web service does not run them.

1. **New +** → **Background Worker** → same repo, same region.
2. Configure:
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:**
     ```
     celery -A config worker --loglevel=info
     ```
     (`config/__init__.py` exposes `celery_app`, so `-A config` is correct.)
3. Add the **same environment variables** as the web service. The cleanest approach is a Render
   **Environment Group**: create one with all shared vars, then link it to both the web service
   and the worker.

---

## Step 6 — Verify

1. Web service **Logs** — confirm gunicorn started and migrations ran cleanly.
2. Visit `https://roam-backend.onrender.com/admin/` — the login page should render **with CSS**
   (proves `collectstatic` + WhiteNoise work).
3. Call an API endpoint (e.g. auth/OTP) to confirm DB + Redis connectivity.
4. Trigger an action that enqueues a Celery task; check the **worker logs** to confirm it runs.

Create an admin user from the web service **Shell** tab:
```
python manage.py createsuperuser
```

---

## Optional — Blueprint (`render.yaml`)

Commit this to the repo root and use **New + → Blueprint** to provision everything at once:

```yaml
databases:
  - name: roam-db
    plan: free

services:
  - type: keyvalue
    name: roam-redis
    plan: free
    maxmemoryPolicy: noeviction
    ipAllowList: []

  - type: web
    name: roam-backend
    runtime: python
    plan: free
    buildCommand: "pip install -r requirements.txt && python manage.py collectstatic --no-input && python manage.py migrate"
    startCommand: "gunicorn config.wsgi:application --bind 0.0.0.0:$PORT"
    envVars: &shared
      - key: SECRET_KEY
        generateValue: true
      - key: DEBUG
        value: "False"
      - key: ALLOWED_HOSTS
        value: "roam-backend.onrender.com"
      - key: DATABASE_URL
        fromDatabase: { name: roam-db, property: connectionString }
      - key: REDIS_URL
        fromService: { type: keyvalue, name: roam-redis, property: connectionString }
      - key: CELERY_BROKER_URL
        fromService: { type: keyvalue, name: roam-redis, property: connectionString }
      # add EMAIL_* vars here or via the dashboard

  - type: worker
    name: roam-celery
    runtime: python
    plan: free
    buildCommand: "pip install -r requirements.txt"
    startCommand: "celery -A config worker --loglevel=info"
    envVars: *shared
```

---

## Free-tier caveats

- **Web services sleep** after ~15 min idle and cold-start (~30s) on the next request.
- **Background workers** may require a paid plan — check current Render pricing before relying
  on the free tier for Celery.
- **Ephemeral filesystem:** the `RotatingFileHandler` writing to `logs/roam.log` works but is
  wiped on each deploy/restart. Console logs (also configured) remain visible in Render logs.
  The same applies to `MEDIA_ROOT` — for persistent uploads use a Render Disk or S3-style storage.
