---
name: roam-backend
description: Conventions and architecture reference for building the Roam travel-tracker backend (Django + DRF + PostgreSQL + Redis). Use this any time work touches the Roam project — building a new endpoint, model, migration, serializer, test, or Docker/deploy config for Roam. Also use it when deciding how a new feature (bucket list, trips, tags, follows, nearby search, caching, rate limiting, background jobs) should be structured, so it matches the conventions used in earlier features instead of introducing a new pattern. Trigger this even if the user just says "let's build the next feature" or names a feature by number (e.g. "Feature 6") without saying "Roam" explicitly, once the project has been established in conversation.
---

# Roam Backend (Django + DRF + PostgreSQL + Redis)

Reference for building the Roam API consistently across a long, multi-session build. Read this before generating models, views, serializers, migrations, or tests for Roam.

## Stack

- **Framework:** Django + Django REST Framework (DRF)
- **DB:** PostgreSQL
- **Cache / queue backing store:** Redis
- **Background jobs:** Celery + Redis broker (maps to Feature 12)
- **Auth:** `djangorestframework-simplejwt` for JWT (maps to Feature 1)
- **Testing:** `pytest` + `pytest-django` + DRF's `APIClient`
- **Env config:** `django-environ`, `.env` file, never hardcoded secrets
- **Deploy:** Docker + docker-compose (api + postgres + redis), Fly.io/Railway target

If any of these were a guess rather than something you confirmed, flag it back to the user before locking in code that depends on it — swapping ORMs or auth libraries mid-project is expensive.

## Project layout

One Django app per bounded entity group, not one giant app:

```
backend/
├── config/              # settings, urls, wsgi/asgi, celery.py
├── users/               # User, profile, stats, follows
├── places/              # Place, search, nearby
├── trips/               # BucketItem, Trip, TripEntry, Photo, Tag
├── core/                # PLAIN PACKAGE, NOT an app — shared mixins, pagination, exceptions
└── tests/               # or co-located tests/ per app — pick one, stay consistent
```

`core/` holds cross-cutting pieces so they're written once: a `TimestampedModel` abstract base (`created_at`, `updated_at`), a `SoftDeleteModel` mixin, the custom DRF exception handler (`core/exceptions.py`, logs every API error under the `"roam"` logger), and the standard pagination class. **`core` is not in `INSTALLED_APPS`** — it has no apps.py/admin/migrations; only abstract models and plain modules live there.

**Package layout inside apps (user preference, established Feature 1):** no single-file `models.py`/`serializers.py`/`views.py`. Each is a folder package split by concern, with classes re-exported through `__init__.py` so imports stay `from users.models import User`:

```
users/
├── models/        # __init__.py re-exports; user.py, otp.py
├── serializers/   # registration.py, login.py, password_reset.py, user.py
├── views/         # registration.py, login.py, password_reset.py
├── managers.py, tasks.py, urls.py, admin.py, tests.py
```

## Established Feature-1 decisions (auth)

- Login by **email** (`USERNAME_FIELD = "email"`); `username` stays unique public handle.
- `User.Role` TextChoices: `user` / `admin`. Custom `UserManager` in `users/managers.py`.
- Registration requires email-OTP verification (`EmailOTP` model, 6-digit, 10-min expiry, 5-attempt cap, `OTP_EXPIRY_MINUTES`/`OTP_MAX_ATTEMPTS` settings). Login before verification → 403.
- Password reset is two-step: verify OTP → one-time `reset_token` (UUID on the OTP row) → set new password.
- OTP emails sent only via Celery task `users.tasks.send_otp_email`, dispatched with `transaction.on_commit` (helper `issue_and_send_otp` in `users/views/registration.py`).
- Logout = refresh-token blacklist (`token_blacklist` app, rotation enabled).
- No-account-enumeration rule: forgot-password / resend-otp always return 200 with a generic message.
- App code logs under the `"roam"` logger (console + `logs/roam.log`, configured in settings `LOGGING`).

## Model conventions

- Every model inherits `TimestampedModel` (`created_at`, `updated_at`, auto-managed).
- Soft-deletable models (e.g. `Trip`) inherit `SoftDeleteModel`: a `deleted_at` nullable field, a manager that filters it out by default, and a `.delete()` override that sets the timestamp instead of removing the row. Never physically delete rows for entities the spec calls out as soft-deleted.
- Priority/status-like fields use `models.TextChoices`, not free strings:
  ```python
  class Priority(models.TextChoices):
      DREAM = "dream", "Dream"
      SOMEDAY = "someday", "Someday"
      NEXT = "next", "Next"
  ```
