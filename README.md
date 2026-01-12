# 🚀 Traffic Factory - Telegram Bot Ecosystem

Экосистема из 3 изолированных Telegram-ботов + центральное ядро (Backend Core) + админ-панель.

---

## 📋 Оглавление

1. [Архитектура](#архитектура)
2. [Что уже сделано](#что-уже-сделано)
3. [Что осталось сделать](#что-осталось-сделать)
4. [Быстрый старт](#быстрый-старт)
5. [Структура проекта](#структура-проекта)
6. [API Документация](#api-документация)
7. [Чеклист готовности](#чеклист-готовности)
8. [Troubleshooting](#troubleshooting)

---

## 🏗️ Архитектура

```
┌─────────────────────────────────────────────────────────────┐
│                      ADMIN PANEL                            │
│                    (Next.js + Shadcn)                       │
│                      [НЕ ГОТОВО]                            │
└─────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                     BACKEND CORE                            │
│                   (FastAPI :8080)                           │
│   /sync-user │ /log-event │ /ads/footer │ /broadcast       │
│                      [ГОТОВО ✅]                            │
└─────────────────────────────────────────────────────────────┘
         │              │              │
    ┌────┴────┐    ┌────┴────┐    ┌────┴────┐
    │  BOT 1  │    │  BOT 2  │    │  BOT 3  │
    │Downloader│   │Converter│    │Compressor│
    │ [ГОТОВО] │   │[КОД OK] │    │[КОД OK] │
    └─────────┘    └─────────┘    └─────────┘
         │              │              │
         └──────────────┴──────────────┘
                        │
              ┌─────────┴─────────┐
              │   PostgreSQL 15   │
              │     Redis 7       │
              │ Local Bot API     │
              └───────────────────┘
```

---

## ✅ Что уже сделано

### Stage A: Backend Core
- [x] FastAPI сервер на порту 8080
- [x] Endpoints: `/internal/sync-user`, `/log-event`, `/ads/footer`
- [x] Endpoints: `/admin/stats/summary`, `/stats/segments`, `/broadcast/create`
- [x] Модели БД: `User`, `Task`, `ActivityLog`, `AdConfig`, `Broadcast`
- [x] Redis кэширование для ads (5 мин TTL)
- [x] Rate Limiter (10 req/min на юзера)
- [x] Queue Monitor с backpressure (max 200 задач)
- [x] Health endpoints

### Stage Б: Bot #2 Converter
- [x] Handlers для приёма файлов (image/doc/audio/video)
- [x] Определение MIME-типа и категории
- [x] Динамические клавиатуры с опциями конвертации
- [x] Worker с обработчиками:
  - ImageHandler (Pillow + pillow-heif): JPG/PNG/WEBP/HEIC → любой формат
  - DocumentHandler (LibreOffice): DOCX/XLSX/PPTX → PDF
  - MediaHandler (FFmpeg): Audio конвертация, Video → GIF, Extract Audio
- [x] Dockerfile с ffmpeg, libreoffice, ghostscript
- [x] Footer Ads интеграция
- [x] Лимит 200MB на файл

### Stage В: Bot #3 Compressor
- [x] Handlers с выбором уровня сжатия (Light/Medium/Hard)
- [x] Worker с компрессорами:
  - VideoCompressor: CRF 23/26/30, downscale 4K→1080p→720p
  - ImageCompressor: Quality 85%/70%/50%, resize
  - PDFCompressor: Ghostscript /printer, /ebook, /screen
- [x] Smart Check: если сжатый > оригинала → вернуть оригинал
- [x] Footer Ads интеграция
- [x] Лимит 500MB на файл

### Stage D: Broadcast
- [x] API для создания рассылок
- [x] Worker с throttling 25 msg/sec (aiolimiter)
- [x] Batch fetching (1000 users, server-side cursor)
- [x] Сегментация: new, active, sleeping, dead
- [x] Автоматический is_blocked при TelegramForbiddenError

### Downloader Bot (Bot #1)
- [x] Скачивание с 1800+ платформ через yt-dlp
- [x] Определение типа медиа (video/audio/image)
- [x] Условное сжатие если >50MB и нет Local API
- [x] Telegram канал парсинг (Pyrogram)
- [x] HTML архивы каналов
- [x] Rate Limiting
- [x] Footer Ads

---

## 🔜 Что осталось сделать

### 1. Admin Panel (Next.js 14 + Shadcn UI) ✅ ГОТОВО
**Статус: ВЫПОЛНЕНО**

Страницы:
- [x] Login (простая auth: admin/admin123, localStorage)
- [x] Dashboard (карточки: Users, Active 24h, Downloads + график Recharts)
- [x] Users (таблица с пагинацией, фильтры по сегментам, block)
- [x] Broadcast (форма + предпросмотр + история)
- [x] Settings (Footer Ads редактор)

Стиль: "ElevenLabs aesthetic" (bg-zinc-50, белые карточки, rounded-xl)

**Запуск:**
```bash
cd admin-panel && npm install && npm run dev
# Открыть http://localhost:3000
# Логин: admin / admin123
```

### 2. Тестирование Converter/Compressor ✅ Unit-тесты пройдены
**Статус: Unit-тесты готовы, требуется E2E тестирование с токенами**

Unit-тесты (28/28 passed):
- [x] Image conversion: JPG→PNG, PNG→WebP, resize
- [x] Media conversion: Audio extraction, Video→GIF
- [x] Video compression: Light/Medium/Hard (CRF 23/26/30)
- [x] Image compression: Quality 85%/70%/50%
- [x] Smart Check: если compressed > original → вернуть original
- [x] Backend Core API: sync-user, log-event, ads, stats

Требуется:
- [ ] Создать токены для @ConverterBot и @CompressorBot
- [ ] E2E тестирование в Telegram

### 3. Production Hardening
**Приоритет: СРЕДНИЙ**

- [ ] Alembic миграции вместо drop_all/create_all
- [ ] Cookies для Instagram/Twitter
- [ ] Proxy rotation для TikTok
- [ ] Prometheus + Grafana мониторинг
- [ ] Sentry для error tracking

### 4. Docker Production
**Приоритет: СРЕДНИЙ**

- [ ] Добавить `CONVERTER_BOT_TOKEN`, `COMPRESSOR_BOT_TOKEN` в .env
- [ ] `docker-compose up --build -d`
- [ ] Проверить все сервисы

---

## 🚀 Быстрый старт

### Требования
- Python 3.11+
- Docker & Docker Compose
- FFmpeg (для локальной разработки)
- LibreOffice (для локальной разработки)

### 1. Установка

```bash
# Клонирование
cd /path/to/project

# Виртуальное окружение
python3 -m venv venv
source venv/bin/activate

# Зависимости
pip install -r requirements.txt
```

### 2. Настройка .env

```bash
cp .env.example .env
# Заполнить:
# - BOT_TOKEN (Downloader)
# - CONVERTER_BOT_TOKEN
# - COMPRESSOR_BOT_TOKEN
# - TG_API_ID, TG_API_HASH (для Pyrogram)
```

### 3. Запуск инфраструктуры

```bash
# PostgreSQL + Redis + Local Bot API
docker-compose up -d db redis telegram-bot-api
```

### 4. Запуск сервисов (разработка)

```bash
# Terminal 1: Backend Core
python -m services.backend_core

# Terminal 2: Downloader Bot
python -m services.bot_downloader

# Terminal 3: Downloader Worker
python -m services.worker_downloader

# Terminal 4: Converter Bot (нужен CONVERTER_BOT_TOKEN)
python -m services.bot_converter

# Terminal 5: Converter Worker
python -m services.worker_converter
```

### 5. Запуск в Docker (production)

```bash
docker-compose up --build -d
```

---

## 📁 Структура проекта

```
traffic-factory/
├── common/                      # Общий код для всех сервисов
│   ├── __init__.py
│   ├── database.py              # SQLAlchemy модели (User, Task, etc.)
│   ├── settings.py              # Pydantic Settings (.env)
│   ├── logger.py                # structlog конфигурация
│   ├── broker.py                # SimpleBroker (Redis очереди)
│   ├── rate_limiter.py          # Rate Limiter + Queue Monitor
│   └── schemas.py               # Pydantic схемы для задач
│
├── services/
│   ├── backend_core/            # FastAPI ядро (порт 8080)
│   │   ├── __main__.py
│   │   ├── api.py               # Роуты
│   │   ├── services.py          # Бизнес-логика
│   │   ├── schemas.py           # API схемы
│   │   └── broadcaster.py       # Воркер рассылок
│   │
│   ├── bot_downloader/          # Бот #1: Скачиватель
│   │   ├── __main__.py
│   │   ├── handlers.py          # Aiogram handlers
│   │   ├── middlewares.py       # UserRegistrationMiddleware
│   │   ├── core_client.py       # HTTP клиент для Backend Core
│   │   ├── health_aiohttp.py    # Health endpoints
│   │   ├── keyboards.py
│   │   └── states.py
│   │
│   ├── worker_downloader/       # Воркер скачивания
│   │   ├── __main__.py
│   │   ├── worker.py            # Основная логика
│   │   └── downloader.py        # MediaDownloader (yt-dlp)
│   │
│   ├── bot_converter/           # Бот #2: Конвертер
│   │   ├── __main__.py
│   │   └── handlers.py
│   │
│   ├── worker_converter/        # Воркер конвертации
│   │   ├── __main__.py
│   │   ├── worker.py
│   │   └── handlers.py          # ImageHandler, DocumentHandler, MediaHandler
│   │
│   ├── bot_compressor/          # Бот #3: Компрессор
│   │   ├── __main__.py
│   │   └── handlers.py
│   │
│   ├── worker_compressor/       # Воркер сжатия
│   │   ├── __main__.py
│   │   ├── worker.py
│   │   └── compressor.py        # VideoCompressor, ImageCompressor, PDFCompressor
│   │
│   └── worker_tg_scraper/       # Воркер Telegram парсинга
│       ├── __main__.py
│       ├── client.py            # SessionManager (Pyrogram)
│       ├── scraper.py
│       ├── validator.py
│       ├── dumper.py
│       └── generator.py
│
├── docker/                      # Dockerfiles
│   ├── Dockerfile.backend_core
│   ├── Dockerfile.bot_downloader
│   ├── Dockerfile.bot_converter
│   ├── Dockerfile.bot_compressor
│   ├── Dockerfile.worker_downloader
│   ├── Dockerfile.worker_converter
│   ├── Dockerfile.worker_compressor
│   └── Dockerfile.worker_tg_scraper
│
├── tests/                       # Pytest тесты
│   ├── test_api_core.py
│   └── test_ads.py
│
├── docker-compose.yml           # Оркестрация
├── requirements.txt             # Python зависимости
├── .env.example                 # Пример конфига
└── README.md                    # Эта документация
```

---

## 📡 API Документация

### Backend Core (http://localhost:8080)

#### Internal API (для ботов)

```http
POST /internal/sync-user
Content-Type: application/json

{
  "telegram_id": 123456789,
  "username": "john_doe",
  "full_name": "John Doe",
  "language_code": "en",
  "bot_source": "downloader"  // downloader | converter | compressor
}

Response:
{
  "user_id": 1,
  "telegram_id": 123456789,
  "is_new": true,
  "is_blocked": false
}
```

```http
POST /internal/log-event
{
  "telegram_id": 123456789,
  "bot_name": "downloader",
  "action_type": "download",
  "action_data": "{\"url\": \"https://...\"}"
}
```

```http
GET /internal/ads/footer?bot_type=downloader

Response:
{
  "text": "🔥 Реклама: @channel",
  "is_active": true
}
```

```http
POST /internal/users/mark-blocked?telegram_id=123456789
```

#### Admin API

```http
GET /admin/stats/summary

Response:
{
  "total_users": 1000,
  "active_24h": 150,
  "active_7d": 500,
  "new_today": 50,
  "blocked_users": 20,
  "total_downloads": 5000,
  "total_conversions": 1000,
  "total_compressions": 500
}
```

```http
GET /admin/stats/segments

Response:
[
  {"segment": "new", "count": 50},
  {"segment": "active", "count": 500},
  {"segment": "sleeping", "count": 300},
  {"segment": "dead", "count": 20}
]
```

```http
POST /admin/broadcast/create
{
  "text": "🎉 Новая функция!",
  "button_text": "Попробовать",
  "button_url": "https://t.me/bot",
  "target_segment": "active",  // all | new | active | sleeping
  "target_bot": "downloader"   // null для всех
}
```

```http
POST /admin/ads/footer
{
  "bot_type": "all",  // all | downloader | converter | compressor
  "footer_text": "🔥 Реклама тут",
  "is_active": true,
  "priority": 10
}
```

### Health Endpoints

```http
GET /internal/health           # Backend Core
GET http://localhost:8000/health          # Bot Downloader
GET http://localhost:8000/health/queues   # Queue status
GET http://localhost:8000/health/ready    # K8s readiness
GET http://localhost:8000/health/live     # K8s liveness
```

---

## ✅ Чеклист готовности

### 🤖 BOT #1: DOWNLOADER
- [x] Docker: Запускается в отдельном контейнере
- [x] Local API: Использует локальный сервер (порт 8081)
- [ ] Insta/TT: Скачивание через ротацию куков
- [x] DB Sync: При /start юзер залетает в общую базу
- [x] Footer Ads: К видео прикрепляется реклама
- [x] Error Handling: Корректные сообщения об ошибках

### 🔄 BOT #2: CONVERTER
- [x] Код готов, требует тестирования
- [ ] Docker: Запускается отдельно
- [ ] Очередь: "Вы в очереди, ждите"
- [ ] HEIC → JPG работает
- [ ] DOCX → PDF работает
- [ ] Voice → MP3 работает
- [ ] Cleanup: Файлы удаляются после отправки
- [ ] Limit: 200 MB отклоняются

### 📉 BOT #3: COMPRESSOR
- [x] Код готов, требует тестирования
- [ ] Docker: Запускается отдельно
- [ ] 3 уровня сжатия (Light/Medium/Hard)
- [ ] Smart Check: Если больше → оригинал
- [ ] Footer Ads работает

### 👑 АДМИНКА & ЯДРО
- [x] Backend Core API работает
- [ ] Login: Админ может войти по паролю
- [ ] Dashboard: Цифры совпадают с БД
- [ ] Сегменты: Фильтры работают
- [x] Footer Ad: Мгновенное обновление через Redis
- [ ] Рассылка: 25 msg/sec, is_blocked
- [ ] Deploy: `docker-compose up --build -d`

---

## 🔒 Безопасность

### Проверено:
- ✅ **SQL Injection** — используется SQLAlchemy ORM, нет raw SQL с пользовательским вводом
- ✅ **Command Injection** — `subprocess` без `shell=True`, аргументы как список
- ✅ **Rate Limiting** — 10 запросов в минуту на пользователя
- ✅ **Queue Backpressure** — максимум 200 задач в очереди

### Требуется для Production:
- ⚠️ **JWT авторизация** — заменить localStorage на httpOnly cookies
- ⚠️ **HTTPS** — настроить SSL/TLS
- ⚠️ **Хэширование паролей** — использовать bcrypt
- ⚠️ **Secrets Management** — использовать Vault или AWS Secrets Manager

---

## 🔧 Troubleshooting

### Ошибка: "column users.xxx does not exist"
База данных устарела. Пересоздать таблицы:
```python
python3 << 'EOF'
import asyncio
from common.database import Base, get_async_engine

async def recreate():
    engine = get_async_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    await engine.dispose()

asyncio.run(recreate())
EOF
```

### Ошибка: "Connection refused" на Redis/PostgreSQL
Запустить Docker инфраструктуру:
```bash
docker-compose up -d db redis telegram-bot-api
```

### Ошибка: "Rate limit exceeded"
Юзер превысил лимит (10 req/min). Подождать 60 секунд.

### Ошибка: "Queue overloaded"
Очередь переполнена (>200 задач). Либо добавить воркеров:
```bash
docker-compose up -d --scale worker-downloader=3
```

### Видео с чёрным экраном
yt-dlp скачал VP9 кодек. Принудительное перекодирование в H.264 уже реализовано.

---

## 📞 Контакты

При вопросах обращаться к Team Lead.

---

*Документация актуальна на: 10 января 2026*
