

📄 ТЕХНИЧЕСКОЕ ЗАДАНИЕ (ТЗ) — ЭТАП Б
Модуль: Бот №2 "Pocket Office" (Converter) + Celery Workers
Сложность: Высокая (CPU Intensive)
Архитектура: Producer-Consumer (Бот ставит задачи — Воркеры выполняют)

1. АРХИТЕКТУРА СЕРВИСОВ (DOCKER)
Нам нужно добавить в docker-compose два новых элемента. Бот и Воркер должны быть разными контейнерами, чтобы падение LibreOffice не убивало интерфейс бота.
1.1. Service: bot-converter (Interface)
Задача: Принять файл, определить формат, показать кнопки, отправить задачу в Redis.
Стек: Python, Aiogram 3.
Volume: Доступ к папке Local Bot API (RO).
1.2. Service: worker-converter (Heavy Lifter)
Задача: Взять задачу из Redis, запустить FFmpeg/LibreOffice, сохранить результат, пнуть Бота "Отправляй".
Стек: Python, Celery.
Окружение (Dockerfile):
ffmpeg (для аудио/видео).
libreoffice-headless + java (для документов).
poppler-utils (для работы с PDF).
Python libs: Pillow, pillow-heif (для iPhone фото), pydub.
Volume: Доступ к папке Local Bot API (RO) + Temp Folder (RW) для сохранения готовых файлов.

2. ЛОГИКА КОНВЕРТАЦИИ (МАТРИЦА ФОРМАТОВ)
Бот должен быть "умным". Если ему кидают голосовое, он не должен предлагать конвертировать его в PDF.
Сценарий 1: Изображения (Images)
Вход: JPG, PNG, WEBP, HEIC (iPhone).
Меню кнопок: to PNG, to JPG, to PDF, to WEBP, to ICO.
Инструмент: Библиотека Pillow + pillow-heif.
Очередь: images_queue (Быстрая, высокий приоритет).
Сценарий 2: Документы (Docs)
Вход: DOCX, XLSX, TXT, PPTX.
Меню кнопок: to PDF.
Инструмент: LibreOffice (команда soffice --headless --convert-to pdf).
Очередь: docs_queue (Средняя скорость).
Сценарий 3: Аудио/Видео (Media)
Вход: OGG (Голосовые), MP3, WAV, MP4, MOV.
Меню кнопок:
Если Аудио: to MP3 (для голосовых), to WAV.
Если Видео: Extract Audio (MP3), to GIF, to MP4 (если это MOV/MKV).
Инструмент: FFmpeg.
Очередь: media_queue (Медленная, может занимать минуты).

3. ПОЛЬЗОВАТЕЛЬСКИЙ ПУТЬ (UX & QUEUES)
Здесь мы решаем проблему "зависания".
User: Кидает файл contract.docx.
Bot: Определяет MIME-type. Шлет клавиатуру: [ Конвертировать в PDF 📄 ].
User: Жмет кнопку.
Bot:
Шлет сообщение: "⏳ Файл добавлен в очередь. Перед вами: 2 задачи."
Создает задачу в Celery: convert_task.delay(chat_id, file_path, target_format).
Worker:
Подхватывает задачу.
Выполняет конвертацию в /tmp/converted/.
ВАЖНО: Если ошибка (битый файл) -> шлет статус FAILED.
Bot (через Webhook от воркера или polling):
Удаляет сообщение "В очередь...".
Шлет готовый документ с подписью (Footer Ad).
Шлет запрос в Core API: /internal/stats/event (Action: convert_doc).

4. БЕЗОПАСНОСТЬ И ЧИСТКА (GARBAGE COLLECTION)
Так как у нас локальный сервер, диск не резиновый.
Temp Cleaner: Воркер должен удалять созданный им файл (result.pdf) сразу после успешной отправки пользователю.
Input Cleaner: Входящие файлы в Local Bot API хранятся по правилам самого сервера (настраиваем TTL сервера на 1-2 часа).
Quotas: Запрещаем загружать файлы > 100 МБ для конвертации (конвертировать 2ГБ видео — это смерть для CPU). Для скачивания лимит 2ГБ, для конвертации — строже.

5. ИНТЕГРАЦИЯ С CORE API (ИЗ ЭТАПА А)
При старте (/start) бот обязан:
Отправить запрос POST /internal/users/sync с параметром bot_source="converter".
Это позволит нам в админке видеть: "Ага, этот юзер пришел через Конвертер, а потом начал качать видео".