- Many-to-many with extra columns (bucket list, tags) always goes through an explicit `through=` model — never Django's implicit M2M table — because the spec requires extra columns (priority, notes, timestamps) on the join.
- Self-referential M2M (`Follow`) is its own explicit model with `follower` and `followee` FKs to `User`, plus a `CheckConstraint` blocking `follower_id == followee_id` and a `unique_together` on the pair.
- Geospatial fields (`latitude`, `longitude`) are `DecimalField(max_digits=9, decimal_places=6)` unless/until PostGIS is introduced — the spec's Feature 9 explicitly plans for `earthdistance`, not full PostGIS, so don't reach for `django.contrib.gis` unless the user asks to upgrade.
- Add `db_index=True` (or a migration-level composite index) on columns named in the spec's search/lookup paths: `Place.name`, `Place.country_code`, `Follow.follower_id`/`followee_id`.

## API conventions

- Use DRF `ModelViewSet` + `routers` for standard CRUD resources (Places, Trips, TripEntries, BucketItems). Use plain `APIView` for anything that isn't straightforward CRUD (`/auth/*`, `/feed`, `/places/nearby`, `/users/:username/follow`).
- Permissions: a shared `IsOwnerOrReadOnly` in `core/permissions.py` for anything with per-user edit rights (profile, bucket list, trips). Don't reinvent this per-app.
- Errors: use DRF's default exception format (`{"detail": "..."}`) unless the user asks for a custom envelope — don't introduce a bespoke error shape without discussing it, since it touches every endpoint.
- Pagination: one shared `PageNumberPagination` subclass in `core/pagination.py`, reused everywhere the spec calls for pagination (Feature 6 entries, Feature 8 feed). Feed pagination (Feature 8) is cursor-based per the spec — that's the one place to use DRF's `CursorPagination` instead.
- Partial updates (`PUT /users/me`) map to DRF's `partial=True` on the serializer via `PATCH`; reserve `PUT` for full replacement if you support both.
- File uploads (Feature 6 photos): `MultiPartParser` + `FormParser`, validate content-type and size in the serializer's `validate_*` method before touching storage, not after.

## Auth

- JWT via `simplejwt`: `POST /auth/login` returns access + refresh tokens; `GET /auth/me` reads off `request.user` (set by the JWT auth middleware).
- 401 vs 403: DRF's default `IsAuthenticated` gives 401 for missing/invalid token; a custom permission class denying access to another user's resource should return 403, not 401 — don't let these blur together.

## Testing

- `pytest-django`, one test module per app, mirroring the app layout.
- Every endpoint gets at minimum: one authenticated success-path test, one auth-required test (401), one authorization test where relevant (403 editing someone else's resource), one validation-failure test.
- Use a separate test settings module pointing at a disposable test DB; never point tests at the dev DB.
- Mock Celery tasks and the email backend in tests (`CELERY_ALWAYS_EAGER=False` + task mocking, or Django's `locmem` email backend) — no real emails or job dispatches in the test suite.

## Caching (Feature 10)

- Cache-aside only: check Redis, miss → query Postgres → populate Redis with a TTL → return. Never write-through unless the user asks.
- Centralize cache key naming in one place (e.g. `core/cache_keys.py`) — `user_profile:{username}`, `user_stats:{username}`, `places_popular` — so invalidation call sites can't typo a key that never gets busted.
- Invalidate explicitly at the point of the write that changed the source data (profile update → delete `user_profile:{username}`; new trip → delete `user_stats:{username}`), rather than relying on TTL alone for anything the spec calls out as invalidated-on-write.

## Build order

Follow the order in the project doc — schema design, then Places, Auth, Profiles, Bucket list, Trips, Entries/Photos, Tags, Follows/Feed, Nearby, Caching, Rate limiting, Jobs, Tests, Docker. Each later feature assumes the conventions above are already in place; if a new feature seems to need a new pattern, check whether an existing convention in this file already covers it before introducing another one.

## When something isn't covered here

If a decision comes up that this file doesn't answer (e.g. a new library, a new response shape, a schema change that contradicts what's above), resolve it with the user and then update this file — that's the whole point of keeping conventions in one place instead of re-deriving them each session.