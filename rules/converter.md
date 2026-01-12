PRODUCTION SPEC: FILE CONVERTER SERVICE (Microservice)
1. Концепция и Стек
Сервис работает асинхронно. Бот (Interface) только принимает файл и настройки. Воркер (Engine) запускает тяжелые процессы в изолированной среде.
Технологический стек:
Language: Python 3.11+.
Office Engine: LibreOffice (режим --headless — без графического интерфейса). Единственный надежный способ конвертировать MS Office в PDF на Linux.
Image Engine: Pillow (PIL) + pillow-heif (для поддержки фото с iPhone).
PDF Engine: pdf2image (poppler) + img2pdf.
Security: python-magic (детект реального типа файла по байтам).
Concurrency: asyncio.subprocess с жесткими таймаутами.

2. Docker и Окружение (Infrastructure)
В отличие от других ботов, здесь критичен Dockerfile. Если не установить шрифты, документы пользователей поедут (вместо Times New Roman будут кракозябры или дефолтный шрифт Linux).
Требования к Dockerfile Воркера:
Base Image: python:3.11-slim-bookworm (Debian 12).
System Packages:
libreoffice-writer, libreoffice-calc, libreoffice-impress.
default-jre (Java нужна для некоторых плагинов Libre).
poppler-utils (для работы с PDF).
ffmpeg (для аудио).
libmagic1 (для безопасности).
Fonts (КРИТИЧНО):
Обязательно установить ttf-mscorefonts-installer (шрифты Microsoft).
Скопировать кастомные шрифты (если есть) в /usr/share/fonts.
Выполнить fc-cache -f -v при сборке.

3. Модуль 1: Bot Interface (Логика выбора)
Бот должен быть "умным". Он не должен предлагать конвертировать MP3 в PDF.
3.1. Router & Validation Logic
Входящее событие: Файл (Document) или Фото (Photo).
Шаг 1: Pre-Validation (MIME Sniffing).
Не верим расширению .docx. Смотрим поле mime_type от Telegram.
Blacklist: Если mime-type похож на исполняемый файл (application/x-dosexec, application/x-sh) — Silent Drop (игнор) или сообщение об ошибке.
Шаг 2: Генерация меню (Inline Keyboard).
Группа "OFFICE" (.doc, .docx, .xls, .xlsx, .ppt, .pptx, .txt, .rtf):
Кнопка: 📄 В PDF
Группа "IMAGE" (.jpg, .png, .webp, .heic):
Кнопка: 📑 В PDF (Собрать в документ).
Кнопка: 🖼 В JPG (Например, если исходник HEIC/WEBP).
Кнопка: 🖼 В PNG (Для сохранения прозрачности).
Группа "PDF" (.pdf):
Кнопка: 🖼 В Картинки (JPG) (Каждая страница — отдельное фото).
Примечание: Обратная конвертация PDF -> Word работает плохо (теряется верстка), на старте не реализуем, чтобы не получать жалобы.
Группа "AUDIO" (.ogg, .wav, .m4a):
Кнопка: 🎵 В MP3 (Самый частый кейс — голосовое в файл).
Шаг 3: Task Creation.
Формируем payload в Redis:
JSON
{
  "task_id": "uuid4",
  "user_id": 12345,
  "file_id": "tg_file_id_...",
  "file_name": "contract.docx",
  "conversion_type": "office_to_pdf" // или "img_to_jpg", "pdf_to_img"
}





4. Модуль 2: Worker Engine (Движок)
Самая сложная часть. Здесь обрабатываются файлы.
4.1. The Sandbox (Изоляция)
Каждая задача выполняется в уникальной директории.
workspace = Path(f"/tmp/converter_tasks/{task_id}")
input/ — сюда качаем исходник.
output/ — сюда кладем результат.
4.2. Security Layer (Magic Bytes Check)
Сразу после скачивания файла (перед конвертацией):
Прочитать первые 2KB файла.
Использовать python-magic.
Если детектится PE32 executable (Windows EXE) — Panic Mode:
Удалить файл немедленно.
Пометить задачу FAILED (Security Risk).
Забанить юзера (опционально).
4.3. Стратегии конвертации (Implementation Details)
Стратегия A: LibreOffice (Docs -> PDF)
Команда запуска:
Bash
soffice --headless --nologo --no-restore --convert-to pdf --outdir /tmp/.../output /tmp/.../input/file.docx




Concurrency Control (Важно): LibreOffice жрет много RAM. Нельзя запускать больше 3-5 процессов одновременно на стандартном сервере. Использовать asyncio.Semaphore(5) в воркере.
Timeout Guard: Обернуть процесс в тайм-аут 45 секунд. Если завис — process.kill(). LibreOffice часто зависает на битых файлах.
Стратегия B: Images (Pillow)
HEIC Support: Обязательно подключить pillow-heif.register_heif_opener(), иначе фотки с Айфона не откроются.
RGBA to RGB: Если конвертируем PNG (с прозрачностью) в JPG, нужно заменить прозрачный фон на белый (255, 255, 255), иначе Pillow упадет с ошибкой.
Стратегия C: PDF to Images
Использовать pdf2image.convert_from_path.
Ограничение: Если в PDF > 10 страниц, конвертировать только первые 10 (или архивировать в ZIP). Иначе мы заспамим юзера 100 картинками и получим бан от Телеграма за флуд.
4.4. Обработка ошибок (Error Handling)
Воркер должен различать типы ошибок для юзера:
Симптом
Причина
Сообщение Юзеру
subprocess.TimeoutExpired
LibreOffice висел > 45 сек
"Файл слишком сложный или поврежден. Не удалось обработать."
Command return code != 0
Внутренняя ошибка Libre
"Ошибка структуры документа. Попробуйте пересохранить его."
Bad Magic Byte
Подмена расширения
"Формат файла не соответствует расширению."
PasswordProtected
PDF с паролем
"Файл защищен паролем. Я не умею взламывать пароли 🔒"


