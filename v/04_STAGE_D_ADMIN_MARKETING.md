📂 ФАЙЛ: 04_STAGE_D_FULL_ADMIN_SPEC.md
📡 STAGE D: THE CONTROL CENTER (Admin Panel & CRM)
Роль: Fullstack Developer (FastAPI + Next.js + Celery). Цель: Создать единую точку управления тремя ботами, рекламой и массовыми рассылками с сегментацией.

1. БЭКЕНД АРХИТЕКТУРА (FastAPI)
1.1. Аутентификация (Security)
Метод: OAuth2 (JWT Tokens).

Доступ: Только один Супер-Админ.

Config: Логин/Пароль хранятся в .env (ADMIN_USERNAME, ADMIN_PASSWORD_HASH). Базу для админов не раздуваем.

1.2. Сегментация Аудитории (Smart Segments Logic)
Система должна на лету считать сегменты SQL-запросами.

👶 Новички (New): created_at >= NOW() - INTERVAL '24 HOURS'

🔥 Активные (Active): last_active_at >= NOW() - INTERVAL '7 DAYS'

😴 Спящие (Sleeping): last_active_at < NOW() - INTERVAL '30 DAYS'

💀 Мертвые (Dead): is_blocked = TRUE (Боты сами должны ловить ошибку BotBlocked и ставить этот флаг).

1.3. API Endpoints (Детализация)
Group: Analytics

GET /admin/stats/summary:

Возвращает: total_users, dau (за сегодня), active_24h, cpu_usage (через psutil), ram_usage.

GET /admin/stats/chart:

Params: period (week/month).

Returns: Массив [date, users_count, actions_count] для графиков.

Group: Users

GET /admin/users:

Params: page, limit, segment (new/active/sleep), source_bot (downloader/converter).

Returns: Список юзеров с пагинацией.

Group: Ads (Footer)

POST /admin/ads/footer:

Body: {"text": "Sub to <a href="...">Channel</a>", "is_active": true}.

Logic: Сохранить в БД -> Обновить ключ в Redis (чтобы боты не долбили БД).

Group: Broadcast (Рассылка)

POST /admin/broadcast/create:

Body:

JSON

{
  "text": "Мы обновили бота! Жми кнопку.",
  "button_text": "Попробовать",
  "button_url": "https://...",
  "target_segment": "sleeping",  // Кому шлем
  "target_bot": "all"            // В каком боте слать
}
Logic: Создает запись в таблице campaigns со статусом PENDING.

2. ВОРКЕР РАССЫЛКИ (The Broadcaster)
Это самый критичный модуль. Если он написан криво — ботов забанят.

Технология: Celery Task.

Лимиты (Throttling): Строго 25 сообщений в секунду на один токен бота. Использовать библиотеку aiolimiter внутри воркера.

Алгоритм работы:

Воркер берет кампанию PENDING. Меняет статус на PROCESSING.

Делает SQL SELECT telegram_id FROM users WHERE ... (по сегменту). Итератор (batch) по 1000 юзеров (Server-side cursor).

Отправляет сообщение через Local Bot API.

Обработка ошибок:

403 Forbidden (Юзер блокнул бота): Делаем UPDATE users SET is_blocked=TRUE. Не шлем ему больше.

429 Too Many Requests: asyncio.sleep(retry_after).

По завершении: Статус COMPLETED, запись в лог sent_count, failed_count.

3. ФРОНТЕНД (Next.js 14 + Shadcn UI)
Стиль: "ElevenLabs aesthetic" (Чистый, серый фон bg-zinc-50, белые карточки, скругления rounded-xl).

3.1. Страницы
Login: Простое окно ввода пароля.

Dashboard:

Карточки-счетчики (Users, Online, Server Load).

График (Recharts): Рост аудитории.

Таблица "Recent Logs": Кто что сейчас качает/конвертирует.

Users:

Таблица (TanStack Table). Колонки: ID, Username, Откуда пришел, Дата реги, Статус.

Фильтры: "Показать только Спящих", "Показать пришедших с ТикТока".

Broadcast:

Форма создания рассылки.

Предпросмотр сообщения (Визуальный макет, как это будет в ТГ).

Выбор сегмента (Dropdown).

История рассылок (Таблица: Дата, Текст, Доставлено, Кликов).

Settings:

Поле ввода Footer Ads (Rich Text Editor или просто Textarea с поддержкой HTML тегов).