# Инструкция по деплою

## Предварительные требования

1. Docker и Docker Compose установлены
2. Получены:
   - Токен бота от @BotFather
   - API_ID и API_HASH от https://my.telegram.org/apps

## Быстрый старт

### 1. Создайте файл .env

```bash
cp .env.example .env
```

Заполните следующие обязательные переменные:

```env
DOWNLOADER_BOT_TOKEN=1234567890:ABCdefGHIjklMNOpqrsTUVwxyz
TELEGRAM_API_ID=12345678
TELEGRAM_API_HASH=abcdef1234567890abcdef1234567890
```

### 2. (Опционально) Добавьте cookies для Instagram

Если вы хотите скачивать видео с Instagram, создайте файл `cookies/cookies.txt`:

1. Установите расширение "Get cookies.txt" в браузер
2. Войдите в Instagram
3. Экспортируйте cookies в файл `cookies/cookies.txt`

### 3. Запустите сервисы

```bash
docker-compose up -d
```

Проверьте статус:

```bash
docker-compose ps
```

### 4. Проверьте логи

```bash
# Логи бота
docker-compose logs -f bot-downloader

# Логи воркера
docker-compose logs -f worker-downloader
```

## Структура сервисов

- **db** - PostgreSQL база данных
- **redis** - Redis брокер очередей
- **telegram-bot-api** - Локальный Telegram Bot API сервер
- **bot-downloader** - Telegram бот (интерфейс)
- **worker-downloader** - Воркер для скачивания (движок)

## Мониторинг

### Проверка работы бота

1. Найдите своего бота в Telegram
2. Отправьте команду `/start`
3. Отправьте ссылку на видео с YouTube, TikTok или Instagram

### Проверка базы данных

```bash
docker-compose exec db psql -U botuser -d tg_bots

# Проверить пользователей
SELECT * FROM users;

# Проверить задачи
SELECT id, status, platform, created_at FROM tasks ORDER BY created_at DESC LIMIT 10;
```

### Проверка Redis

```bash
docker-compose exec redis redis-cli

# Проверить очередь
LLEN taskiq:list
```

## Обновление кода

```bash
# Остановить сервисы
docker-compose down

# Обновить код (git pull или изменения)

# Пересобрать образы
docker-compose build

# Запустить
docker-compose up -d
```

## Troubleshooting

### Бот не отвечает

1. Проверьте логи: `docker-compose logs bot-downloader`
2. Проверьте токен бота в `.env`
3. Убедитесь, что все контейнеры запущены: `docker-compose ps`

### Видео не скачивается

1. Проверьте логи воркера: `docker-compose logs worker-downloader`
2. Убедитесь, что Redis работает: `docker-compose exec redis redis-cli ping`
3. Проверьте доступность видео (откройте в браузере)

### Ошибка "File too large"

Видео превышает 2 GB - это ограничение Telegram. Попробуйте другое видео.

### Instagram не работает

1. Добавьте cookies (см. шаг 2)
2. Перезапустите воркер: `docker-compose restart worker-downloader`

## Production настройки

### Webhook режим

В `.env` добавьте:

```env
WEBHOOK_HOST=https://your-domain.com
WEBHOOK_PATH=/webhook/downloader
```

### SSL сертификаты

Используйте Nginx или Traefik для терминации SSL.

### Масштабирование воркеров

Увеличьте количество воркеров:

```bash
docker-compose up -d --scale worker-downloader=3
```

### Backup базы данных

```bash
docker-compose exec db pg_dump -U botuser tg_bots > backup.sql
```

Восстановление:

```bash
docker-compose exec -T db psql -U botuser tg_bots < backup.sql
```

## Безопасность

1. **Не публикуйте `.env` файл!**
2. Используйте сильные пароли для PostgreSQL
3. Ограничьте доступ к портам (используйте firewall)
4. Регулярно обновляйте зависимости
5. Мониторьте логи на подозрительную активность

## Поддержка

При возникновении проблем:

1. Проверьте логи всех сервисов
2. Убедитесь в правильности конфигурации `.env`
3. Проверьте доступность всех сервисов
4. Изучите документацию в `README.md`