5. Работа с файлами и Cleanup (Жизненный цикл)
Download: Используем bot.download(file_id, destination=input_path).
Process: Генерируем файл в output_path.
Validate Output: Проверяем os.path.getsize(output_file) > 0. Иногда LibreOffice создает пустой PDF при ошибке.
Upload: Отправляем через Local Bot API.
CLEANUP (Критично):
Использовать конструкцию try...finally.
В finally: shutil.rmtree(workspace).
Удаляем ВСЮ папку задачи, независимо от того, был успех или ошибка. Иначе сервер переполнится за час.

6. Acceptance Criteria (Как проверить работу)
Разработчик (или AI) сдает бота, если проходят эти кейсы:
[ ] Кейс "Русский бухгалтер": Загружаем .docx с таблицами и кириллицей. На выходе PDF, где текст читается, таблицы не уехали.
[ ] Кейс "iPhone User": Загружаем .heic файл. На выходе получаем JPG.
[ ] Кейс "Хакер": Берем calc.exe, переименовываем в test.docx, кидаем боту. Бот должен отклонить задачу (не пытаться открыть его в LibreOffice).
[ ] Кейс "Битое говно": Кидаем текстовый файл, в котором просто мусор, но расширение .docx. Бот не должен зависнуть, должен отдать ошибку за <10 сек.

ADDENDUM: CONVERTER "DEV KIT"
1. Строгий requirements.txt (Чтобы не было конфликтов)
Прикажи использовать именно эти библиотеки.
Plaintext
aiogram>=3.10.0          # Последний бот фреймворк
sqlalchemy>=2.0.23       # Работа с БД
asyncpg>=0.29.0          # Драйвер Postgres
redis>=5.0.1             # Коннектор к Redis
taskiq>=0.11.0           # Менеджер очередей (или celery)
taskiq-redis>=0.5.0
pydantic>=2.5.0          # Валидация данных
pydantic-settings>=2.1.0

# --- Converter Core ---
pillow>=10.1.0           # Работа с картинками
pillow-heif>=0.13.0      # !ВАЖНО: Поддержка HEIC (iPhone)
pdf2image>=1.16.3        # PDF -> Image
img2pdf>=0.5.1           # Image -> PDF
python-magic>=0.4.27     # Определение реального типа файла
structlog>=23.2.0        # Правильные JSON логи


2. Эталонный Dockerfile для Конвертера
AI часто пишет Dockerfile неправильно, забывая шрифты. Из-за этого документы выходят кривыми.
Прикажи ему использовать эту структуру:
Dockerfile
# Используем slim версию для меньшего веса, но bookworm (Debian 12) для свежих пакетов
FROM python:3.11-slim-bookworm

WORKDIR /app

# 1. УСТАНОВКА СИСТЕМНЫХ ПАКЕТОВ (CRITICAL LAYER)
# libreoffice-java-common - нужен для некоторых форматов
# ttf-mscorefonts-installer - шрифты Microsoft (Times, Arial)
# ffmpeg - для аудио
# ghostscript - для сжатия PDF
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libreoffice-core \
    libreoffice-writer \
    libreoffice-calc \
    libreoffice-impress \
    libreoffice-java-common \
    default-jre-headless \
    ffmpeg \
    poppler-utils \
    ghostscript \
    libmagic1 \
    curl \
    fontconfig \
    && curl -sS http://http.us.debian.org/debian/pool/contrib/m/msttcorefonts/ttf-mscorefonts-installer_3.8.1_all.deb -o ms-fonts.deb \
    && dpkg -i ms-fonts.deb || true \
    && apt-get -f install -y \
    && rm -rf /var/lib/apt/lists/* ms-fonts.deb

# 2. Python зависимости
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 3. Код
COPY . .

# 4. Создаем пользователя (не запускать под root!)
RUN useradd -m botuser && chown -R botuser:botuser /app
USER botuser

CMD ["python", "-m", "services.converter.worker"]


3. Структура сообщения в Redis (Task Payload)
Чтобы бот и воркер говорили на одном языке, определи Pydantic-модель.
Python
from enum import Enum
from pydantic import BaseModel
import uuid

class ConversionTarget(str, Enum):
    TO_PDF = "pdf"
    TO_JPG = "jpg"
    TO_PNG = "png"
    TO_MP3 = "mp3"

class ConverterTask(BaseModel):
    task_id: uuid.UUID
    user_id: int
    chat_id: int          # Куда отправлять результат
    file_id: str          # ID файла в Телеграм
    file_name: str        # Оригинальное имя
    target_format: ConversionTarget
    
    # Метаданные для аналитики
    source_size: int | None = None




