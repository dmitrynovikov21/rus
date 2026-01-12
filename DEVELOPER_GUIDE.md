# 🎯 DEVELOPER GUIDE — Traffic Factory

> **Этот файл — главный документ для разработчика.**  
> Прочитай его полностью перед началом работы.

---

## 📋 Содержание

1. [Цель проекта](#цель-проекта)
2. [Что уже сделано](#что-уже-сделано)
3. [Что нужно доделать](#что-нужно-доделать)
4. [Архитектура](#архитектура)
5. [Как развернуть проект](#как-развернуть-проект)
6. [Как тестировать](#как-тестировать)
7. [Чеклист перед сдачей](#чеклист-перед-сдачей)
8. [Известные проблемы](#известные-проблемы)
9. [Контакты](#контакты)

---

## 🎯 Цель проекта

Создать **экосистему из 3 Telegram-ботов** + **админ-панель** для управления:

| Бот | Функция | Лимит файла |
|-----|---------|-------------|
| **Bot #1: Downloader** | Скачивание видео/аудио с YouTube, TikTok, Instagram и 1800+ платформ | 2GB (Local API) |
| **Bot #2: Converter** | Конвертация форматов: HEIC→JPG, DOCX→PDF, MP4→GIF, Video→Audio | 200MB |
| **Bot #3: Compressor** | Сжатие видео/изображений/PDF с выбором уровня (Light/Medium/Hard) | 500MB |

**Требования к production:**
- Поддержка **100-500 одновременных пользователей**
- Единая база данных для всех ботов
- Footer Ads (реклама в сообщениях)
- Рассылки через админ-панель
- Сегментация пользователей (new, active, sleeping, dead)

---

## ✅ Что уже сделано

### Backend Core (FastAPI) — **100% готов**
```
services/backend_core/
├── api.py          # REST API endpoints
├── services.py     # Бизнес-логика
├── schemas.py      # Pydantic модели
└── broadcaster.py  # Воркер рассылок
```

**Endpoints:**
- `POST /internal/sync-user` — синхронизация юзера при /start
- `POST /internal/log-event` — логирование действий
- `GET /internal/ads/footer` — получение рекламы
- `GET /admin/stats/summary` — статистика для дашборда
- `POST /admin/broadcast/create` — создание рассылки

### Bot #1: Downloader — **90% готов**
```
services/bot_downloader/     # Telegram бот
services/worker_downloader/  # Воркер скачивания
```

**Что работает:**
- ✅ Скачивание с YouTube, TikTok, VK, и др. через yt-dlp
- ✅ Определение типа медиа (video/audio/image)
- ✅ Сжатие если >50MB и нет Local API
- ✅ Footer Ads интеграция
- ✅ Rate Limiting (10 req/min)

**Что НЕ работает:**
- ❌ Instagram (нужны cookies)
- ❌ Twitter/X (нужны cookies)
- ❌ Telegram каналы (нужна сессия Pyrogram)

### Bot #2: Converter — **80% готов (код написан, не протестирован)**
```
services/bot_converter/      # Telegram бот
services/worker_converter/   # Воркер конвертации
```

**Что должно работать:**
- Изображения: JPG ↔ PNG ↔ WebP ↔ HEIC
- Документы: DOCX/XLSX/PPTX → PDF
- Медиа: Video → Audio, Video → GIF
- Лимит: 200MB

**Зависимости в Docker:**
- FFmpeg
- LibreOffice
- Ghostscript
- pillow-heif

### Bot #3: Compressor — **80% готов (код написан, не протестирован)**
```
services/bot_compressor/     # Telegram бот
services/worker_compressor/  # Воркер сжатия
```

**Что должно работать:**
- Video: 3 уровня сжатия (CRF 23/26/30)
- Image: Quality 85%/70%/50%
- PDF: Ghostscript (/printer, /ebook, /screen)
- Smart Check: если сжатый > оригинала → вернуть оригинал

### Admin Panel (Next.js) — **90% готов**
```
admin-panel/
├── src/app/
│   ├── page.tsx           # Login
│   ├── dashboard/         # Статистика
│   ├── users/             # Управление юзерами
│   ├── broadcast/         # Рассылки
│   └── settings/          # Footer Ads
```

**Логин:** admin / admin123 (localStorage, нужно заменить на JWT)

---

## 🔴 Что нужно доделать

### ПРИОРИТЕТ 1: E2E Тестирование (КРИТИЧНО)

| Задача | Файл/Директория | Статус |
|--------|-----------------|--------|
| Создать токены для всех 3 ботов | .env | ❌ |
| Протестировать Downloader с реальными ссылками | services/bot_downloader | ❌ |
| Протестировать Converter со всеми форматами | services/bot_converter | ❌ |
| Протестировать Compressor со всеми уровнями | services/bot_compressor | ❌ |
| Проверить Footer Ads во всех ботах | - | ❌ |
| Проверить синхронизацию юзеров в общую БД | - | ❌ |

### ПРИОРИТЕТ 2: Instagram/Twitter (ВАЖНО)

1. **Instagram cookies:**
   - Залогиниться в Instagram в браузере
   - Экспортировать cookies в Netscape формат
   - Положить в `cookies/cookies.txt`
   - Формат: см. `cookies/cookies.txt.example`

2. **Twitter/X:**
   - Аналогично Instagram

### ПРИОРИТЕТ 3: Production Hardening

| Задача | Описание |
|--------|----------|
| JWT авторизация | Заменить localStorage на httpOnly cookies |
| HTTPS | Настроить SSL/TLS (Caddy/nginx) |
| Alembic миграции | Использовать вместо drop_all/create_all |
| Prometheus + Grafana | Мониторинг |
| Sentry | Error tracking |

---

## 🏗️ Архитектура

```
┌─────────────────────────────────────────────────────────────┐
│                      ADMIN PANEL                            │
│                    (Next.js :3000)                          │
└─────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                     BACKEND CORE                            │
│                   (FastAPI :8080)                           │
│   /sync-user │ /log-event │ /ads/footer │ /broadcast       │
└─────────────────────────────────────────────────────────────┘
         │              │              │
    ┌────┴────┐    ┌────┴────┐    ┌────┴────┐
    │  BOT 1  │    │  BOT 2  │    │  BOT 3  │
    │Downloader│   │Converter│    │Compressor│
    └─────────┘    └─────────┘    └─────────┘
         │              │              │
    ┌────┴────┐    ┌────┴────┐    ┌────┴────┐
    │ WORKER 1│    │ WORKER 2│    │ WORKER 3│
    │Download │    │Convert  │    │Compress │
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

### Коммуникация:
- **Боты → Redis** — задачи в очереди
- **Воркеры ← Redis** — забирают задачи
- **Боты → Backend Core** — sync-user, log-event, get-ads
- **Admin Panel → Backend Core** — stats, broadcast, settings

---

## 🚀 Как развернуть проект

### Шаг 1: Создать .env файл

```bash
cp .env.example .env
```

Заполнить:
```env
# Обязательно
BOT_TOKEN=123456:ABC...          # @DownloaderBot
CONVERTER_BOT_TOKEN=123456:DEF... # @ConverterBot
COMPRESSOR_BOT_TOKEN=123456:GHI... # @CompressorBot

# Для Telegram каналов (Pyrogram)
TG_API_ID=12345678
TG_API_HASH=abcdef123456

# База данных
DATABASE_URL=postgresql+asyncpg://user:pass@localhost:5432/traffic_factory

# Redis
REDIS_URL=redis://localhost:6379

# Local Bot API (для файлов >50MB)
LOCAL_BOT_API_URL=http://localhost:8081
```

### Шаг 2: Запустить инфраструктуру

```bash
docker-compose up -d db redis telegram-bot-api
```

### Шаг 3: Создать таблицы в БД

```bash
python -c "
import asyncio
from common.database import Base, get_async_engine

async def init():
    engine = get_async_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    await engine.dispose()

asyncio.run(init())
"
```

### Шаг 4: Запустить сервисы (разработка)

**Терминал 1:** Backend Core
```bash
python -m services.backend_core
```

**Терминал 2:** Downloader Bot
```bash
python -m services.bot_downloader
```

**Терминал 3:** Downloader Worker
```bash
python -m services.worker_downloader
```

**Терминал 4:** Converter Bot
```bash
python -m services.bot_converter
```

**Терминал 5:** Converter Worker
```bash
python -m services.worker_converter
```

**Терминал 6:** Compressor Bot
```bash
python -m services.bot_compressor
```

**Терминал 7:** Compressor Worker
```bash
python -m services.worker_compressor
```

**Терминал 8:** Admin Panel
```bash
cd admin-panel && npm install && npm run dev
```

### Шаг 5: Docker Production

```bash
docker-compose up --build -d
```

---

## 🧪 Как тестировать

### Unit-тесты (уже написаны)

```bash
# Все тесты
pytest tests/ -v

# Конкретный модуль
pytest tests/test_converter_worker.py -v
pytest tests/test_compressor_worker.py -v
pytest tests/test_api_core.py -v
```

### E2E тестирование (НУЖНО СДЕЛАТЬ)

#### Bot #1: Downloader

| Тест | Ссылка | Ожидание |
|------|--------|----------|
| YouTube короткое | https://youtube.com/shorts/xxx | Видео скачано |
| YouTube длинное | https://youtube.com/watch?v=xxx | Видео скачано |
| TikTok | https://tiktok.com/@user/video/xxx | Видео без водяного знака |
| VK видео | https://vk.com/video-xxx | Видео скачано |
| Instagram Reel | https://instagram.com/reel/xxx | Видео скачано (нужны cookies) |

#### Bot #2: Converter

| Тест | Входной файл | Действие | Ожидание |
|------|--------------|----------|----------|
| Image | photo.heic | → JPG | Конвертировано |
| Image | photo.png | → WebP | Конвертировано |
| Document | file.docx | → PDF | Конвертировано |
| Video | video.mp4 | → GIF | Конвертировано |
| Video | video.mp4 | Extract Audio | MP3 извлечён |

#### Bot #3: Compressor

| Тест | Входной файл | Уровень | Ожидание |
|------|--------------|---------|----------|
| Video 100MB | video.mp4 | Light | < 80MB |
| Video 100MB | video.mp4 | Medium | < 50MB |
| Video 100MB | video.mp4 | Hard | < 30MB |
| Image 5MB | photo.jpg | Medium | < 2MB |
| PDF 10MB | doc.pdf | Hard | < 3MB |

#### Admin Panel

| Тест | Действие | Ожидание |
|------|----------|----------|
| Login | admin / admin123 | Редирект на /dashboard |
| Dashboard | Открыть | Карточки с цифрами |
| Users | Фильтр по сегменту | Таблица обновляется |
| Broadcast | Создать рассылку | Статус "pending" |
| Settings | Изменить Footer Ad | Сохранено, появляется в ботах |

---

## ✅ Чеклист перед сдачей

### Боты

- [ ] Все 3 бота запускаются без ошибок
- [ ] /start во всех ботах работает
- [ ] Юзер записывается в общую БД
- [ ] Downloader скачивает YouTube
- [ ] Downloader скачивает TikTok
- [ ] Converter конвертирует HEIC → JPG
- [ ] Converter конвертирует DOCX → PDF
- [ ] Compressor сжимает видео (3 уровня)
- [ ] Footer Ads отображается
- [ ] Rate Limiting работает (10 req/min)

### Admin Panel

- [ ] Логин работает
- [ ] Dashboard показывает статистику
- [ ] Таблица Users с пагинацией
- [ ] Создание рассылки работает
- [ ] Рассылка отправляется (25 msg/sec)
- [ ] Footer Ads редактируется

### Production

- [ ] Docker Compose запускается
- [ ] Все контейнеры healthy
- [ ] Нет memory leaks при 100+ юзерах
- [ ] Логи пишутся корректно

---

## ⚠️ Известные проблемы

### 1. Instagram скачивание
**Проблема:** yt-dlp требует cookies для Instagram  
**Решение:** Экспортировать cookies из браузера в `cookies/cookies.txt`

### 2. Telegram каналы
**Проблема:** Нужна сессия Pyrogram  
**Решение:** Запустить `python scripts/auth_tg.py` и пройти авторизацию

### 3. Local Bot API
**Проблема:** Файлы >50MB не отправляются  
**Решение:** Убедиться что `telegram-bot-api` контейнер запущен и доступен на порту 8081

### 4. LibreOffice в Docker
**Проблема:** Может не конвертировать некоторые DOCX  
**Решение:** Установить дополнительные шрифты в Dockerfile

---

## 📁 Структура файлов

```
/
├── common/                 # Общий код
│   ├── database.py         # SQLAlchemy модели
│   ├── settings.py         # Настройки из .env
│   ├── broker.py           # Redis очереди
│   └── rate_limiter.py     # Rate limiting
│
├── services/
│   ├── backend_core/       # FastAPI сервер (:8080)
│   ├── bot_downloader/     # Telegram бот #1
│   ├── bot_converter/      # Telegram бот #2
│   ├── bot_compressor/     # Telegram бот #3
│   ├── worker_downloader/  # Воркер скачивания
│   ├── worker_converter/   # Воркер конвертации
│   └── worker_compressor/  # Воркер сжатия
│
├── admin-panel/            # Next.js админка
├── docker/                 # Dockerfiles
├── tests/                  # Pytest тесты
├── alembic/                # Миграции БД
│
├── docker-compose.yml      # Оркестрация
├── requirements.txt        # Python зависимости
├── .env.example            # Пример конфига
├── README.md               # Общая документация
└── DEVELOPER_GUIDE.md      # ЭТО РУКОВОДСТВО
```

---

## 📞 Контакты

При вопросах обращаться к Team Lead.

---

## 🔄 История изменений

| Дата | Автор | Изменения |
|------|-------|-----------|
| 12.01.2026 | AI | Создан DEVELOPER_GUIDE.md |

---

*Последнее обновление: 12 января 2026*
