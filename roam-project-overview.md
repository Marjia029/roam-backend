# Roam — Travel Bucket List & Trip Tracker
### Project Overview · Feature List · Backend Concept Map

---

## What Is Roam?

Roam is a backend API for a travel app where users build a personal bucket list of places they want to visit, log trips they've actually taken, write travel notes and memories, upload photos, and follow friends to see where they've been. Think of it as a private travel journal meets a social discovery tool.

You'll build this as a REST API from scratch — no frontend. By the time you're done, it's a fully deployed, tested, documented backend that you can show in any interview.

---

## Core Entities

| Entity | Description |
|---|---|
| **User** | A traveler with a profile, bio, and home country |
| **Place** | A location (city, landmark, country) with coordinates |
| **BucketItem** | A place a user *wants* to visit, with a priority and notes |
| **Trip** | A completed visit to a place, with dates and a status |
| **TripEntry** | A journal note or memory attached to a trip |
| **Photo** | An image uploaded to a trip or place |
| **Follow** | A social connection between two users |
| **Tag** | A label (e.g. "beach", "solo", "foodie") for categorizing trips |

---

## Feature List & Backend Concept Map

---

### Feature 1 — User registration & login

**What it does:** Users sign up with email and password. They receive a JWT token on login which they include in every subsequent request.

**Endpoints:**
- `POST /auth/register`
- `POST /auth/login`
- `GET /auth/me`

**Backend concepts covered:**
- Password hashing with **bcrypt / Argon2**
- **JWT** creation, signing, and verification
- Auth **middleware** — protecting routes that require login
- **HTTP 401 vs 403** — the difference between "not logged in" and "not allowed"
- **Input validation** — reject weak passwords, duplicate emails

---

### Feature 2 — User profiles

**What it does:** Each user has a public profile showing their home country, bio, trip count, and countries visited. Users can update their own profile.

**Endpoints:**
- `GET /users/:username`
- `PUT /users/me`
- `GET /users/me/stats` — total trips, countries visited, bucket list count

**Backend concepts covered:**
- **Aggregate SQL queries** — `COUNT`, `COUNT DISTINCT` to compute stats
- **Partial updates** with `PATCH` semantics
- **Authorization** — users can only edit their own profile, not others'
- **Data shaping** — returning different fields for "my profile" vs "someone else's profile"

---

### Feature 3 — Places (the location database)

**What it does:** A searchable database of places — cities, countries, landmarks. Users can search by name, filter by country or continent, and view basic info including coordinates.

**Endpoints:**
- `GET /places` — search with `?q=paris&country=FR`
- `GET /places/:id`
- `POST /places` — authenticated users can add new places

**Backend concepts covered:**
- **Full-text search** — `ILIKE` or PostgreSQL `tsvector` / `to_tsquery`
- **Geospatial data** — storing `latitude` and `longitude` as DECIMAL columns
- **Database indexing** — adding an index on `name` and `country_code` for fast search
- **Query performance** — running `EXPLAIN ANALYZE` to see the difference indexes make

---

### Feature 4 — Bucket list (places to visit)

**What it does:** Users add places to their bucket list with a priority (dream / someday / next), personal notes, and a target year. They can reorder, update, and remove items.

**Endpoints:**
- `GET /me/bucket-list`
- `POST /me/bucket-list` — add a place
- `PUT /me/bucket-list/:id` — update priority or notes
- `DELETE /me/bucket-list/:id`

**Backend concepts covered:**
- **Many-to-many relationship** between users and places, with extra columns (priority, notes) on the join table
- **Enum types** — storing priority as a constrained value, not a free string
- **Soft constraints** — preventing duplicate entries (same user + same place)
- **Ordering** — `ORDER BY` priority, `created_at`

---

### Feature 5 — Trips (completed visits)

**What it does:** Users log trips they've taken — start date, end date, travel companions, overall rating. A trip is linked to one place. Users can mark a trip as "draft" (still writing) or "published" (visible to followers).

**Endpoints:**
- `POST /trips`
- `GET /trips/:id`
- `PUT /trips/:id`
- `DELETE /trips/:id`
- `GET /users/:username/trips`

