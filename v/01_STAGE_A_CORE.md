# 🏗️ STAGE A: CORE INFRASTRUCTURE & ADMIN BACKEND
**Goal:** Deploy the central nervous system (DB, API, Redis) and integrate the existing Bot #1.

## 1. INFRASTRUCTURE (Docker Compose)
Create `docker-compose.yml` defining:
1.  `telegram-bot-api`: (Image: `aiogram/telegram-bot-api`). Maps `./telegram-bot-api-data` volume. Exposes port 8081.
2.  `postgres`: (Ver 15). Persistent volume.
3.  `redis`: (Ver 7). Persistent volume (`appendonly yes`).
4.  `backend-core`: (FastAPI). Connects to PG and Redis.

## 2. DATABASE SCHEMA (PostgreSQL)
Create SQLAlchemy Async models:
* `User`: `id`, `telegram_id` (Unique, Index), `username`, `first_bot_seen` (enum), `is_blocked` (bool), `created_at`.
* `ActivityLog`: `user_id`, `bot_name`, `action_type` (download/convert), `created_at`.
* `AdConfig`: `id`, `bot_type` (all/downloader/etc), `footer_text`, `is_active`. (For Footer Ads).

## 3. BACKEND API (FastAPI)
Implement endpoints:
* `POST /internal/sync-user`: Upsert user data (Update `last_active` if exists).
* `POST /internal/log-event`: Save activity log.
* `GET /internal/ads/footer`: Get current active footer text (Cached in Redis for 5 min).

## 4. INTEGRATION: BOT #1 (DOWNLOADER)
* **Action:** Modify the *existing* bot code.
* **Local API:** Switch `Bot(token, base_url="http://telegram-bot-api:8081")`.
* **Middleware:** Add `TrackUserMiddleware`. On every update, call `POST /internal/sync-user`.
* **Ad Injection:** Before sending the video, call `GET /internal/ads/footer` and append text to caption.

## 🧪 TESTING (Stage A)
1.  `tests/test_api_core.py`: Test User Upsert (create new, update existing).
2.  `tests/test_ads.py`: Set ad text in DB -> Check if API returns it.