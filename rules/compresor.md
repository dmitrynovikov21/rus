MASTER SPEC: MEDIA COMPRESSOR SERVICE
1. Архитектура и Цели
Цель: Сервис для сжатия медиафайлов (Видео, Фото, PDF) с сохранением приемлемого качества.
Ограничения:
Максимальный размер файла: 1.95 GB (Хард-лимит Local Bot API).
Обработка: CPU-bound (используем только процессорные мощности).
Технологический стек
Language: Python 3.11+.
Queue: TaskIQ (Redis).
Video Engine: FFmpeg (binary) + ffmpeg-python (wrapper).
PDF Engine: Ghostscript (binary).
Image Engine: Pillow.

2. Infrastructure & Docker (DevOps Layer)
Воркер потребляет много ресурсов. Конфигурация контейнера критична.
2.1. Dockerfile (Worker)
Dockerfile
FROM python:3.11-slim-bookworm

# Установка кодеков и утилит
# ffmpeg - для видео/аудио
# ghostscript - для PDF
# libmagic1 - для валидации типов файлов
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    ghostscript \
    libmagic1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Создаем пользователя (security best practice)
RUN useradd -m botuser
# Создаем папки для монтирования Local API (важно для прав доступа)
RUN mkdir -p /var/lib/telegram-bot-api && chown -R botuser:botuser /var/lib/telegram-bot-api

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
USER botuser

CMD ["python", "-m", "services.compressor.worker"]


2.2. Volume Mapping (Critical for Local API)
В docker-compose.yml папка данных локального сервера должна быть смонтирована в воркер по тому же пути.
Local Bot API container: /var/lib/telegram-bot-api:/var/lib/telegram-bot-api
Compressor Worker container: /var/lib/telegram-bot-api:/var/lib/telegram-bot-api

3. Модуль 1: Bot Interface (Router)
Задача: Отфильтровать файлы, которые мы физически не можем обработать, и дать меню выбора.
3.1. Валидация (Input Gate)
Проверка размера:
if file.file_size > 1.95 * 1024**3: (1.95 GB) -> ОТКАЗ.
Ответ: "Файл слишком большой (>1.95 GB). Телеграм не позволит его обработать."
if file.file_size < 100 * 1024: (100 KB) -> ОТКАЗ.
Ответ: "Файл слишком маленький, сжимать некуда."
Проверка типа:
Принимаем: Video, Document (только mime application/pdf), Photo.
3.2. Меню выбора (Compression Level)
Если файл прошел валидацию, отправляем клавиатуру:
Для Видео/PDF:
🟢 Light (Легкое сжатие, удаление метаданных).
🟡 Medium (Баланс качества и веса).
🔴 Hard (Максимальное сжатие, потеря качества).
Для Фото:
Сжимаем автоматически (режим Medium) без лишних вопросов.

4. Модуль 2: Worker Engine (Algorithms)
Реализация класса CompressorService.
4.1. Video Strategy (FFmpeg)
Важно: Использовать флаг -noautorotate нельзя, видео должно поворачиваться согласно метаданным iPhone.
Матрица настроек (Config):
Режим
Video Flags
Audio Flags
Описание
LIGHT
-c:v libx264 -crf 23 -preset veryfast -map_metadata -1
-c:a copy
Звук не трогаем. Видео чистим и слегка жмем.
MEDIUM
-c:v libx264 -crf 28 -preset veryfast -map_metadata -1
-c:a aac -b:a 128k -ac 2
Звук в AAC стерео. Битрейт видео понижен.
HARD
-c:v libx264 -crf 36 -preset superfast -vf "scale='min(720,iw)':-2"
-c:a aac -b:a 64k -ac 1
Ресайз до 720p. Звук моно.


Примечание: Если CRF (качество) вызывает вопросы, можно использовать -b:v (битрейт), но CRF надежнее для разного контента.
4.2. PDF Strategy (Ghostscript)
Запускаем через subprocess.
Команда: gs -sDEVICE=pdfwrite -dCompatibilityLevel=1.4 -dPDFSETTINGS={setting} -dNOPAUSE -dQUIET -dBATCH -sOutputFile={output} {input}
Settings:
Light: /prepress
Medium: /ebook
Hard: /screen
4.3. Image Strategy (Pillow)
Формат: JPG сохраняем как JPG, PNG как PNG.
Метод: image.save(output_path, quality=80, optimize=True).
EXIF: Удаляем image.info.pop('exif', None) перед сохранением.

5. Logic & Safety (Business Rules)
5.1. Smart Size Check
После сжатия воркер обязан проверить размер результата:
Python
if os.path.getsize(output) >= os.path.getsize(input):
    # Сжатие не удалось (файл был уже сжат)
    return send_original_file()
else:
    return send_compressed_file()


5.2. Concurrency (Semaphore)
FFmpeg сжирает CPU. Если запустить 10 процессов на 4-ядерном сервере, сервер зависнет.
Решение: Использовать asyncio.Semaphore(value=N_CORES - 1).
Воркер берет задачу, только если есть свободный слот в семафоре.
5.3. Timeouts
Видео > 500 МБ может жаться 15-20 минут.
Установить execution_timeout в TaskIQ на 1800 секунд (30 минут).
В коде запуска subprocess ставить таймаут на процесс.

6. Integration: Local Bot API (Zero-Copy)
Это самый важный пункт для производительности.
Input: Получаем файл. Метод bot.get_file(file_id).
Результат file_path будет указывать на путь внутри контейнера API.
Так как папки смонтированы, воркер читает файл напрямую по этому пути (добавив префикс корня, если нужно). Не скачиваем через HTTP!
Output: Отправляем файл.
Используем FSInputFile(path_to_result).
Local Bot API сам подхватит файл с диска.
Cleanup:
После отправки — удалить сжатый файл.
Оригинальный файл удалится сам (политика Local Bot API) или мы его не трогаем, так как он в папке API.

7. Python Dependencies (requirements.txt)
Plaintext
aiogram>=3.10.0
taskiq>=0.11.0
taskiq-redis>=0.5.0
redis>=5.0.1
ffmpeg-python>=0.2.0
Pillow>=10.2.0
structlog>=23.2.0
pydantic-settings>=2.1.0



Дмитрий, это финальная сборка для Бота №3.
Она учитывает твое требование про локальный сервер, про "без воды" и про правильную обработку ошибок. Можно отдавать в работу.