**Backend concepts covered:**
- **Date validation** — end date must be after start date
- **Status / state machine** — `draft → published`, with rules about what state changes are allowed
- **Soft delete** — marking trips as deleted without removing the row
- **Transactions** — when publishing a trip, simultaneously update the user's `trip_count` stat atomically

---

### Feature 6 — Trip journal entries & photos

**What it does:** Each trip can have multiple journal entries (text notes with a date) and photos. Users write about what they did, what they ate, what surprised them.

**Endpoints:**
- `POST /trips/:id/entries`
- `GET /trips/:id/entries`
- `PUT /trips/:id/entries/:entryId`
- `POST /trips/:id/photos` — multipart file upload
- `GET /trips/:id/photos`

**Backend concepts covered:**
- **One-to-many relationships** — one trip has many entries, many photos
- **File uploads** — handling `multipart/form-data`, storing files to disk or S3-compatible storage
- **File validation** — rejecting non-image files, enforcing max file size
- **Pagination** — `GET /trips/:id/entries?page=1&limit=10` so a trip with 50 entries doesn't return them all at once

---

### Feature 7 — Tagging system

**What it does:** Trips and bucket list items can be tagged with labels like "solo travel", "beach", "foodie", "backpacker", "luxury". Users can filter their trips by tag.

**Endpoints:**
- `POST /trips/:id/tags`
- `DELETE /trips/:id/tags/:tagId`
- `GET /trips?tag=beach`

**Backend concepts covered:**
- **Many-to-many via a join table** — `trip_tags` table linking trips and tags
- **Upsert pattern** — create the tag if it doesn't exist, then link it
- **Filtering with JOINs** — `WHERE tag.name = 'beach'` requires joining through the join table
- **Normalization** — tags are their own table, not a comma-separated string column

---

### Feature 8 — Social follows

**What it does:** Users follow other users. A user's feed shows recent trips from people they follow. Users can see who follows them and who they follow.

**Endpoints:**
- `POST /users/:username/follow`
- `DELETE /users/:username/follow`
- `GET /users/:username/followers`
- `GET /users/:username/following`
- `GET /feed` — trips from followed users, newest first

**Backend concepts covered:**
- **Self-referential many-to-many** — a `follows` table where both columns reference the `users` table
- **Feed query with JOIN** — `SELECT trips.* FROM trips WHERE trips.user_id IN (SELECT followee_id FROM follows WHERE follower_id = ?)`
- **Preventing self-follows** — a `CHECK` constraint or application-level guard
- **Pagination on the feed** — cursor-based pagination to handle a large, ever-growing feed

---

### Feature 9 — Nearby places (geospatial queries)

**What it does:** Given a user's current coordinates, return places within a certain radius that other users have visited. "People on Roam have been to 14 places near you."

**Endpoints:**
- `GET /places/nearby?lat=48.8566&lng=2.3522&radius=50` — places within 50km

**Backend concepts covered:**
- **Haversine formula** — calculating distance between two lat/lng points
- **PostgreSQL `earthdistance` extension** — the proper way to do radius queries
- **Geospatial indexing** — using a GiST index for fast proximity searches
- **Query parameters as numbers** — validating that lat/lng are valid coordinate ranges

---

### Feature 10 — Redis caching

**What it does:** Cache the most expensive queries — popular places, a user's public profile, the travel stats. Invalidate the cache when data changes.

**What gets cached:**
- `GET /places/popular` — top 20 most-visited places (refreshes every hour)
- `GET /users/:username` — public profile (invalidated on profile update)
- `GET /users/:username/stats` — trip count, countries visited (invalidated on new trip)

**Backend concepts covered:**
- **Redis `GET` / `SET` / `DEL`** — the core three commands
- **TTL (time-to-live)** — auto-expiring cache entries
- **Cache invalidation** — manually busting the cache when the source data changes
- **Cache-aside pattern** — check cache first, hit DB on miss, populate cache

---

### Feature 11 — Rate limiting & security hardening

**What it does:** Protect the API from abuse. Limit login attempts to prevent brute-force attacks. Limit photo uploads per day. Add standard security headers.

**What gets limited:**
- `POST /auth/login` — max 10 attempts per IP per 15 minutes
- `POST /trips/:id/photos` — max 20 uploads per user per day
- All routes — standard security headers via Helmet.js or equivalent

