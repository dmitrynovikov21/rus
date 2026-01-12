PROJECT: TG SOCIAL DOWNLOADER (Microservices)
1. Архитектурный Обзор (High-Level Design)
Система строится по паттерну Asynchronous Worker Queue. Бот не выполняет работу сам, он лишь регистрирует намерение пользователя. Тяжелую работу выполняют изолированные воркеры.
Компоненты системы
Bot Service (Interface): Принимает сообщения, валидирует URL, ставит задачи в Redis, отдает статус пользователю.
Worker Service (Engine): Слушает Redis, запускает процесс скачивания (yt-dlp), взаимодействует с ФС, отправляет файл в Telegram.
Telegram Bot API (Local): Локальный инстанс сервера Telegram для обхода лимита в 50MB на отправку и ускорения I/O операций.
Database (PostgreSQL): Хранение профилей пользователей и истории операций.
Broker (Redis): Очередь задач и временный кэш состояний.
Технологический стек
Language: Python 3.11+.
Web/Bot Framework: Aiogram 3.x (Webhook mode).
Queue/Task Manager: TaskIQ (предпочтительно для полной асинхронности) или Celery (Redis backend).
Core Lib: yt-dlp (версия fixed release или latest git).
Media Processing: FFmpeg (binary).
DB ORM: SQLAlchemy (Async).
Deploy: Docker Compose (раздельные контейнеры для бота, воркера, БД, редиса и локального API).

2. Проектирование Базы Данных (Database Schema)
Используем PostgreSQL. Требуется строгая нормализация.
Таблица users (Пользователи)
id: BIGINT (Primary Key).
telegram_id: BIGINT (Unique, Index). Критично для поиска.
username: VARCHAR(32) (Nullable).
full_name: VARCHAR(255).
created_at: TIMESTAMPTZ (Default: Now).
is_active: BOOLEAN (Default: True). Для рассылок.
language_code: VARCHAR(10).
Таблица download_tasks (История и Аналитика)
id: UUID (Primary Key).
user_id: BIGINT (Foreign Key -> users.id).
source_url: TEXT (Исходная ссылка).
platform: VARCHAR(20) (Enum: 'youtube', 'tiktok', 'instagram', 'other').
status: VARCHAR(20) (Enum: 'queued', 'processing', 'uploading', 'completed', 'failed').
file_size_bytes: BIGINT (Nullable). Для аналитики трафика.
error_message: TEXT (Nullable). Для дебага.
created_at: TIMESTAMPTZ.
completed_at: TIMESTAMPTZ (Nullable).
processing_time: FLOAT (Generated: completed_at - created_at). Метрика производительности.

3. Модуль 1: Bot Service (Interface Layer)
Задача: Максимально быстрый ответ (Latency < 200ms). Никаких блокирующих операций.
3.1. Middleware
UserRegistrationMiddleware: Перед каждым апдейтом проверяет наличие user_id в локальном кэше (LRU cache). Если нет — лезет в БД, если нет в БД — создает юзера. Цель: минимизировать SELECT запросы к базе.
3.2. Logic Flow (Обработчик сообщений)
Input: Текстовое сообщение.
Validation:
Regex проверка на URL.
Domain Whitelist: instagram.com, tiktok.com, youtube.com, youtu.be.
Если не URL: ignore или reply("Send link").
Task Creation:
Генерация task_id (UUID4).
INSERT INTO download_tasks (status='queued').
Async Push to Redis: Отправка сообщения в очередь downloads_queue. Пейлоад: {"task_id": "...", "url": "...", "chat_id": 123}.
User Feedback:
Отправка сообщения: "⏳ Задача в очереди...".
Сохранение message_id этого сообщения в Redis (ключ task_msg:{task_id}), чтобы воркер мог его редактировать.

4. Модуль 2: Worker Service (Processing Engine)
Задача: Надежное скачивание и работа с файловой системой.
4.1. Конфигурация yt-dlp (Strict Mode)
Воркер должен инициализировать класс загрузчика со следующими параметрами.
Python
YDLP_OPTS = {
    'format': 'bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best', # Принудительный MP4
    'outtmpl': '/tmp/downloads/%(id)s.%(ext)s', # Строгая изоляция путей
    'noplaylist': True,
    'max_filesize': 1950 * 1024 * 1024, # 1.95 GB Hard Limit
    'quiet': True,
    'no_warnings': True,
    'geo_bypass': True,
    # User-Agent rotation (использовать библиотеку fake-useragent при инициализации)
    'user_agent': '<RANDOM_AGENT>',
    # Cookie path is vital for Instagram
    'cookiefile': '/etc/secrets/cookies.txt', 
    'concurrent_fragment_downloads': 5, # Ускорение для HLS потоков
}


