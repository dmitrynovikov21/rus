# 🔧 SETUP GUIDE

## Переменные окружения (.env)

Создай файл `.env` в корне проекта со следующими переменными:

```bash
# ============================================
# BOT TOKENS (получить у @BotFather)
# ============================================

# Bot #1: Downloader
BOT_TOKEN=123456789:ABC-DEF1234ghIkl-zyx57W2v1u123ew11

# Bot #2: Converter (создать нового бота)
CONVERTER_BOT_TOKEN=123456789:ABC-...

# Bot #3: Compressor (создать нового бота)
COMPRESSOR_BOT_TOKEN=123456789:ABC-...

# ============================================
# TELEGRAM API (https://my.telegram.org)
# ============================================

TG_API_ID=12345678
TG_API_HASH=0123456789abcdef0123456789abcdef

# ============================================
# DATABASE
# ============================================

POSTGRES_USER=botuser
POSTGRES_PASSWORD=botpass
POSTGRES_DB=tg_bots

# Локально:
DATABASE_URL=postgresql+asyncpg://botuser:botpass@localhost:5432/tg_bots

# Docker:
# DATABASE_URL=postgresql+asyncpg://botuser:botpass@db:5432/tg_bots

# ============================================
# REDIS
# ============================================

# Локально:
REDIS_URL=redis://localhost:6379/0

# Docker:
# REDIS_URL=redis://redis:6379/0

# ============================================
# TELEGRAM BOT API
# ============================================

# Локально (публичный API, лимит 50MB):
TELEGRAM_API_URL=https://api.telegram.org

# Docker (Local Bot API, лимит 2GB):
# TELEGRAM_API_URL=http://telegram-bot-api:8081

# ============================================
# BACKEND CORE
# ============================================

# Локально:
BACKEND_CORE_URL=http://localhost:8080

# Docker:
# BACKEND_CORE_URL=http://backend-core:8080

# ============================================
# OTHER
# ============================================

TEMP_DIR=/tmp/bot_temp
MAX_FILE_SIZE_MB=1950
LOG_LEVEL=INFO
DEBUG=false
```

---

## Создание ботов

### 1. Downloader Bot
1. Открой @BotFather в Telegram
2. `/newbot` → Имя: `Your Downloader Bot`
3. Сохрани токен в `BOT_TOKEN`

### 2. Converter Bot
1. `/newbot` → Имя: `Your Converter Bot`
2. Сохрани токен в `CONVERTER_BOT_TOKEN`

### 3. Compressor Bot
1. `/newbot` → Имя: `Your Compressor Bot`
2. Сохрани токен в `COMPRESSOR_BOT_TOKEN`

---

## Получение API ID/Hash

1. Зайди на https://my.telegram.org
2. Авторизуйся номером телефона
3. Нажми "API development tools"
4. Создай приложение
5. Скопируй `api_id` → `TG_API_ID`
6. Скопируй `api_hash` → `TG_API_HASH`

---

## Запуск

### Разработка (без Docker)

```bash
# 1. Инфраструктура
docker-compose up -d db redis

# 2. Virtual env
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# 3. Backend Core
python -m services.backend_core

# 4. Bot + Worker (в разных терминалах)
python -m services.bot_downloader
python -m services.worker_downloader
```

### Production (Docker)

```bash
# Собрать и запустить всё
docker-compose up --build -d

# Проверить логи
docker-compose logs -f bot-downloader

# Масштабирование воркеров
docker-compose up -d --scale worker-downloader=3
```

---

## Проверка работоспособности

```bash
# Backend Core
curl http://localhost:8080/internal/health

# Bot Health
curl http://localhost:8000/health

# Queue Status
curl http://localhost:8000/health/queues
```

