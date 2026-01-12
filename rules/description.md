PROJECT CONTEXT: TELEGRAM UTILITY BOT FARM (HighLoad Architecture)
1. Общее описание проекта (Project Vision)
Мы разрабатываем экосистему из 3-х утилитных Telegram-ботов с единой базой пользователей и централизованной админ-панелью.
Цель: Обеспечить бесплатными инструментами 200k+ пользователей/мес, собирая их в единую CRM для аналитики и рассылок.
Состав системы:
Social Downloader: Скачивание видео (TikTok, Reels, Shorts) без водяных знаков.
File Converter: Конвертация документов (Office ↔ PDF) и медиа.
Media Compressor: Сжатие видео, фото и PDF для уменьшения веса.
Unified Admin Panel: CRM для сегментации аудитории, аналитики трафика и управления рассылками.

2. Архитектура и Технический Стек (Tech Stack)
Принцип: Microservices in Monorepo. Каждый бот и каждый воркер — это изолированный Docker-контейнер.
Language: Python 3.11+.
Repo Structure: Monorepo.
Web Framework: FastAPI (для Админки и Webhooks).
Bot Framework: Aiogram 3.x (Webhook mode).
Database: PostgreSQL 15 (Async SQLAlchemy).
Broker & Queue: Redis + TaskIQ (или Celery).
Infrastructure: Docker Compose.
Telegram API: Local Telegram Bot API Server (Critical requirement).

3. Глобальные правила разработки (Global Rules)
Local Bot API Integration (Zero-Copy):
Мы используем локальный сервер Telegram для работы с файлами до 2000 MB.
Воркеры и Local API имеют общую смонтированную папку (Volume).
Файлы НЕ скачиваются через HTTP. Воркер читает их напрямую с диска по пути, полученному от bot.get_file().
Async & Concurrency:
Все I/O операции (БД, Сеть) — асинхронные (async/await).
CPU-bound задачи (FFmpeg, LibreOffice) запускаются в отдельных процессах с Semaphore (ограничение кол-ва одновременных задач) и Hard Timeouts.
File Cleanup (Garbage Collection):
Каждая задача создает временную папку /tmp/task_{uuid}.
Блок finally обязан удалять эту папку, независимо от исхода задачи.
Database Strategy:
Таблица users — общая для всех ботов (Unique Index по tg_id).
Таблица tasks — хранит историю всех операций для аналитики.

4. Спецификация Сервисов (Services Breakdown)
Service A: Social Downloader
Задача: Скачивание контента по ссылке.
Engine: yt-dlp (Python wrapper).
Важные настройки:
Cookie-файлы для Instagram (монтируются как secret).
Geo-bypass и User-Agent rotation.
Принудительная конвертация в MP4.
Logic: Скачать во временную папку -> Отправить -> Удалить.
Service B: File Converter
Задача: Конвертация форматов.
Engine:
LibreOffice (--headless) для документов (.docx, .xlsx -> .pdf).
Pillow + pillow-heif для изображений.
pdf2image для PDF -> JPG.
Security: Проверка Magic Bytes перед обработкой (блокировка переименованных .exe).
Stability: Жесткий таймаут на процесс LibreOffice (kill process if > 60s).
Service C: Media Compressor
Задача: Умное сжатие файлов.
Engine: FFmpeg (CPU only), Ghostscript (для PDF).
Modes:
Light: Удаление метаданных, crf 23.
Medium: crf 28, аудио AAC 128k.
Hard: Ресайз до 720p, моно звук.
Logic: Если сжатый файл > исходного, возвращать оригинал.
Service D: Admin Panel (CRM)
Backend: FastAPI.
Frontend: React (React Admin).
Features:
Dashboard: Очереди в реальном времени, нагрузка.
Segments: Фильтрация юзеров (Active, Sleepers, Downloaders Only).
Broadcasts: Рассылка по сегментам через фоновые задачи (с учетом лимитов Телеграм).

5. Схема Базы Данных (Database Schema Preview)
users:
id (PK), tg_id (Unique), username, first_name, created_at, source_bot (откуда пришел), is_active (не заблокировал ли бота).
tasks:
id (UUID), user_id (FK), bot_type (Enum: downloader, converter, compressor), task_type, status (queued, processing, done, failed), file_size, created_at.
broadcasts:
id, admin_id, message, target_segment, sent_count, block_count, status.

6. Docker Structure (Инфраструктура)
YAML
services:
  db: (PostgreSQL)
  redis: (Cache & Broker)
  telegram-bot-api: (Local Server, Volume: ./tg_data:/var/lib/telegram-bot-api)
  
  # Bots (Interfaces)
  bot-downloader: (Aiogram, Producer)
  bot-converter: (Aiogram, Producer)
  bot-compressor: (Aiogram, Producer)
  
  # Workers (Consumers)
  worker-downloader: (yt-dlp, Volume: ./tg_data:/var/lib/telegram-bot-api)
  worker-converter: (LibreOffice, Volume: ./tg_data:/var/lib/telegram-bot-api)
  worker-compressor: (FFmpeg, Volume: ./tg_data:/var/lib/telegram-bot-api)
  
  # Management
  admin-panel: (FastAPI + React build)