4.2. Алгоритм исполнения задачи (Worker Flow)
Fetch: Взять задачу из Redis.
Update Status: В БД статус -> processing. Редактировать сообщение юзера в ТГ -> "🚀 Скачиваю...".
Download Execution:
Обернуть вызов yt_dlp.YoutubeDL(opts).download([url]) в try/except.
Critical: Использовать DownloadError перехват.
Парсинг специфичных ошибок:
"Sign in to confirm your age" -> Ошибка куков (Log level: ERROR).
"Video unavailable" -> Ошибка контента (Log level: INFO).
Post-Processing Check:
Найти скачанный файл (он может иметь расширение .mkv, если merge не сработал, проверить директорию /tmp/downloads/ по ID).
Проверить размер (os.path.getsize). Если > 2GB -> Risk Exception.
Upload to Telegram:
Важно: Использовать Local Bot API URL для отправки.
Метод send_video с параметром supports_streaming=True.
Таймаут на чтение: 300 секунд (для больших файлов).
Cleanup (Garbage Collection):
Блок finally: os.remove(file_path).
Файл должен быть удален даже при падении скрипта.
Final Status:
В БД -> completed.
В ТГ -> Удалить служебное сообщение "Скачиваю...", оставить только видео.

5. Инфраструктура и Docker (Deployment Specs)
Для реализации микросервисной архитектуры требуется docker-compose.yml.
Services Definition
db: postgres:15-alpine. Volume: pg_data.
redis: redis:7-alpine. Persistence: AOF enabled.
telegram-bot-api:
Image: aiogram/telegram-bot-api:latest.
Environment: TELEGRAM_API_ID, TELEGRAM_API_HASH.
Volumes: ./telegram-bot-api-data:/var/lib/telegram-bot-api.
bot-service:
Build: ./services/bot.
Env: BOT_TOKEN, DB_URL, REDIS_URL, TELEGRAM_API_URL=http://telegram-bot-api:8081.
worker-service:
Build: ./services/worker.
Volumes:
./cookies:/etc/secrets: Монтирование файла куков для Инстаграма.
./telegram-bot-api-data:/var/lib/telegram-bot-api: КРИТИЧНО! Воркер должен иметь доступ к папке локального сервера Телеграм, чтобы перемещать файлы (zero-copy), а не отправлять их по HTTP. Это снизит нагрузку на CPU в 10 раз.
Требования к Dockerfile воркера
Base image: python:3.11-slim.
System dependencies: ffmpeg, curl.
COPY requirements.txt . && pip install ...

6. Обработка ошибок (Error Matrix)
Разработчик должен реализовать маппинг исключений Python в человекочитаемые ответы.
Тип ошибки (Exception)
Причина
Действие в БД
Ответ пользователю
yt_dlp.utils.DownloadError (404/403)
Видео удалено/Приватно
failed
"Видео недоступно или закрыто настройками приватности."
yt_dlp.utils.DownloadError (429)
Бан по IP
failed
"Сервис перегружен. Повторите через 5 минут." + Alert to Admin.
FileSizeError (>2GB)
Лимит Телеграм
failed
"Файл слишком большой (>2GB). Телеграм не примет."
IOError / DiskFull
Кончилось место
failed
"Внутренняя ошибка сервера." + Critical Alert.
TimeoutError
Медленная сеть
failed
"Не удалось скачать видео вовремя."


7. Чек-лист для реализации (Acceptance Criteria)
Разработчик сдает задачу, если:
[ ] Бот не виснет при одновременной отправке 50 ссылок (очередь работает).
[ ] Видео скачивается с Инстаграма, ТикТока и Ютуба.
[ ] Временные файлы удаляются из папки /tmp сразу после отправки.
[ ] В БД пишутся логи по каждой задаче.
[ ] Исползуется Local Bot API (проверить по логам, что отправка идет через локальный URL).
[ ] При падении воркера (kill container) задача переходит в статус failed или ретраится (настроить retry_on_error в TaskIQ).
Это ТЗ полностью покрывает жизненный цикл бота. Можно отдавать в разработку.