🚀 ИНСТРУКЦИЯ ДЛЯ CURSOR (ЭТАП Б)
Скопируй это разработчику:
ROLE: Python Backend Developer (Celery + Aiogram + FFmpeg).
TASK: Implement Stage B: The Converter Bot ecosystem.
1. DOCKER ENVIRONMENT UPDATE:
Update docker-compose.yml. Add:
bot-converter: Similar structure to downloader but focused on file handling.
worker-converter: Based on python:3.11-slim but MUST install system dependencies: ffmpeg, libreoffice, ghostscript, libmagickwand-dev.
Ensure both share a volume ./temp_data for processing files.
2. CELERY WORKER LOGIC (worker/tasks.py):
Create generic task process_conversion(file_path, target_format, user_id).
Implement wrapper classes for:
FFmpegHandler (using ffmpeg-python).
LibreOfficeHandler (subprocess call to soffice).
ImageHandler (Pillow + pillow_heif).
CRITICAL: Ensure generated files are deleted after sending back to Telegram.
3. BOT LOGIC (bot-converter/handlers.py):
Middleware: Sync user with Core API on /start.
File Handler: Detect file extension/MIME type.
Keyboards: Dynamic Inline Keyboard based on file type (e.g., if .ogg -> show "To MP3").
Queue Feedback: Send a "Processing..." message immediately upon clicking.
4. CONSTRAINTS:
Use Redis as Celery Broker.
Max file size for conversion: 200MB (Check message.document.file_size before accepting).
Add Footer text to all captions (placeholder for ads).


⚙️ ЭТАП Б: КОНВЕРТЕР (С ТЕСТАМИ)
(Логика та же, добавляем проверку тяжелых задач)
🧪 QA & TESTING STRATEGY (ЭТАП Б)
Поскольку тут воркеры, тесты сложнее.
Worker Mock Test:
Unit-тест для функции конвертации: подаем на вход реальный файл (например, маленький test.docx), запускаем функцию convert_to_pdf локально (без Celery) и проверяем, что на выходе появился .pdf и он не пустой (size > 0).
Integration Test (Redis):
Скрипт, который кидает задачу в Redis и проверяет, что воркер её подхватил (статус задачи меняется с PENDING на SUCCESS).
File Cleanup Test:
Проверка, что после выполнения задачи папка /temp пуста.

НА ТЕСТАХ ВАЖНО ОТКРЫВАТЬ ФАЙЛЫ - СМОТРЕТЬ НА НИХ ЧТО ВСЕ ЧЕТКО КАК НАДО ПО ТЗ и нет ошибок




📄 ТЕХНИЧЕСКОЕ ЗАДАНИЕ (ТЗ) — ЭТАП В
Модуль: Бот №3 "Media Compressor" + Optimization Algorithms Сложность: Средняя (Настройка параметров FFmpeg) Цель: Сжимать файлы (Видео, Фото, PDF) на 30-80% веса.
1. АРХИТЕКТУРА
Добавляем в экосистему:
Service: bot-compressor (Aiogram 3).
Worker: Можно использовать тот же контейнер worker-converter (так как инструменты те же: ffmpeg, ghostscript), просто добавить новые Таски (Tasks) в код. DRY принцип!
2. АЛГОРИТМЫ СЖАТИЯ (SMART COMPRESSION)
Воркер должен иметь функцию process_compression(file_path, level). Уровни сжатия (Levels):
A. Видео (FFmpeg)
Light (Легкое): CRF 23, Preset medium. Сохраняет разрешение. Уменьшение веса ~20-30%.
Medium (Баланс): CRF 26, Preset faster. Если видео 4K -> даунискейл до 1080p. Уменьшение ~50%.
Hard (Максимальное): CRF 30, Preset veryfast. Даунискейл до 720p. Битрейт аудио 64k. Уменьшение ~70-80%.
B. PDF (Ghostscript)
Light: Параметр /printer (300 dpi).
Medium: Параметр /ebook (150 dpi). Самый ходовой.
Hard: Параметр /screen (72 dpi). Только для чтения на экране, печать будет мыльной.
C. Фото (Pillow/MozJPEG)
Logic: Ресайз (если ширина > 2500px -> 2048px). Качество JPEG 85% (Light), 70% (Medium), 50% (Hard).
3. ПОЛЬЗОВАТЕЛЬСКИЙ СЦЕНАРИЙ
Юзер кидает видео (500 МБ).
Бот спрашивает: [ 📉 Немного (-30%) ] [ ⚖️ Средне (-50%) ] [ 🧱 Сильно (-80%) ].
Юзер выбирает. Бот ставит задачу в очередь compress_queue.
Воркер сжимает -> Проверяет результат -> Если новый файл больше старого (бывает такое!), отправляет оригинал и пишет "Сжать не удалось, файл уже оптимизирован".
4. МОНЕТИЗАЦИЯ (FOOTER ADS)
Во все три бота (Downloader, Converter, Compressor) внедряем Middleware:
Перед отправкой файла (send_document / send_video), бот лезет в конфиг (или Redis).
Берет случайный рекламный текст.
Добавляет его в caption.
Пример: "Сжато ботом @CompressBot. 🔥 Скидки на кроссовки тут: t.me/shop..."
5. 🧪 QA & TESTING STRATEGY (ЭТАП В)
Compression Efficiency Test:
Авто-тест берет эталонное видео (10 МБ).
Прогоняет через режимы Light/Medium/Hard.
assert result_size < original_size (Проверяем, что сжатие реально работает).
Timeout Test:
Проверка, что если FFmpeg завис (более 300 сек), воркер убивает процесс и кидает ошибку, а не висит вечно.
Bad File Test:
Скормить текстовый файл под видом видео. Воркер должен вернуть корректную ошибку "Invalid format", а не упасть с эксепшеном.

