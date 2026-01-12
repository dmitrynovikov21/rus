# 📋 TODO для разработчика

**Приоритет:** 🔴 Критично | 🟠 Высокий | 🟡 Средний | 🟢 Низкий

---

## ✅ ВЫПОЛНЕНО

### Admin Panel (Next.js 14 + Shadcn UI)
- [x] Next.js 14 + Tailwind + Shadcn UI setup
- [x] Login page (admin/admin123)
- [x] Dashboard (stats, charts, segments)
- [x] Users table (pagination, filters, block)
- [x] Broadcast form (text, button, segments, preview)
- [x] Settings (Footer Ads management)
- [x] Backend API: /admin/users, /admin/logs/recent, /admin/broadcasts

### Тесты (28/28 passed)
- [x] test_api_core.py (7 tests): sync-user, log-event, stats, health
- [x] test_ads.py (7 tests): create ad, get footer, priority, inactive
- [x] test_converter_worker.py (7 tests): image convert, media convert, resize
- [x] test_compressor_worker.py (8 tests): video/image compression, smart check

---

## 🔴 КРИТИЧНО (сделать первым)

### 1. Создать токены для ботов
- [ ] Создать бота @ConverterBot через @BotFather
- [ ] Создать бота @CompressorBot через @BotFather
- [ ] Добавить токены в .env:
  - `CONVERTER_BOT_TOKEN=...`
  - `COMPRESSOR_BOT_TOKEN=...`

### 2. Протестировать Converter Bot
- [ ] Запустить `python -m services.bot_converter`
- [ ] Запустить `python -m services.worker_converter`
- [ ] Тесты:
  - [ ] Отправить JPG → конвертировать в PNG
  - [ ] Отправить HEIC (iPhone фото) → JPG
  - [ ] Отправить DOCX → PDF
  - [ ] Отправить голосовое → MP3
  - [ ] Отправить видео → GIF
  - [ ] Отправить видео → Extract Audio (MP3)
- [ ] Проверить, что файлы удаляются после отправки

### 3. Протестировать Compressor Bot
- [ ] Запустить `python -m services.bot_compressor`
- [ ] Запустить `python -m services.worker_compressor`
- [ ] Тесты:
  - [ ] Видео Light (-30%) - CRF 23
  - [ ] Видео Medium (-50%) - CRF 26, downscale to 1080p
  - [ ] Видео Hard (-80%) - CRF 30, downscale to 720p
  - [ ] Фото Light/Medium/Hard
  - [ ] PDF Light/Medium/Hard
- [ ] Проверить Smart Check: если сжатый > оригинала → вернуть оригинал

---

## 🟡 СРЕДНИЙ ПРИОРИТЕТ

### 6. Alembic миграции
- [ ] `alembic init alembic`
- [ ] Создать initial migration
- [ ] Убрать `drop_all/create_all` из кода

### 7. Broadcast Worker в production
- [ ] Запустить воркер как отдельный процесс
- [ ] Проверить throttling 25 msg/sec
- [ ] Проверить is_blocked при TelegramForbiddenError

---

## 🟢 НИЗКИЙ ПРИОРИТЕТ (на будущее)

### 8. Cookies для Instagram/Twitter
- [ ] Создать папку `cookies/`
- [ ] Экспортировать cookies из браузера
- [ ] Настроить ротацию cookies

### 9. Proxy для TikTok
- [ ] Настроить proxy pool
- [ ] Добавить `PROXY_URL` в .env

### 10. Мониторинг
- [ ] Prometheus metrics
- [ ] Grafana dashboards
- [ ] Sentry error tracking

### 11. CI/CD
- [ ] GitHub Actions для тестов
- [ ] Auto-deploy при push в main

---

## 📝 Заметки

### Структура очередей Redis
```
downloads_queue     - задачи скачивания (Downloader)
images_queue        - конвертация изображений (приоритет высокий)
docs_queue          - конвертация документов (приоритет средний)
media_queue         - конвертация audio/video (приоритет низкий)
compress_queue      - задачи сжатия (Compressor)
tg_scraper_tasks    - парсинг Telegram каналов
tg_validation_queue - валидация каналов
tg_archive_queue    - архивация каналов
```

### Rate Limits
- Юзер: 10 запросов в минуту
- Очередь: max 200 задач (backpressure)
- Broadcast: 25 msg/sec на токен

### Уровни сжатия
| Уровень | Video CRF | Video Res | Image Quality | PDF |
|---------|-----------|-----------|---------------|-----|
| Light   | 23        | Original  | 85%           | /printer (300dpi) |
| Medium  | 26        | 1080p     | 70%           | /ebook (150dpi) |
| Hard    | 30        | 720p      | 50%           | /screen (72dpi) |

---

## ✅ Уже сделано

- [x] Backend Core API (FastAPI)
- [x] Модели БД (User, Task, ActivityLog, AdConfig, Broadcast)
- [x] Bot #1 Downloader (полностью)
- [x] Rate Limiter + Queue Monitor
- [x] Footer Ads система
- [x] Broadcast API и Worker
- [x] Converter Bot handlers + worker (код готов)
- [x] Compressor Bot handlers + worker (код готов)
- [x] Dockerfiles для всех сервисов
- [x] Health endpoints
- [x] Pytest тесты (базовые)