**Backend concepts covered:**
- **Rate limiting middleware** using Redis as the counter store
- **IP-based vs user-based** rate limiting — different strategies for different endpoints
- **OWASP headers** — `X-Content-Type-Options`, `X-Frame-Options`, `Strict-Transport-Security`
- **SQL injection prevention** — using parameterized queries everywhere, never string concatenation
- **Environment secrets** — JWT secret, DB password, never hardcoded

---

### Feature 12 — Background jobs (trip summary emails)

**What it does:** When a user publishes a trip, send their followers an email notification asynchronously. Don't make the API wait for the email to send before returning a response.

**What triggers a job:**
- Trip published → notify followers
- Weekly digest → email users their bucket list items they haven't visited yet

**Backend concepts covered:**
- **Job queue** — BullMQ (Node) or Celery (Python) backed by Redis
- **Workers** — a separate process consuming jobs from the queue
- **Async vs sync I/O** — why you must never send email inside a request handler
- **Retry logic** — automatically retrying failed email jobs with exponential backoff
- **Job scheduling** — cron-style weekly digest using a scheduler

---

### Feature 13 — Testing

**What it does:** Write automated tests so you can change code confidently without breaking things.

**What gets tested:**
- Unit tests on validation logic (is this a valid coordinate? is the password strong enough?)
- Integration tests on every endpoint — does `POST /trips` actually create a row in the DB?
- Auth tests — can an unauthenticated user access protected routes?

**Backend concepts covered:**
- **Unit testing** with Jest / Pytest
- **Integration testing** with Supertest (Node) or TestClient (FastAPI)
- **Test database** — running tests against a separate DB that resets between tests
- **Test coverage** — measuring what percentage of your code is exercised by tests
- **Mocking** — faking the email sender in tests so no real emails are sent

---

### Feature 14 — Docker & deployment

**What it does:** Package the app so it runs the same everywhere — your laptop, a CI server, a cloud host. Deploy to a live URL so anyone can call your API.

**What you build:**
- `Dockerfile` for the API
- `docker-compose.yml` for API + PostgreSQL + Redis together
- GitHub Actions CI — run tests on every push
- Deploy to Fly.io or Railway with a real public URL

**Backend concepts covered:**
- **Docker images & containers** — the difference between the two
- **docker-compose** — orchestrating multiple services locally
- **Environment variables** — injecting secrets at runtime, not baking them into the image
- **CI/CD pipeline** — automated test → build → deploy on every merge to main
- **Health check endpoint** — `GET /health` that returns 200 when the app is ready

---

## Concept Coverage Summary

| Concept | Covered By |
|---|---|
| SQL queries, JOINs, aggregates | Features 2, 4, 7, 8 |
| Database indexing | Features 3, 9 |
| Transactions & ACID | Feature 5 |
| Geospatial / PostGIS | Features 3, 9 |
| REST API design | All features |
| JWT authentication | Feature 1 |
| Authorization & roles | Features 1, 2, 5 |
| Input validation & error handling | Features 1, 4, 6 |
| File uploads | Feature 6 |
| Pagination | Features 6, 8 |
| Many-to-many relationships | Features 4, 7, 8 |
| Redis caching | Feature 10 |
| Rate limiting | Feature 11 |
| Security (OWASP, SQL injection) | Feature 11 |
| Background jobs & queues | Feature 12 |
| Unit & integration testing | Feature 13 |
| Docker & deployment | Feature 14 |
| CI/CD | Feature 14 |

---

## Build Order

The recommended order follows dependency — each feature builds on the one before it:

1. Schema design (before any code)
2. Project setup + places CRUD (Feature 3)
3. Auth — register & login (Feature 1)
4. User profiles (Feature 2)
5. Bucket list (Feature 4)
6. Trips (Feature 5)
7. Journal entries & photos (Feature 6)
8. Tags (Feature 7)
9. Social follows + feed (Feature 8)
10. Nearby places (Feature 9)
11. Redis caching (Feature 10)
12. Rate limiting & security (Feature 11)
13. Background jobs (Feature 12)
14. Tests (Feature 13)
15. Docker & deploy (Feature 14)

---

*Roam project document — generated as part of the backend learning roadmap.*
