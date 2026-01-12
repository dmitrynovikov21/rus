MASTER SPEC: UNIFIED ADMIN PANEL & CRM
1. Архитектура и Стек
Админка — это отдельный сервис. Он не тормозит работу ботов.
Backend: FastAPI (Python). Работает с той же БД, что и боты.
Frontend: React (рекомендую React Admin или Mantine UI) — это фреймворки, где уже готовы таблицы, фильтры и графики. Вайбкодер соберет на них интерфейс за час.
Database: Read-Only доступ к таблицам ботов + Write доступ к таблицам рассылок.
Auth: JWT Tokens (Hardcoded admin/password в конфиге для начала).

2. Модуль аналитики (BI Core)
Вайбкодер должен создать API, которое агрегирует сырые данные в метрики. Не заставляй фронтенд считать цифры, это должен делать SQL.
2.1. Dashboard (Главный экран)
Эндпоинт: GET /api/stats/dashboard Что выводим:
Real-time Queues:
Downloader: Redis.llen('downloader_queue')
Converter: Redis.llen('converter_queue')
Compressor: Redis.llen('compressor_queue')
Total Users: Цифра всех уникальных юзеров.
Active Workers: Статус контейнеров (Health check).
2.2. User Growth & Retention (Графики)
Эндпоинт: GET /api/stats/growth?range=30d Визуализация: Линейный график.
New Users: Кол-во новых users с группировкой по дням (GROUP BY date(created_at)).
Active Users (DAU): Кол-во уникальных user_id в таблице tasks за последние 24ч.
Churn Rate (Отвал): % пользователей, которые не делали задач более 30 дней.
2.3. Cross-Usage (Пересечение аудиторий)
Эндпоинт: GET /api/stats/cross-usage Визуализация: Диаграмма Венна (или таблица).
Сколько юзеров юзают только Скачиватель.
Сколько юзеров юзают Скачиватель + Конвертер.
Сколько юзеров юзают Всё.
SQL логика: SELECT user_id, array_agg(distinct bot_type) FROM tasks GROUP BY user_id.

3. Модуль Сегментации Клиентов (CRM)
Самая важная часть для маркетинга. Мы не храним категории жестко, мы вычисляем их на лету (Smart Segments).
Требование: Реализовать фильтрацию пользователей по критериям.
Категории (Segments):
👶 Newbies (Новички): Дата регистрации < 3 дней назад.
🔥 Power Users (Активные): > 10 задач за последнюю неделю.
😴 Sleepers (Спящие): Последняя активность > 30 дней назад.
💀 Dead (Мертвые): Бот заблокирован (получена ошибка BotBlocked при рассылке).
📹 Downloaders Only: Только качают, не конвертируют.
📎 Converters Only: Только конвертируют.
Интерфейс таблицы пользователей:
Колонки: ID, Username, Registration Date, Last Active, Total Tasks, Tags (Auto).
Фильтры (Select): "Показать только Спящих", "Показать только тех, кто пришел с TikTok бота".

4. Модуль Рассылок (Broadcast Engine)
Это то, чем ты будешь зарабатывать или возвращать юзеров.
4.1. Создание рассылки (Wizard)
Вайбкодер должен сделать форму:
Выбор аудитории (Targeting):
[ ] All Users (Все)
[ ] By Bot (Только юзеры Скачивателя)
[ ] By Segment (Только "Спящие", чтобы их разбудить)
[ ] By Language (Только ru)
Контент:
Текст.
Медиа (Фото/Видео по file_id или загрузка).
Кнопка (Text + URL).
Настройки:
Скорость рассылки (например, 20 сообщений в секунду, чтобы Телеграм не забанил бота).
Отложенный старт (дата/время).
4.2. Техническая реализация (Queue Worker)
Рассылка — это тяжелая задача. Она не должна вешать админку.
При нажатии "Отправить" -> Создается запись в таблице broadcasts.
Создается фоновая задача в TaskIQ (broadcast_task).
Задача берет пачку юзеров (по 1000 шт) и рассылает.
Обработка блокировок: Если бот получает 403 Forbidden (Bot blocked by user):
Помечаем юзера в базе флагом is_active = False.
Исключаем из будущих рассылок (чтобы не тратить ресурсы).
4.3. Статистика рассылки
После завершения я хочу видеть:
✅ Отправлено: 150,000
🚫 Заблокировано (пользователь удалил бота): 12,000
⌛ Время выполнения: 2 часа.

5. Addendum: Configuration for AI-Coder
Скопируй это вайбкодеру, чтобы он собрал именно то, что нужно.
Стек для Админки
Backend: FastAPI, SQLAlchemy, Pydantic.
Frontend: React + React-Admin (библиотека ra-data-simple-rest). Это сэкономит 100 часов верстки таблиц.
Charts: Recharts (для графиков React).
SQL Views (Для ускорения аналитики)
Скажи AI: "Создай в базе PostgreSQL материализованные представления (Materialized Views) для статистики, чтобы дашборд не тормозил при 200к юзерах."
Пример SQL для AI:
SQL
-- Daily Stats View (обновляется раз в час)
CREATE MATERIALIZED VIEW analytics_daily AS
SELECT
    DATE(created_at) as day,
    bot_type,
    COUNT(*) as tasks_count,
    COUNT(DISTINCT user_id) as active_users
FROM tasks
GROUP BY 1, 2;

API Endpoints Spec (Для AI)
Python
# Определение сегментов для фильтрации
class UserSegment(str, Enum):
    ALL = "all"
    ACTIVE_7_DAYS = "active_7d"
    INACTIVE_30_DAYS = "inactive_30d"
    BLOCKED = "blocked"

# Модель создания рассылки
class BroadcastCreate(BaseModel):
    bot_selection: List[str] # ['downloader', 'converter']
    segment: UserSegment
    message_text: str
    button_url: str | None
    button_text: str | None
    image_url: str | None

